"""Rysowanie etykiet kartograficznych: nazw ulic (SK), miejscowości (ADMS) oraz rzędnych wysokościowych (RTPW)."""
import math
import re
from typing import Dict, List, Optional, Tuple

from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen

from bdot.core.geometry import punkt_w_poligonie
from bdot.core.models import ObiektBDOT

PROG_ETYKIET_ULIC_M = 1500.0
PROG_ETYKIET_OBIEKTOW_SKALA = 2100.0  # Wyświetlanie nazw obiektów (szkoły, szpitale, pomniki itp.) od 1:2 000 i bliżej
PROG_ETYKIET_PARKOW_SKALA = 5200.0    # Wyświetlanie nazw parków od 1:5 000 i bliżej
MIN_ODLEGLOSC_TA_SAMA_NAZWA_PX = 420.0

KLASY_PARKOW = frozenset({'OT_KUSK_A', 'OT_TCPK_A', 'OT_TCPN_A', 'OT_TCRZ_A'})

# Klasy wykluczone z ogólnych etykiet nazw (obsługiwane osobno lub granice administracyjne)
_KLASY_BEZ_ETYKIETY_OGOLNEJ = frozenset({'OT_ADJA_A', 'OT_ADMS_A', 'OT_ADMS_P'})

# Priorytet (niższy = ważniejszy) oraz styl (kolor RGB, rozmiar pt, italic, bold) dla nazw obiektów
_STYLE_NAZW_OBIEKTOW: Dict[str, Tuple[int, Tuple[int, int, int], float, bool, bool]] = {
    # Parki, tereny zielone i chronione
    'OT_KUSK_A': (1, (26, 94, 38), 8.5, True, True),
    'OT_TCRZ_A': (1, (26, 94, 38), 8.0, True, True),
    'OT_TCPK_A': (1, (26, 94, 38), 8.5, True, True),
    'OT_TCPN_A': (1, (20, 82, 32), 9.0, True, True),
    'OT_OIPR_P': (3, (34, 102, 42), 7.5, True, False),
    # Wody
    'OT_PTWP_A': (1, (20, 86, 153), 8.5, True, True),
    'OT_SWRS_L': (1, (20, 86, 153), 8.0, True, True),
    'OT_SWKN_L': (1, (20, 86, 153), 8.0, True, True),
    # Edukacja, ochrona zdrowia, kultura, sakralne, zabytki, nazwane budynki
    'OT_KUOS_A': (1, (32, 54, 98), 8.0, False, True),
    'OT_KUOZ_A': (1, (132, 30, 48), 8.0, False, True),
    'OT_KUSC_A': (1, (82, 42, 92), 8.0, False, True),
    'OT_KUZA_A': (1, (108, 58, 30), 8.0, False, True),
    'OT_BUBD_A': (1, (92, 34, 42), 8.0, False, True),
    'OT_KUKO_P': (1, (24, 58, 104), 8.0, False, True),
    # Obiekty sportowe, hotele, handel, pomniki, zakłady
    'OT_BUSP_A': (2, (46, 98, 42), 7.5, False, True),
    'OT_KUHO_A': (2, (112, 56, 62), 7.5, False, True),
    'OT_KUHU_A': (2, (110, 48, 86), 7.5, False, True),
    'OT_OIOR_P': (2, (64, 46, 78), 7.5, False, False),
    'OT_KUKO_A': (2, (52, 64, 82), 7.5, False, False),
    'OT_KUPG_A': (2, (68, 62, 78), 7.5, False, False),
    'OT_KUPG_P': (2, (68, 62, 78), 7.5, False, False),
    # Przystanki i osiedla (niższy priorytet – nie zasłaniają szkół/parków/ulic)
    'OT_OIKM_P': (4, (72, 66, 48), 7.0, False, False),
    'OT_KUMN_A': (4, (110, 78, 58), 8.0, True, False),
}

_DOMYSLNY_STYL_NAZWY = (3, (48, 52, 60), 7.5, False, False)

# Zbiór wszystkich klas, które mogą posiadać etykiety (używany również przy przyrostowym przesuwaniu)
KLASY_Z_ETYKIETAMI = frozenset(
    {'OT_SKJZ_L', 'OT_SKDR_L', 'OT_SKRP_L', 'OT_ADMS_P', 'OT_RTPW_P'}
    | set(_STYLE_NAZW_OBIEKTOW.keys())
)


# Cechy techniczne ULIC, których nigdy nie doklejamy jako prefiksu nazwy
_CECHY_POMIJANE = frozenset({'inne', 'inna', 'brak', '-'})

# Pełnosłowne cechy, przy których zachowujemy oryginalną pisownię nazwy (bez zamiany na małe litery)
_CECHY_PELNOSLOWNE = frozenset({'rondo', 'skwer', 'park', 'rynek', 'szosa', 'droga', 'trakt', 'pasaż', 'pasaz', 'most'})

# Mapowanie skróconej cechy ulicy na pełne/alternatywne prefiksy, których nie wolno powielać
_DUBLOWANE_PREFIKSY_CECHY: Dict[str, Tuple[str, ...]] = {
    'pl.': ('pl.', 'plac'),
    'ul.': ('ul.', 'ulica'),
    'al.': ('al.', 'aleja', 'aleje', 'alejka'),
    'os.': ('os.', 'osiedle'),
    'bulw.': ('bulw.', 'bulwar', 'bulwary'),
    'wyb.': ('wyb.', 'wybrzeże', 'wybrzeze'),
    'rondo': ('rondo',),
    'skwer': ('skwer',),
    'park': ('park',),
    'droga': ('droga',),
    'rynek': ('rynek',),
    'szosa': ('szosa',),
    'trakt': ('trakt',),
    'pasaż': ('pasaż', 'pasaz'),
}

_REGEX_ZDUBLOWANE_CECHY = [
    (re.compile(r'^(?:inne|inna)\s+', re.IGNORECASE), ''),
    (re.compile(r'^(pl\.)\s+(?:pl\.|plac)\s+', re.IGNORECASE), 'pl. '),
    (re.compile(r'^(ul\.)\s+(?:ul\.|ulica)\s+', re.IGNORECASE), 'ul. '),
    (re.compile(r'^(al\.)\s+(?:al\.|aleja|aleje|alejka)\s+', re.IGNORECASE), 'al. '),
    (re.compile(r'^(os\.)\s+(?:os\.|osiedle)\s+', re.IGNORECASE), 'os. '),
    (re.compile(r'^(bulw\.)\s+(?:bulw\.|bulwar|bulwary)\s+', re.IGNORECASE), 'bulw. '),
    (re.compile(r'^(wyb\.)\s+(?:wyb\.|wybrze[żz]e)\s+', re.IGNORECASE), 'wyb. '),
    (re.compile(r'^(rondo)\s+rondo\s+', re.IGNORECASE), 'Rondo '),
    (re.compile(r'^(skwer)\s+skwer\s+', re.IGNORECASE), 'Skwer '),
    (re.compile(r'^(park)\s+park\s+', re.IGNORECASE), 'Park '),
    (re.compile(r'^(rynek)\s+rynek\s+', re.IGNORECASE), 'Rynek '),
    (re.compile(r'^(szosa)\s+szosa\s+', re.IGNORECASE), 'Szosa '),
    (re.compile(r'^(pasa[żz])\s+pasa[żz]\s+', re.IGNORECASE), 'Pasaż '),
]


def _oczysc_zdublowana_ceche(tekst: str) -> str:
    wynik = ' '.join(tekst.strip().split())
    for wzorzec, zamiana in _REGEX_ZDUBLOWANE_CECHY:
        wynik = wzorzec.sub(zamiana, wynik, count=1)
    return wynik


def formatuj_nazwe_ulicy(atrybuty: Dict[str, str]) -> Optional[str]:
    if atrybuty.get('nazwaDrogi'):
        return _oczysc_zdublowana_ceche(atrybuty['nazwaDrogi'])

    nazwa1 = (atrybuty.get('ulicaNazwa1') or '').strip()
    if not nazwa1:
        return None

    nazwa2 = (atrybuty.get('ulicaNazwa2') or '').strip()
    cecha = (atrybuty.get('ulicaCecha') or '').strip()

    pelna_nazwa = f"{nazwa2} {nazwa1}".strip() if nazwa2 else nazwa1
    cecha_low = cecha.lower()

    # Cecha techniczna 'inne' (np. 'inne' + 'Pasaż Wiecha') nie jest dodawana przed nazwą
    if not cecha or cecha_low in _CECHY_POMIJANE:
        return _oczysc_zdublowana_ceche(pelna_nazwa)

    nazwa_low = pelna_nazwa.lower()

    # Usuń z początku nazwy zdublowane słowo odpowiadające cesze (np. cecha='pl.' + 'Plac Defilad' -> 'pl. Defilad')
    prefiksy = _DUBLOWANE_PREFIKSY_CECHY.get(cecha_low, (cecha_low,))
    for pref in prefiksy:
        if nazwa_low.startswith(pref + ' '):
            if cecha_low in _CECHY_PELNOSLOWNE:
                return _oczysc_zdublowana_ceche(pelna_nazwa)
            reszta = pelna_nazwa[len(pref):].lstrip()
            if reszta:
                return _oczysc_zdublowana_ceche(f"{cecha} {reszta}")
            return pelna_nazwa

    # Nie dokładaj cechy, jeśli nazwa zaczyna się już od jawnego typu drogi/miejsca
    if nazwa_low.startswith((
        'ul.', 'al.', 'pl.', 'os.', 'bulw.', 'wyb.',
        'rondo ', 'droga ', 'skwer ', 'park ', 'rynek ', 'szosa ', 'pasaż ', 'pasaz ', 'most ', 'trasa ',
    )):
        return _oczysc_zdublowana_ceche(pelna_nazwa)

    return _oczysc_zdublowana_ceche(f"{cecha} {pelna_nazwa}")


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
        _rysuj_tekst_z_otoczka(painter, tx, ty, nazwa, text_pen, halo_pen)
        painter.restore()


def _zawin_tekst(tekst: str, max_znakow: int = 24, max_linii: int = 3) -> List[str]:
    """Dzieli długie nazwy obiektów (np. szkół, szpitali) na zwarte wiersze z ewentualnym skróceniem."""
    slowa = tekst.strip().split()
    if not slowa:
        return []
    linie: List[str] = []
    biezaca = slowa[0]
    for slowo in slowa[1:]:
        if len(biezaca) + 1 + len(slowo) <= max_znakow:
            biezaca = f"{biezaca} {slowo}"
        else:
            linie.append(biezaca)
            biezaca = slowo
            if len(linie) == max_linii:
                break
    if len(linie) < max_linii:
        linie.append(biezaca)
    else:
        # Pozostały niezmieszczone słowa – dodaj wielokropek w ostatnim wierszu
        ostatnia = linie[-1]
        if len(ostatnia) > max_znakow - 1:
            ostatnia = ostatnia[: max_znakow - 1].rstrip()
        linie[-1] = f"{ostatnia}…"
    return linie


def _punkt_etykiety_obiektu(
    obiekt: ObiektBDOT,
    min_e: float,
    max_n: float,
    skala: float,
    offset_x: float,
    offset_y: float,
) -> Optional[Tuple[float, float, float]]:
    """Zwraca (px, py, kat_deg) optymalnego miejsca na etykietę obiektu (poligonu, linii lub punktu)."""
    typ = obiekt.typ_geometrii
    if typ == 'P':
        if not obiekt.e:
            return None
        px = (obiekt.e[0] - min_e) * skala + offset_x
        py = (max_n - obiekt.n[0]) * skala + offset_y + 13.0
        return (px, py, 0.0)

    if typ == 'L':
        if len(obiekt.e) < 2:
            return None
        px, py, seg_len, kat = _najdluzszy_segment_ekran(obiekt, min_e, max_n, skala, offset_x, offset_y)
        if seg_len < 30.0:
            return None
        return (px, py, kat)

    # Poligon (_A): środek bbox, a dla wklęsłych wielokątów zapasowo środek ciężkości wierzchołków
    if obiekt.bbox is None:
        return None
    cx = (obiekt.bbox.min_e + obiekt.bbox.max_e) * 0.5
    cy = (obiekt.bbox.min_n + obiekt.bbox.max_n) * 0.5
    if not punkt_w_poligonie(cx, cy, obiekt) and obiekt.e:
        cx = sum(obiekt.e) / len(obiekt.e)
        cy = sum(obiekt.n) / len(obiekt.n)
    px = (cx - min_e) * skala + offset_x
    py = (max_n - cy) * skala + offset_y
    return (px, py, 0.0)


def _rysuj_tekst_z_otoczka(
    painter: QPainter,
    x: int,
    y: int,
    tekst: str,
    pen_tekstu: QPen,
    pen_otoczki: QPen,
):
    painter.setPen(pen_otoczki)
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        painter.drawText(x + dx, y + dy, tekst)
    painter.setPen(pen_tekstu)
    painter.drawText(x, y, tekst)


def _czy_obiekt_parkowy(obiekt: ObiektBDOT) -> bool:
    if obiekt.klasa in ('OT_TCPK_A', 'OT_TCPN_A', 'OT_TCRZ_A'):
        return True
    if obiekt.klasa == 'OT_KUSK_A':
        rodzaj = (obiekt.atrybuty.get('rodzaj') or '').lower()
        return any(slowo in rodzaj for slowo in ('park', 'ogród', 'skwer')) or 'park' in (obiekt.atrybuty.get('nazwa') or '').lower()
    return False


def _prog_skali_nazwy_obiektu(obiekt: ObiektBDOT) -> float:
    """Zwraca maksymalny mianownik skali, przy którym wyświetlana jest nazwa danego obiektu."""
    if _czy_obiekt_parkowy(obiekt):
        return PROG_ETYKIET_PARKOW_SKALA
    return PROG_ETYKIET_OBIEKTOW_SKALA


def rysuj_etykiety_obiektow(
    painter: QPainter,
    obiekty: List[ObiektBDOT],
    min_e: float,
    max_n: float,
    skala: float,
    offset_x: float,
    offset_y: float,
    szer_ekranu: int,
    wys_ekranu: int,
    mianownik_skali: float,
    zajete_ramki: List[QRectF],
    priorytet_max: Optional[int] = None,
    priorytet_min: int = 1,
):
    """Rysuje nazwy obiektów (parki od 1:5 000; szkoły, szpitale, kościoły, pomniki, rzeki, przystanki od 1:2 000)."""
    if mianownik_skali > PROG_ETYKIET_PARKOW_SKALA:
        return

    kandydaci = []
    for obj in obiekty:
        if obj.klasa in _KLASY_BEZ_ETYKIETY_OGOLNEJ:
            continue
        if mianownik_skali > _prog_skali_nazwy_obiektu(obj):
            continue
        nazwa = (obj.atrybuty.get('nazwa') or '').strip()
        if not nazwa:
            continue
        nazwa = _oczysc_zdublowana_ceche(nazwa)
        styl = _STYLE_NAZW_OBIEKTOW.get(obj.klasa, _DOMYSLNY_STYL_NAZWY)
        prio = styl[0]
        if prio < priorytet_min or (priorytet_max is not None and prio > priorytet_max):
            continue
        rozmiar_obj = obj.bbox.pole if (obj.bbox and obj.typ_geometrii == 'A') else 0.0
        kandydaci.append((prio, -rozmiar_obj, obj, nazwa, styl))

    if not kandydaci:
        return

    kandydaci.sort(key=lambda item: (item[0], item[1]))
    pen_halo = QPen(QColor(248, 247, 242, 235))
    pozycje_nazw: Dict[str, List[Tuple[float, float]]] = {}

    for _prio, _neg_pole, obj, nazwa, styl in kandydaci:
        _, rgb, pt_size, is_italic, is_bold = styl
        lok = _punkt_etykiety_obiektu(obj, min_e, max_n, skala, offset_x, offset_y)
        if lok is None:
            continue
        px, py, kat = lok
        if not (-20 <= px <= szer_ekranu + 20 and -20 <= py <= wys_ekranu + 20):
            continue

        # Unikaj powielania tej samej nazwy blisko siebie (np. sąsiednie działki tego samego parku/rzeki)
        if any(math.hypot(px - ox, py - oy) < 260.0 for ox, oy in pozycje_nazw.get(nazwa, ())):
            continue

        font = QFont("Segoe UI")
        font.setPointSizeF(pt_size)
        font.setItalic(is_italic)
        font.setBold(is_bold)
        painter.setFont(font)
        fm = QFontMetrics(font)

        linie = _zawin_tekst(nazwa, max_znakow=24 if kat == 0.0 else 32, max_linii=3 if kat == 0.0 else 1)
        if not linie:
            continue

        szer_bloku = max(fm.horizontalAdvance(l) for l in linie)
        wys_wiersza = fm.lineSpacing()
        wys_bloku = wys_wiersza * len(linie)

        ramka = QRectF(px - szer_bloku * 0.5, py - wys_bloku * 0.5, szer_bloku, wys_bloku)
        if any(ramka.adjusted(-5.0, -3.0, 5.0, 3.0).intersects(z) for z in zajete_ramki):
            continue

        zajete_ramki.append(ramka)
        pozycje_nazw.setdefault(nazwa, []).append((px, py))

        pen_txt = QPen(QColor(*rgb))
        painter.save()
        painter.translate(px, py)
        if kat != 0.0:
            painter.rotate(kat)

        y_start = -wys_bloku * 0.5 + fm.ascent()
        for idx, linia in enumerate(linie):
            lw = fm.horizontalAdvance(linia)
            tx = int(-lw * 0.5)
            ty = int(y_start + idx * wys_wiersza)
            _rysuj_tekst_z_otoczka(painter, tx, ty, linia, pen_txt, pen_halo)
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
    """Rysuje wszystkie etykiety mapy topograficznej: miejscowości, parki/szkoły/obiekty (<=1:2000), ulice oraz rzędne."""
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
        halo_pen = QPen(QColor(248, 247, 242, 235))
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
            _rysuj_tekst_z_otoczka(painter, tx, ty, nazwa, txt_pen, halo_pen)

    # 2. Główne nazwy obiektów (parki od 1:5 000; szkoły, szpitale, kościoły, rzeki, zakłady od 1:2 000)
    if mianownik_skali <= PROG_ETYKIET_PARKOW_SKALA:
        rysuj_etykiety_obiektow(
            painter=painter,
            obiekty=obiekty,
            min_e=min_e,
            max_n=max_n,
            skala=skala,
            offset_x=offset_x,
            offset_y=offset_y,
            szer_ekranu=szer_ekranu,
            wys_ekranu=wys_ekranu,
            mianownik_skali=mianownik_skali,
            zajete_ramki=zajete,
            priorytet_min=1,
            priorytet_max=2,
        )

    # 3. Etykiety ulic (SK)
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

    # 4. Drugorzędne nazwy obiektów (przystanki, osiedla, pozostałe nazwane obiekty) – dla skali <= 1:2 000
    if mianownik_skali <= PROG_ETYKIET_OBIEKTOW_SKALA:
        rysuj_etykiety_obiektow(
            painter=painter,
            obiekty=obiekty,
            min_e=min_e,
            max_n=max_n,
            skala=skala,
            offset_x=offset_x,
            offset_y=offset_y,
            szer_ekranu=szer_ekranu,
            wys_ekranu=wys_ekranu,
            mianownik_skali=mianownik_skali,
            zajete_ramki=zajete,
            priorytet_min=3,
            priorytet_max=4,
        )

    # 5. Rzędne punktów wysokościowych (OT_RTPW_P)
    if mianownik_skali <= 16000.0:
        rtpw_pts = [o for o in obiekty if o.klasa == 'OT_RTPW_P' and o.atrybuty.get('wysokosc')]
        if rtpw_pts:
            font_h = QFont("Segoe UI", 7)
            font_h.setItalic(True)
            painter.setFont(font_h)
            fm_h = QFontMetrics(font_h)
            halo_h = QPen(QColor(248, 247, 242, 220))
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
                _rysuj_tekst_z_otoczka(painter, tx, ty, wys, pen_h, halo_h)
