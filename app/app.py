"""Hamburgarkartan – how far do people in Sweden live from the nearest burger?

Reads the dbt marts from the DuckDB warehouse once, then closes the connection.
Run from the repo root:  uv run streamlit run app/app.py
"""

import json
from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

DB_PATH = Path(__file__).resolve().parents[1] / "warehouse" / "hamburgarkartan.duckdb"
FAR_KM = 20  # a "burger desert": more than 20 km to the nearest restaurant

CHAINS = {
    "All chains": "any",
    "McDonald's": "mcdonalds",
    "Max": "max",
    "Burger King": "burger_king",
    "Sibylla": "sibylla",
}
CHAIN_NAMES = {v: k for k, v in CHAINS.items()}
CHAIN_COLORS = {
    "mcdonalds": "#FFC72C",
    "max": "#D62828",
    "burger_king": "#F28C28",
    "sibylla": "#1F77B4",
}

# Fixed bands for the share of people living more than FAR_KM away,
# so the colours mean the same thing for every chain
BANDS = ["0%", "Under 10%", "10–25%", "25–50%", "Over 50%"]
BAND_COLORS = {
    "0%": "#1a9850",
    "Under 10%": "#91cf60",
    "10–25%": "#fee08b",
    "25–50%": "#fc8d59",
    "Over 50%": "#d73027",
}


@st.cache_data
def load_data():
    """Read everything the app needs in one go, then close the database."""
    con = duckdb.connect(str(DB_PATH), read_only=True)
    con.load_extension("spatial")

    # Per municipality and chain: population-weighted mean distance and people beyond FAR_KM
    kommun_rows = []
    for chain in CHAINS.values():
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
        kommun_rows.append(df)
    kommun = pd.concat(kommun_rows, ignore_index=True)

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
    geojson = {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "id": row.kommun_code, "properties": {}, "geometry": json.loads(row.geojson)}
            for row in shapes.itertuples()
        ],
    }

    # Restaurants as lat/lon points for the dots on the map
    restaurants = con.sql("""
        select
            chain,
            coalesce(name, chain) as name,
            ST_Y(ST_Transform(geom, 'EPSG:3006', 'EPSG:4326', always_xy := true)) as lat,
            ST_X(ST_Transform(geom, 'EPSG:3006', 'EPSG:4326', always_xy := true)) as lon
        from marts.dim_restaurant
    """).df()

    # Which chain is nearest, for how many people (whole Sweden)
    nearest = con.sql("""
        select nearest_chain as chain, sum(population) as people
        from marts.fct_grid_accessibility
        group by nearest_chain
        order by people desc
    """).df()

    # Per municipality: the chain that is nearest for most residents, and restaurant counts
    dominant = con.sql("""
        select kommun_code, dominant_chain
        from marts.fct_kommun_accessibility
    """).df()
    counts = con.sql("""
        select kommun_code, chain, count(*) as n
        from marts.dim_restaurant
        group by kommun_code, chain
    """).df()

    con.close()
    return kommun, geojson, restaurants, nearest, dominant, counts


def band(share: float) -> str:
    """Put a municipality's share of people beyond FAR_KM (in %) into a colour band."""
    if share == 0:
        return BANDS[0]
    if share < 10:
        return BANDS[1]
    if share < 25:
        return BANDS[2]
    if share < 50:
        return BANDS[3]
    return BANDS[4]


def fmt(n: float) -> str:
    """12345 -> '12 345' (Swedish style thousands)."""
    return f"{n:,.0f}".replace(",", " ")


def map_layout(fig, legend_title: str):
    """Same clean look for every map: no margins, readable legend in the top left corner."""
    fig.update_layout(
        margin={"l": 0, "r": 0, "t": 0, "b": 0},
        legend={
            "x": 0.01, "y": 0.99, "bgcolor": "rgba(255,255,255,0.9)", "font": {"color": "#222"},
            "title": {"text": legend_title, "font": {"color": "#222"}},
        },
    )
    return fig


# ---------------------------------------------------------------- page
st.set_page_config(page_title="Hamburgarkartan", page_icon="🍔", layout="wide")
st.title("🍔 How far is the nearest burger?")
st.write(
    f"How far people in Sweden live from McDonald's, Max, Burger King and Sibylla. "
    f"Someone who lives **more than {FAR_KM} km** from the nearest one lives in a **burger desert**."
)

kommun, geojson, restaurants, nearest, dominant, counts = load_data()

label = st.radio("Show distance to", list(CHAINS), horizontal=True)
chain = CHAINS[label]
data = kommun[(kommun["chain"] == chain) & kommun["population"].notna()].copy()
data["share_far"] = data["people_far"] / data["population"] * 100
place = "burger restaurant" if chain == "any" else label


# ---------------------------------------------------------------- 1. the answer
total_pop = data["population"].sum()
avg_km = (data["avg_km"] * data["population"]).sum() / total_pop
people_far = data["people_far"].sum()

c1, c2 = st.columns(2)
c1.metric(f"Average distance to the nearest {place}", f"{avg_km:.1f} km")
c2.metric(f"People in a burger desert (> {FAR_KM} km)",
          f"{fmt(people_far)}  ({people_far / total_pop:.0%})")

# ---------------------------------------------------------------- 2. where
st.subheader("Where are the burger deserts?")
left, right = st.columns([3, 2])

with left:
    data["Share in burger desert"] = data["share_far"].apply(band)
    fig = px.choropleth_map(
        data,
        geojson=geojson,
        locations="kommun_code",
        color="Share in burger desert",
        category_orders={"Share in burger desert": BANDS},
        color_discrete_map=BAND_COLORS,
        hover_name="kommun_name",
        hover_data={"kommun_code": False, "Share in burger desert": False,
                    "people_far": ":,.0f", "share_far": ":.0f"},
        labels={"people_far": f"People > {FAR_KM} km", "share_far": "Share (%)"},
        map_style="carto-positron",
        center={"lat": 62.5, "lon": 16.5},
        zoom=3.7,
        opacity=0.8,
        height=650,
    )
    if st.checkbox("Show restaurants as dots", value=True):
        dots = restaurants if chain == "any" else restaurants[restaurants["chain"] == chain]
        for ch, pts in dots.groupby("chain"):
            fig.add_trace(go.Scattermap(
                lat=pts["lat"], lon=pts["lon"], mode="markers",
                marker={"size": 7, "color": CHAIN_COLORS[ch]},
                name=CHAIN_NAMES[ch],
                text=pts["name"],
                hovertemplate="<b>%{text}</b><br>" + CHAIN_NAMES[ch] + "<extra></extra>",
            ))
    st.plotly_chart(map_layout(fig, "Share of residents<br>in a burger desert"), width="stretch")

with right:
    st.write("**Most people in a burger desert**")
    top = (
        data[data["people_far"] > 0]
        .sort_values("people_far", ascending=False)
        .head(10)[["kommun_name", "people_far", "share_far"]]
        .rename(columns={"kommun_name": "Municipality", "people_far": "People",
                         "share_far": "Share of residents"})
    )
    st.dataframe(
        top, hide_index=True, width="stretch",
        column_config={
            "People": st.column_config.NumberColumn(format="%d"),
            "Share of residents": st.column_config.ProgressColumn(format="%.0f %%", min_value=0, max_value=100),
        },
    )
    st.caption("Red on the map = more than half of the residents live in a burger desert.")

# ---------------------------------------------------------------- 3. which chain (all chains only)
if chain == "any":
    st.subheader("Which chain is closest?")
    nearest["share"] = nearest["people"] / nearest["people"].sum() * 100
    top_chain = nearest.iloc[0]
    st.write(
        f"For most Swedes the nearest burger is **{CHAIN_NAMES[top_chain['chain']]}** "
        f"({top_chain['share']:.0f}%). "
        + ", ".join(f"{CHAIN_NAMES[r.chain]} {r.share:.0f}%" for r in nearest.iloc[1:].itertuples())
        + ". The map shows which chain is closest for most residents in each municipality."
    )
    dom = dominant.merge(data[["kommun_code", "kommun_name"]], on="kommun_code")
    dom["Nearest chain"] = dom["dominant_chain"].map(CHAIN_NAMES)
    dom_map = px.choropleth_map(
        dom,
        geojson=geojson,
        locations="kommun_code",
        color="Nearest chain",
        category_orders={"Nearest chain": [CHAIN_NAMES[c] for c in CHAIN_COLORS]},
        color_discrete_map={CHAIN_NAMES[c]: col for c, col in CHAIN_COLORS.items()},
        hover_name="kommun_name",
        hover_data={"kommun_code": False},
        map_style="carto-positron",
        center={"lat": 62.5, "lon": 16.5},
        zoom=3.7,
        opacity=0.8,
        height=650,
    )
    st.plotly_chart(map_layout(dom_map, "Closest chain"), width="stretch")

# ---------------------------------------------------------------- 4. my municipality
st.subheader("Check a municipality")
names = sorted(data["kommun_name"])
picked = st.selectbox("Municipality", names, index=names.index("Stockholm") if "Stockholm" in names else 0)

row = data[data["kommun_name"] == picked].iloc[0]
code = row["kommun_code"]
dom_chain = dominant.loc[dominant["kommun_code"] == code, "dominant_chain"]
in_kommun = counts[counts["kommun_code"] == code].set_index("chain")["n"]
closest = CHAIN_NAMES.get(dom_chain.iloc[0], "–") if len(dom_chain) else "–"

st.write(
    f"In **{picked}**, people live on average **{row['avg_km']:.1f} km** from the nearest {place}. "
    f"**{fmt(row['people_far'])}** of them ({row['share_far']:.0f}%) live in a burger desert. "
    f"The closest chain for most residents is **{closest}**."
)
st.caption(
    "Restaurants in the municipality: "
    + " · ".join(f"{CHAIN_NAMES[c]} {int(in_kommun.get(c, 0))}" for c in CHAIN_COLORS)
)

# ---------------------------------------------------------------- about
with st.expander("About the data"):
    st.markdown(f"""
- **Restaurants:** OpenStreetMap (26 Oct 2026), checked by hand on Google Maps, news and the chains'
  own lists on 21–22 Nov 2026. Temporarily closed restaurants are included.
- **People:** SCB population per 1 × 1 km square, 2025.
- **Distance:** straight line from each populated square to the nearest restaurant, not road distance.
- **Average distance** is per person, so places where many people live count more.
- **Burger desert:** living more than {FAR_KM} km from the nearest restaurant.
""")