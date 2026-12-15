from typing import List, Optional, Dict, Any, Tuple, Iterator


class BoundingBox:
    """Prostokąt ograniczający (AABB) w układzie PL-1992 (e = Y wschód, n = X północ)."""

    __slots__ = ('min_e', 'min_n', 'max_e', 'max_n')

    def __init__(self, min_e: float, min_n: float, max_e: float, max_n: float):
        self.min_e = min_e
        self.min_n = min_n
        self.max_e = max_e
        self.max_n = max_n

    def przecina(self, inny: 'BoundingBox') -> bool:
        """Sprawdzenie przecięcia dwóch prostokątów – cztery porównania."""
        if self.max_e < inny.min_e or self.min_e > inny.max_e:
            return False
        if self.max_n < inny.min_n or self.min_n > inny.max_n:
            return False
        return True

    def zawiera_punkt(self, e: float, n: float) -> bool:
        return self.min_e <= e <= self.max_e and self.min_n <= n <= self.max_n

    @property
    def szerokosc(self) -> float:
        return self.max_e - self.min_e

    @property
    def wysokosc(self) -> float:
        return self.max_n - self.min_n

    @property
    def pole(self) -> float:
        return max(0.0, self.max_e - self.min_e) * max(0.0, self.max_n - self.min_n)

    def __repr__(self) -> str:
        return f"BoundingBox({self.min_e:.2f}, {self.min_n:.2f}, {self.max_e:.2f}, {self.max_n:.2f})"


CzescGeometrii = Tuple[List[float], List[float], List[List[float]], List[List[float]]]


class ObiektBDOT:
    """Reprezentacja pojedynczego obiektu BDOT10k (w tym geometrii z otworami i wieloczęściowych)."""

    __slots__ = (
        'id_obiektu', 'klasa', 'kategoria', 'typ_geometrii',
        'e', 'n', 'otwory_e', 'otwory_n', 'czesci',
        'bbox', 'atrybuty', 'w_budowie', 'geometria_qt', 'regula_cache',
    )

    def __init__(
        self,
        id_obiektu: str,
        klasa: str,
        kategoria: str,
        typ_geometrii: str,
        e: Optional[List[float]] = None,
        n: Optional[List[float]] = None,
        otwory_e: Optional[List[List[float]]] = None,
        otwory_n: Optional[List[List[float]]] = None,
        czesci: Optional[List[CzescGeometrii]] = None,
        bbox: Optional[BoundingBox] = None,
        atrybuty: Optional[Dict[str, Any]] = None,
    ):
        self.id_obiektu = id_obiektu
        self.klasa = klasa
        self.kategoria = kategoria
        self.typ_geometrii = typ_geometrii

        self.e: List[float] = e if e is not None else []
        self.n: List[float] = n if n is not None else []
        self.otwory_e: List[List[float]] = otwory_e if otwory_e is not None else []
        self.otwory_n: List[List[float]] = otwory_n if otwory_n is not None else []
        # Wypełniane tylko dla geometrii wieloczęściowych (MultiPolygon / MultiCurve / MultiPoint)
        self.czesci: Optional[List[CzescGeometrii]] = czesci

        self.bbox: Optional[BoundingBox] = bbox
        self.atrybuty: Dict[str, Any] = atrybuty if atrybuty is not None else {}
        kat_ist = self.atrybuty.get('kategoriaIstnienia')
        self.w_budowie: bool = bool(kat_ist and 'budow' in str(kat_ist).lower())

        # Bufory obliczeń dla silnika rysującego
        self.geometria_qt: Any = None
        self.regula_cache: Any = None

    def iteruj_czesci(self) -> Iterator[CzescGeometrii]:
        """Zwraca kolejne części geometrii jako (e, n, otwory_e, otwory_n)."""
        if self.czesci:
            yield from self.czesci
        elif self.e:
            yield (self.e, self.n, self.otwory_e, self.otwory_n)

    def wyznacz_bbox(self):
        """Wyznacza prostokąt ograniczający jednym przebiegiem po wszystkich współrzędnych."""
        min_e = float('inf')
        min_n = float('inf')
        max_e = float('-inf')
        max_n = float('-inf')
        znaleziono = False

        for pe, pn, _, _ in self.iteruj_czesci():
            if not pe:
                continue
            znaleziono = True
            l_min_e = min(pe)
            l_max_e = max(pe)
            l_min_n = min(pn)
            l_max_n = max(pn)
            if l_min_e < min_e:
                min_e = l_min_e
            if l_max_e > max_e:
                max_e = l_max_e
            if l_min_n < min_n:
                min_n = l_min_n
            if l_max_n > max_n:
                max_n = l_max_n

        if znaleziono:
            self.bbox = BoundingBox(min_e=min_e, min_n=min_n, max_e=max_e, max_n=max_n)
