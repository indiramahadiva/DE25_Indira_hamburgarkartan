"""Export the small tables the dashboard needs, from the DuckDB marts to app/data/.

The dashboard then reads these files instead of the database, so it can run anywhere
(Docker, Azure) without the 943 MB OSM file or the DuckDB warehouse.

Run on its own:  uv run python -m hamburgarkartan.dashboard_data
In Dagster it is the asset "dashboard_data", which runs after dbt.
"""

import json
import time
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "warehouse" / "hamburgarkartan.duckdb"
OUT_DIR = ROOT / "app" / "data"

FAR_KM = 20  # a "burger desert": more than 20 km to the nearest restaurant
CHAINS = ["any", "mcdonalds", "max", "burger_king", "sibylla"]


def export(db_path: Path = DB_PATH, out_dir: Path = OUT_DIR) -> dict[str, int]:
    """Write the dashboard files and return how many rows each one has."""
    start = time.perf_counter()
    out_dir.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(db_path), read_only=True)
    con.load_extension("spatial")

    tables: dict[str, pd.DataFrame] = {}

    # Per municipality and chain: population-weighted mean distance and people beyond FAR_KM
    parts = []
    for chain in CHAINS:
        col = "dist_any_m" if chain == "any" else f"dist_{chain}_m"
        df = con.sql(f"""
            select
                k.kommun_code,
                k.kommun_name,
                sum(g.population)                                          as population,
                sum(g.population * g.{col}) / sum(g.population) / 1000.0   as avg_km,
                coalesce(sum(g.population) filter (where g.{col} > {FAR_KM * 1000}), 0) as people_far
            from marts.fct_grid_accessibility g
            join marts.dim_kommun k using (kommun_code)
            group by k.kommun_code, k.kommun_name
        """).df()
        df["chain"] = chain
        parts.append(df)
    tables["kommun"] = pd.concat(parts, ignore_index=True)

    # Restaurants as lat/lon points for the dots on the map
    tables["restaurants"] = con.sql("""
        select
            r.chain,
            r.name,
            k.kommun_name,
            ST_Y(ST_Transform(r.geom, 'EPSG:3006', 'EPSG:4326', always_xy := true)) as lat,
            ST_X(ST_Transform(r.geom, 'EPSG:3006', 'EPSG:4326', always_xy := true)) as lon
        from marts.dim_restaurant r
        left join marts.dim_kommun k using (kommun_code)
    """).df()

    # People per county and nearest chain (first two digits of the municipality code = county)
    tables["cells"] = con.sql("""
        select left(kommun_code, 2) as county, nearest_chain as chain, sum(population) as population
        from marts.fct_grid_accessibility
        group by 1, 2
    """).df()

    # Which chain is nearest, for how many people (whole Sweden)
    tables["nearest"] = con.sql("""
        select nearest_chain as chain, sum(population) as people
        from marts.fct_grid_accessibility
        group by nearest_chain
        order by people desc
    """).df()

    # Per municipality: the chain that is nearest for most residents
    tables["dominant"] = con.sql("""
        select kommun_code, dominant_chain
        from marts.fct_kommun_accessibility
    """).df()

    # Number of restaurants per municipality and chain
    tables["counts"] = con.sql("""
        select kommun_code, chain, count(*) as n
        from marts.dim_restaurant
        group by kommun_code, chain
    """).df()

    # Municipality borders as GeoJSON (simplified to 500 m so the map loads fast)
    shapes = con.sql("""
        select
            kommun_code,
            ST_AsGeoJSON(
                ST_Transform(ST_SimplifyPreserveTopology(geom, 500),
                             'EPSG:3006', 'EPSG:4326', always_xy := true)
            ) as geojson
        from marts.dim_kommun
    """).df()
    con.close()

    for name, df in tables.items():
        df.to_parquet(out_dir / f"{name}.parquet", index=False)

    geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": row.kommun_code,
                "properties": {},
                "geometry": json.loads(row.geojson),
            }
            for row in shapes.itertuples()
        ],
    }
    (out_dir / "kommun_shapes.geojson").write_text(
        json.dumps(geojson), encoding="utf-8"
    )

    rows = {name: len(df) for name, df in tables.items()} | {
        "kommun_shapes": len(shapes)
    }
    print(
        f"Dashboard data written to {out_dir} ({time.perf_counter() - start:.0f} s): {rows}"
    )
    return rows


if __name__ == "__main__":
    export()
