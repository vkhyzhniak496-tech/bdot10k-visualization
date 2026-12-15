"""Generator kafelkowych wypełnień wzorowych (sygnatury powierzchniowe 1:10 000 BDOT10k)."""
from typing import Dict, Tuple
from PyQt6.QtCore import Qt, QPointF
from PyQt6.QtGui import QBrush, QColor, QPainter, QPen, QPixmap, QPolygonF, QTransform


_CACHE_KAFELKOW: Dict[Tuple[str, str, str, int], QPixmap] = {}


def parsuj_kolor(hex_str: str, domyslny: QColor = QColor(180, 180, 180)) -> QColor:
    """Obsługuje formaty #RRGGBB oraz #RRGGBBAA (z kanałem alfa na końcu)."""
    if not hex_str:
        return QColor(domyslny)
    s = hex_str.strip()
    if s.startswith('#') and len(s) == 9:
        r = int(s[1:3], 16)
        g = int(s[3:5], 16)
        b = int(s[5:7], 16)
        a = int(s[7:9], 16)
        return QColor(r, g, b, a)
    c = QColor(s)
    return c if c.isValid() else QColor(domyslny)


def _narysuj_drzewo_lisciaste(p: QPainter, cx: float, cy: float, r: float):
    p.drawEllipse(QPointF(cx, cy), r, r)
    p.drawLine(QPointF(cx, cy + r), QPointF(cx, cy + r * 1.55))


def _narysuj_drzewo_iglaste(p: QPainter, cx: float, cy: float, r: float):
    poly = QPolygonF([
        QPointF(cx, cy - r * 1.4),
        QPointF(cx - r * 0.95, cy + r * 0.8),
        QPointF(cx + r * 0.95, cy + r * 0.8),
    ])
    p.drawPolyline(poly)
    p.drawLine(QPointF(cx, cy - r * 1.2), QPointF(cx, cy + r * 1.4))


def _wygeneruj_kafelek(nazwa: str, fill_hex: str, pat_hex: str, rozmiar: int) -> QPixmap:
    pm = QPixmap(rozmiar, rozmiar)
    tlo = parsuj_kolor(fill_hex, QColor(0, 0, 0, 0))
    pm.fill(tlo)

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    kolor_wz = parsuj_kolor(pat_hex, QColor(50, 90, 50))
    pen = QPen(kolor_wz, max(1.0, rozmiar / 28.0))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    s = float(rozmiar)

    if nazwa == 'forest_deciduous':
        r = s * 0.115
        _narysuj_drzewo_lisciaste(p, s * 0.25, s * 0.28, r)
        _narysuj_drzewo_lisciaste(p, s * 0.75, s * 0.72, r)

    elif nazwa == 'forest_coniferous':
        r = s * 0.12
        _narysuj_drzewo_iglaste(p, s * 0.26, s * 0.30, r)
        _narysuj_drzewo_iglaste(p, s * 0.76, s * 0.76, r)

    elif nazwa == 'forest_mixed':
        r = s * 0.115
        _narysuj_drzewo_lisciaste(p, s * 0.25, s * 0.28, r)
        _narysuj_drzewo_iglaste(p, s * 0.75, s * 0.74, r)

    elif nazwa == 'forest_young':
        r = s * 0.085
        for cx, cy in ((0.22, 0.25), (0.72, 0.30), (0.48, 0.75)):
            _narysuj_drzewo_lisciaste(p, s * cx, s * cy, r)

    elif nazwa == 'orchard':
        p.setBrush(QBrush(kolor_wz))
        r = max(1.2, s * 0.065)
        for gx in (0.25, 0.75):
            for gy in (0.25, 0.75):
                p.drawEllipse(QPointF(s * gx, s * gy), r, r)

    elif nazwa == 'allotment':
        pen_grid = QPen(QColor(kolor_wz.red(), kolor_wz.green(), kolor_wz.blue(), 115), 0.9)
        p.setPen(pen_grid)
        p.drawLine(QPointF(0, s * 0.5), QPointF(s, s * 0.5))
        p.drawLine(QPointF(s * 0.5, 0), QPointF(s * 0.5, s))
        p.setBrush(QBrush(kolor_wz))
        r = max(1.1, s * 0.05)
        p.drawEllipse(QPointF(s * 0.25, s * 0.25), r, r)
        p.drawEllipse(QPointF(s * 0.75, s * 0.75), r, r)

    elif nazwa == 'shrubs':
        r = max(1.1, s * 0.055)
        for cx, cy in ((0.25, 0.32), (0.72, 0.74)):
            p.drawEllipse(QPointF(s * cx, s * cy), r, r)
            p.drawEllipse(QPointF(s * (cx + 0.1), s * (cy - 0.04)), r * 0.85, r * 0.85)
            p.drawEllipse(QPointF(s * (cx + 0.05), s * (cy + 0.07)), r * 0.85, r * 0.85)

    elif nazwa == 'wetland':
        pen_w = QPen(kolor_wz, max(1.0, s / 26.0))
        p.setPen(pen_w)
        p.drawLine(QPointF(s * 0.08, s * 0.25), QPointF(s * 0.48, s * 0.25))
        p.drawLine(QPointF(s * 0.52, s * 0.75), QPointF(s * 0.92, s * 0.75))

    elif nazwa == 'swamp':
        pen_w = QPen(kolor_wz, max(1.0, s / 26.0))
        p.setPen(pen_w)
        for y in (0.20, 0.45, 0.70, 0.92):
            off = 0.06 if int(y * 10) % 2 == 0 else 0.42
            p.drawLine(QPointF(s * off, s * y), QPointF(s * (off + 0.46), s * y))

    elif nazwa == 'reeds':
        for cx, cy in ((0.26, 0.42), (0.74, 0.85)):
            bx, by = s * cx, s * cy
            h = s * 0.22
            p.drawLine(QPointF(bx - h * 0.6, by), QPointF(bx + h * 0.6, by))
            p.drawLine(QPointF(bx, by), QPointF(bx, by - h))
            p.drawLine(QPointF(bx - h * 0.2, by), QPointF(bx - h * 0.5, by - h * 0.85))
            p.drawLine(QPointF(bx + h * 0.2, by), QPointF(bx + h * 0.5, by - h * 0.85))

    elif nazwa == 'cemetery':
        arm = s * 0.12
        for cx, cy in ((0.25, 0.30), (0.75, 0.76)):
            x, y = s * cx, s * cy
            p.drawLine(QPointF(x, y - arm), QPointF(x, y + arm * 1.2))
            p.drawLine(QPointF(x - arm * 0.75, y - arm * 0.15), QPointF(x + arm * 0.75, y - arm * 0.15))

    elif nazwa == 'sand':
        p.setBrush(QBrush(kolor_wz))
        p.setPen(Qt.PenStyle.NoPen)
        r = max(0.9, s * 0.04)
        for dx, dy in ((0.18, 0.22), (0.62, 0.16), (0.38, 0.54), (0.82, 0.60), (0.16, 0.84), (0.58, 0.88)):
            p.drawEllipse(QPointF(s * dx, s * dy), r, r)

    elif nazwa == 'quarry':
        p.drawLine(QPointF(s * 0.15, s * 0.30), QPointF(s * 0.35, s * 0.15))
        p.drawLine(QPointF(s * 0.60, s * 0.75), QPointF(s * 0.82, s * 0.58))
        p.drawEllipse(QPointF(s * 0.72, s * 0.26), s * 0.04, s * 0.04)
        p.drawEllipse(QPointF(s * 0.26, s * 0.78), s * 0.04, s * 0.04)

    elif nazwa == 'greenhouse':
        pen_g = QPen(kolor_wz, 0.9)
        p.setPen(pen_g)
        p.drawLine(QPointF(0, s), QPointF(s, 0))
        p.drawLine(QPointF(-s * 0.5, s * 0.5), QPointF(s * 0.5, -s * 0.5))
        p.drawLine(QPointF(s * 0.5, s * 1.5), QPointF(s * 1.5, s * 0.5))

    elif nazwa == 'construction':
        # Wyraźne ukośne kreskowanie budowlane (pomarańczowo-bursztynowe pasy)
        pen_c = QPen(kolor_wz, max(1.4, s / 16.0))
        p.setPen(pen_c)
        for off in (-s, -s * 0.5, 0.0, s * 0.5, s):
            p.drawLine(QPointF(off, s), QPointF(off + s, 0))

    p.end()
    return pm


def pobierz_pedzel_wzorowy(
    nazwa_wzoru: str,
    fill_hex: str,
    pat_hex: str,
    skala: float,
    rozmiar_kafelka_px: int = 28,
) -> QBrush:
    """Zwraca QBrush z kafelkiem wzoru oraz odwrotną transformacją skali, aby wzór był ostry w pikselach ekranu."""
    rozmiar = max(16, min(48, int(rozmiar_kafelka_px)))
    klucz = (nazwa_wzoru, fill_hex or '', pat_hex or '', rozmiar)
    pm = _CACHE_KAFELKOW.get(klucz)
    if pm is None:
        pm = _wygeneruj_kafelek(nazwa_wzoru, fill_hex, pat_hex, rozmiar)
        _CACHE_KAFELKOW[klucz] = pm

    brush = QBrush(pm)
    if skala > 0:
        inv = 1.0 / skala
        brush.setTransform(QTransform.fromScale(inv, inv))
    return brush
