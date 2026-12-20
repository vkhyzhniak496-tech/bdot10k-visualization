import unittest

from bdot.core import BoundingBox, IndeksPowiatu, ObiektBDOT


class TestRTree(unittest.TestCase):
    def test_rtree_zgodne_z_liniowym(self):
        indeks = IndeksPowiatu(maksymalna_pojemnosc=4)
        obiekty = []
        for i in range(100):
            x = (i % 10) * 100.0
            y = (i // 10) * 100.0
            o = ObiektBDOT(
                f"B{i}", "OT_BUBD_A", "BU", "A",
                e=[x, x + 20, x + 20, x],
                n=[y, y, y + 20, y + 20],
            )
            o.wyznacz_bbox()
            obiekty.append(o)
        indeks.dodaj_warstwe("BU", "OT_BUBD_A", obiekty)

        q = BoundingBox(150.0, 250.0, 550.0, 650.0)
        r_tree, _, t_tree = indeks.pobierz_do_rysowania_ze_statystykami(q, uzyj_indeksu=True)
        r_lin, _, t_lin = indeks.pobierz_do_rysowania_ze_statystykami(q, uzyj_indeksu=False)
        self.assertEqual({o.id_obiektu for o in r_tree}, {o.id_obiektu for o in r_lin})
        self.assertLess(t_tree, t_lin)

    def test_pobierz_dla_obszarow_bez_duplikatow(self):
        indeks = IndeksPowiatu(maksymalna_pojemnosc=4)
        o = ObiektBDOT("BIG", "OT_PTLZ_A", "PT", "A", e=[0, 100, 100, 0], n=[0, 0, 100, 100])
        o.wyznacz_bbox()
        indeks.dodaj_warstwe("PT", "OT_PTLZ_A", [o])

        pasy = [BoundingBox(0, 0, 50, 100), BoundingBox(40, 0, 100, 100)]
        wynik, _, _ = indeks.pobierz_dla_obszarow(pasy, uzyj_indeksu=True)
        self.assertEqual(len(wynik), 1)

    def test_rtree_pelne_zawieranie_obszaru(self):
        indeks = IndeksPowiatu(maksymalna_pojemnosc=4)
        obiekty = []
        for i in range(64):
            x = (i % 8) * 10.0
            y = (i // 8) * 10.0
            o = ObiektBDOT(f"P{i}", "OT_BUBD_A", "BU", "A", e=[x, x + 5, x + 5], n=[y, y, y + 5])
            o.wyznacz_bbox()
            obiekty.append(o)
        indeks.dodaj_warstwe("BU", "OT_BUBD_A", obiekty)

        # Całe drzewo mieści się w obszarze zapytania -> tylko 1 test bbox na korzeniu!
        q = BoundingBox(-100.0, -100.0, 500.0, 500.0)
        r_tree, _, t_tree = indeks.pobierz_do_rysowania_ze_statystykami(q, uzyj_indeksu=True)
        r_lin, _, t_lin = indeks.pobierz_do_rysowania_ze_statystykami(q, uzyj_indeksu=False)
        self.assertEqual({o.id_obiektu for o in r_tree}, {o.id_obiektu for o in r_lin})
        self.assertEqual(t_tree, 1)
        self.assertEqual(t_lin, 64)
