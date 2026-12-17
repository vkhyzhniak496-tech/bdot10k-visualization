import os
import unittest

from bdot.cartography import (
    PROG_ETYKIET_OBIEKTOW_SKALA,
    PROG_ETYKIET_PARKOW_SKALA,
    SVG_DIR,
    SilnikStylow,
    formatuj_nazwe_ulicy,
    mm_na_px,
    oblicz_mianownik_skali,
    skala_dla_mianownika,
)
from bdot.cartography.labels import _prog_skali_nazwy_obiektu
from bdot.core import ObiektBDOT


class TestStyleIKartografia(unittest.TestCase):
    def test_skala_i_milimetry(self):
        dpi = 96.0
        skala_10k = skala_dla_mianownika(10000.0, dpi)
        self.assertAlmostEqual(oblicz_mianownik_skali(skala_10k, dpi), 10000.0, places=3)
        self.assertAlmostEqual(mm_na_px(1.0, skala_10k, dpi), dpi / 25.4, places=3)

    def test_silnik_stylow_i_symbole_svg(self):
        silnik = SilnikStylow()
        self.assertGreaterEqual(len(silnik.klasy), 60)

        for klasa_def in silnik.klasy.values():
            for reg in klasa_def.rules:
                if reg.svg:
                    self.assertTrue(
                        os.path.isfile(os.path.join(SVG_DIR, reg.svg)),
                        f"Brak pliku SVG: {reg.svg}",
                    )

        droga = ObiektBDOT("D1", "OT_SKJZ_L", "SK", "L", e=[0, 10], n=[0, 0], atrybuty={"klasaDrogi": "autostrada"})
        reg = silnik.dopasuj_regule(droga)
        self.assertIsNotNone(reg)
        self.assertEqual(reg.label, "Autostrada")
        self.assertGreater(reg.casing_width_mm, reg.width_mm)

        las = ObiektBDOT("F1", "OT_PTLZ_A", "PT", "A", e=[0, 10, 10], n=[0, 0, 10], atrybuty={"rodzaj": "las", "kategoria": "iglasty"})
        reg_f = silnik.dopasuj_regule(las)
        self.assertIsNotNone(reg_f)
        self.assertEqual(reg_f.pattern, "forest_coniferous")

        bud_w_budowie = ObiektBDOT(
            "B_CONST", "OT_BUBD_A", "BU", "A",
            e=[0, 10, 10, 0], n=[0, 0, 10, 10],
            atrybuty={"kategoriaIstnienia": "w budowie", "funkcjaOgolnaBudynku": "budynki mieszkalne"},
        )
        self.assertTrue(bud_w_budowie.w_budowie)
        reg_b = silnik.dopasuj_regule(bud_w_budowie)
        self.assertIsNotNone(reg_b)
        self.assertEqual(reg_b.pattern, "construction")

        # OT_ADMS_P ukryte w dużym zbliżeniu (mianownik < 2500), widoczne dla >= 2500
        adms = ObiektBDOT("M1", "OT_ADMS_P", "AD", "P", e=[0], n=[0], atrybuty={"rodzaj": "miasto", "nazwa": "Warszawa"})
        reg_a = silnik.dopasuj_regule(adms)
        self.assertFalse(silnik.czy_widoczny_w_skali(adms, reg_a, 1000.0))
        self.assertFalse(silnik.czy_widoczny_w_skali(adms, reg_a, 2499.0))
        self.assertTrue(silnik.czy_widoczny_w_skali(adms, reg_a, 2500.0))
        self.assertTrue(silnik.czy_widoczny_w_skali(adms, reg_a, 50000.0))
        self.assertNotIn("OT_ADMS_P", silnik.klasy_widoczne_w_skali({"OT_ADMS_P", "OT_BUBD_A"}, 1500.0))
        self.assertIn("OT_ADMS_P", silnik.klasy_widoczne_w_skali({"OT_ADMS_P", "OT_BUBD_A"}, 5000.0))

    def test_formatowanie_nazw_ulic_bez_dublowania_cechy(self):
        self.assertEqual(
            formatuj_nazwe_ulicy({"ulicaCecha": "pl.", "ulicaNazwa1": "Plac Defilad"}),
            "pl. Defilad",
        )
        self.assertEqual(
            formatuj_nazwe_ulicy({"ulicaCecha": "pl.", "ulicaNazwa2": "Plac", "ulicaNazwa1": "Defilad"}),
            "pl. Defilad",
        )
        self.assertEqual(
            formatuj_nazwe_ulicy({"nazwaDrogi": "pl. Plac Konstytucji"}),
            "pl. Konstytucji",
        )
        self.assertEqual(
            formatuj_nazwe_ulicy({"ulicaCecha": "al.", "ulicaNazwa1": "Aleje Jerozolimskie"}),
            "al. Jerozolimskie",
        )
        self.assertEqual(
            formatuj_nazwe_ulicy({"ulicaCecha": "ul.", "ulicaNazwa1": "Ulica Polna"}),
            "ul. Polna",
        )
        self.assertEqual(
            formatuj_nazwe_ulicy({"ulicaCecha": "ul.", "ulicaNazwa1": "Zamkowa"}),
            "ul. Zamkowa",
        )
        self.assertEqual(
            formatuj_nazwe_ulicy({"ulicaCecha": "inne", "ulicaNazwa1": "Pasaż Wiecha"}),
            "Pasaż Wiecha",
        )
        self.assertEqual(
            formatuj_nazwe_ulicy({"nazwaDrogi": "inne Pasaż Wiecha"}),
            "Pasaż Wiecha",
        )
        self.assertEqual(
            formatuj_nazwe_ulicy({"ulicaCecha": "rynek", "ulicaNazwa1": "Rynek Nowego Miasta"}),
            "Rynek Nowego Miasta",
        )
        self.assertEqual(
            formatuj_nazwe_ulicy({"ulicaCecha": "park", "ulicaNazwa1": "Park Karola Beyera"}),
            "Park Karola Beyera",
        )

    def test_progi_skalowe_nazw_parkow_i_szkol(self):
        park = ObiektBDOT(
            "P1", "OT_KUSK_A", "KU", "A", e=[0, 10, 10], n=[0, 0, 10],
            atrybuty={"rodzaj": "park lub skwer", "nazwa": "Park Radziwiłłowski"},
        )
        szkola = ObiektBDOT(
            "S1", "OT_KUOS_A", "KU", "A", e=[0, 10, 10], n=[0, 0, 10],
            atrybuty={"rodzaj": "szkoła lub zespół szkół", "nazwa": "Szkoła Podstawowa nr 3"},
        )
        self.assertGreaterEqual(_prog_skali_nazwy_obiektu(park), 5000.0)
        self.assertEqual(_prog_skali_nazwy_obiektu(park), PROG_ETYKIET_PARKOW_SKALA)
        self.assertGreaterEqual(_prog_skali_nazwy_obiektu(szkola), 2000.0)
        self.assertLess(_prog_skali_nazwy_obiektu(szkola), 5000.0)
        self.assertEqual(_prog_skali_nazwy_obiektu(szkola), PROG_ETYKIET_OBIEKTOW_SKALA)
