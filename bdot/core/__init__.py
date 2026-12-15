"""Warstwa logiki przestrzennej BDOT10k (czysty Python, bez zależności od PyQt6)."""
from bdot.core.geometry import (
    WynikIdentyfikacji,
    dlugosc_obiektu_m,
    identyfikuj_obiekty,
    odleglosc_punktu_od_linii,
    odleglosc_punktu_od_odcinka,
    odleglosc_punktu_od_punktu,
    pole_obiektu_m2,
    pole_pierscienia,
    punkt_w_poligonie,
    punkt_w_wielokacie,
)
from bdot.core.gml_parser import parsuj_wspolrzedne, wczytaj_powiat_i_zbuduj_indeks
from bdot.core.models import BoundingBox, CzescGeometrii, ObiektBDOT
from bdot.core.rtree import (
    DOMYSLNY_Z_ORDER_KLAS,
    KATEGORIE_OPISY,
    KOLEJNOSC_KATEGORII,
    IndeksPowiatu,
    RTree,
    WezelRTree,
    klucz_kolejnosci_klasy,
)

__all__ = [
    'BoundingBox',
    'CzescGeometrii',
    'ObiektBDOT',
    'DOMYSLNY_Z_ORDER_KLAS',
    'KATEGORIE_OPISY',
    'KOLEJNOSC_KATEGORII',
    'IndeksPowiatu',
    'RTree',
    'WezelRTree',
    'klucz_kolejnosci_klasy',
    'parsuj_wspolrzedne',
    'wczytaj_powiat_i_zbuduj_indeks',
    'WynikIdentyfikacji',
    'dlugosc_obiektu_m',
    'identyfikuj_obiekty',
    'odleglosc_punktu_od_linii',
    'odleglosc_punktu_od_odcinka',
    'odleglosc_punktu_od_punktu',
    'pole_obiektu_m2',
    'pole_pierscienia',
    'punkt_w_poligonie',
    'punkt_w_wielokacie',
]
