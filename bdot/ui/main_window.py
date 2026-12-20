"""Główne okno przeglądarki mapy topograficznej BDOT10k."""
import os
import time
from typing import Optional

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QStatusBar,
    QToolBar,
)

from bdot.cartography import SilnikStylow
from bdot.core import wczytaj_powiat_i_zbuduj_indeks
from bdot.ui.inspect_panel import PanelIdentyfikacji
from bdot.ui.layer_panel import PanelWarstw
from bdot.ui.map_widget import MapaBDOT


class Aplikacja(QMainWindow):
    def __init__(self, sciezka_startowa: Optional[str] = None):
        super().__init__()
        self.setWindowTitle("BDOT10k – Przeglądarka mapy topograficznej 1:10 000")
        self.resize(1440, 900)

        self.silnik_stylow = SilnikStylow()
        self._utworz_pasek_stanu()
        self._utworz_widok_mapy()
        self._utworz_panele()
        self._utworz_pasek_narzedzi()

        if sciezka_startowa and os.path.exists(sciezka_startowa):
            QTimer.singleShot(50, lambda: self.wczytaj_zrodlo(sciezka_startowa))

    def _utworz_pasek_stanu(self):
        self.pasek_stanu = QStatusBar()
        self.setStatusBar(self.pasek_stanu)

        self.etykieta_info = QLabel("Wskaż katalog powiatu BDOT10k lub archiwum ZIP")
        self.etykieta_wydajnosc = QLabel("Indeks: R-Tree (WŁ) | Zapytanie: --- ms | Render: --- ms")
        self.etykieta_skali = QLabel("Skala: ---")
        self.etykieta_wspolrzednych = QLabel("PL-1992: X (Północ): --- m | Y (Wschód): --- m")

        self.pasek_stanu.addWidget(self.etykieta_info, 1)
        self.pasek_stanu.addPermanentWidget(self.etykieta_wydajnosc)
        self.pasek_stanu.addPermanentWidget(self.etykieta_skali)
        self.pasek_stanu.addPermanentWidget(self.etykieta_wspolrzednych)

    def _utworz_widok_mapy(self):
        self.widok = MapaBDOT(
            silnik_stylow=self.silnik_stylow,
            status_callback=self.pokaz_wspolrzedne,
            render_info_callback=self.pokaz_wydajnosc,
            skala_callback=self.pokaz_skale,
        )
        self.setCentralWidget(self.widok)

    def _utworz_panele(self):
        self.panel_warstw = PanelWarstw(self.silnik_stylow, self)
        self.panel_warstw.warstwy_zmienione.connect(self._ustaw_aktywne_warstwy)
        self.panel_warstw.styl_zmieniony.connect(self.widok.odswiez_widok)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.panel_warstw)

        self.panel_identyfikacji = PanelIdentyfikacji(self.silnik_stylow, self)
        self.panel_identyfikacji.obiekt_wybrany.connect(self.widok.ustaw_podswietlony_obiekt)
        self.panel_identyfikacji.tolerancja_zmieniona.connect(self._ustaw_tolerancje)
        self.widok.identyfikacja_callback = self.panel_identyfikacji.pokaz_wyniki
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.panel_identyfikacji)

    def _utworz_pasek_narzedzi(self):
        pasek = QToolBar("Główne akcje")
        pasek.setMovable(False)
        self.addToolBar(pasek)

        akcja_folder = QAction("Wczytaj katalog", self)
        akcja_folder.setToolTip("Wskaż rozpakowany katalog powiatu BDOT10k")
        akcja_folder.triggered.connect(self.otworz_katalog)
        pasek.addAction(akcja_folder)

        akcja_zip = QAction("Wczytaj ZIP", self)
        akcja_zip.setToolTip("Wczytaj paczkę powiatu BDOT10k bezpośrednio z pliku ZIP")
        akcja_zip.triggered.connect(self.otworz_zip)
        pasek.addAction(akcja_zip)

        pasek.addSeparator()

        akcja_plus = QAction("Powiększ (+)", self)
        akcja_plus.triggered.connect(lambda: self.widok.powieksz())
        pasek.addAction(akcja_plus)

        akcja_minus = QAction("Pomniejsz (-)", self)
        akcja_minus.triggered.connect(lambda: self.widok.pomniejsz())
        pasek.addAction(akcja_minus)

        akcja_calosc = QAction("Widok całości", self)
        akcja_calosc.triggered.connect(self.widok.dopasuj_do_calosci)
        pasek.addAction(akcja_calosc)

        akcja_10k = QAction("1:10 000", self)
        akcja_10k.setToolTip("Ustaw nominalną skalę mapy topograficznej 1:10 000")
        akcja_10k.triggered.connect(lambda: self.widok.ustaw_skale_docelowa(10000.0))
        pasek.addAction(akcja_10k)

        pasek.addSeparator()

        pasek.addWidget(QLabel(" Styl: "))
        self.combo_tryb = QComboBox()
        self.combo_tryb.addItem("Topograficzna 1:10 000", "topo")
        self.combo_tryb.addItem("Uproszczona (kolory warstw)", "uproszczony")
        self.combo_tryb.currentIndexChanged.connect(self._zmien_tryb_stylu)
        pasek.addWidget(self.combo_tryb)

        self.chk_skala = QCheckBox("Ukrywaj wg skali")
        self.chk_skala.setChecked(True)
        self.chk_skala.setToolTip("Ukrywa szczegółowe warstwy przy małych skalach")
        self.chk_skala.toggled.connect(self._przelacz_ukrywanie_wg_skali)
        pasek.addWidget(self.chk_skala)

        pasek.addSeparator()

        self.chk_indeks = QCheckBox("Indeks R-Tree")
        self.chk_indeks.setChecked(True)
        self.chk_indeks.setToolTip("Włącza lub wyłącza przestrzenny indeks STR R-Tree (domyślnie włączony)")
        self.chk_indeks.toggled.connect(self._przelacz_indeks)
        pasek.addWidget(self.chk_indeks)

        akcja_bench = QAction("Benchmark R-Tree", self)
        akcja_bench.setToolTip("Porównaj czas zapytania i rysowania bieżącego widoku Z indeksem i BEZ indeksu")
        akcja_bench.triggered.connect(self.uruchom_benchmark)
        pasek.addAction(akcja_bench)

    def _ustaw_aktywne_warstwy(self, aktywne: set):
        self.widok.aktywne_klasy = aktywne
        self.widok.odswiez_widok()

    def _ustaw_tolerancje(self, tolerancja_px: float):
        self.widok.tolerancja_klik_px = tolerancja_px

    def _zmien_tryb_stylu(self, _index: int):
        self.silnik_stylow.tryb = self.combo_tryb.currentData()
        self.widok.odswiez_widok()

    def _przelacz_ukrywanie_wg_skali(self, stan: bool):
        self.silnik_stylow.ukrywaj_wg_skali = stan
        self.widok.odswiez_widok()

    def _przelacz_indeks(self, stan: bool):
        self.widok.uzyj_indeksu = stan
        self.widok.odswiez_widok()

    def otworz_katalog(self):
        wybrany = QFileDialog.getExistingDirectory(self, "Wybierz katalog powiatu BDOT10k")
        if wybrany:
            self.wczytaj_zrodlo(wybrany)

    def otworz_zip(self):
        wybrany, _ = QFileDialog.getOpenFileName(
            self, "Wybierz archiwum ZIP z paczką BDOT10k", "", "Archiwa ZIP (*.zip)"
        )
        if wybrany:
            self.wczytaj_zrodlo(wybrany)

    def wczytaj_zrodlo(self, sciezka: str):
        self.etykieta_info.setText(f"Wczytywanie {os.path.basename(sciezka)} i budowa R-drzew (STR)...")
        postep = QProgressDialog("Parsowanie strumieniowe GML i budowa STR R-Tree...", None, 0, 100, self)
        postep.setWindowTitle("Wczytywanie BDOT10k")
        postep.setWindowModality(Qt.WindowModality.WindowModal)
        postep.setMinimumDuration(0)
        postep.show()

        def aktualizuj_postep(biezacy: int, razem: int, klasa: str):
            postep.setMaximum(max(1, razem))
            postep.setValue(biezacy)
            postep.setLabelText(f"Parsowanie ({biezacy}/{razem}): {klasa}")
            QApplication.processEvents()

        try:
            start_budowy = time.perf_counter()
            indeks, bbox = wczytaj_powiat_i_zbuduj_indeks(sciezka, progress_callback=aktualizuj_postep)
            czas_budowy = time.perf_counter() - start_budowy
            postep.close()

            if indeks.laczna_liczba_obiektow == 0:
                QMessageBox.warning(self, "Brak danych", "Nie wczytano żadnych obiektów BDOT10k z wybranego źródła.")
                return

            self.silnik_stylow.wyczysc_nadpisania()
            aktywne = self.panel_warstw.wypelnij(indeks)
            self.widok.ustaw_indeks(indeks, bbox, aktywne)
            self.panel_identyfikacji.wyczysc()

            stat = indeks.statystyki_indeksu()
            nazwa = os.path.basename(sciezka.rstrip('/\\'))
            self.etykieta_info.setText(
                f"{nazwa} | Obiekty: {indeks.laczna_liczba_obiektow:,} | "
                f"Warstwy: {stat['liczba_warstw']} | Węzły R-Tree: {stat['liczba_wezlow']:,} | "
                f"Budowa: {czas_budowy:.2f} s"
            )
        except Exception as e:
            postep.close()
            QMessageBox.critical(self, "Błąd wczytywania", f"Wystąpił błąd podczas wczytywania danych:\n{e}")

    def uruchom_benchmark(self):
        wynik = self.widok.wykonaj_benchmark_indeksu()
        if wynik is None:
            QMessageBox.information(self, "Benchmark R-Tree", "Najpierw wczytaj dane powiatu BDOT10k.")
            return

        q_r = wynik['rtree_query_ms']
        q_l = wynik['linear_query_ms']
        t_r = wynik['rtree_total_ms']
        t_l = wynik['linear_total_ms']
        przysp_q = q_l / max(q_r, 1e-4)
        przysp_t = t_l / max(t_r, 1e-4)
        redukcja_testow = wynik['linear_tests'] / max(wynik['rtree_tests'], 1.0)

        msg = (
            f"Porównanie dla bieżącego widoku (skala 1:{int(round(wynik['mianownik'])):,}):\n"
            f"Wszystkich obiektów w powiecie: {int(wynik['wszystkie']):,}\n"
            f"Kandydatów w widoku: {int(wynik['kandydaci']):,} (narysowano: {int(wynik['narysowane']):,})\n\n"
            f"1) Z indeksem STR R-Tree:\n"
            f"   • Czas zapytania: {q_r:.2f} ms ({int(wynik['rtree_tests']):,} testów bbox)\n"
            f"   • Czas rysowania: {wynik['rtree_draw_ms']:.2f} ms\n"
            f"   • Łącznie: {t_r:.2f} ms\n\n"
            f"2) Bez indeksu (przeszukiwanie liniowe):\n"
            f"   • Czas zapytania: {q_l:.2f} ms ({int(wynik['linear_tests']):,} testów bbox)\n"
            f"   • Czas rysowania: {wynik['linear_draw_ms']:.2f} ms\n"
            f"   • Łącznie: {t_l:.2f} ms\n\n"
            f"Przyspieszenie zapytania: {przysp_q:.1f}x\n"
            f"Redukcja testów bbox: {redukcja_testow:.1f}x\n"
            f"Przyspieszenie całkowite klatki: {przysp_t:.2f}x"
        ).replace(",", " ")
        if wynik['wszystkie'] > 0 and (wynik['kandydaci'] / wynik['wszystkie']) > 0.5:
            msg += (
                "\n\nUwaga: w bieżącym oddaleniu widoczna jest większość obiektów powiatu – "
                "największy zysk z R-drzewa widać przy zbliżeniu (np. 1:10 000 – 1:5 000)."
            )
        QMessageBox.information(self, "Benchmark: Z indeksem R-Tree vs Bez indeksu", msg)

    def pokaz_wydajnosc(
        self,
        narysowane: int,
        kandydaci: int,
        wszystkie: int,
        zapytanie_ms: float,
        rysowanie_ms: float,
        lacznie_ms: float,
        testy_bbox: int,
        uzyto_indeksu: bool,
        przyrostowo: bool,
    ):
        tryb_idx = "R-Tree (WŁ)" if uzyto_indeksu else "BEZ indeksu (liniowo)"
        dopisek = " [pan]" if przyrostowo else ""
        self.etykieta_wydajnosc.setText(
            f"Indeks: {tryb_idx}{dopisek} | Zapytanie: {zapytanie_ms:.1f} ms ({testy_bbox:,} testów) | "
            f"Rys.: {rysowanie_ms:.1f} ms | Razem: {lacznie_ms:.1f} ms | "
            f"Obiekty: {narysowane:,} / {wszystkie:,}"
        )

    def pokaz_skale(self, mianownik: float):
        self.etykieta_skali.setText(f"Skala 1:{int(round(mianownik)):,}".replace(",", " "))

    def pokaz_wspolrzedne(self, x_teren: float, y_teren: float):
        self.etykieta_wspolrzednych.setText(
            f"PL-1992: X (Północ) = {x_teren:,.2f} m | Y (Wschód) = {y_teren:,.2f} m"
        )
