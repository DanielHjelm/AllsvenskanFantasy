import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import plotly.graph_objects as go
import streamlit as st

from allsvenskan_fantasy.dashboard.connection import get_dashboard_connection
from allsvenskan_fantasy.dashboard.queries import get_upcoming_fixtures_df
from allsvenskan_fantasy.dashboard.style import CHALK, CHALK_LINE, PLOTLY_TEMPLATE, inject_css, page_header

st.set_page_config(page_title="Fixtures", page_icon="📅", layout="wide")
inject_css()
page_header(
    "1 = EASIEST · 5 = HARDEST",
    "Fixture Difficulty",
    "Opponent strength from goal difference per game so far -- a descriptive stat, not a "
    "model prediction. Teams are sorted by easiest average run of the fixtures shown.",
)


@st.cache_data(ttl=300)
def load_fixtures(n_gameweeks: int):
    return get_upcoming_fixtures_df(get_dashboard_connection(), n_gameweeks=n_gameweeks)


n_gameweeks = st.slider("Number of upcoming gameweeks", min_value=1, max_value=10, value=5)
fx = load_fixtures(n_gameweeks)

if fx.empty:
    st.info("No upcoming fixtures found -- has data been ingested yet?")
else:
    fx["label"] = fx["opponent_short"] + fx["was_home"].map({True: " (H)", False: " (A)"})
    pivot_diff = fx.groupby(["team_short", "round"])["difficulty"].mean().unstack("round")
    pivot_text = fx.groupby(["team_short", "round"])["label"].agg(lambda s: " + ".join(s)).unstack("round")

    team_order = pivot_diff.mean(axis=1).sort_values().index
    pivot_diff = pivot_diff.loc[team_order]
    pivot_text = pivot_text.loc[team_order]

    gws = list(pivot_diff.columns)
    fig = go.Figure(
        data=go.Heatmap(
            z=pivot_diff.values,
            x=[f"GW{g}" for g in gws],
            y=list(pivot_diff.index),
            text=pivot_text.fillna("-").values,
            texttemplate="%{text}",
            textfont={"size": 12, "family": "IBM Plex Mono, monospace"},
            colorscale=[[0, "#2ECC71"], [0.5, "#2A2E22"], [1, "#E74C3C"]],
            zmin=1,
            zmax=5,
            showscale=False,
            xgap=3,
            ygap=3,
        )
    )
    fig.update_layout(
        **PLOTLY_TEMPLATE["layout"],
        height=max(400, 30 * len(pivot_diff.index)),
        yaxis={"autorange": "reversed", "tickfont": {"family": "IBM Plex Mono, monospace", "color": CHALK}},
        xaxis={"tickfont": {"family": "IBM Plex Mono, monospace", "color": CHALK}, "gridcolor": CHALK_LINE},
        margin=dict(l=10, r=10, t=10, b=10),
    )
    st.plotly_chart(fig, use_container_width=True)
