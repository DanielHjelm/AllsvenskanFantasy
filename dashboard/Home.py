import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import streamlit as st

from allsvenskan_fantasy.config import load_config
from allsvenskan_fantasy.dashboard.connection import get_dashboard_connection
from allsvenskan_fantasy.dashboard.style import inject_css, nav_tile_html, page_header, scoreboard_row
from allsvenskan_fantasy.data_sources.fantasy_allsvenskan import FantasyAllsvenskanClient

st.set_page_config(page_title="Allsvenskan Fantasy", page_icon="⚽", layout="wide")
inject_css()

conn = get_dashboard_connection()


def _time_ago(iso_timestamp: str | None) -> str:
    if not iso_timestamp:
        return "never"
    then = datetime.fromisoformat(iso_timestamp)
    minutes = int((datetime.now(timezone.utc) - then).total_seconds() / 60)
    if minutes < 1:
        return "just now"
    if minutes < 60:
        return f"{minutes} min ago"
    hours = minutes // 60
    if hours < 24:
        return f"{hours}h ago"
    return f"{hours // 24}d ago"


@st.cache_data(ttl=300)
def load_entry_summary(entry_id: int | None):
    if not entry_id:
        return None
    config = load_config()
    try:
        return FantasyAllsvenskanClient(config).entry(entry_id)
    except Exception:
        return None


next_gw = conn.execute("SELECT name, deadline_time FROM gameweeks WHERE is_next = 1").fetchone()
if next_gw and next_gw["deadline_time"]:
    deadline = datetime.fromisoformat(next_gw["deadline_time"].replace("Z", "+00:00"))
    eyebrow = f"{next_gw['name'].upper()} · DEADLINE {deadline.strftime('%a %d %b, %H:%M UTC')}"
else:
    eyebrow = "SEASON IN PROGRESS"

config = load_config()
entry = load_entry_summary(config.entry_id)
if entry:
    subtitle = (
        f"{entry.get('name', 'Your team')} · managed by "
        f"{entry.get('player_first_name', '')} {entry.get('player_last_name', '')} · "
        f"rank {entry.get('summary_overall_rank'):,} · {entry.get('summary_overall_points')} pts"
    )
else:
    subtitle = "A personal scouting terminal for Fantasy Allsvenskan -- monitor players, track fixtures, plan transfers."

page_header(eyebrow, "Allsvenskan Fantasy", subtitle)

n_players = conn.execute("SELECT COUNT(*) c FROM players WHERE removed = 0").fetchone()["c"]
n_gws = conn.execute("SELECT COUNT(*) c FROM gameweeks WHERE finished = 1").fetchone()["c"]
last_refresh = conn.execute("SELECT MAX(updated_at) t FROM players").fetchone()["t"]

scoreboard_row(
    [
        (str(n_players), "Players tracked"),
        (str(n_gws), "Gameweeks played"),
        (_time_ago(last_refresh), "Data refreshed"),
    ]
)

col1, col2 = st.columns(2)
with col1:
    st.markdown(
        nav_tile_html("Player Explorer", "Sort and filter the full player pool", "/Player_Explorer"),
        unsafe_allow_html=True,
    )
with col2:
    st.markdown(
        nav_tile_html("Fixtures", "Spot good fixture runs before they turn", "/Fixtures"),
        unsafe_allow_html=True,
    )

st.markdown("")
st.caption(
    "No prediction model yet (that's Phase 5 of the build) -- this shows raw stats from the "
    "two data sources documented in `DATA_SOURCES.md`."
)
