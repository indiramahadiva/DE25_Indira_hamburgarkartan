# Hamburgarkartan 🍔

[![CI](https://github.com/indiramahadiva/DE25_Indira_hamburgarkartan/actions/workflows/ci.yml/badge.svg)](https://github.com/indiramahadiva/DE25_Indira_hamburgarkartan/actions/workflows/ci.yml)

How far do people in Sweden live from the nearest McDonald's, Max, Burger King or Sibylla?
A geospatial ELT pipeline that measures the distance from every populated 1 × 1 km square in Sweden to the nearest restaurant, and shows the result in a dashboard.

Degree project, Data Engineer DE25, STI – Putu Indira Mahadiva Arysaputri.

**Live dashboard:** https://hamburgarkartan.orangesky-57897331.swedencentral.azurecontainerapps.io

## Results in short

- The average person in Sweden lives **6.4 km** from the nearest burger restaurant
- **853,026 people (8.1%)** live in a _burger desert_: more than 20 km away
- McDonald's is closest for most people (36%, 46% in Stockholm county), Sibylla rules Norrland

## How it works

```
OpenStreetMap + SCB  →  Python (ingestion)  →  DuckDB  →  dbt (staging → intermediate → marts)
                                                              ↓
                     Dagster runs it all in order    →  dashboard_data (Parquet)  →  Streamlit
                                                                                         ↓
                                                                Docker  →  Azure (Terraform)
```

| Part                      | Tools                                           |
| ------------------------- | ----------------------------------------------- |
| Ingestion                 | Python, uv                                      |
| Storage and geodata       | DuckDB + spatial                                |
| Transformations and tests | dbt (105 tests)                                 |
| Orchestration             | Dagster                                         |
| Dashboard                 | Streamlit + Plotly                              |
| Container and cloud       | Docker Compose, Terraform, Azure Container Apps |
| Code quality              | Ruff, GitHub Actions (CI)                       |

## Getting started

Needs [uv](https://docs.astral.sh/uv/), or only Docker (see below).

```bash
uv sync
```

**Run the whole pipeline** (downloads the data, ~2.5 min)

```bash
uv run dagster dev
```

Open http://localhost:3000 → **Materialize all** (once, wait until it's done).

**Start the dashboard**

```bash
uv run streamlit run app/app.py
```

Open http://localhost:8501.

**Everything in Docker** (no Python needed, only Docker)

```bash
docker compose up --build pipeline     # Dagster on http://localhost:3000 → Materialize all
docker compose up --build dashboard    # dashboard on http://localhost:8501
```

The data and the database stay in `data/raw/` and `warehouse/` on your computer (volumes), so nothing is lost when the container stops.

**Deploy to Azure:** see [docs/deploy.md](docs/deploy.md).

## Project structure

```
app/              Streamlit dashboard, Dockerfile, exported data (app/data/)
pipeline/         Dockerfile for the whole pipeline (Dagster + dbt)
dbt/              dbt project: models, seeds, tests
docs/             logbook, data model, deploy guide
infra/            Terraform for Azure
notebooks/        exploring the sources (01–04)
src/hamburgarkartan/
  geofabrik.py      restaurants from OpenStreetMap
  scb_grid.py       population per km square (SCB)
  scb_pxweb.py      municipality stats (SCB, table TAB628)
  boundaries.py     DeSO areas → municipality borders (SCB)
  dashboard_data.py export of the marts for the dashboard
  definitions.py    the Dagster pipeline
```

## Data

- **Restaurants:** OpenStreetMap via Geofabrik (© OpenStreetMap contributors, ODbL), checked by hand on 21–22 Nov 2026 against Google Maps and the chains' own lists (598 restaurants)
- **Population:** SCB, population per 1 × 1 km square, 2025
- **Municipalities:** SCB DeSO 2025 and table TAB628

Why 20 km? People in the countryside drive, and the USDA counts rural areas as low food access at more than 10 miles (≈16 km) from a supermarket [7]. We use 20 km, a bit more generous, since a burger place isn't a supermarket.

## Limitations

- Straight-line distance, not travel time or road distance
- Only four chains
- OSM isn't always complete, which is why the restaurants were checked by hand

## Documentation

- [Logbook](docs/loggbok.md) – process, problems and solutions
- [Data model](docs/datamodell.md) – the star schema and the layers
- [Deploy](docs/deploy.md) – Docker, Terraform and Azure

## References

**Data**

1. OpenStreetMap contributors. _OpenStreetMap_, ODbL licence. https://www.openstreetmap.org/copyright
2. Geofabrik. _OpenStreetMap extract for Sweden_ (.osm.pbf, snapshot 2026-10-26). https://download.geofabrik.de/europe/sweden.html
3. Statistics Sweden (SCB). _Open data for grid statistics_ (population per 1 km square, 2025). https://scb.se/en/services/open-data-api/open-geodata/grid-statistics
4. Statistics Sweden (SCB). _Open geodata_ (DeSO 2025). https://www.scb.se/vara-tjanster/oppna-data/oppna-geodata/
5. Statistics Sweden (SCB). _PxWebApi v2_ (table TAB628). https://www.scb.se/en/services/open-data-api/pxwebapi/
6. Wikidata. Brand ids: McDonald's [Q38076](https://www.wikidata.org/wiki/Q38076), Max [Q1912172](https://www.wikidata.org/wiki/Q1912172), Burger King [Q177054](https://www.wikidata.org/wiki/Q177054), Sibylla [Q488643](https://www.wikidata.org/wiki/Q488643)

**Method**

7. USDA Economic Research Service. _Food Access Research Atlas – Documentation_. https://www.ers.usda.gov/data-products/food-access-research-atlas/documentation
8. Microsoft. _Mandatory multifactor authentication for Azure_. https://learn.microsoft.com/entra/identity/authentication/concept-mandatory-multifactor-authentication

**Tools**

9. uv – https://docs.astral.sh/uv/
10. DuckDB + spatial extension – https://duckdb.org/docs/
11. dbt – https://docs.getdbt.com/
12. Dagster – https://docs.dagster.io/
13. Streamlit – https://docs.streamlit.io/
14. Plotly – https://plotly.com/python/
15. Terraform AzureRM provider – https://registry.terraform.io/providers/hashicorp/azurerm/latest/docs
16. Azure Container Apps – https://learn.microsoft.com/azure/container-apps/
