# BDOT10k Topographic Map Viewer (1:10 000)

A standalone **Python 3 / PyQt6** desktop viewer for Poland's national **BDOT10k** (*Baza Danych Obiektów Topograficznych*) GML/XML datasets, built from scratch with **zero external GIS libraries** (no GDAL/OGR, QGIS, Shapely, or third-party spatial indices).

> Full Polish technical report: [OPIS.md](OPIS.md).

---

## Processing Large National GML/XML Datasets

County-level BDOT10k packages from [geoportal.gov.pl](https://www.geoportal.gov.pl) span 70+ feature classes and hundreds of megabytes of XML (over **535,000 objects** for Warsaw). To handle datasets of this scale smoothly in pure Python:

- **Streaming XML Parsing (`iterparse`):** Reads unpacked directories or `.zip` archives directly on the fly (`zipfile` + `ElementTree.iterparse`), clearing XML nodes after each feature to avoid DOM memory overhead. Supports polygon holes (`gml:interior`), multi-part geometries, and PL-1992 (`EPSG:2180`) axis conventions, using `__slots__`-backed models.
- **Static STR R-Tree Spatial Index:** Builds a Sort-Tile-Recursive R-Tree (`M = 32`) per feature class with full-containment subtree fast paths and scale-based layer pre-filtering. Includes a live R-Tree toggle and built-in benchmark comparing indexed queries against linear scans.

| County Dataset (Geoportal) | Objects | Load + Index Build | Scale | R-Tree vs. Linear Query | BBox Test Reduction |
|---|---:|---:|---:|---:|---:|
| Biała Podlaska (`0661`) | 36,550 | 1.0 s | 1:5 000 | 1.9 ms vs. 6.5 ms (**3.4×**) | 6.6× |
| Szczecin (`3262`) | 172,124 | 5.6 s | 1:5 000 | 1.9 ms vs. 26.9 ms (**14.2×**) | **38.9×** |
| Warsaw ZIP (`1465_GML.zip`, 85 MB) | 535,790 | ~20–55 s* | 1:5 000 | 4.7 ms vs. 88.0 ms (**18.8×**) | **56.1×** |
| Warsaw ZIP (`1465_GML.zip`, 85 MB) | 535,790 | ~20–55 s* | 1:10 000 | 8.3 ms vs. 90.9 ms (**11.0×**) | **30.0×** |

*\*Empirical Warsaw ZIP load time varies with OS disk cache and background load (`21.6 s` with warm cache).*

---

## Computational Geometry & 1:10 000 Cartography

- **Own Geometric Algorithms (`bdot/core/geometry.py`):** Custom **Ray Casting** point-in-polygon test handling interior holes and multi-part polygons, orthogonal **point-to-segment distance** with pixel-scale tolerance for lines, and Gauss/Shoelace area & polyline length calculations.
- **1:10 000 Topographic Symbology (`bdot/cartography/`, `assets/`):** Declarative JSON rules for 71 BDOT10k classes (`assets/bdot10k_rules.json`) modeled on Polish 1:10 000 standards and GUGiK's `BDOT10k_GML_SHP`: attribute-driven styling (including hatched/dashed objects under construction), 36 vector SVG point symbols with rotation, seamless tiled fill patterns (forests, wetlands, orchards, cemeteries), two-pass cased roads, repeating line markers (railways, slope hachures, power lines, pipelines), map-millimeter-to-pixel scaling, and collision-free labels.
- **Interactive Viewer (`bdot/ui/`):** Buffered rendering with incremental strip-based panning, cursor-centered zoom, category-grouped layer/style controls, and click-to-inspect attribute lookup.

---

## AI Agent Usage & Development Workflow

Development was assisted by **Google Antigravity** running **Gemini 4 Neon (High)** (initial `/goal` multi-step execution with automated test/render checks, followed by iterative refinements).

- **Inputs provided:** assignment specification PDF, real Geoportal BDOT10k GML/ZIP county datasets with XSD schemas (Biała Podlaska, Szczecin, Warsaw), and an existing prototype (streaming parser, core models, initial STR R-Tree, PyQt6 skeleton, basic road styling). No local copies of Polish legal acts were on disk — the agent referenced BDOT10k cartographic regulations and `BDOT10k_GML_SHP` conventions via domain knowledge and web search, verifying attribute values and `kodKarto10k` codes directly against the local GML/XSD files.
- **Stages:** functional expansion to full 1:10 000 scope → refactoring into clean layers (`bdot/core`, `bdot/cartography`, `bdot/ui`, `assets/`, `tests/`) → targeted cartographic refinements (construction symbology, scale thresholds, park/POI/street label cleanup).

---

## Quick Start

```bash
pip install -r requirements.txt
python main.py                        # or: python main.py path/to/1465_GML.zip
python -m unittest discover -s tests -v
```
