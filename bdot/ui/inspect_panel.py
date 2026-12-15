"""Panel identyfikacji obiektów BDOT10k (lista trafień, parametry geometrii i tabela atrybutów)."""
from typing import List

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QDockWidget,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from bdot.cartography import SilnikStylow
from bdot.core import (
    KATEGORIE_OPISY,
    WynikIdentyfikacji,
    dlugosc_obiektu_m,
    pole_obiektu_m2,
)


class PanelIdentyfikacji(QDockWidget):
    """Dokowany panel prezentujący zidentyfikowane obiekty oraz ich atrybuty."""

    obiekt_wybrany = pyqtSignal(object)
    tolerancja_zmieniona = pyqtSignal(float)

    def __init__(self, silnik_stylow: SilnikStylow, parent=None):
        super().__init__("Identyfikacja obiektu", parent)
        self.silnik_stylow = silnik_stylow
        self.ostatnie_trafienia: List[WynikIdentyfikacji] = []

        self.setAllowedAreas(Qt.DockWidgetArea.RightDockWidgetArea | Qt.DockWidgetArea.LeftDockWidgetArea)
        self.setMinimumWidth(310)
        self._zbuduj_interfejs()

    def _zbuduj_interfejs(self):
        kontener = QWidget()
        uklad = QVBoxLayout(kontener)
        uklad.setContentsMargins(6, 6, 6, 6)
        uklad.setSpacing(6)

        wiersz_tol = QHBoxLayout()
        wiersz_tol.addWidget(QLabel("Tolerancja linii/punktów (px):"))
        self.spin_tolerancja = QSpinBox()
        self.spin_tolerancja.setRange(2, 25)
        self.spin_tolerancja.setValue(6)
        self.spin_tolerancja.valueChanged.connect(lambda v: self.tolerancja_zmieniona.emit(float(v)))
        wiersz_tol.addWidget(self.spin_tolerancja)
        uklad.addLayout(wiersz_tol)

        self.etykieta_klik = QLabel("Kliknij obiekt na mapie, aby wyświetlić klasę i atrybuty.")
        self.etykieta_klik.setWordWrap(True)
        uklad.addWidget(self.etykieta_klik)

        self.lista_trafien = QListWidget()
        self.lista_trafien.setMaximumHeight(150)
        self.lista_trafien.currentRowChanged.connect(self._wybrano_trafienie)
        uklad.addWidget(self.lista_trafien)

        self.tabela_atrybutow = QTableWidget(0, 2)
        self.tabela_atrybutow.setHorizontalHeaderLabels(["Atrybut", "Wartość"])
        self.tabela_atrybutow.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.tabela_atrybutow.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tabela_atrybutow.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tabela_atrybutow.setAlternatingRowColors(True)
        uklad.addWidget(self.tabela_atrybutow, 1)

        self.setWidget(kontener)

    def wyczysc(self):
        self.ostatnie_trafienia = []
        self.lista_trafien.clear()
        self.tabela_atrybutow.setRowCount(0)
        self.etykieta_klik.setText("Kliknij obiekt na mapie, aby wyświetlić klasę i atrybuty.")

    def pokaz_wyniki(self, wyniki: List[WynikIdentyfikacji], x_polnoc: float, y_wschod: float):
        self.ostatnie_trafienia = wyniki
        self.lista_trafien.clear()
        self.tabela_atrybutow.setRowCount(0)

        if not wyniki:
            self.etykieta_klik.setText(
                f"Brak obiektów w punkcie X={x_polnoc:,.2f} m, Y={y_wschod:,.2f} m."
            )
            return

        self.etykieta_klik.setText(
            f"Znaleziono {len(wyniki)} obiekt(y) w punkcie X={x_polnoc:,.2f} m, Y={y_wschod:,.2f} m:"
        )
        for w in wyniki:
            obj = w.obiekt
            opis = self.silnik_stylow.pobierz_opis_klasy(obj.klasa)
            szczegol = (
                obj.atrybuty.get('nazwa')
                or obj.atrybuty.get('ulicaNazwa1')
                or obj.atrybuty.get('klasaDrogi')
                or obj.atrybuty.get('funkcjaSzczegolowaBudynku')
                or obj.atrybuty.get('rodzaj')
                or ''
            )
            info_d = "wewnątrz" if obj.typ_geometrii == 'A' else f"d={w.odleglosc_px:.1f} px"
            self.lista_trafien.addItem(QListWidgetItem(f"{obj.klasa} – {szczegol or opis} ({info_d})"))

        self.lista_trafien.setCurrentRow(0)

    def _wybrano_trafienie(self, row: int):
        if row < 0 or row >= len(self.ostatnie_trafienia):
            return
        trafienie = self.ostatnie_trafienia[row]
        obj = trafienie.obiekt
        self.obiekt_wybrany.emit(obj)

        wiersze = [
            ("Klasa", f"{obj.klasa} ({self.silnik_stylow.pobierz_opis_klasy(obj.klasa)})"),
            ("Kategoria", f"{obj.kategoria} – {KATEGORIE_OPISY.get(obj.kategoria, '')}"),
            ("Typ geometrii", {'A': 'Poligon (_A)', 'L': 'Linia (_L)', 'P': 'Punkt (_P)'}.get(obj.typ_geometrii, obj.typ_geometrii)),
            ("ID obiektu", obj.id_obiektu or "—"),
        ]
        if obj.typ_geometrii == 'A':
            pole = pole_obiektu_m2(obj)
            wiersze.append(("Pole powierzchni", f"{pole:,.1f} m² ({pole / 10000.0:.3f} ha)"))
            if obj.otwory_e:
                wiersze.append(("Liczba otworów", str(len(obj.otwory_e))))
        elif obj.typ_geometrii == 'L':
            wiersze.append(("Długość", f"{dlugosc_obiektu_m(obj):,.1f} m"))
            wiersze.append(("Odległość od kliknięcia", f"{trafienie.odleglosc_m:.2f} m ({trafienie.odleglosc_px:.1f} px)"))
        else:
            wiersze.append(("Odległość od kliknięcia", f"{trafienie.odleglosc_m:.2f} m ({trafienie.odleglosc_px:.1f} px)"))

        if obj.czesci:
            wiersze.append(("Liczba części geometrii", str(len(obj.czesci))))

        for k in sorted(obj.atrybuty.keys()):
            wiersze.append((k, str(obj.atrybuty[k])))

        self.tabela_atrybutow.setRowCount(len(wiersze))
        for idx, (k, v) in enumerate(wiersze):
            self.tabela_atrybutow.setItem(idx, 0, QTableWidgetItem(k))
            self.tabela_atrybutow.setItem(idx, 1, QTableWidgetItem(v))
