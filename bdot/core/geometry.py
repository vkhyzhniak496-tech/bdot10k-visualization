import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Set

from bdot.core.models import BoundingBox, ObiektBDOT
from bdot.core.rtree import IndeksPowiatu


@dataclass
class WynikIdentyfikacji:
    """Pojedynczy trafiony obiekt podczas identyfikacji na mapie."""
    obiekt: ObiektBDOT
    odleglosc_m: float
    odleglosc_px: float


def punkt_w_wielokacie(px: float, py: float, ring_e: List[float], ring_n: List[float]) -> bool:
    """
    Algorytm Ray Casting (rzucania promienia) sprawdzający położenie punktu (px, py)
    względem pojedynczego pierścienia wielokąta.
    Zwraca True, jeśli punkt leży wewnątrz wielokąta (nieparzysta liczba przecięć).
    """
    n = len(ring_e)
    if n < 3:
        return False

    wewnatrz = False
    j = n - 1
    for i in range(n):
        xi = ring_e[i]
        yi = ring_n[i]
        xj = ring_e[j]
        yj = ring_n[j]

        # Półotwarty przedział po osi Y zapobiega podwójnemu zliczaniu wierzchołków
        if (yi > py) != (yj > py):
            x_przec = xi + (py - yi) * (xj - xi) / (yj - yi)
            if px < x_przec:
                wewnatrz = not wewnatrz
        j = i

    return wewnatrz


def punkt_w_poligonie(px: float, py: float, obiekt: ObiektBDOT) -> bool:
    """
    Sprawdza, czy punkt (px, py) leży wewnątrz obiektu poligonowego BDOT10k,
    z uwzględnieniem otworów (gml:interior) oraz geometrii wieloczęściowej.
    """
    if obiekt.bbox is None or not obiekt.bbox.zawiera_punkt(px, py):
        return False

    for ext_e, ext_n, otw_e_list, otw_n_list in obiekt.iteruj_czesci():
        if punkt_w_wielokacie(px, py, ext_e, ext_n):
            w_otworze = False
            for oe, on in zip(otw_e_list, otw_n_list):
                if punkt_w_wielokacie(px, py, oe, on):
                    w_otworze = True
                    break
            if not w_otworze:
                return True
    return False


def odleglosc_punktu_od_odcinka(
    px: float,
    py: float,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
) -> float:
    """Oblicza dokładną odległość euklidesową punktu (px, py) od odcinka [(x1, y1), (x2, y2)]."""
    dx = x2 - x1
    dy = y2 - y1
    dl_kw = dx * dx + dy * dy
    if dl_kw == 0.0:
        return math.hypot(px - x1, py - y1)

    t = ((px - x1) * dx + (py - y1) * dy) / dl_kw
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0

    rzut_x = x1 + t * dx
    rzut_y = y1 + t * dy
    return math.hypot(px - rzut_x, py - rzut_y)


def odleglosc_punktu_od_linii(px: float, py: float, obiekt: ObiektBDOT) -> float:
    """Zwraca minimalną odległość punktu (px, py) od łamanej (w tym wieloczęściowej)."""
    min_d = float('inf')
    for pe, pn, _, _ in obiekt.iteruj_czesci():
        m = len(pe)
        if m == 1:
            d = math.hypot(px - pe[0], py - pn[0])
            if d < min_d:
                min_d = d
        else:
            for i in range(m - 1):
                d = odleglosc_punktu_od_odcinka(px, py, pe[i], pn[i], pe[i + 1], pn[i + 1])
                if d < min_d:
                    min_d = d
    return min_d


def odleglosc_punktu_od_punktu(px: float, py: float, obiekt: ObiektBDOT) -> float:
    """Zwraca minimalną odległość euklidesową punktu (px, py) od obiektu punktowego."""
    min_d = float('inf')
    for pe, pn, _, _ in obiekt.iteruj_czesci():
        for x, y in zip(pe, pn):
            d = math.hypot(px - x, py - y)
            if d < min_d:
                min_d = d
    return min_d


def pole_pierscienia(ring_e: List[float], ring_n: List[float]) -> float:
    """Oblicza pole powierzchni wielokąta wzorem Gaussa (Shoelace) w m²."""
    n = len(ring_e)
    if n < 3:
        return 0.0
    suma = 0.0
    j = n - 1
    for i in range(n):
        suma += (ring_e[j] + ring_e[i]) * (ring_n[j] - ring_n[i])
        j = i
    return abs(suma) * 0.5


def pole_obiektu_m2(obiekt: ObiektBDOT) -> float:
    """Oblicza łączne pole poligonu z odjęciem otworów w m²."""
    if obiekt.typ_geometrii != 'A':
        return 0.0
    pole = 0.0
    for ext_e, ext_n, otw_e_list, otw_n_list in obiekt.iteruj_czesci():
        pole += pole_pierscienia(ext_e, ext_n)
        for oe, on in zip(otw_e_list, otw_n_list):
            pole -= pole_pierscienia(oe, on)
    return max(0.0, pole)


def dlugosc_obiektu_m(obiekt: ObiektBDOT) -> float:
    """Oblicza łączną długość linii (lub obwód poligonu) w metrach."""
    dl = 0.0
    for pe, pn, _, _ in obiekt.iteruj_czesci():
        for i in range(len(pe) - 1):
            dl += math.hypot(pe[i + 1] - pe[i], pn[i + 1] - pn[i])
    return dl


def identyfikuj_obiekty(
    indeks: IndeksPowiatu,
    px: float,
    py: float,
    skala: float,
    aktywne_klasy: Optional[Set[str]] = None,
    tolerancja_px: float = 6.0,
    uzyj_indeksu: bool = True,
    z_order_map: Optional[Dict[str, int]] = None,
    max_wynikow: int = 25,
    tryb_budowy: str = 'wszystkie',
) -> List[WynikIdentyfikacji]:
    """
    Identyfikuje obiekty BDOT10k w zadanym punkcie terenowym (px = E, py = N).
    - Dla punktów i linii: odległość <= tolerancja_px (przeliczona na metry przez skalę widoku).
    - Dla poligonów: algorytm położenia punktu względem wielokąta (Ray Casting z otworami).
    Zwraca trafienia w kolejności od najważniejszego/najwyżej narysowanego obiektu.
    """
    if skala <= 0:
        return []

    tol_m = tolerancja_px / skala
    obszar = BoundingBox(px - tol_m, py - tol_m, px + tol_m, py + tol_m)

    kandydaci = indeks.pobierz_do_rysowania(
        obszar,
        aktywne_klasy=aktywne_klasy,
        uzyj_indeksu=uzyj_indeksu,
        z_order_map=z_order_map,
    )

    # Klasy o przezroczystym wnętrzu (same granice/obrysy) nie powinny przysłaniać kliknięć w obiekty pod nimi
    klasy_obrysowe = {
        'OT_ADJA_A', 'OT_ADMS_A', 'OT_TCON_A', 'OT_TCPK_A', 'OT_TCPN_A', 'OT_TCRZ_A', 'OT_KUMN_A'
    }

    trafienia: List[tuple] = []

    # Przeglądamy w odwrotnej kolejności rysowania (od obiektów rysowanych na wierzchu)
    for idx_rysowania, obj in enumerate(kandydaci):
        if tryb_budowy == 'ukryj' and obj.w_budowie:
            continue
        if tryb_budowy == 'tylko' and not obj.w_budowie:
            continue
        typ = obj.typ_geometrii
        hit: Optional[WynikIdentyfikacji] = None
        if typ == 'P':
            d_m = odleglosc_punktu_od_punktu(px, py, obj)
            d_px = d_m * skala
            if d_px <= tolerancja_px + 2.0:
                hit = WynikIdentyfikacji(obj, d_m, d_px)
        elif typ == 'L':
            d_m = odleglosc_punktu_od_linii(px, py, obj)
            d_px = d_m * skala
            if d_px <= tolerancja_px:
                hit = WynikIdentyfikacji(obj, d_m, d_px)
        elif typ == 'A':
            if punkt_w_poligonie(px, py, obj):
                hit = WynikIdentyfikacji(obj, 0.0, 0.0)

        if hit is not None:
            czy_obrys = 1 if obj.klasa in klasy_obrysowe else 0
            # Wyższy indeks w kolejności rysowania = wyżej na mapie (np. budynek nad poziomicą, droga nad zabudową)
            trafienia.append((czy_obrys, -idx_rysowania, hit.odleglosc_px, hit))

    trafienia.sort(key=lambda t: (t[0], t[1], t[2]))
    return [t[3] for t in trafienia[:max_wynikow]]

