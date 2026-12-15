"""
Silnik stylizacji BDOT10k (mapa topograficzna 1:10 000 oraz tryb uproszczony).
Odczytuje reguły z pliku JSON (`styles/bdot10k_rules.json`), przelicza wielkości z milimetrów mapy
na piksele ekranu wg skali widoku, obsługuje ukrywanie warstw wg skali oraz nadpisania użytkownika.
"""
import json
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QBrush, QColor, QPen

from bdot.core.models import ObiektBDOT
from bdot.cartography.patterns import parsuj_kolor, pobierz_pedzel_wzorowy
from bdot.cartography.symbols import MagazynSymboliSVG

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DOMYSLNA_SCIEZKA_REGUL = os.path.join(PROJECT_ROOT, "assets", "bdot10k_rules.json")

_PEN_STYLES = {
    'solid': Qt.PenStyle.SolidLine,
    'dash': Qt.PenStyle.DashLine,
    'dot': Qt.PenStyle.DotLine,
    'dash_dot': Qt.PenStyle.DashDotLine,
    'dash_dot_dot': Qt.PenStyle.DashDotDotLine,
    'none': Qt.PenStyle.NoPen,
}

# Domyślne kolory zapasowe dla nieznanych klas (wg kategorii)
_DOMYSLNE_KOLORY_KATEGORII: Dict[str, Tuple[str, str]] = {
    'PT': ('#C5E3B4', '#7BA868'),
    'KU': ('#E0D0B8', '#9E8C70'),
    'TC': ('#80C49033', '#2E7D32'),
    'RT': ('#00000000', '#A66E3E'),
    'SW': ('#9AD0F5', '#2274BA'),
    'SU': ('#00000000', '#8E24AA'),
    'SK': ('#00000000', '#66666E'),
    'BU': ('#D97A6C', '#8C382B'),
    'AD': ('#00000000', '#333333'),
    'OI': ('#C8B0DC', '#755094'),
}


@dataclass
class RegulaStylu:
    """Skompilowana pojedyncza reguła z bdot10k_rules.json."""
    klasa: str
    label: str
    match: Dict[str, Any]
    min_scale_denom: int = 0
    max_scale_denom: int = 0
    hidden: bool = False

    # Poligony
    fill_hex: str = ''
    fill_color: Optional[QColor] = None
    stroke_color: Optional[QColor] = None
    stroke_width_mm: float = 0.12
    stroke_style: Qt.PenStyle = Qt.PenStyle.SolidLine
    pattern: Optional[str] = None
    pattern_color_hex: str = ''

    # Linie
    line_color: Optional[QColor] = None
    width_mm: float = 0.25
    line_style: Qt.PenStyle = Qt.PenStyle.SolidLine
    dash_mm: Optional[List[float]] = None
    casing_color: Optional[QColor] = None
    casing_width_mm: float = 0.0
    marker: Optional[Dict[str, Any]] = None

    # Punkty
    svg: Optional[str] = None
    size_mm: float = 2.0
    rotation_attr: Optional[str] = None
    label_attr: Optional[str] = None


@dataclass
class DefinicjaKlasy:
    klasa: str
    label: str
    z_order: int
    min_scale_denom: int
    max_scale_denom: int
    simple_fill: Optional[QColor]
    simple_stroke: QColor
    simple_width_px: float
    rules: List[RegulaStylu]


@dataclass
class NadpisanieWarstwy:
    """Własny kolor i grubość linii ustawione przez użytkownika w panelu warstw."""
    kolor: Optional[QColor] = None
    grubosc_px: Optional[float] = None


def oblicz_mianownik_skali(skala_px_na_m: float, dpi: float = 96.0) -> float:
    """
    Przelicza skalę widoku (piksele / metr terenu) na mianownik skali kartograficznej 1:M.
    Przy 96 DPI: 1 mm na ekranie = 96 / 25.4 ≈ 3.7795 px.
    Dla skali 1:10 000: 10 m w terenie = 1 mm na ekranie => skala ≈ 0.37795 px/m.
    """
    if skala_px_na_m <= 1e-9:
        return 1_000_000.0
    px_na_mm = max(72.0, dpi) / 25.4
    return (1000.0 * px_na_mm) / skala_px_na_m


def skala_dla_mianownika(mianownik: float, dpi: float = 96.0) -> float:
    """Odwrotność: wyznacza `skala` (px/m) odpowiadającą żądanej skali mapy 1:mianownik."""
    px_na_mm = max(72.0, dpi) / 25.4
    return (1000.0 * px_na_mm) / max(100.0, mianownik)


def mm_na_px(
    mm: float,
    skala_px_na_m: float,
    dpi: float = 96.0,
    min_px: float = 0.6,
    max_px: float = 28.0,
) -> float:
    """
    Przelicza wielkość znaku określoną w milimetrach mapy 1:10 000 na piksele ekranu wg skali widoku.
    W skali nominalnej 1:10 000: 1 mm mapy = 10 m terenu = (10 * skala) px = dokładnie 1 mm ekranu!
    """
    if mm <= 0:
        return 0.0
    # 1 mm na mapie 1:10 000 odpowiada 10 metrom w terenie
    px = mm * 10.0 * skala_px_na_m
    return max(min_px, min(max_px, px))


def _dopasuj_wartosc(wartosc_obiektu: str, wzorzec: Any) -> bool:
    if isinstance(wzorzec, list):
        return any(_dopasuj_wartosc(wartosc_obiektu, w) for w in wzorzec)
    if not isinstance(wzorzec, str):
        return False
    val_low = wartosc_obiektu.lower()
    if wzorzec.startswith('~'):
        return wzorzec[1:].lower() in val_low
    return val_low == wzorzec.lower()


def _dopasuj_regule_do_atrybutow(regula: RegulaStylu, atrybuty: Dict[str, Any]) -> bool:
    if not regula.match:
        return True
    for attr_name, oczekiwana in regula.match.items():
        val = atrybuty.get(attr_name)
        if not val:
            return False
        if not _dopasuj_wartosc(str(val), oczekiwana):
            return False
    return True


class SilnikStylow:
    """Centralny silnik stylów BDOT10k obsługujący reguły JSON, SVG, wzory i nadpisania użytkownika."""

    def __init__(self, sciezka_regul: str = DOMYSLNA_SCIEZKA_REGUL):
        self.sciezka_regul = sciezka_regul
        self.meta: Dict[str, Any] = {}
        self.klasy: Dict[str, DefinicjaKlasy] = {}
        self.nadpisania: Dict[str, NadpisanieWarstwy] = {}
        self.symbole_svg = MagazynSymboliSVG()

        # Tryb wizualizacji: 'topo' (zaawansowany 1:10 000) lub 'uproszczony' (podstawowy/rozszerzony)
        self.tryb: str = 'topo'
        self.ukrywaj_wg_skali: bool = True

        self._wczytaj_reguly(sciezka_regul)

    def _wczytaj_reguly(self, sciezka: str):
        self.klasy.clear()
        if not os.path.isfile(sciezka):
            return
        with open(sciezka, 'r', encoding='utf-8') as fh:
            dane = json.load(fh)

        self.meta = dane.get('meta', {})
        for klasa, cfg in dane.get('classes', {}).items():
            simple_cfg = cfg.get('simple', {})
            simple_fill_hex = simple_cfg.get('fill')
            simple_fill = parsuj_kolor(simple_fill_hex) if simple_fill_hex else None
            simple_stroke = parsuj_kolor(simple_cfg.get('stroke', '#555555'))
            simple_width = float(simple_cfg.get('width_px', 1.2))
            klasa_min_scale = int(cfg.get('min_scale_denom', 0) or 0)
            klasa_max_scale = int(cfg.get('max_scale_denom', 0) or 0)

            reguly: List[RegulaStylu] = []
            for r in cfg.get('rules', []):
                fill_hex = r.get('fill') or ''
                fill_c = parsuj_kolor(fill_hex) if fill_hex else None
                stroke_hex = r.get('stroke') or ''
                stroke_c = parsuj_kolor(stroke_hex) if stroke_hex else None
                line_hex = r.get('color') or ''
                line_c = parsuj_kolor(line_hex) if line_hex else None
                casing_hex = r.get('casing_color') or ''
                casing_c = parsuj_kolor(casing_hex) if casing_hex else None

                r_min = r.get('min_scale_denom')
                min_scale = klasa_min_scale if r_min is None else int(r_min)
                r_max = r.get('max_scale_denom')
                max_scale = klasa_max_scale if r_max is None else int(r_max)

                reguly.append(RegulaStylu(
                    klasa=klasa,
                    label=r.get('label', klasa),
                    match=r.get('match', {}),
                    min_scale_denom=min_scale,
                    max_scale_denom=max_scale,
                    hidden=bool(r.get('hidden', False)),
                    fill_hex=fill_hex,
                    fill_color=fill_c,
                    stroke_color=stroke_c,
                    stroke_width_mm=float(r.get('stroke_width_mm', 0.12)),
                    stroke_style=_PEN_STYLES.get(r.get('stroke_style', 'solid'), Qt.PenStyle.SolidLine),
                    pattern=r.get('pattern'),
                    pattern_color_hex=r.get('pattern_color', '#3A6E35'),
                    line_color=line_c,
                    width_mm=float(r.get('width_mm', 0.25)),
                    line_style=_PEN_STYLES.get(r.get('line_style', 'solid'), Qt.PenStyle.SolidLine),
                    dash_mm=r.get('dash_mm'),
                    casing_color=casing_c,
                    casing_width_mm=float(r.get('casing_width_mm', 0.0)),
                    marker=r.get('marker'),
                    svg=r.get('svg'),
                    size_mm=float(r.get('size_mm', 2.0)),
                    rotation_attr=r.get('rotation_attr'),
                    label_attr=r.get('label_attr'),
                ))

            self.klasy[klasa] = DefinicjaKlasy(
                klasa=klasa,
                label=cfg.get('label', klasa),
                z_order=int(cfg.get('z_order', 100)),
                min_scale_denom=klasa_min_scale,
                max_scale_denom=klasa_max_scale,
                simple_fill=simple_fill,
                simple_stroke=simple_stroke,
                simple_width_px=simple_width,
                rules=reguly,
            )

    def pobierz_z_order_map(self) -> Dict[str, int]:
        return {k: v.z_order for k, v in self.klasy.items()}

    def pobierz_opis_klasy(self, klasa: str) -> str:
        defn = self.klasy.get(klasa)
        return defn.label if defn else klasa

    def ustaw_nadpisanie(
        self,
        klasa: str,
        kolor: Optional[QColor] = None,
        grubosc_px: Optional[float] = None,
    ):
        istniejace = self.nadpisania.get(klasa, NadpisanieWarstwy())
        if kolor is not None:
            istniejace.kolor = QColor(kolor)
        if grubosc_px is not None:
            istniejace.grubosc_px = float(grubosc_px)
        self.nadpisania[klasa] = istniejace

    def usun_nadpisanie(self, klasa: str):
        self.nadpisania.pop(klasa, None)

    def wyczysc_nadpisania(self):
        self.nadpisania.clear()

    def pobierz_kolor_warstwy(self, klasa: str) -> QColor:
        nad = self.nadpisania.get(klasa)
        if nad and nad.kolor is not None:
            return QColor(nad.kolor)
        defn = self.klasy.get(klasa)
        if defn:
            if defn.simple_fill is not None and defn.simple_fill.alpha() > 20:
                return QColor(defn.simple_fill)
            return QColor(defn.simple_stroke)
        kat = klasa.split('_')[1][:2] if len(klasa.split('_')) >= 3 else 'OI'
        fill_hex, stroke_hex = _DOMYSLNE_KOLORY_KATEGORII.get(kat, ('#CCCCCC', '#666666'))
        c = parsuj_kolor(fill_hex)
        return c if c.alpha() > 20 else parsuj_kolor(stroke_hex)

    def pobierz_grubosc_warstwy(self, klasa: str) -> float:
        nad = self.nadpisania.get(klasa)
        if nad and nad.grubosc_px is not None:
            return nad.grubosc_px
        defn = self.klasy.get(klasa)
        return defn.simple_width_px if defn else 1.2

    def dopasuj_regule(self, obiekt: ObiektBDOT) -> Optional[RegulaStylu]:
        """Zwraca dopasowaną regułę JSON dla obiektu z buforowaniem w `obiekt.regula_cache`."""
        if obiekt.regula_cache is not None:
            return obiekt.regula_cache if obiekt.regula_cache is not False else None

        defn = self.klasy.get(obiekt.klasa)
        if defn is None:
            obiekt.regula_cache = False
            return None

        for reg in defn.rules:
            if _dopasuj_regule_do_atrybutow(reg, obiekt.atrybuty):
                obiekt.regula_cache = reg
                return reg

        obiekt.regula_cache = False
        return None

    def czy_widoczny_w_skali(self, obiekt: ObiektBDOT, regula: Optional[RegulaStylu], mianownik_skali: float) -> bool:
        if not self.ukrywaj_wg_skali:
            return True
        if regula is not None:
            if regula.hidden:
                return False
            if regula.min_scale_denom > 0 and mianownik_skali < regula.min_scale_denom:
                return False
            if regula.max_scale_denom > 0 and mianownik_skali > regula.max_scale_denom:
                return False
            return True
        defn = self.klasy.get(obiekt.klasa)
        if defn:
            if defn.min_scale_denom > 0 and mianownik_skali < defn.min_scale_denom:
                return False
            if defn.max_scale_denom > 0 and mianownik_skali > defn.max_scale_denom:
                return False
        return True

    def klasy_widoczne_w_skali(self, aktywne_klasy, mianownik_skali: float):
        """Szybkie wstępne odfiltrowanie całych warstw ukrytych w danej skali przed zapytaniem do R-Tree."""
        if not self.ukrywaj_wg_skali:
            return set(aktywne_klasy)
        wynik = set()
        for klasa in aktywne_klasy:
            defn = self.klasy.get(klasa)
            if defn is None:
                wynik.add(klasa)
                continue
            # Warstwa jest widoczna, jeśli przynajmniej jedna jej nieukryta reguła mieści się w bieżącej skali
            if defn.rules:
                widoczna = False
                for r in defn.rules:
                    if r.hidden:
                        continue
                    min_ok = r.min_scale_denom == 0 or mianownik_skali >= r.min_scale_denom
                    max_ok = r.max_scale_denom == 0 or mianownik_skali <= r.max_scale_denom
                    if min_ok and max_ok:
                        widoczna = True
                        break
                if widoczna:
                    wynik.add(klasa)
            else:
                min_ok = defn.min_scale_denom == 0 or mianownik_skali >= defn.min_scale_denom
                max_ok = defn.max_scale_denom == 0 or mianownik_skali <= defn.max_scale_denom
                if min_ok and max_ok:
                    wynik.add(klasa)
        return wynik

    def pobierz_regule_w_budowie(self, obiekt: ObiektBDOT) -> RegulaStylu:
        """Zwraca wyróżnioną regułę kartograficzną dla obiektów w budowie nieposiadających dedykowanej reguły w JSON."""
        typ = obiekt.typ_geometrii
        if typ == 'A':
            return RegulaStylu(
                klasa=obiekt.klasa,
                label=f"{obiekt.klasa} (w budowie)",
                match={},
                fill_hex='#FFF3DB',
                fill_color=QColor(255, 243, 219),
                stroke_color=QColor(198, 93, 0),
                stroke_width_mm=0.22,
                stroke_style=Qt.PenStyle.DashLine,
                pattern='construction',
                pattern_color_hex='#E67E00',
            )
        if typ == 'L':
            return RegulaStylu(
                klasa=obiekt.klasa,
                label=f"{obiekt.klasa} (w budowie)",
                match={},
                line_color=QColor(217, 107, 0),
                width_mm=0.45,
                line_style=Qt.PenStyle.DashLine,
                dash_mm=[2.2, 1.1],
            )
        return RegulaStylu(
            klasa=obiekt.klasa,
            label=f"{obiekt.klasa} (w budowie)",
            match={},
            svg='construction_point.svg',
            size_mm=2.6,
        )

    def zbuduj_styl_uproszczony(self, obiekt: ObiektBDOT) -> Dict[str, Any]:
        """Zwraca prosty styl (pioro + pedzel) dla trybu uproszczonego lub nadpisań użytkownika."""
        klasa = obiekt.klasa
        nad = self.nadpisania.get(klasa)
        defn = self.klasy.get(klasa)

        if defn:
            fill_c = defn.simple_fill
            stroke_c = defn.simple_stroke
            width_px = defn.simple_width_px
        else:
            fh, sh = _DOMYSLNE_KOLORY_KATEGORII.get(obiekt.kategoria, ('#C8C8C880', '#6E6E6E'))
            fill_c = parsuj_kolor(fh)
            stroke_c = parsuj_kolor(sh)
            width_px = 1.2

        if nad:
            if nad.kolor is not None:
                if obiekt.typ_geometrii == 'A':
                    fill_c = QColor(nad.kolor)
                    stroke_c = nad.kolor.darker(135)
                elif obiekt.typ_geometrii == 'L':
                    stroke_c = QColor(nad.kolor)
                else:
                    fill_c = QColor(nad.kolor)
                    stroke_c = nad.kolor.darker(150)
            if nad.grubosc_px is not None:
                width_px = nad.grubosc_px

        pen = QPen(stroke_c, max(0.5, width_px), Qt.PenStyle.SolidLine)
        pen.setCosmetic(True)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)

        if obiekt.typ_geometrii == 'L' or fill_c is None or fill_c.alpha() == 0:
            brush = QBrush(Qt.BrushStyle.NoBrush)
        else:
            brush = QBrush(fill_c)

        return {'pioro': pen, 'pedzel': brush, 'grubosc_px': width_px}

    def zbuduj_pioro_linii(
        self,
        kolor: QColor,
        width_mm: float,
        skala: float,
        dpi: float,
        line_style: Qt.PenStyle = Qt.PenStyle.SolidLine,
        dash_mm: Optional[List[float]] = None,
        min_px: float = 0.7,
        max_px: float = 22.0,
        flat_cap: bool = False,
    ) -> QPen:
        w_px = mm_na_px(width_mm, skala, dpi, min_px=min_px, max_px=max_px)
        pen = QPen(kolor, w_px, line_style)
        pen.setCosmetic(True)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap if flat_cap else Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        if dash_mm and len(dash_mm) >= 2:
            # W Qt wzór dash jest podawany jako wielokrotność grubości pióra
            pen.setStyle(Qt.PenStyle.CustomDashLine)
            pen.setDashPattern([max(1.2, (d * 10.0 * skala) / max(w_px, 0.8)) for d in dash_mm])
        return pen

    def zbuduj_pedzel_poligonu(
        self,
        regula: RegulaStylu,
        skala: float,
        dpi: float,
        mianownik_skali: float,
    ) -> QBrush:
        # Wzory rysujemy w skalach szczegółowych (<= 1:30 000), przy dużym oddaleniu jednolity kolor jest szybszy i czytelniejszy
        if regula.pattern and mianownik_skali <= 30000.0:
            # Rozmiar kafelka rośnie łagodnie przy zbliżeniu (około 24–38 px w okolicach 1:10 000)
            tile_px = int(max(20, min(42, mm_na_px(7.5, skala, dpi, min_px=20.0, max_px=42.0))))
            return pobierz_pedzel_wzorowy(
                regula.pattern,
                regula.fill_hex,
                regula.pattern_color_hex,
                skala=skala,
                rozmiar_kafelka_px=tile_px,
            )

        if regula.fill_color is None or regula.fill_color.alpha() == 0:
            return QBrush(Qt.BrushStyle.NoBrush)
        return QBrush(regula.fill_color)

    def wyciagnij_kat_obrotu(self, obiekt: ObiektBDOT, regula: RegulaStylu) -> float:
        """Odczytuje kąt obrotu symbolu punktowego z atrybutów obiektu (jeśli występuje)."""
        kandydaci = []
        if regula.rotation_attr:
            kandydaci.append(regula.rotation_attr)
        kandydaci.extend(('katObrotu', 'katObrotuZnaku', 'orientacja', 'azymut'))
        for attr in kandydaci:
            raw = obiekt.atrybuty.get(attr)
            if raw:
                try:
                    return float(str(raw).replace(',', '.').split()[0])
                except ValueError:
                    pass
        return 0.0
