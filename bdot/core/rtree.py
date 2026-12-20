import math
import time
from collections import defaultdict
from typing import Dict, List, Optional, Set, Tuple

from bdot.core.models import BoundingBox, ObiektBDOT

KATEGORIE_OPISY: Dict[str, str] = {
    'PT': 'Pokrycie terenu',
    'SW': 'Sieć wodna',
    'SK': 'Komunikacja',
    'SU': 'Sieć uzbrojenia',
    'BU': 'Budynki i budowle',
    'KU': 'Kompleksy użytkowania',
    'TC': 'Tereny chronione',
    'AD': 'Podział administracyjny',
    'OI': 'Inne obiekty',
    'RT': 'Rzeźba terenu',
}

# Domyślna kolejność kategorii dla grupowania w panelu warstw
KOLEJNOSC_KATEGORII: List[str] = ['PT', 'KU', 'TC', 'RT', 'SW', 'SU', 'SK', 'BU', 'AD', 'OI']

# Domyślna kolejność kartograficzna klas (od najniższego tła do znaków na wierzchu)
# Zgodna ze strukturą mapy topograficznej 1:10 000 (pokrycie -> wody -> rzeźba -> drogi -> budynki -> punkty)
DOMYSLNY_Z_ORDER_KLAS: Dict[str, int] = {
    # 1. Pokrycie terenu (tło)
    'OT_PTTR_A': 10,   # Roślinność trawiasta i uprawy rolne
    'OT_PTGN_A': 15,   # Grunty nieużytkowane (piaski, żwiry)
    'OT_PTWZ_A': 18,   # Wyrobiska i zwałowiska
    'OT_PTLZ_A': 20,   # Tereny leśne i zadrzewione
    'OT_PTUT_A': 25,   # Uprawy trwałe (sady, ogródki działkowe)
    'OT_PTRK_A': 28,   # Roślinność krzewiasta
    'OT_PTZB_A': 30,   # Tereny zabudowane (tło zabudowy)
    'OT_PTNZ_A': 32,   # Pozostałe tereny niezabudowane
    'OT_PTSO_A': 34,   # Składowiska odpadów
    'OT_PTPL_A': 36,   # Place
    'OT_PTKM_A': 38,   # Tereny pod drogami kołowymi, szynowymi i lotniskowymi
    # 2. Kompleksy użytkowania (nakładki powierzchniowe, cmentarze, parki, obiekty sportowe)
    'OT_KUSK_A': 42,
    'OT_KUMN_A': 44,
    'OT_KUHO_A': 45,
    'OT_KUHU_A': 46,
    'OT_KUOS_A': 47,
    'OT_KUOZ_A': 48,
    'OT_KUPG_A': 49,
    'OT_KUKO_A': 50,
    'OT_KUZA_A': 51,
    'OT_KUSC_A': 52,   # Cmentarze i zespoły sakralne
    'OT_BUSP_A': 55,   # Obiekty sportowe (boiska, korty, baseny)
    'OT_OIKM_A': 56,   # Pasy startowe
    # 3. Tereny podmokłe i szuwary (wzory na tle pokrycia/wód)
    'OT_OIMK_A': 60,   # Bagna i tereny podmokłe
    'OT_OISZ_A': 62,   # Szuwary
    # 4. Wody powierzchniowe i cieki
    'OT_PTWP_A': 70,   # Wody powierzchniowe (jeziora, rzeki powierzchniowe)
    'OT_SWRM_L': 74,   # Rowy melioracyjne
    'OT_SWRS_L': 76,   # Rzeki i strumienie
    'OT_SWKN_L': 78,   # Kanały
    'OT_BUHD_A': 80,   # Budowle hydrotechniczne powierzchniowe
    'OT_BUHD_L': 82,   # Jazy, zapory
    'OT_BUUO_L': 84,   # Umocnienia brzegów, ściany oporowe
    # 5. Rzeźba terenu (poziomice, skarpy, wały, nasypy)
    'OT_RTLW_L': 90,   # Poziomice i skarpy
    'OT_BUZM_L': 94,   # Wały przeciwpowodziowe, nasypy, wykopy
    # 6. Tereny chronione (granice i obrysy)
    'OT_TCON_A': 100,
    'OT_TCPK_A': 102,
    'OT_TCPN_A': 104,
    'OT_TCRZ_A': 106,
    # 7. Sieć uzbrojenia (przewody, linie energetyczne)
    'OT_SUPR_L': 110,  # Przewody rurowe (ciepłociągi, wodociągi, gazociągi)
    'OT_SULN_L': 115,  # Linie elektroenergetyczne
    # 8. Komunikacja (ciągi pieszo-rowerowe -> drogi -> koleje -> obiekty inżynierskie)
    'OT_SKRP_L': 125,  # Ciągi ruchu pieszego i rowerowego
    'OT_SKPP_L': 128,  # Przeprawy
    'OT_SKDR_L': 130,  # Osie dróg
    'OT_SKJZ_L': 135,  # Jezdnie dróg
    'OT_SKTR_L': 142,  # Tory kolejowe i tramwajowe
    'OT_BUIB_A': 146,  # Perony, amfiteatry
    'OT_BUIB_L': 147,
    'OT_BUSP_L': 148,  # Bieżnie, tory sportowe
    'OT_BUIN_L': 152,  # Mosty, wiadukty, estakady, kładki
    'OT_BUTR_L': 154,  # Suwnice, taśmociągi
    'OT_OIKM_L': 156,  # Ekrany akustyczne
    'OT_OIOR_L': 158,  # Pomosty, mola, mury historyczne
    'OT_OIPR_L': 160,  # Rzędy drzew, żywopłoty, linie oddziałowe
    # 9. Budynki i obiekty techniczne
    'OT_BUZT_A': 166,  # Zbiorniki i osadniki
    'OT_BUIT_A': 168,  # Zespoły transformatorów
    'OT_OIOR_A': 170,  # Szklarnie, wiaty, bunkry
    'OT_BUBD_A': 175,  # Budynki (na wierzchu nad zabudową i drogami lokalnymi)
    # 10. Granice administracyjne
    'OT_ADMS_A': 185,  # Granice miejscowości
    'OT_ADJA_A': 188,  # Granice jednostek administracyjnych (gmina, powiat, województwo, państwo)
    # 11. Obiekty punktowe (na samej górze)
    'OT_OIPR_P': 200,  # Drzewa, krzewy, głazy
    'OT_RTPW_P': 205,  # Punkty wysokościowe
    'OT_BUZT_P': 210,  # Zbiorniki punktowe
    'OT_BUIT_P': 212,  # Transformatory, dystrybutory paliw
    'OT_BUWT_P': 215,  # Słupy, maszty, kominy, wieże
    'OT_BUTR_P': 218,  # Obrotnice
    'OT_OIOR_P': 220,  # Krzyże, kapliczki, pomniki, studnie, bunkry
    'OT_KUPG_P': 222,  # Elektrownie, podstacje
    'OT_OIKM_P': 225,  # Przystanki, sygnalizatory
    'OT_KUKO_P': 228,  # Dworce, porty, lotniska
    'OT_SKRW_P': 230,  # Ronda, węzły drogowe
    'OT_ADMS_P': 235,  # Miejscowości punktowe
}


def klucz_kolejnosci_klasy(nazwa_klasy: str, z_order_map: Optional[Dict[str, int]] = None) -> Tuple[int, str]:
    """Zwraca klucz sortowania kartograficznego dla klasy BDOT10k."""
    if z_order_map and nazwa_klasy in z_order_map:
        return (z_order_map[nazwa_klasy], nazwa_klasy)
    if nazwa_klasy in DOMYSLNY_Z_ORDER_KLAS:
        return (DOMYSLNY_Z_ORDER_KLAS[nazwa_klasy], nazwa_klasy)
    # Fallback wg typu geometrii
    if nazwa_klasy.endswith('_P'):
        return (240, nazwa_klasy)
    if nazwa_klasy.endswith('_L'):
        return (140, nazwa_klasy)
    return (65, nazwa_klasy)


class WezelRTree:
    __slots__ = ('bbox', 'dzieci', 'czy_lisc')

    def __init__(self, bbox: BoundingBox, dzieci: list, czy_lisc: bool = False):
        self.bbox = bbox
        self.dzieci = dzieci
        self.czy_lisc = czy_lisc


class RTree:
    """Statyczne R-drzewo budowane metodą Sort-Tile-Recursive (STR)."""

    def __init__(self, maksymalna_pojemnosc: int = 32):
        self.M = maksymalna_pojemnosc
        self.korzen: Optional[WezelRTree] = None
        self.liczba_obiektow = 0
        self.liczba_wezlow = 0
        self.wysokosc = 0

    def zbuduj_str(self, obiekty: List[ObiektBDOT]):
        prawidlowe = [o for o in obiekty if o.bbox is not None]
        self.liczba_obiektow = len(prawidlowe)
        self.liczba_wezlow = 0
        self.wysokosc = 0
        if not prawidlowe:
            self.korzen = None
            return

        aktualny_poziom = self._spakuj_poziom(prawidlowe, czy_lisc=True)
        self.wysokosc = 1
        while len(aktualny_poziom) > 1:
            aktualny_poziom = self._spakuj_poziom(aktualny_poziom, czy_lisc=False)
            self.wysokosc += 1

        self.korzen = aktualny_poziom[0]

    def _spakuj_poziom(self, elementy: list, czy_lisc: bool) -> List[WezelRTree]:
        n = len(elementy)
        M = self.M
        liczba_wezlow = math.ceil(n / M)
        liczba_pasow = max(1, math.ceil(math.sqrt(liczba_wezlow)))
        rozmiar_pasa = liczba_pasow * M

        elementy.sort(key=lambda el: (el.bbox.min_e + el.bbox.max_e) * 0.5)

        wezly: List[WezelRTree] = []
        for i in range(0, n, rozmiar_pasa):
            pas = elementy[i:i + rozmiar_pasa]
            pas.sort(key=lambda el: (el.bbox.min_n + el.bbox.max_n) * 0.5)

            for j in range(0, len(pas), M):
                paczka = pas[j:j + M]
                b0 = paczka[0].bbox
                min_e, min_n, max_e, max_n = b0.min_e, b0.min_n, b0.max_e, b0.max_n
                for el in paczka[1:]:
                    b = el.bbox
                    if b.min_e < min_e:
                        min_e = b.min_e
                    if b.min_n < min_n:
                        min_n = b.min_n
                    if b.max_e > max_e:
                        max_e = b.max_e
                    if b.max_n > max_n:
                        max_n = b.max_n
                wspolny_bbox = BoundingBox(min_e, min_n, max_e, max_n)
                wezly.append(WezelRTree(bbox=wspolny_bbox, dzieci=paczka, czy_lisc=czy_lisc))

        self.liczba_wezlow += len(wezly)
        return wezly

    def szukaj(self, obszar: BoundingBox, wynik: List[ObiektBDOT]) -> int:
        """Wyszukuje obiekty przecinające obszar; zwraca liczbę wykonanych testów bbox."""
        if self.korzen is None:
            return 0
        min_e = obszar.min_e
        min_n = obszar.min_n
        max_e = obszar.max_e
        max_n = obszar.max_n

        testy = 0
        stos = [self.korzen]
        while stos:
            wezel = stos.pop()
            testy += 1
            wb = wezel.bbox
            if wb.max_e < min_e or wb.min_e > max_e or wb.max_n < min_n or wb.min_n > max_n:
                continue

            # Węzeł w całości zawiera się w obszarze zapytania – dodajemy poddrzewo bez dalszych testów bbox
            if min_e <= wb.min_e and wb.max_e <= max_e and min_n <= wb.min_n and wb.max_n <= max_n:
                if wezel.czy_lisc:
                    wynik.extend(wezel.dzieci)
                else:
                    stos_pelne = list(wezel.dzieci)
                    while stos_pelne:
                        w = stos_pelne.pop()
                        if w.czy_lisc:
                            wynik.extend(w.dzieci)
                        else:
                            stos_pelne.extend(w.dzieci)
                continue

            if wezel.czy_lisc:
                for obj in wezel.dzieci:
                    testy += 1
                    ob = obj.bbox
                    if not (ob.max_e < min_e or ob.min_e > max_e or ob.max_n < min_n or ob.min_n > max_n):
                        wynik.append(obj)
            else:
                stos.extend(wezel.dzieci)
        return testy


class IndeksPowiatu:
    """Kontener warstw powiatu BDOT10k z indeksem przestrzennym STR R-Tree i trybem bez indeksu."""

    def __init__(self, maksymalna_pojemnosc: int = 32):
        self.M = maksymalna_pojemnosc
        self.drzewa: Dict[str, Dict[str, RTree]] = defaultdict(dict)
        self.obiekty_klasy: Dict[str, List[ObiektBDOT]] = {}
        self.kategoria_klasy: Dict[str, str] = {}
        self.liczba_w_budowie_klasy: Dict[str, int] = {}
        self.laczna_liczba_obiektow = 0
        self.laczna_liczba_w_budowie = 0

    def dodaj_warstwe(self, kategoria: str, nazwa_klasy: str, obiekty: List[ObiektBDOT]):
        prawidlowe = [o for o in obiekty if o.bbox is not None]
        if not prawidlowe:
            return
        drzewo = RTree(maksymalna_pojemnosc=self.M)
        drzewo.zbuduj_str(prawidlowe)
        self.drzewa[kategoria][nazwa_klasy] = drzewo
        self.obiekty_klasy[nazwa_klasy] = prawidlowe
        self.kategoria_klasy[nazwa_klasy] = kategoria
        w_bud = sum(1 for o in prawidlowe if o.w_budowie)
        self.liczba_w_budowie_klasy[nazwa_klasy] = w_bud
        self.laczna_liczba_obiektow += drzewo.liczba_obiektow
        self.laczna_liczba_w_budowie += w_bud

    def pobierz_klasy_w_kolejnosci_rysowania(
        self,
        aktywne_klasy: Optional[Set[str]] = None,
        z_order_map: Optional[Dict[str, int]] = None,
    ) -> List[str]:
        wszystkie = list(self.obiekty_klasy.keys())
        if aktywne_klasy is not None:
            wszystkie = [k for k in wszystkie if k in aktywne_klasy]
        wszystkie.sort(key=lambda k: klucz_kolejnosci_klasy(k, z_order_map))
        return wszystkie

    def _szukaj_w_klasie(
        self,
        nazwa_klasy: str,
        obszar: BoundingBox,
        wynik: List[ObiektBDOT],
        uzyj_indeksu: bool,
    ) -> int:
        if uzyj_indeksu:
            kat = self.kategoria_klasy[nazwa_klasy]
            return self.drzewa[kat][nazwa_klasy].szukaj(obszar, wynik)

        # Tryb BEZ indeksu przestrzennego (przeszukiwanie liniowe wszystkich obiektów warstwy)
        min_e = obszar.min_e
        min_n = obszar.min_n
        max_e = obszar.max_e
        max_n = obszar.max_n
        obiekty = self.obiekty_klasy[nazwa_klasy]
        for obj in obiekty:
            ob = obj.bbox
            if not (ob.max_e < min_e or ob.min_e > max_e or ob.max_n < min_n or ob.min_n > max_n):
                wynik.append(obj)
        return len(obiekty)

    def pobierz_do_rysowania_ze_statystykami(
        self,
        ekran_bbox: BoundingBox,
        aktywne_klasy: Optional[Set[str]] = None,
        uzyj_indeksu: bool = True,
        z_order_map: Optional[Dict[str, int]] = None,
    ) -> Tuple[List[ObiektBDOT], float, int]:
        """Zwraca (obiekty_w_kolejnosci_rysowania, czas_zapytania_ms, liczba_testow_bbox)."""
        t0 = time.perf_counter()
        widoczne: List[ObiektBDOT] = []
        testy = 0

        klasy = self.pobierz_klasy_w_kolejnosci_rysowania(aktywne_klasy, z_order_map)
        for nazwa_klasy in klasy:
            testy += self._szukaj_w_klasie(nazwa_klasy, ekran_bbox, widoczne, uzyj_indeksu)

        czas_ms = (time.perf_counter() - t0) * 1000.0
        return widoczne, czas_ms, testy

    def pobierz_do_rysowania(
        self,
        ekran_bbox: BoundingBox,
        aktywne_klasy: Optional[Set[str]] = None,
        uzyj_indeksu: bool = True,
        z_order_map: Optional[Dict[str, int]] = None,
    ) -> List[ObiektBDOT]:
        widoczne, _, _ = self.pobierz_do_rysowania_ze_statystykami(
            ekran_bbox, aktywne_klasy, uzyj_indeksu=uzyj_indeksu, z_order_map=z_order_map
        )
        return widoczne

    def pobierz_dla_obszarow(
        self,
        obszary: List[BoundingBox],
        aktywne_klasy: Optional[Set[str]] = None,
        uzyj_indeksu: bool = True,
        z_order_map: Optional[Dict[str, int]] = None,
    ) -> Tuple[List[ObiektBDOT], float, int]:
        """Pobiera unikalne obiekty przecinające którykolwiek z podanych prostokątów (np. pasy przy przesuwaniu)."""
        if len(obszary) == 1:
            return self.pobierz_do_rysowania_ze_statystykami(
                obszary[0], aktywne_klasy, uzyj_indeksu=uzyj_indeksu, z_order_map=z_order_map
            )

        t0 = time.perf_counter()
        widoczne: List[ObiektBDOT] = []
        widziane: Set[int] = set()
        testy = 0

        klasy = self.pobierz_klasy_w_kolejnosci_rysowania(aktywne_klasy, z_order_map)
        for nazwa_klasy in klasy:
            lokalne: List[ObiektBDOT] = []
            for obszar in obszary:
                testy += self._szukaj_w_klasie(nazwa_klasy, obszar, lokalne, uzyj_indeksu)
            for obj in lokalne:
                oid = id(obj)
                if oid not in widziane:
                    widziane.add(oid)
                    widoczne.append(obj)

        czas_ms = (time.perf_counter() - t0) * 1000.0
        return widoczne, czas_ms, testy

    def pobierz_strukture_warstw(self) -> Dict[str, List[Tuple[str, int]]]:
        struktura: Dict[str, List[Tuple[str, int]]] = {}
        for kat, klasy_dict in self.drzewa.items():
            struktura[kat] = [
                (klasa, drzewo.liczba_obiektow)
                for klasa, drzewo in sorted(klasy_dict.items())
            ]
        return struktura

    def statystyki_indeksu(self) -> Dict[str, int]:
        liczba_drzew = 0
        liczba_wezlow = 0
        max_wysokosc = 0
        for klasy_dict in self.drzewa.values():
            for drzewo in klasy_dict.values():
                liczba_drzew += 1
                liczba_wezlow += drzewo.liczba_wezlow
                if drzewo.wysokosc > max_wysokosc:
                    max_wysokosc = drzewo.wysokosc
        return {
            'liczba_warstw': liczba_drzew,
            'liczba_obiektow': self.laczna_liczba_obiektow,
            'liczba_wezlow': liczba_wezlow,
            'max_wysokosc': max_wysokosc,
        }

