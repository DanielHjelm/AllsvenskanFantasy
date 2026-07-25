import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import streamlit as st

from allsvenskan_fantasy.dashboard.connection import get_dashboard_connection
from allsvenskan_fantasy.dashboard.queries import get_player_explorer_df
from allsvenskan_fantasy.dashboard.style import CHALK, PITCH_ELEVATED, SAGE, heat_style_column, inject_css, page_header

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
HEAT_COLUMNS = ["Points", "Pts/Game", "Min/Game", "xG", "xA"]


@st.cache_data(ttl=300)
def load_players(form_window_mode: str, form_window_n: int | None):
    return get_player_explorer_df(get_dashboard_connection(), form_window_mode, form_window_n)


st.markdown("**Form window**")
form_col1, form_col2 = st.columns([1, 2])
with form_col1:
    window_choice = st.radio(
        "Compute form over",
        options=["Whole season", "Last N gameweeks", "Last N games played"],
        label_visibility="collapsed",
    )
with form_col2:
    if window_choice != "Whole season":
        window_n = st.slider("N", min_value=1, max_value=10, value=5, label_visibility="collapsed")
    else:
        window_n = None

window_mode = {
    "Whole season": "season",
    "Last N gameweeks": "gameweeks",
    "Last N games played": "games_played",
}[window_choice]

df = load_players(window_mode, window_n)

with st.sidebar:
    st.header("Filters")
    search = st.text_input("Search player", placeholder="Search by name...")
    positions = st.multiselect("Position", options=["GKP", "DEF", "MID", "FWD"], default=[])
    teams = st.multiselect("Team", options=sorted(df["team_name"].unique()), default=[])
    price_range = st.slider(
        "Price (M)",
        min_value=float(df["price_m"].min()),
        max_value=float(df["price_m"].max()),
        value=(float(df["price_m"].min()), float(df["price_m"].max())),
        step=0.1,
    )
    min_minutes = st.number_input("Min minutes played (in window)", min_value=0, value=0, step=90)
    availability = st.multiselect("Availability", options=sorted(df["availability"].unique()), default=[])

filtered = df.copy()
if search:
    filtered = filtered[filtered["name"].str.contains(search, case=False, na=False)]
if positions:
    filtered = filtered[filtered["position"].isin(positions)]
if teams:
    filtered = filtered[filtered["team_name"].isin(teams)]
filtered = filtered[(filtered["price_m"] >= price_range[0]) & (filtered["price_m"] <= price_range[1])]
filtered = filtered[filtered["minutes_total"] >= min_minutes]
if availability:
    filtered = filtered[filtered["availability"].isin(availability)]

st.markdown(
    f'<div style="font-family:\'IBM Plex Mono\',monospace;color:{SAGE};font-size:0.85rem;'
    f'margin:0.6rem 0;">SHOWING {len(filtered)} OF {len(df)} PLAYERS</div>',
    unsafe_allow_html=True,
)

display = filtered[
    [
        "name", "team_short", "position", "price_m", "points_per_game", "points_total",
        "xg", "xa", "minutes_total", "minutes_per_game", "games", "availability", "news",
    ]
].rename(
    columns={
        "name": "Name",
        "team_short": "Team",
        "position": "Pos",
        "price_m": "Price (M)",
        "points_per_game": "Pts/Game",
        "points_total": "Points",
        "xg": "xG",
        "xa": "xA",
        "minutes_total": "Minutes",
        "minutes_per_game": "Min/Game",
        "games": "GP",
        "availability": "Status",
        "news": "News",
    }
).sort_values("Pts/Game", ascending=False)


def _style_pos(val: str) -> str:
    color = POSITION_COLORS.get(val, CHALK)
    return f"color: {color}; font-weight: 600; background-color: {PITCH_ELEVATED};"


def _style_status(val: str) -> str:
    color = STATUS_COLORS.get(val, CHALK)
    return f"color: {color};"


styler = display.style.map(_style_pos, subset=["Pos"]).map(_style_status, subset=["Status"])
for col in HEAT_COLUMNS:
    styler = styler.apply(heat_style_column, subset=[col])

st.dataframe(
    styler,
    use_container_width=True,
    hide_index=True,
    column_config={
        "Price (M)": st.column_config.NumberColumn(format="%.1f"),
        "Pts/Game": st.column_config.NumberColumn(format="%.1f"),
        "Points": st.column_config.NumberColumn(format="%d"),
        "Minutes": st.column_config.NumberColumn(format="%d"),
        "Min/Game": st.column_config.NumberColumn(format="%d"),
        "GP": st.column_config.NumberColumn(format="%d"),
        "xG": st.column_config.NumberColumn(format="%.2f"),
        "xA": st.column_config.NumberColumn(format="%.2f"),
    },
    height=600,
)

st.caption(
    "Points, Minutes, Min/Game, GP, xG and xA all reflect the form window selected above -- "
    "\"Whole season\" shows season totals, the other two modes show only that window. "
    "Cell shading is quintile-based within the currently filtered players, not a fixed "
    "scale. xG/xA come from bolldata.se, matched to Fantasy Allsvenskan players by name -- "
    "blank means that player couldn't be matched yet (see player_id_map)."
)
