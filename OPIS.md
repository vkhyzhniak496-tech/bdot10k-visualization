# Wizualizacja danych BDOT10k – opis techniczny programu

Program stanowi samodzielną implementację przeglądarki danych **Bazy Danych Obiektów Topograficznych (BDOT10k)** w formacie GML, zrealizowaną w języku **Python 3** z użyciem biblioteki **PyQt6** (wyłącznie do interfejsu graficznego i rysowania 2D / rasteryzacji SVG). Parser GML, struktury danych, indeks przestrzenny, algorytmy identyfikacji geometrycznej oraz silnik stylizacji kartograficznej są w całości własną implementacją – bez wykorzystania bibliotek GIS (GDAL/OGR, QGIS, Shapely, rtree).

Program realizuje wszystkie wymagania **wariantu podstawowego, rozszerzonego oraz zaawansowanego** (wizualizacja zbliżona do mapy topograficznej 1:10 000).

---

## 1. Struktura projektu

Program został podzielony na trzy warstwy o jednokierunkowych zależnościach (`ui → cartography → core`) oraz oddzielony katalog zasobów `assets/`:

| Plik / katalog | Rola |
|---|---|
| `main.py` | Punkt wejścia aplikacji (uruchomienie `QApplication` i `Aplikacja`). |
| `bdot/core/models.py` | Struktury danych `BoundingBox` i `ObiektBDOT` (z obsługą otworów `gml:interior` i geometrii wieloczęściowych) – czysty Python, bez zależności od PyQt6. |
| `bdot/core/gml_parser.py` | Własny strumieniowy parser GML (`xml.etree.ElementTree.iterparse`), obsługa katalogów oraz bezpośredniego wczytywania archiwów `.zip`. |
| `bdot/core/rtree.py` | Własna implementacja statycznego R-drzewa budowanego metodą STR (`RTree`, `WezelRTree`, `IndeksPowiatu`) wraz z trybem porównawczym bez indeksu (przeszukiwanie liniowe). |
| `bdot/core/geometry.py` | Własne algorytmy identyfikacji: Ray Casting (punkt w wielokącie z otworami), odległość punktu od odcinka, obliczanie pola i długości. |
| `bdot/cartography/engine.py` | Silnik reguł JSON, przeliczanie milimetrów mapy na piksele wg skali i DPI, ukrywanie warstw przy małych skalach, obsługa nadpisań użytkownika. |
| `bdot/cartography/patterns.py` | Generator bezszwowych kafelków wypełnień wzorowych (lasy iglaste/liściaste/mieszane, sady, ogródki działkowe, bagna, tereny podmokłe, szuwary, cmentarze, piaski, wyrobiska, szklarnie). |
| `bdot/cartography/line_markers.py` | Rysowanie linii złożonych z powtarzającymi się znakami wzdłuż linii (podkłady kolejowe/tramwajowe, kreski spadkowe skarp i wałów, strzałki linii energetycznych, kropki rurociągów, rzędy drzew, skrzydełka mostów). |
| `bdot/cartography/symbols.py` | Loader i cache wektorowych symboli punktowych SVG (`QSvgRenderer`) z obsługą orientacji. |
| `bdot/cartography/labels.py` | Rysowanie etykiet ulic (z unikaniem kolizji), miejscowości oraz rzędnych punktów wysokościowych. |
| `bdot/ui/main_window.py` | Główne okno aplikacji: pasek narzędzi (katalog/ZIP, nawigacja, skala 1:10 000, przełącznik stylu i indeksu R-Tree, benchmark), pasek stanu. |
| `bdot/ui/map_widget.py` | Widżet mapy `MapaBDOT`: buforowanie bitmapowe, przyrostowe przesuwanie widoku, dwuetapowe rysowanie dróg z obrysem, podświetlanie trafień, podziałka liniowa. |
| `bdot/ui/layer_panel.py` | Dokowany panel warstw z grupowaniem kategorii, filtrem i edycją koloru oraz grubości linii. |
| `bdot/ui/inspect_panel.py` | Dokowany panel identyfikacji obiektu z listą trafień, tolerancją w pikselach i tabelą atrybutów. |
| `assets/bdot10k_rules.json` | Czytelny plik JSON z regułami symbolizacji 71 klas BDOT10k (wzorowany na wtyczce GUGiK `BDOT10k_GML_SHP`, rozmiary w milimetrach mapy 1:10 000). |
| `assets/svg/` | 36 wektorowych symboli punktowych SVG mapy topograficznej 1:10 000. |
| `tests/` | Modułowe testy jednostkowe (`test_parser.py`, `test_rtree.py`, `test_geometry.py`, `test_styles.py`). |

---

## 2. Przyjęta struktura danych i wczytywanie GML

### Modele pamięciowe (`bdot/core/models.py`)
Dla zminimalizowania narzutu pamięciowego przy dużych powiatach (np. Szczecin – ponad 172 tys. obiektów) klasy `BoundingBox` i `ObiektBDOT` używają mechanizmu `__slots__`, co istotnie redukuje zużycie RAM i przyspiesza dostęp do pól.

- **`BoundingBox`** przechowuje cztery wartości `float`: `min_e`, `min_n`, `max_e`, `max_n` (w układzie PL-1992: `e` = współrzędna wschodnia `Y`, `n` = współrzędna północna `X`). Metoda `przecina()` wykonuje dokładnie cztery porównania.
- **`ObiektBDOT`** przechowuje identyfikator (`id_obiektu`), nazwę klasy (`klasa`), kategorię (`kategoria`), typ geometrii (`A`/`L`/`P`), słownik atrybutów merytorycznych (`atrybuty`) oraz geometrię:
  - dla obiektów jednoczęściowych: listy współrzędnych `e`, `n` oraz opcjonalne listy otworów `otwory_e`, `otwory_n` (elementy `gml:interior`),
  - dla obiektów wieloczęściowych (`gml:MultiSurface`, `gml:MultiPolygon`, `gml:MultiCurve`, `gml:MultiPoint`): listę krotek `czesci`, przeglądanych jednolitym iteratorem `iteruj_czesci()`,
  - `bbox`: prostokąt ograniczający wyznaczany w jednym przebiegu zaraz po sparsowaniu współrzędnych,
  - `geometria_qt` oraz `regula_cache`: leniwie wypełniane bufory skompilowanej geometrii Qt i dopasowanej reguły JSON, dzięki czemu kolejne klatki rysowania nie przeliczają ponownie geometrii ani reguł atrybutowych.

### Strumieniowy parser GML i obsługa ZIP (`bdot/core/gml_parser.py`)
Pliki GML klas takich jak `OT_BUBD_A` czy `OT_SKJZ_L` mogą zajmować dziesiątki lub setki megabajtów. Parser wykorzystuje strumieniowe przetwarzanie `xml.etree.ElementTree.iterparse(..., events=('start-ns', 'end'))` i po zamknięciu każdego elementu klasy natychmiast wywołuje `elem.clear()`, zwalniając węzły XML z pamięci bez budowania całego drzewa DOM.

- **Obsługa archiwów ZIP**: funkcja `wczytaj_powiat_i_zbuduj_indeks` akceptuje zarówno rozpakowany katalog powiatu (automatycznie wykrywając podkatalog `BDOT10k`), jak i bezpośrednio plik `.zip` pobrany z Geoportalu – strumienie plików XML/GML są czytane w locie przez `zipfile.ZipFile.open()` bez rozpakowywania na dysk.
- **Układ PL-1992 (EPSG:2180)**: parser analizuje atrybut `srsName` – dla pełnego zapisu URN OGC (`urn:ogc:def:crs:EPSG::2180`) stosuje kolejność geodezyjną `(X północ, Y wschód)`, a dla skróconego zapisu stosowanego w bieżących eksportach GUGiK (`EPSG:2180`) kolejność `(Y wschód, X północ)`. W pasku stanu współrzędne kursora prezentowane są zawsze geodezyjnie jako `X (Północ)` oraz `Y (Wschód)`.

---

## 3. Wybrana metoda indeksowania przestrzennego i uzasadnienie

Jako strukturę indeksu przestrzennego wybrano **statyczne R-drzewo budowane metodą STR (Sort-Tile-Recursive)** o pojemności węzła `M = 32`, tworzone osobno dla każdej klasy obiektów BDOT10k (`IndeksPowiatu`).

### Zasada działania STR R-Tree
Dane powiatu BDOT10k są wczytywane jednorazowo i nie podlegają dynamicznym modyfikacjom w trakcie przeglądania. Pozwala to zastosować algorytm pakowania statycznego STR:
1. Wszystkie `N` obiektów warstwy sortuje się według środka prostokąta ograniczającego wzdłuż osi poziomej (`E`), a następnie dzieli na $S = \lceil \sqrt{\lceil N / M \rceil} \rceil$ pionowych pasów.
2. Wewnątrz każdego pasa obiekty sortuje się wzdłuż osi pionowej (`N`) i grupuje w liście o rozmiarze `M = 32`, wyznaczając wspólny `BoundingBox` każdego liścia.
3. Proces powtarza się rekurencyjnie (od dołu do góry) dla kolejnych poziomów węzłów wewnętrznych aż do uzyskania pojedynczego korzenia.

Wyszukiwanie (`szukaj`) realizowane jest iteracyjnie na stosie: jeśli prostokąt węzła nie przecina prostokąta widoku, całe poddrzewo jest natychmiast odrzucane.

### Uzasadnienie wyboru względem alternatyw
1. **Przewaga nad siatką regularną (Regular Grid):**
   - Rozkład obiektów w powiecie jest skrajnie nierównomierny – gęste centrum miasta (dziesiątki tysięcy budynków i dróg na kilku km²) sąsiaduje z rozległymi lasami, polami i wodami (np. Jezioro Dąbie w Szczecinie). Siatka regularna powoduje przepełnienie komórek miejskich i mnóstwo pustych komórek na obrzeżach.
   - Rozległe obiekty (np. granice `OT_ADJA_A`, długie drogi, duże lasy) trafiają w siatce do wielu komórek naraz, wymuszając kosztowną deduplikację wyników przy każdym zapytaniu. W R-drzewie każdy obiekt występuje dokładnie raz.
2. **Przewaga nad drzewem czwórkowym (Quadtree):**
   - Quadtree dzieli przestrzeń na sztywne ćwiartki, co skutkuje częstym przecinaniem obiektów liniowych i poligonowych przez linie podziału (obiekty muszą być wtedy albo duplikowane, albo zatrzymywane w płytkich węzłach wewnętrznych, co obniża selektywność zapytań).
   - Statyczne R-drzewo STR dopasowuje prostokąty ograniczające bezpośrednio do geometrii obiektów, osiągając minimalne nakładanie się węzłów, maksymalne wypełnienie (prawie 100%) oraz bardzo małą wysokość drzewa (3–4 poziomy nawet dla >50 tys. obiektów w jednej warstwie).
3. **Osobne drzewo dla każdej klasy obiektów:**
   - Włączanie i wyłączanie warstw w drzewie warstw nie wymaga przebudowy indeksu ani filtrowania nieaktywnych obiektów podczas przeszukiwania.
   - Zapytania mogą być wykonywane bezpośrednio w zadanej **kolejności kartograficznej (`z_order`)** bez późniejszego sortowania dziesiątek tysięcy obiektów.

---

## 4. Algorytmy identyfikacji i optymalizacje renderowania

- **Identyfikacja obiektów (`bdot/core/geometry.py`)**:
  - Poligony: algorytm **Ray Casting** (zliczanie przecięć półprostej z krawędziami z półotwartym przedziałem osi `N` eliminującym podwójne zliczanie wierzchołków), uwzględniający otwory (`gml:interior` – punkt w otworze zwraca `False`) oraz obiekty wieloczęściowe.
  - Linie: dokładna odległość punktu od każdego odcinka przez rzut prostopadły ograniczony do przedziału $[0, 1]$, porównywana z konfigurowalną tolerancją w pikselach ($\text{tol}_m = \text{tol}_{px} / \text{skala}$).
  - Punkty: odległość euklidesowa z tolerancją w pikselach.
  - Trafienia sortowane są zgodnie z kolejnością kartograficzną (obiekty wierzchnie przed dolnymi, przy czym przezroczyste poligony obrysowe takie jak granice gmin czy obszarów chronionych nie przysłaniają kliknięć w budynki i drogi).
- **Wizualizacja topograficzna 1:10 000 (`bdot/cartography/`, `assets/`)**:
  - Rozmiary znaków, grubości linii, obrysów i odstępów symboli definiowane są w `assets/bdot10k_rules.json` w **milimetrach mapy 1:10 000** i przeliczane na piksele ekranu na podstawie skali widoku oraz rzeczywistego DPI ekranu ($M = \frac{1000 \cdot \text{DPI}/25.4}{\text{skala}}$, $\text{px} = \text{mm} \cdot 10 \cdot \text{skala}$).
  - Przy dużych skalach warstwy szczegółowe (punkty, poziomice, budynki, sieci uzbrojenia) są automatycznie ukrywane jeszcze przed zapytaniem do R-Tree zgodnie z parametrem `max_scale_denom`.
  - Obiekty o statusie `kategoriaIstnienia = 'w budowie'` posiadają wyróżnioną symbolizację na mapie topograficznej (ukośne kreskowanie budowlane i przerywany obrys dla budynków, przerywane jezdnie/tory, dedykowany symbol SVG dla punktów).
  - Drogi (`OT_SKJZ_L`) rysowane są dwuetapowo (najpierw ciemne obrysy, następnie kolorowe wypełnienia z posortowaniem wg klasy drogi i poziomu mostów/tuneli), co zapewnia czyste połączenia skrzyżowań.
- **Optymalizacje rysowania (`bdot/ui/map_widget.py`)**:
  - Renderowanie odbywa się do bufora bitmapowego (`QImage` / `QPixmap`).
  - Podczas przeciągania myszą obraz jest natychmiast przesuwany na ekranie, a po puszczeniu przycisku uruchamiane jest **renderowanie przyrostowe** – gotowa bitmapa bazowa przesuwana jest o wektor $(\Delta x, \Delta y)$, a z R-drzewa pobierane i dorysowywane są wyłącznie obiekty przecinające 1 lub 2 nowo odsłonięte pasy brzegowe.
  - Obiekty niepunktowe mniejsze niż `1 px` w obu wymiarach są pomijane.

---

## 5. Wyniki pomiarów wydajności (Z indeksem STR R-Tree vs BEZ indeksu)

Pomiary wykonano na trzech rzeczywistych powiatach BDOT10k (pełny styl topograficzny 1:10 000):

1. **Powiat m. Biała Podlaska (`PL.PZGiK.3700.0661`)**: `36 550` obiektów, `62` warstwy, `1 239` węzłów R-Tree (wysokość max `3`), czas wczytania GML + budowy R-Tree: **1,02 s**.
2. **Powiat m. Szczecin (`PL.PZGiK.339.3262`)**: `172 124` obiekty, `66` warstw, `5 631` węzłów R-Tree (wysokość max `4`), czas wczytania GML + budowy R-Tree: **5,64 s**.
3. **Powiat m. st. Warszawa (`1465_GML.zip`, odczyt bezpośrednio z archiwum ZIP 85 MB)**: `535 790` obiektów (w tym `1 392` w budowie), `70` warstw, `17 377` węzłów R-Tree (wysokość max `4`), czas wczytania ZIP + budowy R-Tree: **ok. 20–55 s** w testach empirycznych zależnie od cache'u dyskowego i obciążenia systemu operacyjnego (`21,6 s` w pomiarze przy rozgrzanym cache'u).

| Powiat | Skala widoku | Obiekty w widoku | Zapytanie R-Tree | Zapytanie bez indeksu | Przyspieszenie zapytania | Redukcja testów bbox | Czas całkowity (R-Tree vs bez) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Biała Podlaska (36,5 tys.) | 1:5 000 | 1 847 | 1,91 ms | 6,50 ms | **3,4×** | 6,6× | 42,8 ms vs 50,0 ms |
| Biała Podlaska (36,5 tys.) | 1:10 000 | 6 845 | 4,23 ms | 6,92 ms | **1,6×** | 3,0× | 64,0 ms vs 68,0 ms |
| Szczecin (172,1 tys.) | 1:5 000 | 85 | 1,89 ms | 26,93 ms | **14,2×** | **38,9×** | **34,6 ms vs 59,6 ms (1,72×)** |
| Szczecin (172,1 tys.) | 1:10 000 | 853 | 2,67 ms | 29,64 ms | **11,1×** | **25,8×** | **26,5 ms vs 53,6 ms (2,03×)** |
| Szczecin (172,1 tys.) | 1:25 000 | 27 034 | 16,05 ms | 38,65 ms | **2,4×** | 4,2× | 216,4 ms vs 235,8 ms |
| Warszawa ZIP (535,8 tys.) | 1:5 000 | 2 619 | 4,68 ms | 88,01 ms | **18,8×** | **56,1×** | **86,2 ms vs 170,0 ms (1,97×)** |
| Warszawa ZIP (535,8 tys.) | 1:10 000 | 8 587 | 8,28 ms | 90,89 ms | **11,0×** | **30,0×** | **95,9 ms vs 179,9 ms (1,87×)** |
| Warszawa ZIP (535,8 tys.) | 1:25 000 | 43 158 | 29,30 ms | 102,96 ms | **3,5×** | 8,7× | 329,6 ms vs 429,1 ms (1,30×) |

Dodatkowo przyrostowe przesuwanie widoku o `(140, -90) px` w skali `1:5 000` (Biała Podlaska) skraca czas odświeżenia klatki z `42,8 ms` do **`29,7 ms`**. Na dużych powiatach miejskich (Szczecin, Warszawa) przy skalach szczegółowych `1:5 000 – 1:10 000` indeks STR R-Tree redukuje liczbę testów prostokątów ograniczających **26–56 razy**, przyspieszając etap zapytania **11–19 razy** i skracając całkowity czas renderowania klatki blisko dwukrotnie.

---

## 6. Uruchomienie aplikacji i testów

```powershell
# Uruchomienie przeglądarki (opcjonalnie z podaniem ścieżki do powiatu lub pliku ZIP)
.venv\Scripts\python.exe main.py
.venv\Scripts\python.exe main.py PL.PZGiK.3700.0661

# Uruchomienie testów jednostkowych
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

W pasku narzędzi aplikacji dostępny jest przełącznik **„Indeks R-Tree”** (włącz/wyłącz na żywo) oraz przycisk **„Benchmark R-Tree”**, który bezpośrednio na bieżącym widoku mierzy i porównuje czasy zapytania oraz rysowania z indeksem i bez niego.

---

## 7. Wykorzystanie agenta AI w pracach nad projektem

### Parametry i konfiguracja agenta
- **Agent / środowisko:** Google Antigravity (praca bezpośrednio na lokalnym katalogu projektu z uruchamianiem testów i weryfikacją wyrenderowanych obrazów mapy).
- **Model językowy:** **Gemini 4 Neon (High)** (wysoki poziom wnioskowania / *High effort*).
- **Tryb pracy:** początkowa realizacja wymagań w trybie celowym (`/goal` – wieloetapowe wykonanie z automatycznym testowaniem i oceną wizualną), a następnie iteracyjne korekty pod kontrolą autora projektu.

### Dane wejściowe przekazane agentowi
Agent rozpoczynał pracę na bazie przygotowanego wcześniej kontekstu i materiałów:
- **Instrukcja ćwiczenia w formacie PDF** (`Cwiczenie-wizualizacja-danych-BDOT10k.pdf`) określająca wymagania dla wariantów podstawowego, rozszerzonego i zaawansowanego oraz wymagania formalne.
- **Rzeczywiste paczki danych BDOT10k w formacie GML** z serwisu Geoportal wraz ze schematami aplikacyjnymi (`XSD/BDOT10k_BDOO.xsd`, `XSD/KARTO.xsd`): powiat m. Biała Podlaska (`PL.PZGiK.3700.0661`), powiat m. Szczecin (`PL.PZGiK.339.3262`) oraz – na etapie testów wydajnościowych – spakowane archiwum m.st. Warszawy (`1465_GML.zip`).
- **Wstępna implementacja bazowa projektu** zawierająca działający strumieniowy parser GML, podstawowe struktury danych (`BoundingBox`, `ObiektBDOT`), pierwotne R-drzewo STR, szkielet interfejsu PyQt6 (`main.py`, `map_widget.py`) oraz bazową stylizację kategorii komunikacji (`SK`).
- **Przepisy i standardy kartograficzne (ze źródeł zewnętrznych i wiedzy modelu):** na dysku nie przekazano plików z Dziennika Ustaw — agent sięgał samodzielnie (w oparciu o wiedzę domenową oraz wyszukiwanie w sieci) do wymogów *Rozporządzenia ws. BDOT10k i standardowych opracowań kartograficznych*, specyfikacji układu PL-1992 (`EPSG:2180`) oraz informacji o wtyczce GUGiK `BDOT10k_GML_SHP`, a konkretne wartości atrybutów i kodów `kodKarto10k` weryfikował bezpośrednio na lokalnych plikach GML i schematach XSD.

### Przebieg prac wykonanych z udziałem agenta
1. **Rozbudowa funkcjonalna:** rozszerzenie wstępnego parsera o bezpośredni odczyt plików `.zip`, obsługę otworów (`gml:interior`) i geometrii wieloczęściowych; wdrożenie własnych algorytmów identyfikacji obiektów (Ray Casting, odległość punktu od odcinka), trybu porównawczego dla R-Tree (z indeksem / bez indeksu + benchmark), buforowania przyrostowego przy przesuwaniu oraz silnika stylizacji 1:10 000 opartego na regułach JSON, symbolach SVG, wypełnieniach wzorowych i liniach złożonych.
2. **Refaktoryzacja i rozbicie na moduły:** uporządkowanie kodu w czytelną strukturę warstwową (`bdot/core`, `bdot/cartography`, `bdot/ui`, `assets/`, `tests/`), odseparowanie logiki przestrzennej od PyQt6 oraz usunięcie nieużywanych plików i jednorazowych skryptów pomocniczych.
3. **Drobne modyfikacje kartograficzne i ergonomiczne:** wyróżnienie obiektów w budowie (`kategoriaIstnienia = 'w budowie'`), doprecyzowanie progów skalowych widoczności `OT_ADMS_P` (ukrywanie punktów poniżej `1:2 500` i etykiet od `1:10 000`), dodanie etykiet nazw parków (od `1:5 000`) oraz szkół i innych nazwanych obiektów (od `1:2 000`), a także oczyszczenie nazw ulic z dublujących się i technicznych cech rejestru ULIC (np. `pl. Plac …` → `pl. …`, pomijanie cechy `inne`).
