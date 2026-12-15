import io
import os
import tempfile
import unittest
import zipfile

from bdot.core import (
    parsuj_wspolrzedne,
    pole_obiektu_m2,
    punkt_w_poligonie,
    wczytaj_powiat_i_zbuduj_indeks,
)


class TestParserGML(unittest.TestCase):
    def test_poligon_z_otworem_i_wieloczesciowy(self):
        gml = b"""<?xml version="1.0" encoding="UTF-8"?>
        <gml:FeatureCollection xmlns:gml="http://www.opengis.net/gml/3.2" xmlns:ot="urn:gugik:bdot10k">
          <gml:featureMember>
            <ot:OT_PTWP_A>
              <ot:lokalnyId>POLY-MULTI-1</ot:lokalnyId>
              <ot:rodzaj>woda stoj\xc4\x85ca</ot:rodzaj>
              <ot:geometria>
                <gml:MultiSurface srsName="EPSG:2180">
                  <gml:surfaceMember>
                    <gml:Polygon>
                      <gml:exterior><gml:LinearRing><gml:posList>0 0 100 0 100 100 0 100 0 0</gml:posList></gml:LinearRing></gml:exterior>
                      <gml:interior><gml:LinearRing><gml:posList>30 30 70 30 70 70 30 70 30 30</gml:posList></gml:LinearRing></gml:interior>
                    </gml:Polygon>
                  </gml:surfaceMember>
                  <gml:surfaceMember>
                    <gml:Polygon>
                      <gml:exterior><gml:LinearRing><gml:posList>200 0 220 0 220 20 200 20 200 0</gml:posList></gml:LinearRing></gml:exterior>
                    </gml:Polygon>
                  </gml:surfaceMember>
                </gml:MultiSurface>
              </ot:geometria>
            </ot:OT_PTWP_A>
          </gml:featureMember>
        </gml:FeatureCollection>"""
        obiekty = parsuj_wspolrzedne(io.BytesIO(gml), "OT_PTWP_A")
        self.assertEqual(len(obiekty), 1)
        obj = obiekty[0]
        self.assertEqual(obj.id_obiektu, "POLY-MULTI-1")
        self.assertIsNotNone(obj.czesci)
        self.assertEqual(len(obj.czesci), 2)
        self.assertEqual(len(obj.otwory_e), 1)
        self.assertAlmostEqual(obj.bbox.min_e, 0.0)
        self.assertAlmostEqual(obj.bbox.max_e, 220.0)
        self.assertTrue(punkt_w_poligonie(10.0, 10.0, obj))
        self.assertFalse(punkt_w_poligonie(50.0, 50.0, obj))
        self.assertTrue(punkt_w_poligonie(210.0, 10.0, obj))
        self.assertAlmostEqual(pole_obiektu_m2(obj), 8800.0, places=2)

    def test_kolejnosc_osi_urn_epsg_2180(self):
        gml = b"""<?xml version="1.0" encoding="UTF-8"?>
        <gml:FeatureCollection xmlns:gml="http://www.opengis.net/gml/3.2" xmlns:ot="urn:gugik:bdot10k">
          <gml:featureMember>
            <ot:OT_OIPR_P>
              <ot:lokalnyId>PT-URN</ot:lokalnyId>
              <ot:geometria>
                <gml:Point srsName="urn:ogc:def:crs:EPSG::2180">
                  <gml:pos>629275.18 204874.04</gml:pos>
                </gml:Point>
              </ot:geometria>
            </ot:OT_OIPR_P>
          </gml:featureMember>
        </gml:FeatureCollection>"""
        obiekty = parsuj_wspolrzedne(io.BytesIO(gml), "OT_OIPR_P")
        self.assertEqual(len(obiekty), 1)
        self.assertAlmostEqual(obiekty[0].e[0], 204874.04)
        self.assertAlmostEqual(obiekty[0].n[0], 629275.18)

    def test_wczytywanie_zip_bezposrednio(self):
        folder_0661 = os.path.join("PL.PZGiK.3700.0661", "BDOT10k")
        if not os.path.isdir(folder_0661):
            self.skipTest("Brak danych testowych 0661")
        with tempfile.TemporaryDirectory() as tmp:
            zip_path = os.path.join(tmp, "test_bdot.zip")
            wybrane = [
                "PL.PZGiK.3700.0661__OT_ADJA_A.xml",
                "PL.PZGiK.3700.0661__OT_PTWP_A.xml",
                "PL.PZGiK.3700.0661__OT_SKRW_P.xml",
            ]
            with zipfile.ZipFile(zip_path, "w") as zf:
                for fn in wybrane:
                    zf.write(os.path.join(folder_0661, fn), arcname=f"PL.PZGiK.3700.0661/BDOT10k/{fn}")
            indeks, bbox = wczytaj_powiat_i_zbuduj_indeks(zip_path)
            self.assertEqual(indeks.laczna_liczba_obiektow, 4 + 123 + 22)
            self.assertGreater(bbox.szerokosc, 1000.0)
