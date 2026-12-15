# BDOT10k Topographic Map Viewer (1:10 000)

A standalone desktop viewer for Poland's **BDOT10k** (*Baza Danych Obiektów Topograficznych*) GML datasets, built in **Python 3** and **PyQt6** with **zero external GIS libraries** (no GDAL/OGR, QGIS, Shapely, or third-party spatial indices).

The streaming GML parser, Sort-Tile-Recursive (STR) R-Tree spatial index, geometric hit-testing algorithms, and 1:10 000 cartographic rendering engine are implemented from scratch.

> Detailed Polish technical documentation (data structures, indexing rationale, and full benchmarks) is available in [OPIS.md](OPIS.md).

---

## Key Features

- **Streaming GML & Direct ZIP Loading** – parses large county packages via `xml.etree.ElementTree.iterparse` directly from unpacked directories or `.zip` archives downloaded from [geoportal.gov.pl](https://www.geoportal.gov.pl), supporting polygon holes (`gml:interior`), multi-part geometries, and PL-1992 (`EPSG:2180`) coordinate axis handling.
- **Custom STR R-Tree Spatial Index** – static Sort-Tile-Recursive R-Tree per layer (`M = 32`), with a live toolbar toggle and built-in **Benchmark R-Tree** dialog comparing indexed queries against linear scanning on the current viewport.
- **1:10 000 Topographic Cartography** – declarative JSON rules (`assets/bdot10k_rules.json`) for 71 BDOT10k classes inspired by GUGiK's `BDOT10k_GML_SHP` styles:
  - attribute-driven styling (including distinct hatched/dashed symbology for objects under construction),
  - 36 vector SVG point symbols (`assets/svg/`) with orientation support,
  - seamless tiled pattern fills (deciduous/coniferous/mixed forests, orchards, allotments, wetlands, swamps, reeds, cemeteries, sand, quarries),
  - cased two-pass roads with clean intersections and repeating line markers (railway sleepers, slope/embankment hachures, power-line arrows, pipeline dots, tree rows, bridge abutments),
  - map-millimeter-to-pixel sizing (`1:10 000` baseline) and scale-dependent visibility thresholds.
- **Interactive Navigation & Layer Control** – cursor-centered zoom, smooth drag panning with **incremental strip rendering** (re-rendering only newly exposed edges), fit-to-extent, `1:10 000` preset, simplified vs. topographic mode, category-grouped layer tree with search filter, and per-layer color/line-width overrides.
- **Custom Object Identification** – click any map feature to inspect its class, geometry metrics (area/length), and BDOT10k attributes using custom **Ray Casting** (with hole support) for polygons and **point-to-segment distance** with configurable pixel tolerance for lines.

---

## Project Structure

```text
.
├── main.py                  # Application entrypoint
├── requirements.txt         # Runtime dependencies (PyQt6)
├── OPIS.md                  # Polish technical report & indexing justification
├── assets/
│   ├── bdot10k_rules.json   # Declarative 1:10 000 styling rules (71 classes)
│   └── svg/                 # 36 vector SVG point symbols
├── bdot/
│   ├── core/                # Pure Python spatial layer (zero PyQt6 imports)
│   │   ├── models.py        # BoundingBox, ObiektBDOT
│   │   ├── gml_parser.py    # Streaming GML / ZIP parser
│   │   ├── rtree.py         # Static STR R-Tree & county spatial index
│   │   └── geometry.py      # Ray Casting, point-to-segment, hit-testing
│   ├── cartography/         # 1:10 000 styling engine, patterns, SVG, line markers, labels
│   └── ui/                  # PyQt6 main window, map widget, layer & inspector docks
└── tests/                   # Unit test suite (parser, R-Tree, geometry, styles)
```

---

## Performance Highlights (STR R-Tree vs. Linear Scan)

Measured on real Geoportal BDOT10k county datasets at full 1:10 000 topographic styling:

| County Dataset | Objects | Load + Build | Scale | R-Tree Query | Linear Query | Query Speedup | BBox Test Reduction |
|---|---:|---:|---:|---:|---:|---:|---:|
| Biała Podlaska (`0661`) | 36,550 | 1.02 s | 1:5 000 | 1.91 ms | 6.50 ms | **3.4×** | 6.6× |
| Szczecin (`3262`) | 172,124 | 5.64 s | 1:5 000 | 1.89 ms | 26.93 ms | **14.2×** | **38.9×** |
| Warsaw ZIP (`1465_GML.zip`) | 535,790 | 21.6 s | 1:5 000 | 4.68 ms | 88.01 ms | **18.8×** | **56.1×** |
| Warsaw ZIP (`1465_GML.zip`) | 535,790 | 21.6 s | 1:10 000 | 8.28 ms | 90.89 ms | **11.0×** | **30.0×** |

---

## Quick Start

### 1. Setup

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Run the Application

```bash
python main.py
# Or pass an unpacked BDOT10k county folder or ZIP archive directly:
python main.py path/to/PL.PZGiK.xxxx.yyyy
python main.py path/to/1465_GML.zip
```

Datasets can be downloaded from [geoportal.gov.pl](https://www.geoportal.gov.pl) (*Dane do pobrania → Topografia → Baza Danych Obiektów Topograficznych → GML*).

### 3. Run Unit Tests

```bash
python -m unittest discover -s tests -v
```
