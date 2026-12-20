"""Widżet mapy BDOT10k (buforowanie, przyrostowe przesuwanie, renderowanie 1:10 000, podświetlanie i podziałka)."""
import math
import time
from typing import Dict, List, Optional, Set, Tuple

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRegion,
)
from PyQt6.QtWidgets import QWidget

from bdot.cartography import (
    KLASY_PARKOW,
    KLASY_Z_ETYKIETAMI,
    PROG_ETYKIET_OBIEKTOW_SKALA,
    PROG_ETYKIET_PARKOW_SKALA,
    RegulaStylu,
    SilnikStylow,
    mm_na_px,
    oblicz_mianownik_skali,
    parsuj_kolor,
    rysuj_etykiety_mapy,
    rysuj_znaki_wzdluz_linii,
    skala_dla_mianownika,
)
from bdot.core import (
    BoundingBox,
    IndeksPowiatu,
    ObiektBDOT,
    WynikIdentyfikacji,
    identyfikuj_obiekty,
)

KOLOR_TLA_MAPY = QColor(248, 247, 242)

# Priorytet rysowania jezdni OT_SKJZ_L (od podrzędnych do autostrad, mosty zawsze wyżej)
_PRIORYTET_DROGI = {
    'wewnętrzna': 1,
    'dojazdowa': 2,
    'lokalna': 3,
    'zbiorcza': 4,
    'główna': 5,
    'przyśpieszonego': 6,
    'ekspresowa': 7,
    'autostrada': 8,
}


def _klucz_sortowania_drogi(obj: ObiektBDOT) -> Tuple[int, int]:
    pol = (obj.atrybuty.get('polozenie') or '').lower()
    if 'pod' in pol:
        poziom = -1
    elif 'ponad' in pol:
        poziom = 1
    else:
        poziom = 0

    kl = (obj.atrybuty.get('klasaDrogi') or '').lower()
    priorytet = 0
    for klucz, waga in _PRIORYTET_DROGI.items():
        if klucz in kl:
            priorytet = waga
            break
    return (poziom, priorytet)


class MapaBDOT(QWidget):
    """
    Widżet mapy BDOT10k z buforowaniem bitmapowym, przyrostowym przesuwaniem (incremental pan),
    wizualizacją 1:10 000 (SVG, wzory, linie złożone, mm->px) oraz identyfikacją obiektów.
    """

    def __init__(
        self,
        silnik_stylow: Optional[SilnikStylow] = None,
        status_callback=None,
        render_info_callback=None,
        identyfikacja_callback=None,
        skala_callback=None,
    ):
        super().__init__()
        self.silnik_stylow = silnik_stylow or SilnikStylow()
        self.status_callback = status_callback
        self.render_info_callback = render_info_callback
        self.identyfikacja_callback = identyfikacja_callback
        self.skala_callback = skala_callback

        self.indeks: Optional[IndeksPowiatu] = None
        self.aktywne_klasy: Set[str] = set()
        self.min_e, self.min_n, self.max_e, self.max_n = 0.0, 0.0, 0.0, 0.0

        self.skala = 1.0  # piksele na 1 metr terenu
        self.offset_x = 0.0
        self.offset_y = 0.0

        self.uzyj_indeksu = True
        self.tryb_budowy = 'wszystkie'  # 'wszystkie' | 'ukryj' | 'tylko'
        self.tolerancja_klik_px = 6.0
        self.podswietlony_obiekt: Optional[ObiektBDOT] = None
        self.punkt_klikniecia_teren: Optional[Tuple[float, float]] = None

        self._bufor_bazowy: Optional[QImage] = None
        self.bufor_mapy: Optional[QPixmap] = None
        self._przesuniecie_podgladu = QPointF(0, 0)
        self._skala_podgladu = 1.0
        self._punkt_kotwicy_zoom = QPointF(0, 0)

        self._przeciaganie = False
        self._pozycja_startowa_myszy = QPointF()
        self._ostatnia_pozycja_myszy = QPointF()

        self.timer_odswiez = QTimer(self)
        self.timer_odswiez.setSingleShot(True)
        self.timer_odswiez.timeout.connect(self.renderuj_do_bufora)

        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def _dpi(self) -> float:
        d = float(self.logicalDpiX())
        return d if d >= 72.0 else 96.0

    def aktualny_mianownik_skali(self) -> float:
        return oblicz_mianownik_skali(self.skala, self._dpi())

    def ustaw_indeks(self, indeks: IndeksPowiatu, bbox_powiatu: BoundingBox, aktywne_klasy: Set[str]):
        self.indeks = indeks
        self.aktywne_klasy = set(aktywne_klasy)
        self.min_e = bbox_powiatu.min_e
        self.min_n = bbox_powiatu.min_n
        self.max_e = bbox_powiatu.max_e
        self.max_n = bbox_powiatu.max_n
        self.podswietlony_obiekt = None
        self.punkt_klikniecia_teren = None
        self._bufor_bazowy = None
        self.dopasuj_do_calosci()

    def ustaw_podswietlony_obiekt(self, obiekt: Optional[ObiektBDOT]):
        self.podswietlony_obiekt = obiekt
        self.update()

    def dopasuj_do_calosci(self):
        szer_ter = self.max_e - self.min_e
        wys_ter = self.max_n - self.min_n
        if szer_ter <= 0 or wys_ter <= 0:
            return

        w = max(self.width(), 100)
        h = max(self.height(), 100)

        margines = 0.96
        self.skala = min((w * margines) / szer_ter, (h * margines) / wys_ter)

        srodek_e = (self.min_e + self.max_e) * 0.5
        srodek_n = (self.min_n + self.max_n) * 0.5
        self.offset_x = (w * 0.5) - (srodek_e - self.min_e) * self.skala
        self.offset_y = (h * 0.5) - (self.max_n - srodek_n) * self.skala

        self.renderuj_do_bufora()

    def ustaw_skale_docelowa(self, mianownik: float):
        if self.indeks is None:
            return
        nowa_skala = skala_dla_mianownika(mianownik, self._dpi())
        cx = self.width() * 0.5
        cy = self.height() * 0.5
        wsp = nowa_skala / max(self.skala, 1e-9)
        self.offset_x = cx - (cx - self.offset_x) * wsp
        self.offset_y = cy - (cy - self.offset_y) * wsp
        self.skala = nowa_skala
        self.renderuj_do_bufora()

    def powieksz(self, wsp: float = 1.4):
        if self.indeks is None:
            return
        cx = self.width() * 0.5
        cy = self.height() * 0.5
        self.offset_x = cx - (cx - self.offset_x) * wsp
        self.offset_y = cy - (cy - self.offset_y) * wsp
        self.skala *= wsp
        self.renderuj_do_bufora()

    def pomniejsz(self, wsp: float = 1.4):
        self.powieksz(1.0 / wsp)

    def ekran_na_teren(self, px: float, py: float) -> Tuple[float, float]:
        if self.skala == 0:
            return self.min_e, self.max_n
        e = ((px - self.offset_x) / self.skala) + self.min_e
        n = self.max_n - ((py - self.offset_y) / self.skala)
        return e, n

    def teren_na_ekran(self, e: float, n: float) -> Tuple[float, float]:
        px = (e - self.min_e) * self.skala + self.offset_x
        py = (self.max_n - n) * self.skala + self.offset_y
        return px, py

    def pobierz_bbox_widoku(self, prostokat_ekran: Optional[QRect] = None, margines_px: float = 0.0) -> BoundingBox:
        if prostokat_ekran is None:
            x0, y0, x1, y1 = -margines_px, -margines_px, self.width() + margines_px, self.height() + margines_px
        else:
            x0 = prostokat_ekran.left() - margines_px
            y0 = prostokat_ekran.top() - margines_px
            x1 = prostokat_ekran.right() + 1 + margines_px
            y1 = prostokat_ekran.bottom() + 1 + margines_px
        e1, n1 = self.ekran_na_teren(x0, y1)
        e2, n2 = self.ekran_na_teren(x1, y0)
        return BoundingBox(min(e1, e2), min(n1, n2), max(e1, e2), max(n1, n2))

    def odswiez_widok(self):
        self.renderuj_do_bufora()

    def _przygotuj_geometrie_qt(self, obiekt: ObiektBDOT):
        min_e = self.min_e
        max_n = self.max_n
        typ = obiekt.typ_geometrii

        if typ == 'A':
            if not obiekt.czesci and not obiekt.otwory_e:
                obiekt.geometria_qt = QPolygonF([QPointF(e - min_e, max_n - n) for e, n in zip(obiekt.e, obiekt.n)])
            else:
                sciezka = QPainterPath()
                sciezka.setFillRule(Qt.FillRule.OddEvenFill)
                for pe, pn, otw_e_list, otw_n_list in obiekt.iteruj_czesci():
                    sciezka.addPolygon(QPolygonF([QPointF(e - min_e, max_n - n) for e, n in zip(pe, pn)]))
                    for oe, on in zip(otw_e_list, otw_n_list):
                        sciezka.addPolygon(QPolygonF([QPointF(e - min_e, max_n - n) for e, n in zip(oe, on)]))
                obiekt.geometria_qt = sciezka

        elif typ == 'L':
            if not obiekt.czesci:
                pts = [QPointF(e - min_e, max_n - n) for e, n in zip(obiekt.e, obiekt.n)]
                obiekt.geometria_qt = QPolygonF(pts) if len(pts) >= 2 else False
            else:
                linie = []
                for pe, pn, _, _ in obiekt.iteruj_czesci():
                    if len(pe) >= 2:
                        linie.append(QPolygonF([QPointF(e - min_e, max_n - n) for e, n in zip(pe, pn)]))
                obiekt.geometria_qt = linie if linie else False

        elif typ == 'P':
            pts = []
            for pe, pn, _, _ in obiekt.iteruj_czesci():
                for e, n in zip(pe, pn):
                    pts.append(QPointF(e - min_e, max_n - n))
            obiekt.geometria_qt = pts if pts else False

    def _rysuj_linie_geom(self, painter: QPainter, geom):
        if isinstance(geom, QPolygonF):
            painter.drawPolyline(geom)
        else:
            for poly in geom:
                painter.drawPolyline(poly)

    def _klasy_do_zapytania(self, mianownik_skali: float) -> Set[str]:
        """Wyznacza podzbiór aktywnych klas wymagających zapytania w danej skali i trybie obiektów w budowie."""
        if self.indeks is None:
            return set()
        if self.tryb_budowy == 'tylko':
            # W trybie izolacji obiektów w budowie zachowujemy wyłącznie tło geograficzne + klasy zawierające obiekty w budowie
            tlo = {'OT_PTTR_A', 'OT_PTLZ_A', 'OT_PTWP_A', 'OT_PTZB_A', 'OT_ADJA_A', 'OT_ADMS_A', 'OT_ADMS_P'}
            z_budowa = {
                k for k, ile in self.indeks.liczba_w_budowie_klasy.items()
                if ile > 0
            }
            return self.aktywne_klasy & (tlo | z_budowa)

        return self.silnik_stylow.klasy_widoczne_w_skali(self.aktywne_klasy, mianownik_skali)

    def _rysuj_obiekty_bazowe(
        self,
        painter: QPainter,
        obiekty: List[ObiektBDOT],
        mianownik_skali: float,
    ) -> int:
        dpi = self._dpi()
        skala = self.skala
        tryb_topo = self.silnik_stylow.tryb == 'topo'
        tryb_budowy = self.tryb_budowy
        klasy_tla_budowy = {'OT_PTTR_A', 'OT_PTLZ_A', 'OT_PTWP_A', 'OT_PTZB_A', 'OT_ADJA_A', 'OT_ADMS_A', 'OT_ADMS_P'}
        nadpisania = self.silnik_stylow.nadpisania
        symbole_svg = self.silnik_stylow.symbole_svg

        wygladzanie = mianownik_skali <= 30000.0 or len(obiekty) < 6000
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, wygladzanie)
        painter.save()
        painter.translate(self.offset_x, self.offset_y)
        painter.scale(skala, skala)

        licznik = 0
        kolejka_markerow: List[Tuple[ObiektBDOT, RegulaStylu]] = []
        kolejka_punktow_svg: List[Tuple[ObiektBDOT, RegulaStylu]] = []
        kolejka_drog: List[Tuple[ObiektBDOT, RegulaStylu]] = []

        def oproznij_kolejke_drog():
            nonlocal licznik
            if not kolejka_drog:
                return
            kolejka_drog.sort(key=lambda item: _klucz_sortowania_drogi(item[0]))
            for obj, reg in kolejka_drog:
                if reg.casing_color is not None and reg.casing_width_mm > 0:
                    pol = (obj.atrybuty.get('polozenie') or '').lower()
                    if 'pod' in pol:
                        continue
                    c_col = reg.casing_color.darker(130) if 'ponad' in pol else reg.casing_color
                    c_w = reg.casing_width_mm * (1.12 if 'ponad' in pol else 1.0)
                    pen_c = self.silnik_stylow.zbuduj_pioro_linii(
                        c_col, c_w, skala, dpi,
                        line_style=reg.line_style, dash_mm=reg.dash_mm, min_px=1.4, max_px=20.0
                    )
                    painter.setPen(pen_c)
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    self._rysuj_linie_geom(painter, obj.geometria_qt)
            for obj, reg in kolejka_drog:
                pol = (obj.atrybuty.get('polozenie') or '').lower()
                l_style = Qt.PenStyle.DashLine if 'pod' in pol else reg.line_style
                col = reg.line_color or QColor(220, 220, 220)
                pen_f = self.silnik_stylow.zbuduj_pioro_linii(
                    col, reg.width_mm, skala, dpi,
                    line_style=l_style, dash_mm=reg.dash_mm, min_px=0.9, max_px=16.0
                )
                painter.setPen(pen_f)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                self._rysuj_linie_geom(painter, obj.geometria_qt)
                licznik += 1
            kolejka_drog.clear()

        cache_pedzli: Dict[int, QBrush] = {}
        cache_pior: Dict[int, QPen] = {}
        cache_uproszczony: Dict[str, Dict] = {}
        promien_pt_prosty = 3.2 / max(skala, 1e-9)

        for obiekt in obiekty:
            # Filtrowanie obiektów w budowie (kategoriaIstnienia == 'w budowie')
            if tryb_budowy == 'ukryj' and obiekt.w_budowie:
                continue
            if tryb_budowy == 'tylko' and (not obiekt.w_budowie) and (obiekt.klasa not in klasy_tla_budowy):
                continue

            b = obiekt.bbox
            typ = obiekt.typ_geometrii
            if b is not None and typ != 'P':
                subpiksel = (b.max_e - b.min_e) * skala < 1.0 and (b.max_n - b.min_n) * skala < 1.0
                if subpiksel:
                    # W trybie 'tylko w budowie' subpikselowe place budowy rysujemy jako wyraźny punkt znacznikowy
                    if tryb_budowy == 'tylko' and obiekt.w_budowie:
                        cx = ((b.min_e + b.max_e) * 0.5) - self.min_e
                        cy = self.max_n - ((b.min_n + b.max_n) * 0.5)
                        r_ter = 3.2 / max(skala, 1e-9)
                        pen_bud = QPen(QColor(140, 55, 0), 1.2)
                        pen_bud.setCosmetic(True)
                        painter.setPen(pen_bud)
                        painter.setBrush(QBrush(QColor(255, 165, 0, 225)))
                        painter.drawEllipse(QPointF(cx, cy), r_ter, r_ter)
                        licznik += 1
                    continue

            klasa = obiekt.klasa
            ma_nadpisanie = klasa in nadpisania
            uzyj_uproszczonego = (not tryb_topo) or ma_nadpisanie

            if not uzyj_uproszczonego:
                regula = self.silnik_stylow.dopasuj_regule(obiekt)
                if obiekt.w_budowie and (regula is None or 'budow' not in regula.label.lower()):
                    regula = self.silnik_stylow.pobierz_regule_w_budowie(obiekt)
                if not (tryb_budowy == 'tylko' and obiekt.w_budowie):
                    if not self.silnik_stylow.czy_widoczny_w_skali(obiekt, regula, mianownik_skali):
                        continue
            else:
                regula = None
                if self.silnik_stylow.ukrywaj_wg_skali and tryb_topo:
                    if not (tryb_budowy == 'tylko' and obiekt.w_budowie):
                        if not self.silnik_stylow.czy_widoczny_w_skali(obiekt, None, mianownik_skali):
                            continue

            if kolejka_drog and klasa != 'OT_SKJZ_L':
                oproznij_kolejke_drog()

            if obiekt.geometria_qt is None:
                self._przygotuj_geometrie_qt(obiekt)
            geom = obiekt.geometria_qt
            if not geom:
                continue

            if uzyj_uproszczonego or regula is None:
                st = cache_uproszczony.get(klasa)
                if st is None:
                    st = self.silnik_stylow.zbuduj_styl_uproszczony(obiekt)
                    cache_uproszczony[klasa] = st
                painter.setPen(st['pioro'])
                painter.setBrush(st['pedzel'])
                if typ == 'A':
                    if isinstance(geom, QPolygonF):
                        painter.drawPolygon(geom)
                    else:
                        painter.drawPath(geom)
                elif typ == 'L':
                    self._rysuj_linie_geom(painter, geom)
                elif typ == 'P':
                    for pt in geom:
                        painter.drawEllipse(pt, promien_pt_prosty, promien_pt_prosty)
                licznik += 1
                continue

            rid = id(regula)
            if typ == 'A':
                brush = cache_pedzli.get(rid)
                if brush is None:
                    brush = self.silnik_stylow.zbuduj_pedzel_poligonu(regula, skala, dpi, mianownik_skali)
                    cache_pedzli[rid] = brush
                pen = cache_pior.get(rid)
                if pen is None:
                    if regula.stroke_color is not None and regula.stroke_width_mm > 0:
                        pen = self.silnik_stylow.zbuduj_pioro_linii(
                            regula.stroke_color, regula.stroke_width_mm, skala, dpi,
                            line_style=regula.stroke_style, min_px=0.5, max_px=4.5
                        )
                    else:
                        pen = QPen(Qt.PenStyle.NoPen)
                    cache_pior[rid] = pen

                painter.setBrush(brush)
                painter.setPen(pen)
                if isinstance(geom, QPolygonF):
                    painter.drawPolygon(geom)
                else:
                    painter.drawPath(geom)
                licznik += 1

            elif typ == 'L':
                if klasa == 'OT_SKJZ_L':
                    kolejka_drog.append((obiekt, regula))
                    continue

                if regula.casing_color is not None and regula.casing_width_mm > 0:
                    pen_c = self.silnik_stylow.zbuduj_pioro_linii(
                        regula.casing_color, regula.casing_width_mm, skala, dpi, min_px=1.5, max_px=16.0
                    )
                    painter.setPen(pen_c)
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    self._rysuj_linie_geom(painter, geom)

                pen = cache_pior.get(rid)
                if pen is None:
                    col = regula.line_color or QColor(90, 90, 90)
                    pen = self.silnik_stylow.zbuduj_pioro_linii(
                        col, regula.width_mm, skala, dpi,
                        line_style=regula.line_style, dash_mm=regula.dash_mm,
                        min_px=0.7, max_px=14.0
                    )
                    cache_pior[rid] = pen

                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                self._rysuj_linie_geom(painter, geom)

                prog_markerow = 45000.0 if klasa == 'OT_SKTR_L' else 26000.0
                if regula.marker is not None and mianownik_skali <= prog_markerow:
                    kolejka_markerow.append((obiekt, regula))
                licznik += 1

            elif typ == 'P':
                kolejka_punktow_svg.append((obiekt, regula))

        if kolejka_drog:
            oproznij_kolejke_drog()

        painter.restore()

        if kolejka_markerow:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            min_e, max_n, ox, oy = self.min_e, self.max_n, self.offset_x, self.offset_y
            for obj, reg in kolejka_markerow:
                m = reg.marker
                typ_znaku = m.get('type', 'fence_tick')
                odstep_px = mm_na_px(float(m.get('spacing_mm', 2.5)), skala, dpi, min_px=6.0, max_px=42.0)
                rozm_px = mm_na_px(float(m.get('size_mm', 0.7)), skala, dpi, min_px=2.5, max_px=14.0)
                kolor_m = parsuj_kolor(m.get('color', '#222222'))
                strona = m.get('side', 'both')
                for pe, pn, _, _ in obj.iteruj_czesci():
                    if len(pe) < 2:
                        continue
                    pts_ekran = [((e - min_e) * skala + ox, (max_n - n) * skala + oy) for e, n in zip(pe, pn)]
                    rysuj_znaki_wzdluz_linii(painter, pts_ekran, typ_znaku, odstep_px, rozm_px, kolor_m, strona)

        if kolejka_punktow_svg:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            min_e, max_n, ox, oy = self.min_e, self.max_n, self.offset_x, self.offset_y
            for obj, reg in kolejka_punktow_svg:
                svg_name = reg.svg or 'point_default.svg'
                size_px = mm_na_px(reg.size_mm, skala, dpi, min_px=7.0, max_px=34.0)
                kat = self.silnik_stylow.wyciagnij_kat_obrotu(obj, reg)
                for pe, pn, _, _ in obj.iteruj_czesci():
                    for e, n in zip(pe, pn):
                        px = (e - min_e) * skala + ox
                        py = (max_n - n) * skala + oy
                        if -40 <= px <= self.width() + 40 and -40 <= py <= self.height() + 40:
                            symbole_svg.rysuj_symbol(painter, svg_name, px, py, size_px, kat)
                licznik += 1

        return licznik

    def _nanies_etykiety(self, painter: QPainter, obiekty: List[ObiektBDOT], mianownik_skali: float):
        if self.silnik_stylow.tryb != 'topo':
            return
        ekran_bbox = self.pobierz_bbox_widoku()
        rysuj_etykiety_mapy(
            painter=painter,
            obiekty=obiekty,
            min_e=self.min_e,
            max_n=self.max_n,
            skala=self.skala,
            offset_x=self.offset_x,
            offset_y=self.offset_y,
            szer_ekranu=self.width(),
            wys_ekranu=self.height(),
            szerokosc_widoku_m=ekran_bbox.max_e - ekran_bbox.min_e,
            mianownik_skali=mianownik_skali,
        )

    def renderuj_do_bufora(self):
        if self.indeks is None or self.width() <= 0 or self.height() <= 0:
            return

        t_start = time.perf_counter()
        ekran_bbox = self.pobierz_bbox_widoku()
        mianownik = self.aktualny_mianownik_skali()
        z_map = self.silnik_stylow.pobierz_z_order_map()
        klasy_zapytania = self._klasy_do_zapytania(mianownik)

        obiekty, czas_zapytania_ms, liczba_testow = self.indeks.pobierz_do_rysowania_ze_statystykami(
            ekran_bbox,
            aktywne_klasy=klasy_zapytania,
            uzyj_indeksu=self.uzyj_indeksu,
            z_order_map=z_map,
        )

        t_draw0 = time.perf_counter()
        obraz_bazowy = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
        obraz_bazowy.fill(KOLOR_TLA_MAPY)

        painter = QPainter(obraz_bazowy)
        licznik = self._rysuj_obiekty_bazowe(painter, obiekty, mianownik)
        painter.end()

        self._bufor_bazowy = obraz_bazowy

        obraz_finalny = obraz_bazowy.copy()
        p_et = QPainter(obraz_finalny)
        self._nanies_etykiety(p_et, obiekty, mianownik)
        p_et.end()
        czas_rysowania_ms = (time.perf_counter() - t_draw0) * 1000.0
        czas_laczny_ms = (time.perf_counter() - t_start) * 1000.0

        self.bufor_mapy = QPixmap.fromImage(obraz_finalny)
        self._przesuniecie_podgladu = QPointF(0, 0)
        self._skala_podgladu = 1.0
        self.update()

        if self.skala_callback:
            self.skala_callback(mianownik)
        if self.render_info_callback:
            self.render_info_callback(
                licznik,
                len(obiekty),
                self.indeks.laczna_liczba_obiektow,
                czas_zapytania_ms,
                czas_rysowania_ms,
                czas_laczny_ms,
                liczba_testow,
                self.uzyj_indeksu,
                False,
            )

    def _renderuj_przyrostowo_po_przesunieciu(self, dx: int, dy: int):
        if (
            self.indeks is None
            or self._bufor_bazowy is None
            or self._bufor_bazowy.size() != self.size()
            or not self.uzyj_indeksu
        ):
            self.renderuj_do_bufora()
            return

        w, h = self.width(), self.height()
        if abs(dx) >= int(w * 0.72) or abs(dy) >= int(h * 0.72) or (dx == 0 and dy == 0):
            self.renderuj_do_bufora()
            return

        t_start = time.perf_counter()
        mianownik = self.aktualny_mianownik_skali()
        z_map = self.silnik_stylow.pobierz_z_order_map()

        pasy: List[QRect] = []
        if dx > 0:
            pasy.append(QRect(0, 0, dx, h))
        elif dx < 0:
            pasy.append(QRect(w + dx, 0, -dx, h))

        if dy > 0:
            x_start = dx if dx > 0 else 0
            x_szer = w - abs(dx)
            if x_szer > 0:
                pasy.append(QRect(x_start, 0, x_szer, dy))
        elif dy < 0:
            x_start = dx if dx > 0 else 0
            x_szer = w - abs(dx)
            if x_szer > 0:
                pasy.append(QRect(x_start, h + dy, x_szer, -dy))

        if not pasy:
            self.renderuj_do_bufora()
            return

        obszary_teren = [self.pobierz_bbox_widoku(pas, margines_px=18.0) for pas in pasy]
        klasy_zapytania = self._klasy_do_zapytania(mianownik)
        obiekty_pasow, czas_zapytania_ms, liczba_testow = self.indeks.pobierz_dla_obszarow(
            obszary_teren,
            aktywne_klasy=klasy_zapytania,
            uzyj_indeksu=True,
            z_order_map=z_map,
        )

        t_draw0 = time.perf_counter()
        nowy_bazowy = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
        nowy_bazowy.fill(KOLOR_TLA_MAPY)

        p = QPainter(nowy_bazowy)
        p.drawImage(dx, dy, self._bufor_bazowy)

        region = QRegion()
        for pas in pasy:
            region = region.united(QRegion(pas))
        p.setClipRegion(region)
        licznik = self._rysuj_obiekty_bazowe(p, obiekty_pasow, mianownik)
        p.end()

        self._bufor_bazowy = nowy_bazowy

        obraz_finalny = nowy_bazowy.copy()
        if self.silnik_stylow.tryb == 'topo' and mianownik <= 55000.0:
            if mianownik <= PROG_ETYKIET_OBIEKTOW_SKALA:
                docelowe_et = KLASY_Z_ETYKIETAMI
            elif mianownik <= PROG_ETYKIET_PARKOW_SKALA:
                docelowe_et = {'OT_SKJZ_L', 'OT_SKDR_L', 'OT_SKRP_L', 'OT_ADMS_P', 'OT_RTPW_P'} | KLASY_PARKOW
            else:
                docelowe_et = {'OT_SKJZ_L', 'OT_SKDR_L', 'OT_SKRP_L', 'OT_ADMS_P', 'OT_RTPW_P'}
            klasy_etykiet = klasy_zapytania & docelowe_et
            if klasy_etykiet:
                obiekty_et = self.indeks.pobierz_do_rysowania(
                    self.pobierz_bbox_widoku(), aktywne_klasy=klasy_etykiet, uzyj_indeksu=True, z_order_map=z_map
                )
                p_et = QPainter(obraz_finalny)
                self._nanies_etykiety(p_et, obiekty_et, mianownik)
                p_et.end()

        czas_rysowania_ms = (time.perf_counter() - t_draw0) * 1000.0
        czas_laczny_ms = (time.perf_counter() - t_start) * 1000.0

        self.bufor_mapy = QPixmap.fromImage(obraz_finalny)
        self._przesuniecie_podgladu = QPointF(0, 0)
        self._skala_podgladu = 1.0
        self.update()

        if self.render_info_callback:
            self.render_info_callback(
                licznik,
                len(obiekty_pasow),
                self.indeks.laczna_liczba_obiektow,
                czas_zapytania_ms,
                czas_rysowania_ms,
                czas_laczny_ms,
                liczba_testow,
                True,
                True,
            )

    def wykonaj_benchmark_indeksu(self) -> Optional[Dict[str, float]]:
        if self.indeks is None or self.width() <= 0 or self.height() <= 0:
            return None

        ekran_bbox = self.pobierz_bbox_widoku()
        mianownik = self.aktualny_mianownik_skali()
        z_map = self.silnik_stylow.pobierz_z_order_map()
        klasy_zapytania = self._klasy_do_zapytania(mianownik)

        # Rozgrzewka cache geometrii/reguł przed pomiarem, aby pierwszy wariant (R-Tree) nie był obciążony leniwą inicjalizacją
        obiekty_rozgrzewka = self.indeks.pobierz_do_rysowania(
            ekran_bbox, aktywne_klasy=klasy_zapytania, uzyj_indeksu=True, z_order_map=z_map
        )
        for obj in obiekty_rozgrzewka:
            if obj.geometria_qt is None:
                self._przygotuj_geometrie_qt(obj)
            if obj.regula_cache is None:
                self.silnik_stylow.dopasuj_regule(obj)

        wyniki: Dict[str, float] = {}
        for etykieta, flaga in (('rtree', True), ('linear', False)):
            t0 = time.perf_counter()
            obiekty, q_ms, testy = self.indeks.pobierz_do_rysowania_ze_statystykami(
                ekran_bbox, aktywne_klasy=klasy_zapytania, uzyj_indeksu=flaga, z_order_map=z_map
            )
            t_d0 = time.perf_counter()
            img = QImage(self.size(), QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(KOLOR_TLA_MAPY)
            p = QPainter(img)
            narysowane = self._rysuj_obiekty_bazowe(p, obiekty, mianownik)
            p.end()
            d_ms = (time.perf_counter() - t_d0) * 1000.0
            tot_ms = (time.perf_counter() - t0) * 1000.0

            wyniki[f'{etykieta}_query_ms'] = q_ms
            wyniki[f'{etykieta}_draw_ms'] = d_ms
            wyniki[f'{etykieta}_total_ms'] = tot_ms
            wyniki[f'{etykieta}_tests'] = float(testy)
            wyniki['kandydaci'] = float(len(obiekty))
            wyniki['narysowane'] = float(narysowane)

        wyniki['wszystkie'] = float(self.indeks.laczna_liczba_obiektow)
        wyniki['mianownik'] = mianownik
        return wyniki

    def _rysuj_podswietlenie(self, painter: QPainter):
        obj = self.podswietlony_obiekt
        if obj is None or self.indeks is None:
            return
        if obj.geometria_qt is None:
            self._przygotuj_geometrie_qt(obj)
        geom = obj.geometria_qt
        if not geom:
            return

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.translate(self.offset_x, self.offset_y)
        painter.scale(self.skala, self.skala)

        pen_outer = QPen(QColor(0, 190, 255, 220), 6.0)
        pen_outer.setCosmetic(True)
        pen_inner = QPen(QColor(255, 235, 0), 2.5)
        pen_inner.setCosmetic(True)

        typ = obj.typ_geometrii
        if typ == 'A':
            painter.setBrush(QBrush(QColor(0, 200, 255, 55)))
            painter.setPen(pen_outer)
            if isinstance(geom, QPolygonF):
                painter.drawPolygon(geom)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(pen_inner)
                painter.drawPolygon(geom)
            else:
                painter.drawPath(geom)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.setPen(pen_inner)
                painter.drawPath(geom)
        elif typ == 'L':
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(pen_outer)
            self._rysuj_linie_geom(painter, geom)
            painter.setPen(pen_inner)
            self._rysuj_linie_geom(painter, geom)
        elif typ == 'P':
            r_ter = 9.0 / max(self.skala, 1e-9)
            painter.setBrush(QBrush(QColor(255, 235, 0, 120)))
            painter.setPen(pen_outer)
            for pt in geom:
                painter.drawEllipse(pt, r_ter, r_ter)
            painter.setPen(pen_inner)
            for pt in geom:
                painter.drawEllipse(pt, r_ter * 0.7, r_ter * 0.7)

        painter.restore()

    def _rysuj_podzialke_liniowa(self, painter: QPainter):
        if self.indeks is None or self.skala <= 0:
            return

        dlugosc_m = 130.0 / self.skala
        potega = 10.0 ** math.floor(math.log10(max(dlugosc_m, 1e-3)))
        znormal = dlugosc_m / potega
        ladna_m = (5.0 if znormal >= 5.0 else (2.0 if znormal >= 2.0 else 1.0)) * potega

        szer_px = ladna_m * self.skala
        if szer_px < 35 or szer_px > 260:
            return

        etykieta = f"{ladna_m / 1000.0:.0f} km" if ladna_m >= 1000.0 else f"{ladna_m:.0f} m"
        skala_txt = f"1:{int(round(self.aktualny_mianownik_skali())):,}".replace(",", " ")

        x0 = 16
        y0 = self.height() - 26
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        tlo_rect = QRectF(x0 - 8, y0 - 20, max(szer_px + 18, 120), 34)
        painter.fillRect(tlo_rect, QColor(255, 255, 255, 205))
        painter.setPen(QPen(QColor(180, 180, 175), 1.0))
        painter.drawRect(tlo_rect)

        pol = szer_px * 0.5
        painter.fillRect(QRectF(x0, y0, pol, 6), QColor(30, 30, 30))
        painter.fillRect(QRectF(x0 + pol, y0, pol, 6), QColor(250, 250, 250))
        painter.setPen(QPen(QColor(30, 30, 30), 1.0))
        painter.drawRect(QRectF(x0, y0, szer_px, 6))

        font = QFont("Segoe UI", 8)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(25, 25, 25))
        painter.drawText(int(x0), int(y0 - 5), f"{etykieta}   ({skala_txt})")
        painter.restore()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), KOLOR_TLA_MAPY)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)

        if self.bufor_mapy is not None:
            if self._skala_podgladu != 1.0:
                painter.translate(self._punkt_kotwicy_zoom)
                painter.scale(self._skala_podgladu, self._skala_podgladu)
                painter.translate(-self._punkt_kotwicy_zoom)
                painter.drawPixmap(self._przesuniecie_podgladu, self.bufor_mapy)
            elif self._przesuniecie_podgladu != QPointF(0, 0):
                painter.drawPixmap(self._przesuniecie_podgladu, self.bufor_mapy)
            elif self.bufor_mapy.size() != self.size():
                painter.drawPixmap(self.rect(), self.bufor_mapy)
            else:
                painter.drawPixmap(0, 0, self.bufor_mapy)

        if self._skala_podgladu == 1.0 and self._przesuniecie_podgladu == QPointF(0, 0):
            self._rysuj_podswietlenie(painter)

        self._rysuj_podzialke_liniowa(painter)
        painter.end()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.indeks is not None:
            if self.bufor_mapy is None:
                self.dopasuj_do_calosci()
            elif self.bufor_mapy.size() != self.size():
                self.timer_odswiez.start(100)

    def wheelEvent(self, event):
        if self.indeks is None:
            return

        wsp = 1.25 if event.angleDelta().y() > 0 else (1.0 / 1.25)
        kursor = event.position()

        self.offset_x = kursor.x() - (kursor.x() - self.offset_x) * wsp
        self.offset_y = kursor.y() - (kursor.y() - self.offset_y) * wsp
        self.skala *= wsp

        self._punkt_kotwicy_zoom = kursor
        self._skala_podgladu *= wsp
        self.update()

        if self.skala_callback:
            self.skala_callback(self.aktualny_mianownik_skali())

        self.timer_odswiez.start(220)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._przeciaganie = True
            self._pozycja_startowa_myszy = event.position()
            self._ostatnia_pozycja_myszy = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._przeciaganie:
            self._przeciaganie = False
            self.setCursor(Qt.CursorShape.ArrowCursor)

            delta_cal = event.position() - self._pozycja_startowa_myszy
            dystans_px = math.hypot(delta_cal.x(), delta_cal.y())

            if dystans_px < 4.5:
                self._przesuniecie_podgladu = QPointF(0, 0)
                self._wykonaj_identyfikacje(event.position())
            else:
                dx_int = int(round(self._przesuniecie_podgladu.x()))
                dy_int = int(round(self._przesuniecie_podgladu.y()))
                self._renderuj_przyrostowo_po_przesunieciu(dx_int, dy_int)

            event.accept()

    def _wykonaj_identyfikacje(self, pos: QPointF):
        if self.indeks is None:
            return
        e_ter, n_ter = self.ekran_na_teren(pos.x(), pos.y())
        self.punkt_klikniecia_teren = (e_ter, n_ter)

        z_map = self.silnik_stylow.pobierz_z_order_map()
        klasy_widoczne = self._klasy_do_zapytania(self.aktualny_mianownik_skali())
        wyniki: List[WynikIdentyfikacji] = identyfikuj_obiekty(
            indeks=self.indeks,
            px=e_ter,
            py=n_ter,
            skala=self.skala,
            aktywne_klasy=klasy_widoczne,
            tolerancja_px=self.tolerancja_klik_px,
            uzyj_indeksu=self.uzyj_indeksu,
            z_order_map=z_map,
            tryb_budowy=self.tryb_budowy,
        )

        self.podswietlony_obiekt = wyniki[0].obiekt if wyniki else None
        self.update()

        if self.identyfikacja_callback:
            self.identyfikacja_callback(wyniki, n_ter, e_ter)

    def mouseMoveEvent(self, event):
        pos = event.position()
        if self._przeciaganie:
            delta = pos - self._ostatnia_pozycja_myszy
            self._ostatnia_pozycja_myszy = pos
            self.offset_x += delta.x()
            self.offset_y += delta.y()
            self._przesuniecie_podgladu += delta
            self.update()

        if self.indeks is not None and self.status_callback:
            e_teren, n_teren = self.ekran_na_teren(pos.x(), pos.y())
            self.status_callback(n_teren, e_teren)

    def keyPressEvent(self, event):
        if self.indeks is None:
            return
        key = event.key()
        if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.powieksz()
        elif key == Qt.Key.Key_Minus:
            self.pomniejsz()
        elif key == Qt.Key.Key_0:
            self.dopasuj_do_calosci()
        elif key == Qt.Key.Key_Escape:
            self.ustaw_podswietlony_obiekt(None)
        else:
            super().keyPressEvent(event)
