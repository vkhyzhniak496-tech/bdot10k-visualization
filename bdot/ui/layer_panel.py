"""Panel warstw BDOT10k (drzewo kategorii, wyszukiwarka, zmiana koloru i grubości linii)."""
from typing import Dict, Optional, Set

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QColorDialog,
    QDockWidget,
    QDoubleSpinBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from bdot.cartography import SilnikStylow
from bdot.core import KATEGORIE_OPISY, KOLEJNOSC_KATEGORII, IndeksPowiatu


def ikona_koloru(kolor: QColor, rozmiar: int = 14) -> QIcon:
    pm = QPixmap(rozmiar, rozmiar)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setBrush(kolor)
    p.setPen(QColor(60, 60, 60))
    p.drawRect(1, 1, rozmiar - 3, rozmiar - 3)
    p.end()
    return QIcon(pm)


class PanelWarstw(QDockWidget):
    """Dokowany panel wyboru warstw pogrupowanych wg kategorii oraz edycji koloru i grubości linii."""

    warstwy_zmienione = pyqtSignal(set)
    styl_zmieniony = pyqtSignal()

    def __init__(self, silnik_stylow: SilnikStylow, parent=None):
        super().__init__("Warstwy BDOT10k", parent)
        self.silnik_stylow = silnik_stylow
        self._odswiezenie_zaplanowane = False
        self._wybrana_klasa: Optional[str] = None
        self._wezly_klas: Dict[str, QTreeWidgetItem] = {}

        self.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea)
        self.setMinimumWidth(290)
        self._zbuduj_interfejs()

    def _zbuduj_interfejs(self):
        kontener = QWidget()
        uklad = QVBoxLayout(kontener)
        uklad.setContentsMargins(6, 6, 6, 6)
        uklad.setSpacing(6)

        self.pole_filtra = QLineEdit()
        self.pole_filtra.setPlaceholderText("Filtruj warstwy (np. BUBD, droga, las)...")
        self.pole_filtra.textChanged.connect(self._filtruj_drzewo)
        uklad.addWidget(self.pole_filtra)

        wiersz_btn = QHBoxLayout()
        btn_wszystkie = QPushButton("Zaznacz wszystko")
        btn_wszystkie.clicked.connect(lambda: self.ustaw_wszystkie(True))
        btn_zadne = QPushButton("Odznacz wszystko")
        btn_zadne.clicked.connect(lambda: self.ustaw_wszystkie(False))
        wiersz_btn.addWidget(btn_wszystkie)
        wiersz_btn.addWidget(btn_zadne)
        uklad.addLayout(wiersz_btn)

        self.drzewo = QTreeWidget()
        self.drzewo.setHeaderLabel("Kategorie i klasy obiektów")
        self.drzewo.itemChanged.connect(self._zaplanuj_aktualizacje)
        self.drzewo.currentItemChanged.connect(self._wybrano_element)
        uklad.addWidget(self.drzewo, 1)

        grupa_styl = QGroupBox("Styl wybranej warstwy")
        uk_styl = QVBoxLayout(grupa_styl)
        uk_styl.setSpacing(5)

        self.etykieta_warstwy = QLabel("Zaznacz klasę na liście powyżej")
        self.etykieta_warstwy.setWordWrap(True)
        uk_styl.addWidget(self.etykieta_warstwy)

        wiersz_kolor = QHBoxLayout()
        self.btn_kolor = QPushButton("Zmień kolor...")
        self.btn_kolor.setEnabled(False)
        self.btn_kolor.clicked.connect(self._zmien_kolor)
        wiersz_kolor.addWidget(self.btn_kolor)

        self.btn_reset = QPushButton("Domyślny")
        self.btn_reset.setEnabled(False)
        self.btn_reset.setToolTip("Przywraca domyślny styl 1:10 000 dla tej warstwy")
        self.btn_reset.clicked.connect(self._resetuj_styl)
        wiersz_kolor.addWidget(self.btn_reset)
        uk_styl.addLayout(wiersz_kolor)

        wiersz_grub = QHBoxLayout()
        wiersz_grub.addWidget(QLabel("Grubość linii (px):"))
        self.spin_grubosc = QDoubleSpinBox()
        self.spin_grubosc.setRange(0.5, 12.0)
        self.spin_grubosc.setSingleStep(0.5)
        self.spin_grubosc.setDecimals(1)
        self.spin_grubosc.setEnabled(False)
        self.spin_grubosc.valueChanged.connect(self._zmien_grubosc)
        wiersz_grub.addWidget(self.spin_grubosc)
        uk_styl.addLayout(wiersz_grub)

        uklad.addWidget(grupa_styl)
        self.setWidget(kontener)

    def wypelnij(self, indeks: IndeksPowiatu) -> Set[str]:
        self.drzewo.blockSignals(True)
        self.drzewo.clear()
        self._wezly_klas.clear()

        struktura = indeks.pobierz_strukture_warstw()
        aktywne: Set[str] = set()
        kolejnosc = KOLEJNOSC_KATEGORII + [k for k in struktura.keys() if k not in KOLEJNOSC_KATEGORII]

        for kat in kolejnosc:
            if kat not in struktura:
                continue

            opis_kat = KATEGORIE_OPISY.get(kat, f"Kategoria {kat}")
            suma_kat = sum(liczba for _, liczba in struktura[kat])
            wezel_kat = QTreeWidgetItem(self.drzewo, [f"{kat} – {opis_kat} ({suma_kat:,})"])
            wezel_kat.setFlags(
                wezel_kat.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsAutoTristate
            )
            wezel_kat.setCheckState(0, Qt.CheckState.Checked)

            for nazwa_klasy, liczba in struktura[kat]:
                opis_klasy = self.silnik_stylow.pobierz_opis_klasy(nazwa_klasy)
                wezel_klasy = QTreeWidgetItem(wezel_kat, [f"{nazwa_klasy} ({liczba:,})"])
                wezel_klasy.setToolTip(0, f"{nazwa_klasy}: {opis_klasy}")
                wezel_klasy.setFlags(wezel_klasy.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                wezel_klasy.setCheckState(0, Qt.CheckState.Checked)
                wezel_klasy.setData(0, Qt.ItemDataRole.UserRole, nazwa_klasy)
                wezel_klasy.setIcon(0, ikona_koloru(self.silnik_stylow.pobierz_kolor_warstwy(nazwa_klasy)))
                self._wezly_klas[nazwa_klasy] = wezel_klasy
                aktywne.add(nazwa_klasy)

        self.drzewo.expandAll()
        self.drzewo.blockSignals(False)
        return aktywne

    def pobierz_aktywne_klasy(self) -> Set[str]:
        aktywne: Set[str] = set()
        for i in range(self.drzewo.topLevelItemCount()):
            wezel_kat = self.drzewo.topLevelItem(i)
            for j in range(wezel_kat.childCount()):
                wezel_klasy = wezel_kat.child(j)
                if wezel_klasy.checkState(0) == Qt.CheckState.Checked:
                    nazwa_klasy = wezel_klasy.data(0, Qt.ItemDataRole.UserRole)
                    if nazwa_klasy:
                        aktywne.add(nazwa_klasy)
        return aktywne

    def ustaw_wszystkie(self, stan: bool):
        self.drzewo.blockSignals(True)
        docelowy = Qt.CheckState.Checked if stan else Qt.CheckState.Unchecked
        for i in range(self.drzewo.topLevelItemCount()):
            kat_item = self.drzewo.topLevelItem(i)
            kat_item.setCheckState(0, docelowy)
            for j in range(kat_item.childCount()):
                kat_item.child(j).setCheckState(0, docelowy)
        self.drzewo.blockSignals(False)
        self._emituj_zmiane_warstw()

    def _filtruj_drzewo(self, tekst: str):
        fraza = tekst.strip().lower()
        for i in range(self.drzewo.topLevelItemCount()):
            kat_item = self.drzewo.topLevelItem(i)
            widoczne = 0
            for j in range(kat_item.childCount()):
                kl_item = kat_item.child(j)
                klasa = (kl_item.data(0, Qt.ItemDataRole.UserRole) or "").lower()
                opis = (kl_item.toolTip(0) or "").lower()
                ukryj = bool(fraza) and (fraza not in klasa and fraza not in opis)
                kl_item.setHidden(ukryj)
                if not ukryj:
                    widoczne += 1
            kat_item.setHidden(bool(fraza) and widoczne == 0)

    def _zaplanuj_aktualizacje(self, _item: QTreeWidgetItem, _kolumna: int):
        if not self._odswiezenie_zaplanowane:
            self._odswiezenie_zaplanowane = True
            QTimer.singleShot(0, self._emituj_zmiane_warstw)

    def _emituj_zmiane_warstw(self):
        self._odswiezenie_zaplanowane = False
        self.warstwy_zmienione.emit(self.pobierz_aktywne_klasy())

    def _wybrano_element(self, current: Optional[QTreeWidgetItem], _prev: Optional[QTreeWidgetItem]):
        klasa = current.data(0, Qt.ItemDataRole.UserRole) if current else None
        self._wybrana_klasa = klasa
        ma_klase = bool(klasa)
        self.btn_kolor.setEnabled(ma_klase)
        self.btn_reset.setEnabled(ma_klase)
        self.spin_grubosc.setEnabled(ma_klase)

        if not ma_klase:
            self.etykieta_warstwy.setText("Zaznacz klasę na liście powyżej")
            return

        opis = self.silnik_stylow.pobierz_opis_klasy(klasa)
        self.etykieta_warstwy.setText(f"{klasa}\n{opis}")
        self.btn_kolor.setIcon(ikona_koloru(self.silnik_stylow.pobierz_kolor_warstwy(klasa)))

        self.spin_grubosc.blockSignals(True)
        self.spin_grubosc.setValue(self.silnik_stylow.pobierz_grubosc_warstwy(klasa))
        self.spin_grubosc.blockSignals(False)

    def _zmien_kolor(self):
        if not self._wybrana_klasa:
            return
        aktualny = self.silnik_stylow.pobierz_kolor_warstwy(self._wybrana_klasa)
        nowy = QColorDialog.getColor(aktualny, self, f"Wybierz kolor dla {self._wybrana_klasa}")
        if not nowy.isValid():
            return
        self.silnik_stylow.ustaw_nadpisanie(self._wybrana_klasa, kolor=nowy)
        self._odswiez_ikone(self._wybrana_klasa)
        self.styl_zmieniony.emit()

    def _zmien_grubosc(self, wartosc: float):
        if not self._wybrana_klasa:
            return
        self.silnik_stylow.ustaw_nadpisanie(self._wybrana_klasa, grubosc_px=wartosc)
        self.styl_zmieniony.emit()

    def _resetuj_styl(self):
        if not self._wybrana_klasa:
            return
        self.silnik_stylow.usun_nadpisanie(self._wybrana_klasa)
        self._odswiez_ikone(self._wybrana_klasa)
        self.spin_grubosc.blockSignals(True)
        self.spin_grubosc.setValue(self.silnik_stylow.pobierz_grubosc_warstwy(self._wybrana_klasa))
        self.spin_grubosc.blockSignals(False)
        self.styl_zmieniony.emit()

    def _odswiez_ikone(self, klasa: str):
        ikona = ikona_koloru(self.silnik_stylow.pobierz_kolor_warstwy(klasa))
        wezel = self._wezly_klas.get(klasa)
        if wezel is not None:
            wezel.setIcon(0, ikona)
        if klasa == self._wybrana_klasa:
            self.btn_kolor.setIcon(ikona)
