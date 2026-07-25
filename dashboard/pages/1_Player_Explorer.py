import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import streamlit as st

from allsvenskan_fantasy.dashboard.connection import get_dashboard_connection
from allsvenskan_fantasy.dashboard.queries import get_player_explorer_df
from allsvenskan_fantasy.dashboard.style import CHALK, PITCH_ELEVATED, SAGE, inject_css, page_header

st.set_page_config(page_title="Player Explorer", page_icon="🔎", layout="wide")
inject_css()
page_header("463 PLAYERS · 16 CLUBS", "Player Explorer", "Sort, filter, and scan the full Allsvenskan player pool.")

POSITION_COLORS = {"GKP": "#F4B400", "DEF": "#6FA8DC", "MID": "#8FA69B", "FWD": "#FF5A36"}
STATUS_COLORS = {
    "Available": "#8FA69B",
    "Doubtful": "#F4B400",
    "Injured": "#FF5A36",
    "Suspended": "#FF5A36",
    "Unavailable": "#FF5A36",
    "Not registered": SAGE,
}


@st.cache_data(ttl=300)
def load_players():
    return get_player_explorer_df(get_dashboard_connection())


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

st.markdown(
    f'<div style="font-family:\'IBM Plex Mono\',monospace;color:{SAGE};font-size:0.85rem;'
    f'margin-bottom:0.6rem;">SHOWING {len(filtered)} OF {len(df)} PLAYERS</div>',
    unsafe_allow_html=True,
)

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
).sort_values("Points", ascending=False)


def _style_pos(val: str) -> str:
    color = POSITION_COLORS.get(val, CHALK)
    return f"color: {color}; font-weight: 600; background-color: {PITCH_ELEVATED};"


def _style_status(val: str) -> str:
    color = STATUS_COLORS.get(val, CHALK)
    return f"color: {color};"


styler = display.style.map(_style_pos, subset=["Pos"]).map(_style_status, subset=["Status"])

st.dataframe(
    styler,
    use_container_width=True,
    hide_index=True,
    column_config={
        "Price (M)": st.column_config.NumberColumn(format="%.1f"),
        "Owned %": st.column_config.NumberColumn(format="%.1f%%"),
        "Form": st.column_config.NumberColumn(format="%.1f"),
        "Pts/Game": st.column_config.NumberColumn(format="%.1f"),
        "Points": st.column_config.NumberColumn(format="%d"),
        "Minutes": st.column_config.NumberColumn(format="%d"),
    },
    height=600,
)
