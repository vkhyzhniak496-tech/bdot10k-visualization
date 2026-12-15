"""Rysowanie linii złożonych z powtarzającymi się znakami umownymi wzdłuż linii (kolej, skarpy, linie energetyczne, rurociągi, rzędy drzew, mosty)."""
import math
from typing import List, Tuple

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QBrush, QColor, QPainter, QPen, QPolygonF


def rysuj_znaki_wzdluz_linii(
    painter: QPainter,
    punkty_ekran: List[Tuple[float, float]],
    typ_znaku: str,
    odstep_px: float,
    rozmiar_px: float,
    kolor: QColor,
    strona: str = "both",
):
    """
    Rysuje powtarzające się znaki kartograficzne wzdłuż łamanej podanej we współrzędnych ekranowych.
    Wymaga, aby `painter` miał zresetowaną transformację (rysowanie bezpośrednio w pikselach).
    """
    n = len(punkty_ekran)
    if n < 2:
        return

    # Skrzydełka mostu/wiaduktu rysowane wyłącznie na końcach linii
    if typ_znaku == 'bridge_wings':
        _rysuj_skrzydelka_mostu(painter, punkty_ekran, rozmiar_px, kolor)
        return

    odstep = max(5.0, odstep_px)
    r = max(2.0, rozmiar_px)

    pen = QPen(kolor, max(1.0, r * 0.28))
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    painter.setPen(pen)

    if typ_znaku in ('pipeline_dot', 'tree_row', 'hedge'):
        if typ_znaku == 'tree_row':
            painter.setBrush(QBrush(QColor(155, 212, 130, 210)))
        elif typ_znaku == 'hedge':
            painter.setBrush(QBrush(QColor(110, 185, 95, 210)))
        else:
            painter.setBrush(QBrush(kolor))
    else:
        painter.setBrush(Qt.BrushStyle.NoBrush)

    akumulator = odstep * 0.5
    for i in range(n - 1):
        x0, y0 = punkty_ekran[i]
        x1, y1 = punkty_ekran[i + 1]
        dx = x1 - x0
        dy = y1 - y0
        dl = math.hypot(dx, dy)
        if dl < 1e-3:
            continue

        tx = dx / dl
        ty = dy / dl
        nx = -ty
        ny = tx

        dystans = akumulator
        while dystans <= dl:
            px = x0 + tx * dystans
            py = y0 + ty * dystans

            if typ_znaku == 'railway':
                # Prostopadłe podkłady kolejowe
                p_pol = r * 0.65
                painter.drawLine(
                    QPointF(px - nx * p_pol, py - ny * p_pol),
                    QPointF(px + nx * p_pol, py + ny * p_pol),
                )

            elif typ_znaku == 'tram':
                p_pol = r * 0.55
                painter.drawLine(
                    QPointF(px - nx * p_pol, py - ny * p_pol),
                    QPointF(px + nx * p_pol, py + ny * p_pol),
                )

            elif typ_znaku == 'hachure':
                # Klasyczne kreski spadkowe (skarpy, nasypy, wały przeciwpowodziowe)
                if strona in ('right', 'both'):
                    painter.drawLine(QPointF(px, py), QPointF(px + nx * r, py + ny * r))
                if strona in ('left', 'both'):
                    painter.drawLine(QPointF(px, py), QPointF(px - nx * r, py - ny * r))

            elif typ_znaku == 'fence_tick':
                painter.drawLine(QPointF(px, py), QPointF(px + nx * r, py + ny * r))

            elif typ_znaku == 'pier_tick':
                p_pol = r * 0.6
                painter.drawLine(
                    QPointF(px - nx * p_pol, py - ny * p_pol),
                    QPointF(px + nx * p_pol, py + ny * p_pol),
                )

            elif typ_znaku == 'power_arrow':
                # Strzałki / zygzaki linii elektroenergetycznej
                skrz = r * 0.7
                tyl = r * 0.55
                p_tip = QPointF(px + tx * tyl, py + ty * tyl)
                p_l = QPointF(px - tx * tyl + nx * skrz, py - ty * tyl + ny * skrz)
                p_r = QPointF(px - tx * tyl - nx * skrz, py - ty * tyl - ny * skrz)
                painter.drawPolyline(QPolygonF([p_l, p_tip, p_r]))

            elif typ_znaku == 'pipeline_dot':
                rad = max(1.6, r * 0.48)
                painter.drawEllipse(QPointF(px, py), rad, rad)

            elif typ_znaku == 'tree_row':
                rad = max(2.2, r * 0.65)
                painter.drawEllipse(QPointF(px, py), rad, rad)

            elif typ_znaku == 'hedge':
                rad = max(1.8, r * 0.52)
                painter.drawEllipse(QPointF(px, py), rad, rad)

            dystans += odstep

        akumulator = dystans - dl


def _rysuj_skrzydelka_mostu(
    painter: QPainter,
    punkty: List[Tuple[float, float]],
    rozmiar_px: float,
    kolor: QColor,
):
    """Rysuje umowne skrzydełka przyczółków na obu końcach mostu/wiaduktu."""
    r = max(3.0, rozmiar_px)
    pen = QPen(kolor, max(1.2, r * 0.25))
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    painter.setPen(pen)

    # Początek linii (skrzydełka skierowane na zewnątrz)
    x0, y0 = punkty[0]
    x1, y1 = punkty[1]
    dl = math.hypot(x1 - x0, y1 - y0)
    if dl > 1e-3:
        tx, ty = (x1 - x0) / dl, (y1 - y0) / dl
        nx, ny = -ty, tx
        off = r * 0.55
        for znak in (-1.0, 1.0):
            bx, by = x0 + nx * off * znak, y0 + ny * off * znak
            wx = bx + (-tx * 0.65 + nx * 0.75 * znak) * r * 0.85
            wy = by + (-ty * 0.65 + ny * 0.75 * znak) * r * 0.85
            painter.drawLine(QPointF(bx, by), QPointF(wx, wy))

    # Koniec linii
    xa, ya = punkty[-2]
    xb, yb = punkty[-1]
    dl2 = math.hypot(xb - xa, yb - ya)
    if dl2 > 1e-3:
        tx, ty = (xb - xa) / dl2, (yb - ya) / dl2
        nx, ny = -ty, tx
        off = r * 0.55
        for znak in (-1.0, 1.0):
            bx, by = xb + nx * off * znak, yb + ny * off * znak
            wx = bx + (tx * 0.65 + nx * 0.75 * znak) * r * 0.85
            wy = by + (ty * 0.65 + ny * 0.75 * znak) * r * 0.85
            painter.drawLine(QPointF(bx, by), QPointF(wx, wy))
