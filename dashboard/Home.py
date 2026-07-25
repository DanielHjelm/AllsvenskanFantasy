import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import streamlit as st

from allsvenskan_fantasy.dashboard.connection import get_dashboard_connection

st.set_page_config(page_title="Allsvenskan Fantasy", page_icon="⚽", layout="wide")

conn = get_dashboard_connection()

st.title("⚽ Allsvenskan Fantasy")
st.markdown(
    """
Personal analytics dashboard for Fantasy Allsvenskan. Use the sidebar to explore:

- **Player Explorer** — sortable/filterable table of all players
- **Fixtures** — upcoming fixture difficulty per team, to spot good fixture runs

No prediction model yet (Phase 3 of the build) — this shows raw stats from the two data
sources documented in `DATA_SOURCES.md`.
"""
)

n_players = conn.execute("SELECT COUNT(*) c FROM players WHERE removed = 0").fetchone()["c"]
n_gws = conn.execute("SELECT COUNT(*) c FROM gameweeks WHERE finished = 1").fetchone()["c"]
last_refresh = conn.execute("SELECT MAX(updated_at) t FROM players").fetchone()["t"]

col1, col2, col3 = st.columns(3)
col1.metric("Players tracked", n_players)
col2.metric("Gameweeks played", n_gws)
col3.metric("Data last refreshed", (last_refresh or "never")[:16].replace("T", " "))
