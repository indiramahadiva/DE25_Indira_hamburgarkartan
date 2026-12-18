# Logbook – Hamburgarkartan

What I did, what broke, and how I fixed it.

**Entry format:** **Done** · **Problem → Fix** · **Decision**

Last updated: 2026-12-16 (week 51)

---

## Timeline

| Week  | Date           | Phase                                     | Status |
| ----- | -------------- | ----------------------------------------- | ------ |
| 38–40 | Sep            | Planning: topic, project choice, schedule | ✅     |
| 40–41 | Oct 2–5        | Setup: repo, Python, DuckDB               | ✅     |
| 41    | Oct 5          | Supervision 1                             | ✅     |
| 43–44 | Oct 22–26      | Ingestion: four data sources              | ✅     |
| 44–45 | Oct 27 – Nov 4 | Data modeling + dbt                       | ✅     |
| 45    | Nov 6          | Supervision 2                             | ✅     |
| 46–47 | Nov 17         | Distance calculation + fact tables        | ✅     |
| 47    | Nov 21–22      | Manual check of every restaurant          | ✅     |
| 50    | Dec 10–11      | Streamlit dashboard                       | ✅     |
| 50–51 | Dec 12–14      | CI + Dagster                              | ✅     |
| 51    | Dec 14–16      | Docker + Terraform → Azure                | ✅     |
| 51–2  | Dec – Jan      | Report + presentation (Jan 7)             | 🔄     |

---

## Phase 1 – Planning (weeks 38–40)

**Done**

- Picked a topic. Requirements: open data (no login, no scraping), enough volume for a real pipeline, and something I actually care about.
- Also considered an aurora-chance data warehouse (Norrskenskollen), but went with the burger map.
- Wrote the project choice, project plan and Gantt schedule using the course templates. Submitted before the Sep 30 deadline.

**Problem → Fix**

- _Scope could get too big._ → Limited to four chains (McDonald's, Max, Burger King, Sibylla), Sweden only, straight-line distance. Income correlation became a stretch goal.

---

## Phase 2 – Setup (Oct 2–5)

**Done**

- GitHub repo + Python project with `uv` (Python 3.13, pinned in `uv.lock`).
- Folders for raw data (`data/raw/`) and the database (`warehouse/`), not tracked in git.
- Smoke test `scripts/check_duckdb.py`: Stockholm–Uppsala distance calculated two ways.

**Problem → Fix**

- _Distances between GPS coordinates come out in degrees, not meters._ → Everything gets transformed to **SWEREF 99 TM (EPSG:3006)**, Sweden's meter-based CRS. The smoke test shows the difference.

### Oct 5 – Supervision 1

- Went through the project choice, incl. whether the data volume is enough.
- _TODO: add supervisor feedback._

---

## Phase 3 – Ingestion (Oct 22–26)

### Oct 22 – OpenStreetMap, first version

**Done**

- `geofabrik.py` downloads Sweden's OSM data and pulls out all fast food places and restaurants.

**Problem → Fix**

- _Overpass API (from the project plan) was flaky when testing._ → Switched to downloading the full Sweden file from **Geofabrik** (943 MB) and reading it with DuckDB. More reliable, and the same file always gives the same result. _Deviation from plan._
- _Some restaurants are drawn as buildings_ (OSM "ways") with no single coordinate. → The script computes the building's center from its corners.

### Oct 26 – OpenStreetMap, faster + explored

**Done**

- Rewrote the read. Runtime: **28 s**, **15,483** food places in Sweden.
- Notebook `01_explore_osm.ipynb` to check how the chains are tagged.

**Problem → Fix**

- _First version was so slow I had to kill it._ It kept every point in Sweden in memory to find building corners. → Two light passes: first just the food places, then only the corners needed.
- _How do you know a place is really a McDonald's?_ Names are spelled all kinds of ways. → Each chain has a fixed **Wikidata ID** (McDonald's Q38076, Max Q1912172, Burger King Q177054, Sibylla Q488643). **95 %** of places have it; the rest are matched by name.
- _False matches:_ a clothing store called Max, two "Max Falafel", and two Max restaurants not open yet. → Raw data stays untouched. Cleaned in dbt with an exclusion list and an "opens" filter.

### Oct 26 – SCB population grid

**Done**

- `scb_grid.py` fetches population per 1 km cell for **2025** from SCB's map service (WFS). **115,118** cells.
- Notebook `02_explore_scb_grid.ipynb`.

**Decision**

- Got 115,118 cells, not 200,000+ as planned: SCB only publishes cells where people live. _Deviation from plan._
- Year **2025**: latest available and closest to the OSM file (Oct 2026).
- Grid already comes in SWEREF 99 TM, so no transform needed.

### Oct 26 – SCB municipality stats (API)

**Done**

- `scb_pxweb.py` against SCB's new **PxWebApi v2**. Gets table **TAB628** (population, land area, density per region, 2025). **936** values = 290 municipalities + counties + national, × 3 measures.
- Notebook `03_explore_kommun_stats.ipynb`.

### Oct 26 – Municipality boundaries

**Done**

- `boundaries.py` + notebook `04_explore_boundaries.ipynb`. **6,160** DeSO areas.

**Problem → Fix**

- _SCB's map service has no municipality boundary layer._ → Every DeSO sits in exactly one municipality, and the first four chars of the DeSO code are the municipality code. Merging DeSOs by code gives the boundaries — same source, year and CRS as the grid. DeSO is just a building block; analysis stays at municipality level.

### Oct 26 – Ingestion done

All four sources loaded and checked. Merged into `main` via PR.

| Source                               | Raw table              | Rows    |
| ------------------------------------ | ---------------------- | ------- |
| OpenStreetMap (Geofabrik 2026-10-26) | `raw.osm_food_places`  | 15,483  |
| SCB 1 km grid, 2025                  | `raw.scb_grid_1km`     | 115,118 |
| SCB TAB628, 2025                     | `raw.scb_kommun_stats` | 936     |
| SCB DeSO 2025                        | `raw.scb_deso`         | 6,160   |

---

## Phase 4 – Data modeling + dbt (Oct 27 – Nov 4)

### Oct 27 – Data model

**Done**

- Designed a **star schema**: three dims (`dim_chain`, `dim_kommun`, `dim_restaurant`) and two facts (`fct_grid_accessibility` per cell, `fct_kommun_accessibility` per municipality). Each table answers one or more of the questions. See [datamodell.md](datamodell.md).

**Decision**

- Layers: raw → staging → intermediate → marts. Raw is never changed; all cleaning happens in dbt.
- "Burger desert" threshold not decided yet, so keeping three levels (10, 20, 50 km) — bring up at supervision 2.
- Chain list and false matches go in small CSVs (dbt seeds) so the rules are visible and easy to change.

### Oct 27 – dbt project

**Done**

- Set up dbt with DuckDB. First model `stg_scb__kommun_stats` turns SCB's long format into one row per municipality.
- **8 tests green**, e.g. "exactly 290 municipalities" and "population > 0".

**Decision**

- `profiles.yml` lives in the repo (not the home folder), so supervisor and opponent can run everything right after `git clone`.

### Nov 3 – Staging, seeds and dimensions

**Done**

- Staging for the grid and DeSO, one polygon per municipality, and the restaurants with the matching rule.
- Seeds `chains` and `osm_manual_exclusions`. Dimensions `dim_chain`, `dim_kommun`, `dim_restaurant`.
- Grid population is **10,578,118** vs SCB's official **10,605,520** (−0.26 %). Test allows 1 %.

**Problem → Fix**

- _Some restaurants end up just outside their municipality's polygon_ (coast, borders). → Point-in-polygon first, nearest municipality as fallback. All restaurants get a municipality.

### Nov 6 – Supervision 2

- Showed the dbt models and tests. _TODO: add supervisor feedback._

---

## Phase 5 – Distances (Nov 17)

**Done**

- `int_grid_nearest_restaurant`: every populated cell vs every restaurant (~70 million pairs), straight-line distance in meters. Overall and per chain.
- Facts `fct_grid_accessibility` (per cell) and `fct_kommun_accessibility` (per municipality). Whole `dbt build` takes ~15 s.
- Small refactor: SCB rows loaded via pandas instead of a temp JSON file.

**Decision**

- **Burger desert = more than 20 km** to the nearest restaurant. People in the countryside drive, and the USDA rural "food desert" is 10 miles (≈16 km). 10 km was too strict, 50 km too loose.

---

## Phase 6 – Checking every restaurant (Nov 21–22)

**Done**

- Checked **every** restaurant by hand against Google Maps, news and the chains' own lists.
- **36 exclusions** (closed, wrong brand, duplicates) and **28 additions** (open but missing in OSM, with coordinates + source).
- Final: Burger King 109 · Max 167 · McDonald's 203 · Sibylla 119 = **598**.

**Problem → Fix**

- _Burger King Kiruna counted twice:_ OSM had it as a point **and** a building. → Same chain, point + building within 100 m = one restaurant. Plus a test so it can't come back.
- _OSM was missing a lot of Sibyllas_ (Mora, Orsa, Älvsbyn, Lidköping, Jönköping…). → Seed `osm_manual_additions`. Big effect on the north.
- _Official counts don't match:_ McDonald's says "about 200", Sibylla's list still shows closed places. → My count = places that are open (or temporarily closed) on 21–22 Nov.
- _AI tools (Gemini) gave confident but wrong answers_ (closed places that weren't, wrong locations). → Nothing changed in the data without checking it on Google Maps myself.

**Decision**

- Temporarily closed restaurants stay in.

---

## Phase 7 – Dashboard (Dec 10–11)

**Done**

- Streamlit + Plotly: pick a chain, see average distance and people in a burger desert, a map per municipality, top 10 list, which chain is closest (filter by region and county), and a lookup per municipality.

**Problem → Fix**

- _First version was confusing_ (average distance colours didn't match the 20 km numbers). → Map coloured by **share of residents > 20 km** instead, one story on the whole page.

**Decision**

- Dropped "restaurants per inhabitant" as a question. It didn't add much next to distance. Now 3 questions, same as the dashboard: **Q1** distance · **Q2** burger deserts · **Q3** closest chain. _Deviation from plan._

---

## Phase 8 – CI + Dagster (Dec 12–14)

**Done**

- **CI** (GitHub Actions): every PR checks Ruff, `uv.lock`, imports, `dbt parse`, Dagster and the Docker build.
- **Dagster**: 4 ingestion assets → dbt (seeds, staging, intermediate, marts) → dashboard export. All 85 dbt tests show up as checks. One click, ~2.5 min.
- **Dashboard export**: new asset `dashboard_data` writes small Parquet files to `app/data/`. The dashboard reads those instead of DuckDB, so it can run anywhere.

**Problem → Fix**

- _`dbt build` can't run in CI_ (raw data is ~1 GB, not on GitHub). → CI checks code and structure, the data tests run in Dagster.
- _Grid step failed in Dagster_ ("Unsupported geometry type in WKB") but worked on its own. → Each step now runs in its own process, one at a time.
- _"Database is being used by another process"_: two runs at the same time. → DuckDB allows one writer, so click Materialize all once.

---

## Phase 9 – Docker + Azure (Dec 15–16)

**Done**

- Dashboard in **Docker** (`docker compose up --build`). Only the `dashboard` dependency group from `uv.lock`, no Dagster/dbt/DuckDB.
- **Terraform** creates a resource group, container registry and Container App on Azure. Deployed, tested, then destroyed.
- **Dec 16:** the whole **pipeline in Docker** too (`docker compose up --build pipeline`). Data and DuckDB come in as volumes. Same results as the local Windows run: only float noise differed (about 10⁻¹² km).
- **Dec 16:** deployed again for the screenshots and kept running until the presentation. The app scales to zero, so only the registry costs (≈ 2 kr/day).

**Problem → Fix**

- _"Without authenticating through MFA"_: Azure now requires MFA for Terraform/CLI (rolled out from Oct 2025). → Log in again with MFA.
- _"Connection may have been reset"_ on school Wi-Fi. → Ran it on a phone hotspot, worked first try.
- _The app needs the image before it can start._ → Create the registry first, push the image, then the rest.
- _Dagster in Docker couldn't find dbt._ The `dbt` command lives in `.venv/bin`, which wasn't on the PATH. → Added it to `PATH` in the Dockerfile.
- _Terraform kept failing to fetch the registry password_ ("connection reset"), even though everything existed. → `terraform apply -refresh=false` uses the password already saved in Terraform's state.

---

## Deviations from the plan

| Plan                              | Reality                          | Why                                                        |
| --------------------------------- | -------------------------------- | ---------------------------------------------------------- |
| Overpass API                      | Geofabrik file                   | Overpass flaky                                             |
| 200,000+ cells                    | 115,118                          | SCB only publishes populated cells                         |
| Boundaries from a separate source | Built from DeSO                  | No municipality map at SCB                                 |
| Ingestion weeks 41–43             | Done week 44                     | Data messier than expected (false matches, missing places) |
| OSM data used as-is               | Every restaurant checked by hand | OSM had missing, closed and duplicate restaurants          |
| Local only, cloud as stretch goal | Docker + Terraform + Azure       | Had time left; shows the dashboard live                    |
| –                                 | Whole pipeline in Docker         | Runs anywhere with one command                             |
| 4 research questions              | 3 (per-capita dropped)           | Dashboard answers 3; per-capita added little               |
| –                                 | CI with GitHub Actions           | Added to catch broken code before it hits `main`           |

## Lessons learned

- **Explore the data before using it.** The notebooks caught the problems (wrong chains, fewer cells) before they hit the analysis.
- **A fixed ID beats names.** "Max" is a common word; the Wikidata ID separates the burger chain from the clothing store.
- **Never touch raw data.** Then you can always trace why a row was removed.
- **Open data needs checking.** OSM looked complete but missed whole towns of Sibylla.
- **Don't trust AI answers blindly.** Check them against a real source.
- **The boring stuff takes the time.** Logins, MFA, networks and file locks took longer than the actual code.

## Next steps

1. Report: results Q1–Q3, discussion, limitations.
2. Presentation + demo.
3. Remove the Azure resources after the presentation (`terraform destroy`).
