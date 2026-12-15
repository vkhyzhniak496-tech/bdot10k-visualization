"""Bufor i renderer wektorowych symboli punktowych SVG (PyQt6.QtSvg)."""
import os
from typing import Dict, Optional, Tuple

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SVG_DIR = os.path.join(PROJECT_ROOT, "assets", "svg")


class MagazynSymboliSVG:
    """Ładuje symbole SVG i buforuje zrasteryzowane QPixmap w docelowym rozmiarze w pikselach."""

    def __init__(self, katalog_svg: str = SVG_DIR):
        self.katalog_svg = katalog_svg
        self._renderery: Dict[str, Optional[QSvgRenderer]] = {}
        self._pixmapy: Dict[Tuple[str, int], Optional[QPixmap]] = {}

    def _pobierz_renderer(self, nazwa_svg: str) -> Optional[QSvgRenderer]:
        if nazwa_svg in self._renderery:
            return self._renderery[nazwa_svg]
        sciezka = os.path.join(self.katalog_svg, nazwa_svg)
        if not os.path.isfile(sciezka):
            self._renderery[nazwa_svg] = None
            return None
        renderer = QSvgRenderer(sciezka)
        if not renderer.isValid():
            self._renderery[nazwa_svg] = None
            return None
        self._renderery[nazwa_svg] = renderer
        return renderer

    def pobierz_pixmap(self, nazwa_svg: str, rozmiar_px: float) -> Optional[QPixmap]:
        # Kwantyzacja co 2 px ogranicza rozmiar cache przy płynnym skalowaniu
        rozmiar_int = max(6, min(64, int(round(rozmiar_px / 2.0) * 2)))
        klucz = (nazwa_svg, rozmiar_int)
        if klucz in self._pixmapy:
            return self._pixmapy[klucz]

        renderer = self._pobierz_renderer(nazwa_svg)
        if renderer is None:
            self._pixmapy[klucz] = None
            return None

        pm = QPixmap(rozmiar_int, rozmiar_int)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        renderer.render(p)
        p.end()

        self._pixmapy[klucz] = pm
        return pm

    def rysuj_symbol(
        self,
        painter: QPainter,
        nazwa_svg: str,
        px: float,
        py: float,
        rozmiar_px: float,
        kat_obrotu_deg: float = 0.0,
    ) -> bool:
        pm = self.pobierz_pixmap(nazwa_svg, rozmiar_px)
        if pm is None:
            return False

        polowa = pm.width() * 0.5
        if kat_obrotu_deg:
            painter.save()
            painter.translate(px, py)
            painter.rotate(kat_obrotu_deg)
            painter.drawPixmap(int(round(-polowa)), int(round(-polowa)), pm)
            painter.restore()
        else:
            painter.drawPixmap(int(round(px - polowa)), int(round(py - polowa)), pm)
        return True
