"""Hamburgarkartan pipeline: raw data -> dbt -> marts.
Run: uv run dagster dev, then open localhost:3000 and hit "Materialize all".
"""

from pathlib import Path

import dagster as dg
from dagster_dbt import DagsterDbtTranslator, DbtCliResource, DbtProject, dbt_assets

from hamburgarkartan import boundaries, dashboard_data, geofabrik, scb_grid, scb_pxweb

DBT_DIR = Path(__file__).resolve().parents[2] / "dbt"  # repo root / dbt


# 1. Ingestion
# key_prefix="raw" must match the dbt source names, or dbt won't wait for these


@dg.asset(key_prefix="raw", group_name="ingestion")
def osm_food_places(context: dg.AssetExecutionContext):
    """Fast food places from OSM. Reuses the newest file, downloads only if none exists."""
    existing = sorted(geofabrik.RAW_DIR.glob("sweden_*.osm.pbf"))
    pbf = (
        existing[-1] if existing else geofabrik.download_sweden()
    )  # delete old file to force a new download
    context.log.info(f"Using OSM file {pbf.name}")
    geofabrik.extract_food_places(pbf)


@dg.asset(key_prefix="raw", group_name="ingestion")
def scb_grid_1km():
    """Population per 1 km grid cell from SCB."""
    scb_grid.load_grid(scb_grid.download_grid())


@dg.asset(key_prefix="raw", group_name="ingestion")
def scb_kommun_stats():
    """Population, land area and density per municipality (SCB)."""
    scb_pxweb.load_all(scb_pxweb.download_all())


@dg.asset(key_prefix="raw", group_name="ingestion")
def scb_deso():
    """DeSO areas from SCB, used to build municipality borders."""
    boundaries.load_deso(boundaries.download_deso())


# 2. dbt (every model = asset, every test = check)

dbt_project = DbtProject(project_dir=DBT_DIR, profiles_dir=DBT_DIR)
dbt_project.prepare_if_dev()
if not dbt_project.manifest_path.exists():  # first run: create manifest.json
    dbt_project.preparer.prepare(dbt_project)


class LayerGroups(DagsterDbtTranslator):
    """Group dbt assets by layer instead of 'default'."""

    def get_group_name(self, dbt_resource_props):
        if dbt_resource_props["resource_type"] == "seed":
            return "seeds"
        return dbt_resource_props["fqn"][1]  # folder under models/


@dbt_assets(manifest=dbt_project.manifest_path, dagster_dbt_translator=LayerGroups())
def hamburgarkartan_dbt(context: dg.AssetExecutionContext, dbt: DbtCliResource):
    yield from dbt.cli(["build"], context=context).stream()  # = dbt build


# 3. Dashboard files (small export of the marts to app/data/, read by the dashboard)
MARTS = [
    "dim_chain",
    "dim_kommun",
    "dim_restaurant",
    "fct_grid_accessibility",
    "fct_kommun_accessibility",
]


@dg.asset(
    name="dashboard_data",
    group_name="dashboard",
    compute_kind="python",
    deps=[dg.AssetKey(["marts", m]) for m in MARTS],  # waits for dbt's marts
)
def dashboard_files() -> dg.MaterializeResult:
    rows = dashboard_data.export()
    return dg.MaterializeResult(metadata={f"rows_{k}": v for k, v in rows.items()})


# 4. Job, schedule, settings

everything = dg.define_asset_job("full_pipeline", selection=dg.AssetSelection.all())

# 06:00 on the 1st of each month, off by default (turn it on in the UI)
monthly = dg.ScheduleDefinition(
    job=everything, cron_schedule="0 6 1 * *", execution_timezone="Europe/Stockholm"
)

defs = dg.Definitions(
    assets=[
        osm_food_places,
        scb_grid_1km,
        scb_kommun_stats,
        scb_deso,
        hamburgarkartan_dbt,
        dashboard_files,
    ],
    jobs=[everything],
    schedules=[monthly],
    resources={
        "dbt": DbtCliResource(project_dir=dbt_project)
    },  # "dbt" must match the param name above
    executor=dg.multiprocess_executor.configured(
        {"max_concurrent": 1}
    ),  # DuckDB = one writer at a time
)
