import unittest

from bdot.core import (
    IndeksPowiatu,
    ObiektBDOT,
    dlugosc_obiektu_m,
    identyfikuj_obiekty,
    odleglosc_punktu_od_linii,
    odleglosc_punktu_od_odcinka,
    punkt_w_wielokacie,
)


class TestGeometria(unittest.TestCase):
    def test_ray_casting_wklesly(self):
        e = [0, 10, 10, 4, 4, 0, 0]
        n = [0, 0, 4, 4, 10, 10, 0]
        self.assertTrue(punkt_w_wielokacie(2, 2, e, n))
        self.assertTrue(punkt_w_wielokacie(2, 8, e, n))
        self.assertTrue(punkt_w_wielokacie(8, 2, e, n))
        self.assertFalse(punkt_w_wielokacie(8, 8, e, n))
        self.assertFalse(punkt_w_wielokacie(-1, 5, e, n))

    def test_odleglosc_od_odcinka(self):
        self.assertAlmostEqual(odleglosc_punktu_od_odcinka(5, 3, 0, 0, 10, 0), 3.0)
        self.assertAlmostEqual(odleglosc_punktu_od_odcinka(-3, 4, 0, 0, 10, 0), 5.0)
        self.assertAlmostEqual(odleglosc_punktu_od_odcinka(13, 4, 0, 0, 10, 0), 5.0)
        self.assertAlmostEqual(odleglosc_punktu_od_odcinka(3, 4, 0, 0, 0, 0), 5.0)

    def test_dlugosc_i_odleglosc_linii(self):
        linia = ObiektBDOT("L1", "OT_SKJZ_L", "SK", "L", e=[0, 10, 10], n=[0, 0, 10])
        linia.wyznacz_bbox()
        self.assertAlmostEqual(dlugosc_obiektu_m(linia), 20.0)
        self.assertAlmostEqual(odleglosc_punktu_od_linii(8, 5, linia), 2.0)

    def test_filtrowanie_obiektow_w_budowie_przy_identyfikacji(self):
        indeks = IndeksPowiatu()
        b_ekspl = ObiektBDOT(
            "B1", "OT_BUBD_A", "BU", "A", e=[0, 20, 20, 0], n=[0, 0, 20, 20],
            atrybuty={"kategoriaIstnienia": "eksploatowany"},
        )
        b_ekspl.wyznacz_bbox()
        b_bud = ObiektBDOT(
            "B2", "OT_BUBD_A", "BU", "A", e=[0, 20, 20, 0], n=[0, 0, 20, 20],
            atrybuty={"kategoriaIstnienia": "w budowie"},
        )
        b_bud.wyznacz_bbox()
        indeks.dodaj_warstwe("BU", "OT_BUBD_A", [b_ekspl, b_bud])

        h_all = identyfikuj_obiekty(indeks, 10, 10, 1.0, tryb_budowy="wszystkie")
        h_hide = identyfikuj_obiekty(indeks, 10, 10, 1.0, tryb_budowy="ukryj")
        h_only = identyfikuj_obiekty(indeks, 10, 10, 1.0, tryb_budowy="tylko")

        self.assertEqual(len(h_all), 2)
        self.assertEqual([h.obiekt.id_obiektu for h in h_hide], ["B1"])
        self.assertEqual([h.obiekt.id_obiektu for h in h_only], ["B2"])
