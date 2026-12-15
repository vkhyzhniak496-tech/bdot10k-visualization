import os
import zipfile
import xml.etree.ElementTree as ET
from typing import Any, Callable, Dict, IO, List, Optional, Tuple, Union

from bdot.core.models import BoundingBox, CzescGeometrii, ObiektBDOT
from bdot.core.rtree import (
    DOMYSLNY_Z_ORDER_KLAS,
    IndeksPowiatu,
    KATEGORIE_OPISY,
    KOLEJNOSC_KATEGORII,
    RTree,
    WezelRTree,
)

# Tagi techniczne pomijane przy zbieraniu atrybutów merytorycznych obiektu
_TAGI_GEOMETRII = frozenset({
    'geometria', 'posList', 'pos', 'LinearRing', 'Polygon', 'PolygonPatch',
    'Surface', 'MultiSurface', 'MultiPolygon', 'surfaceMember', 'polygonMember',
    'patches', 'exterior', 'interior', 'LineString', 'LineStringSegment',
    'Curve', 'MultiCurve', 'MultiLineString', 'curveMember', 'segments',
    'Point', 'MultiPoint', 'pointMember', 'Ring', 'CompositeCurve',
    'przestrzenNazw', 'lokalnyId',
})


def _odczytaj_pary_wspolrzednych(
    tekst: Optional[str],
    pierwsza_to_polnoc: bool,
) -> Tuple[List[float], List[float]]:
    """Parsuje ciąg liczb z gml:pos / gml:posList na listy (easting_Y, northing_X)."""
    if not tekst:
        return [], []
    coords = [float(v) for v in tekst.split()]
    if len(coords) < 2:
        return [], []
    if pierwsza_to_polnoc:
        return coords[1::2], coords[0::2]
    return coords[0::2], coords[1::2]


def _czy_os_geodezyjna_nx(elem_geom: ET.Element, domyslnie: bool = False) -> bool:
    """Sprawdza atrybut srsName: URN/OGC EPSG::2180 ma kolejność (X północ, Y wschód), skrócone EPSG:2180 (Y, X)."""
    srs = elem_geom.attrib.get('srsName', '')
    if not srs:
        for ch in elem_geom:
            srs = ch.attrib.get('srsName', '')
            if srs:
                break
    if not srs:
        return domyslnie
    srs_low = srs.lower()
    if 'urn:ogc:def:crs:epsg' in srs_low or 'opengis.net/def/crs/epsg' in srs_low:
        return True
    if srs_low == 'epsg:2180':
        return False
    return domyslnie


def _wyodrebnij_ring(ring_elem: ET.Element, gml_ns: str, pierwsza_to_polnoc: bool) -> Tuple[List[float], List[float]]:
    pos_list = ring_elem.find(f".//{{{gml_ns}}}posList")
    if pos_list is not None and pos_list.text:
        return _odczytaj_pary_wspolrzednych(pos_list.text, pierwsza_to_polnoc)

    e_all: List[float] = []
    n_all: List[float] = []
    for pos in ring_elem.findall(f".//{{{gml_ns}}}pos"):
        pe, pn = _odczytaj_pary_wspolrzednych(pos.text, pierwsza_to_polnoc)
        e_all.extend(pe)
        n_all.extend(pn)
    return e_all, n_all


def _wyodrebnij_poligon(poly_elem: ET.Element, gml_ns: str, pierwsza_to_polnoc: bool) -> Optional[CzescGeometrii]:
    ext_elem = poly_elem.find(f"{{{gml_ns}}}exterior")
    if ext_elem is None:
        ext_elem = poly_elem.find(f".//{{{gml_ns}}}exterior")
    if ext_elem is None:
        return None
    ext_e, ext_n = _wyodrebnij_ring(ext_elem, gml_ns, pierwsza_to_polnoc)
    if not ext_e:
        return None

    otwory_e: List[List[float]] = []
    otwory_n: List[List[float]] = []
    for int_elem in poly_elem.findall(f"{{{gml_ns}}}interior"):
        ie, in_ = _wyodrebnij_ring(int_elem, gml_ns, pierwsza_to_polnoc)
        if ie:
            otwory_e.append(ie)
            otwory_n.append(in_)
    return (ext_e, ext_n, otwory_e, otwory_n)


def _wyodrebnij_linie(line_elem: ET.Element, gml_ns: str, pierwsza_to_polnoc: bool) -> Optional[CzescGeometrii]:
    e_all: List[float] = []
    n_all: List[float] = []

    # Najpierw posListy z segmentów (gml:Curve/gml:segments/gml:LineStringSegment lub gml:LineString)
    pos_lists = line_elem.findall(f".//{{{gml_ns}}}posList")
    if pos_lists:
        for pl in pos_lists:
            pe, pn = _odczytaj_pary_wspolrzednych(pl.text, pierwsza_to_polnoc)
            if not pe:
                continue
            # Unikaj duplikacji wierzchołka łączącego kolejne segmenty Curve
            if e_all and pe[0] == e_all[-1] and pn[0] == n_all[-1]:
                e_all.extend(pe[1:])
                n_all.extend(pn[1:])
            else:
                e_all.extend(pe)
                n_all.extend(pn)
    else:
        for pos in line_elem.findall(f".//{{{gml_ns}}}pos"):
            pe, pn = _odczytaj_pary_wspolrzednych(pos.text, pierwsza_to_polnoc)
            e_all.extend(pe)
            n_all.extend(pn)

    if len(e_all) >= 2:
        return (e_all, n_all, [], [])
    return None


def _wyodrebnij_geometrie(
    elem: ET.Element,
    gml_ns: str,
    typ_geom: str,
    wymus_nx: Optional[bool] = None,
) -> List[CzescGeometrii]:
    """Wyodrębnia pojedynczą lub wieloczęściową geometrię z elementu obiektu BDOT10k."""
    geom_kontener = None
    for ch in elem:
        if ch.tag.endswith('}geometria') or ch.tag == 'geometria':
            geom_kontener = ch
            break
    root_geom = geom_kontener if geom_kontener is not None else elem

    pierwsza_to_polnoc = wymus_nx if wymus_nx is not None else _czy_os_geodezyjna_nx(root_geom, False)
    czesci: List[CzescGeometrii] = []

    if typ_geom == 'A':
        poligony = root_geom.findall(f".//{{{gml_ns}}}Polygon")
        if not poligony:
            poligony = root_geom.findall(f".//{{{gml_ns}}}PolygonPatch")
        for poly in poligony:
            czesc = _wyodrebnij_poligon(poly, gml_ns, pierwsza_to_polnoc)
            if czesc is not None:
                czesci.append(czesc)
        # Fallback gdy poligon ma bezpośrednio posList bez tagu Polygon
        if not czesci:
            ext_node = root_geom.find(f".//{{{gml_ns}}}posList")
            if ext_node is not None:
                pe, pn = _odczytaj_pary_wspolrzednych(ext_node.text, pierwsza_to_polnoc)
                if pe:
                    czesci.append((pe, pn, [], []))

    elif typ_geom == 'L':
        # Obsługa MultiCurve / MultiLineString oraz pojedynczych Curve / LineString
        krzywe = root_geom.findall(f".//{{{gml_ns}}}Curve")
        if not krzywe:
            krzywe = root_geom.findall(f".//{{{gml_ns}}}LineString")
        if krzywe:
            for krz in krzywe:
                czesc = _wyodrebnij_linie(krz, gml_ns, pierwsza_to_polnoc)
                if czesc is not None:
                    czesci.append(czesc)
        else:
            czesc = _wyodrebnij_linie(root_geom, gml_ns, pierwsza_to_polnoc)
            if czesc is not None:
                czesci.append(czesc)

    elif typ_geom == 'P':
        punkty = root_geom.findall(f".//{{{gml_ns}}}Point")
        e_pts: List[float] = []
        n_pts: List[float] = []
        if punkty:
            for pt in punkty:
                pos = pt.find(f"{{{gml_ns}}}pos")
                if pos is None:
                    pos = pt.find(f".//{{{gml_ns}}}posList")
                if pos is not None:
                    pe, pn = _odczytaj_pary_wspolrzednych(pos.text, pierwsza_to_polnoc)
                    e_pts.extend(pe)
                    n_pts.extend(pn)
        else:
            for pos in root_geom.findall(f".//{{{gml_ns}}}pos"):
                pe, pn = _odczytaj_pary_wspolrzednych(pos.text, pierwsza_to_polnoc)
                e_pts.extend(pe)
                n_pts.extend(pn)
        if e_pts:
            czesci.append((e_pts, n_pts, [], []))

    return czesci


def _zbierz_atrybuty(elem: ET.Element) -> Dict[str, str]:
    atrybuty: Dict[str, str] = {}
    for ch in elem:
        tag = ch.tag.split('}')[-1]
        if tag in _TAGI_GEOMETRII:
            continue
        if len(ch) == 0:
            if ch.text and ch.text.strip():
                wartosc = ch.text.strip()
                if tag not in atrybuty:
                    atrybuty[tag] = wartosc
                elif wartosc not in atrybuty[tag]:
                    atrybuty[tag] = f"{atrybuty[tag]}; {wartosc}"
        else:
            # Atrybuty złożone (zagnieżdżone elementy bez geometrii)
            for potomek in ch.iter():
                if potomek is ch:
                    continue
                ptag = potomek.tag.split('}')[-1]
                if ptag in _TAGI_GEOMETRII:
                    continue
                if potomek.text and potomek.text.strip():
                    wartosc = potomek.text.strip()
                    if ptag not in atrybuty:
                        atrybuty[ptag] = wartosc
                    elif wartosc not in atrybuty[ptag]:
                        atrybuty[ptag] = f"{atrybuty[ptag]}; {wartosc}"
    return atrybuty


def parsuj_wspolrzedne(
    zrodlo: Union[str, IO[bytes]],
    nazwa_klasy: str,
    wymus_nx: Optional[bool] = None,
) -> List[ObiektBDOT]:
    """Strumieniowo parsuje plik GML/XML (ścieżka lub strumień np. z archiwum ZIP)."""
    obiekty: List[ObiektBDOT] = []
    kontekst = ET.iterparse(zrodlo, events=('start-ns', 'end'))
    namespaces: Dict[str, str] = {}
    pelny_tag_klasy: Optional[str] = None
    gml_ns: Optional[str] = None
    ot_ns: Optional[str] = None

    czlony = nazwa_klasy.split('_')
    kategoria = czlony[1][:2] if len(czlony) >= 3 else "OI"
    typ_geom = czlony[-1] if len(czlony) >= 3 else "A"

    for event, elem in kontekst:
        if event == 'start-ns':
            prefix, uri = elem
            namespaces[prefix] = uri
            if prefix == 'ot' or 'bdot10k' in uri.lower():
                ot_ns = uri
                pelny_tag_klasy = f"{{{ot_ns}}}{nazwa_klasy}"
            elif prefix == 'gml' or 'opengis.net/gml' in uri.lower():
                gml_ns = uri

        elif event == 'end':
            if pelny_tag_klasy is None and elem.tag.endswith('}' + nazwa_klasy):
                pelny_tag_klasy = elem.tag
                ot_ns = elem.tag.split('}')[0][1:]

            if pelny_tag_klasy and elem.tag == pelny_tag_klasy:
                if gml_ns is None:
                    gml_ns = namespaces.get('gml', 'http://www.opengis.net/gml/3.2')

                obj_id = ""
                if ot_ns:
                    id_node = elem.find(f"{{{ot_ns}}}lokalnyId")
                    if id_node is not None and id_node.text:
                        obj_id = id_node.text.strip()
                if not obj_id:
                    obj_id = elem.attrib.get(f"{{{gml_ns}}}id", "")

                atrybuty = _zbierz_atrybuty(elem)
                czesci = _wyodrebnij_geometrie(elem, gml_ns, typ_geom, wymus_nx=wymus_nx)

                if czesci:
                    e0, n0, oe0, on0 = czesci[0]
                    obj = ObiektBDOT(
                        id_obiektu=obj_id,
                        klasa=nazwa_klasy,
                        kategoria=kategoria,
                        typ_geometrii=typ_geom,
                        e=e0,
                        n=n0,
                        otwory_e=oe0,
                        otwory_n=on0,
                        czesci=czesci if len(czesci) > 1 else None,
                        atrybuty=atrybuty,
                    )
                    obj.wyznacz_bbox()
                    if obj.bbox is not None:
                        obiekty.append(obj)

                elem.clear()

    return obiekty


def _wyciagnij_nazwe_klasy(nazwa_pliku: str) -> str:
    baza = os.path.basename(nazwa_pliku)
    nazwa_bez_ext = os.path.splitext(baza)[0]
    return nazwa_bez_ext.split('__')[-1] if '__' in nazwa_bez_ext else nazwa_bez_ext


def _czy_plik_bdot(nazwa_pliku: str) -> bool:
    low = nazwa_pliku.lower().replace('\\', '/')
    if '__macosx' in low or '/xsd/' in low or low.startswith('xsd/'):
        return False
    baza = os.path.basename(low)
    if not baza.endswith(('.xml', '.gml')):
        return False
    return 'ot_' in baza or baza.endswith('.gml')


def _zbierz_zasieg_powiatu(
    obiekty_adja: Optional[List[ObiektBDOT]],
    indeks: IndeksPowiatu,
) -> BoundingBox:
    if obiekty_adja:
        # Preferuj jednostkę poziomu powiatu/gminy (bez ewentualnego poligonu całego kraju)
        powiatowe = [
            o for o in obiekty_adja
            if o.bbox and (o.atrybuty.get('rodzaj') or '').lower() in ('powiat', 'gmina')
        ]
        kandydaci = powiatowe if powiatowe else [o for o in obiekty_adja if o.bbox]
        if kandydaci:
            return BoundingBox(
                min_e=min(o.bbox.min_e for o in kandydaci),
                min_n=min(o.bbox.min_n for o in kandydaci),
                max_e=max(o.bbox.max_e for o in kandydaci),
                max_n=max(o.bbox.max_n for o in kandydaci),
            )

    min_e, min_n = float('inf'), float('inf')
    max_e, max_n = float('-inf'), float('-inf')
    for obiekty in indeks.obiekty_klasy.values():
        for o in obiekty:
            b = o.bbox
            if b:
                if b.min_e < min_e:
                    min_e = b.min_e
                if b.min_n < min_n:
                    min_n = b.min_n
                if b.max_e > max_e:
                    max_e = b.max_e
                if b.max_n > max_n:
                    max_n = b.max_n

    if min_e != float('inf'):
        return BoundingBox(min_e, min_n, max_e, max_n)
    return BoundingBox(0.0, 0.0, 0.0, 0.0)


def wczytaj_powiat_i_zbuduj_indeks(
    sciezka_zrodla: str,
    progress_callback: Optional[Callable[[int, int, str], None]] = None,
) -> Tuple[IndeksPowiatu, BoundingBox]:
    """Wczytuje paczkę powiatu BDOT10k (rozpakowany folder LUB plik ZIP bezpośrednio) i buduje STR R-drzewa."""
    indeks = IndeksPowiatu()
    obiekty_adja: Optional[List[ObiektBDOT]] = None

    if os.path.isfile(sciezka_zrodla) and sciezka_zrodla.lower().endswith('.zip'):
        with zipfile.ZipFile(sciezka_zrodla, 'r') as zf:
            wpisy = sorted(
                w for w in zf.namelist()
                if not w.endswith('/') and _czy_plik_bdot(w)
            )
            razem = len(wpisy)
            for idx, wpis in enumerate(wpisy, start=1):
                nazwa_klasy = _wyciagnij_nazwe_klasy(wpis)
                if progress_callback:
                    progress_callback(idx, razem, nazwa_klasy)
                czlony = nazwa_klasy.split('_')
                kategoria = czlony[1][:2] if len(czlony) >= 3 else "OI"
                with zf.open(wpis, 'r') as strumien:
                    obiekty = parsuj_wspolrzedne(strumien, nazwa_klasy)
                if obiekty:
                    indeks.dodaj_warstwe(kategoria, nazwa_klasy, obiekty)
                    if nazwa_klasy == 'OT_ADJA_A':
                        obiekty_adja = obiekty
    else:
        folder = sciezka_zrodla
        podfolder_bdot = os.path.join(folder, "BDOT10k")
        if os.path.isdir(podfolder_bdot):
            folder = podfolder_bdot

        pliki = sorted(
            f for f in os.listdir(folder)
            if os.path.isfile(os.path.join(folder, f)) and _czy_plik_bdot(f)
        )
        razem = len(pliki)
        for idx, plik in enumerate(pliki, start=1):
            nazwa_klasy = _wyciagnij_nazwe_klasy(plik)
            if progress_callback:
                progress_callback(idx, razem, nazwa_klasy)
            czlony = nazwa_klasy.split('_')
            kategoria = czlony[1][:2] if len(czlony) >= 3 else "OI"
            sciezka_pliku = os.path.join(folder, plik)
            obiekty = parsuj_wspolrzedne(sciezka_pliku, nazwa_klasy)
            if obiekty:
                indeks.dodaj_warstwe(kategoria, nazwa_klasy, obiekty)
                if nazwa_klasy == 'OT_ADJA_A':
                    obiekty_adja = obiekty

    bbox_powiatu = _zbierz_zasieg_powiatu(obiekty_adja, indeks)
    return indeks, bbox_powiatu

