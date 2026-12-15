"""Rysowanie etykiet kartograficznych: nazw ulic (SK), miejscowości (ADMS) oraz rzędnych wysokościowych (RTPW)."""
import math
from typing import Dict, List, Optional, Tuple

from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen

from bdot.core.models import ObiektBDOT

PROG_ETYKIET_ULIC_M = 1500.0
MIN_ODLEGLOSC_TA_SAMA_NAZWA_PX = 420.0


def formatuj_nazwe_ulicy(atrybuty: Dict[str, str]) -> Optional[str]:
    if atrybuty.get('nazwaDrogi'):
        return atrybuty['nazwaDrogi'].strip()

    nazwa1 = (atrybuty.get('ulicaNazwa1') or '').strip()
    if not nazwa1:
        return None

    nazwa2 = (atrybuty.get('ulicaNazwa2') or '').strip()
    cecha = (atrybuty.get('ulicaCecha') or '').strip()

    pelna_nazwa = f"{nazwa2} {nazwa1}".strip() if nazwa2 else nazwa1
    if cecha and not pelna_nazwa.lower().startswith(('ul.', 'al.', 'pl.', 'rondo', 'droga', 'skwer', 'os.')):
        return f"{cecha} {pelna_nazwa}"
    return pelna_nazwa


def _czy_rondo_lub_plac(atrybuty: Dict[str, str], nazwa: str) -> bool:
    cecha = (atrybuty.get('ulicaCecha') or '').strip().lower()
    nazwa_low = nazwa.lower()
    return 'rondo' in cecha or 'rondo' in nazwa_low or cecha.startswith('pl') or nazwa_low.startswith(('pl.', 'plac '))


def _dlugosc_linii_ekran(obiekt: ObiektBDOT, skala: float) -> float:
    if len(obiekt.e) < 2:
        return 0.0
    dlugosc_m = 0.0
    for i in range(len(obiekt.e) - 1):
        dlugosc_m += math.hypot(obiekt.e[i + 1] - obiekt.e[i], obiekt.n[i + 1] - obiekt.n[i])
    return dlugosc_m * skala


def _najdluzszy_segment_ekran(
    obiekt: ObiektBDOT,
    min_e: float,
    max_n: float,
    skala: float,
    offset_x: float,
    offset_y: float,
) -> Tuple[float, float, float, float]:
    """Zwraca (px_srodka, py_srodka, dlugosc_px, kat_deg) dla najdłuższego odcinka linii."""
    best_len = 0.0
    best_mid = (0.0, 0.0)
    best_ang = 0.0

    for i in range(len(obiekt.e) - 1):
        x0 = (obiekt.e[i] - min_e) * skala + offset_x
        y0 = (max_n - obiekt.n[i]) * skala + offset_y
        x1 = (obiekt.e[i + 1] - min_e) * skala + offset_x
        y1 = (max_n - obiekt.n[i + 1]) * skala + offset_y

        dx = x1 - x0
        dy = y1 - y0
        seg_len = math.hypot(dx, dy)
        if seg_len > best_len:
            best_len = seg_len
            best_mid = ((x0 + x1) * 0.5, (y0 + y1) * 0.5)
            kat = math.degrees(math.atan2(dy, dx))
            if kat > 90.0:
                kat -= 180.0
            elif kat < -90.0:
                kat += 180.0
            best_ang = kat

    return best_mid[0], best_mid[1], best_len, best_ang


def _srodek_i_rozmiar_obiektu_ekran(
    obiekt: ObiektBDOT,
    min_e: float,
    max_n: float,
    skala: float,
    offset_x: float,
    offset_y: float,
) -> Tuple[float, float, float]:
    if obiekt.bbox:
        srodek_e = (obiekt.bbox.min_e + obiekt.bbox.max_e) * 0.5
        srodek_n = (obiekt.bbox.min_n + obiekt.bbox.max_n) * 0.5
        px = (srodek_e - min_e) * skala + offset_x
        py = (max_n - srodek_n) * skala + offset_y
        szer_px = max(
            (obiekt.bbox.max_e - obiekt.bbox.min_e) * skala,
            (obiekt.bbox.max_n - obiekt.bbox.min_n) * skala,
        )
        return px, py, szer_px

    px = (sum(obiekt.e) / len(obiekt.e) - min_e) * skala + offset_x
    py = (max_n - sum(obiekt.n) / len(obiekt.n)) * skala + offset_y
    return px, py, _dlugosc_linii_ekran(obiekt, skala)


def _zbyt_blisko_tej_samej_nazwy(
    nazwa: str,
    px: float,
    py: float,
    ostatnie_pozycje: Dict[str, List[Tuple[float, float]]],
) -> bool:
    for ox, oy in ostatnie_pozycje.get(nazwa, ()):
        if math.hypot(px - ox, py - oy) < MIN_ODLEGLOSC_TA_SAMA_NAZWA_PX:
            return True
    return False


def _koliduje(prostokat: QRectF, zajete: List[QRectF]) -> bool:
    margines = prostokat.adjusted(-8.0, -4.0, 8.0, 4.0)
    return any(margines.intersects(z) for z in zajete)


def rysuj_etykiety_ulic(
    painter: QPainter,
    obiekty: List[ObiektBDOT],
    min_e: float,
    max_n: float,
    skala: float,
    offset_x: float,
    offset_y: float,
    szer_ekranu: int,
    wys_ekranu: int,
    szerokosc_widoku_m: float,
    zajete_ramki: Optional[List[QRectF]] = None,
):
    if szerokosc_widoku_m > PROG_ETYKIET_ULIC_M:
        return

    zajete = zajete_ramki if zajete_ramki is not None else []
    pozycje_nazw: Dict[str, List[Tuple[float, float]]] = {}

    font = QFont("Segoe UI", 8)
    font.setBold(True)
    painter.setFont(font)
    fm = QFontMetrics(font)

    halo_pen = QPen(QColor(248, 247, 242, 235), 3.0)
    text_pen = QPen(QColor(25, 30, 38))

    kandydaci = sorted(
        (o for o in obiekty if o.klasa in ('OT_SKJZ_L', 'OT_SKDR_L', 'OT_SKRP_L') and len(o.e) >= 2),
        key=lambda o: _dlugosc_linii_ekran(o, skala),
        reverse=True,
    )

    for obiekt in kandydaci:
        nazwa = formatuj_nazwe_ulicy(obiekt.atrybuty)
        if not nazwa:
            continue

        szer_tekstu = fm.horizontalAdvance(nazwa)
        wys_tekstu = fm.height()

        if _czy_rondo_lub_plac(obiekt.atrybuty, nazwa):
            px, py, dostepna_szer_px = _srodek_i_rozmiar_obiektu_ekran(
                obiekt, min_e, max_n, skala, offset_x, offset_y
            )
            if dostepna_szer_px < szer_tekstu * 0.85:
                continue
            kat = 0.0
        else:
            px, py, dostepna_szer_px, kat = _najdluzszy_segment_ekran(
                obiekt, min_e, max_n, skala, offset_x, offset_y
            )
            if dostepna_szer_px < szer_tekstu * 0.95:
                continue

        if not (0 <= px <= szer_ekranu and 0 <= py <= wys_ekranu):
            continue

        if _zbyt_blisko_tej_samej_nazwy(nazwa, px, py, pozycje_nazw):
            continue

        ramka = QRectF(px - szer_tekstu * 0.5, py - wys_tekstu * 0.5, szer_tekstu, wys_tekstu)
        if _koliduje(ramka, zajete):
            continue

        zajete.append(ramka)
        pozycje_nazw.setdefault(nazwa, []).append((px, py))

        painter.save()
        painter.translate(px, py)
        painter.rotate(kat)

        tx = int(-szer_tekstu * 0.5)
        ty = int(fm.ascent() * 0.5)
        painter.setPen(halo_pen)
        painter.drawText(tx, ty, nazwa)
        painter.setPen(text_pen)
        painter.drawText(tx, ty, nazwa)
        painter.restore()


def rysuj_etykiety_mapy(
    painter: QPainter,
    obiekty: List[ObiektBDOT],
    min_e: float,
    max_n: float,
    skala: float,
    offset_x: float,
    offset_y: float,
    szer_ekranu: int,
    wys_ekranu: int,
    szerokosc_widoku_m: float,
    mianownik_skali: float,
):
    """Rysuje wszystkie etykiety mapy topograficznej: ulice, miejscowości/dzielnice oraz rzędne wysokościowe."""
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

    zajete: List[QRectF] = []

    # 1. Nazwy miejscowości i części miast (OT_ADMS_P) – ukrywane dla mianownika <= 10 000
    adms_pts = (
        [o for o in obiekty if o.klasa == 'OT_ADMS_P' and o.atrybuty.get('nazwa')]
        if mianownik_skali > 10000.0
        else []
    )
    if adms_pts:
        halo_pen = QPen(QColor(248, 247, 242, 235), 3.0)
        txt_pen = QPen(QColor(25, 25, 30))
        for obj in adms_pts:
            rodzaj = (obj.atrybuty.get('rodzaj') or '').lower()
            if rodzaj != 'miasto' and mianownik_skali > 55000.0:
                continue
            nazwa = obj.atrybuty['nazwa']
            font = QFont("Segoe UI", 10 if rodzaj == 'miasto' else 8)
            font.setBold(True)
            painter.setFont(font)
            fm = QFontMetrics(font)
            px = (obj.e[0] - min_e) * skala + offset_x
            py = (max_n - obj.n[0]) * skala + offset_y
            if not (0 <= px <= szer_ekranu and 0 <= py <= wys_ekranu):
                continue
            tw = fm.horizontalAdvance(nazwa)
            th = fm.height()
            rect = QRectF(px - tw * 0.5, py - th - 5, tw, th)
            if any(rect.adjusted(-6, -3, 6, 3).intersects(z) for z in zajete):
                continue
            zajete.append(rect)
            tx, ty = int(rect.left()), int(rect.bottom() - fm.descent())
            painter.setPen(halo_pen)
            painter.drawText(tx, ty, nazwa)
            painter.setPen(txt_pen)
            painter.drawText(tx, ty, nazwa)

    # 2. Etykiety ulic (SK)
    if mianownik_skali <= 15000.0 and any(o.kategoria == 'SK' for o in obiekty):
        rysuj_etykiety_ulic(
            painter=painter,
            obiekty=obiekty,
            min_e=min_e,
            max_n=max_n,
            skala=skala,
            offset_x=offset_x,
            offset_y=offset_y,
            szer_ekranu=szer_ekranu,
            wys_ekranu=wys_ekranu,
            szerokosc_widoku_m=szerokosc_widoku_m,
            zajete_ramki=zajete,
        )

    # 3. Rzędne punktów wysokościowych (OT_RTPW_P)
    if mianownik_skali <= 16000.0:
        rtpw_pts = [o for o in obiekty if o.klasa == 'OT_RTPW_P' and o.atrybuty.get('wysokosc')]
        if rtpw_pts:
            font_h = QFont("Segoe UI", 7)
            font_h.setItalic(True)
            painter.setFont(font_h)
            fm_h = QFontMetrics(font_h)
            halo_h = QPen(QColor(248, 247, 242, 220), 2.5)
            pen_h = QPen(QColor(95, 58, 30))
            for obj in rtpw_pts:
                wys = str(obj.atrybuty['wysokosc']).strip()
                px = (obj.e[0] - min_e) * skala + offset_x
                py = (max_n - obj.n[0]) * skala + offset_y
                if not (0 <= px <= szer_ekranu and 0 <= py <= wys_ekranu):
                    continue
                tw = fm_h.horizontalAdvance(wys)
                th = fm_h.height()
                rect = QRectF(px + 5, py - th * 0.5, tw, th)
                if any(rect.adjusted(-4, -2, 4, 2).intersects(z) for z in zajete):
                    continue
                zajete.append(rect)
                tx, ty = int(rect.left()), int(rect.bottom() - fm_h.descent())
                painter.setPen(halo_h)
                painter.drawText(tx, ty, wys)
                painter.setPen(pen_h)
                painter.drawText(tx, ty, wys)
