import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import streamlit as st

from allsvenskan_fantasy.dashboard.connection import get_dashboard_connection
from allsvenskan_fantasy.dashboard.queries import get_player_explorer_df

st.set_page_config(page_title="Player Explorer", page_icon="🔎", layout="wide")


@st.cache_data(ttl=300)
def load_players():
    return get_player_explorer_df(get_dashboard_connection())


st.title("🔎 Player Explorer")

df = load_players()

with st.sidebar:
    st.header("Filters")
    positions = st.multiselect("Position", options=["GKP", "DEF", "MID", "FWD"], default=[])
    teams = st.multiselect("Team", options=sorted(df["team_name"].unique()), default=[])
    price_range = st.slider(
        "Price (M)",
        min_value=float(df["price_m"].min()),
        max_value=float(df["price_m"].max()),
        value=(float(df["price_m"].min()), float(df["price_m"].max())),
        step=0.1,
    )
    availability = st.multiselect(
        "Availability",
        options=sorted(df["availability"].unique()),
        default=[],
    )

filtered = df.copy()
if positions:
    filtered = filtered[filtered["position"].isin(positions)]
if teams:
    filtered = filtered[filtered["team_name"].isin(teams)]
filtered = filtered[(filtered["price_m"] >= price_range[0]) & (filtered["price_m"] <= price_range[1])]
if availability:
    filtered = filtered[filtered["availability"].isin(availability)]

st.caption(f"{len(filtered)} of {len(df)} players")

display = filtered[
    [
        "web_name", "player_name", "team_short", "position", "price_m", "form",
        "total_points", "points_per_game", "selected_by_percent", "minutes", "availability", "news",
    ]
].rename(
    columns={
        "web_name": "Name",
        "player_name": "Full name",
        "team_short": "Team",
        "position": "Pos",
        "price_m": "Price (M)",
        "form": "Form",
        "total_points": "Points",
        "points_per_game": "Pts/Game",
        "selected_by_percent": "Owned %",
        "minutes": "Minutes",
        "availability": "Status",
        "news": "News",
    }
)

st.dataframe(
    display.sort_values("Points", ascending=False),
    use_container_width=True,
    hide_index=True,
    column_config={
        "Price (M)": st.column_config.NumberColumn(format="%.1f"),
        "Owned %": st.column_config.NumberColumn(format="%.1f%%"),
        "Form": st.column_config.NumberColumn(format="%.1f"),
    },
    height=600,
)
