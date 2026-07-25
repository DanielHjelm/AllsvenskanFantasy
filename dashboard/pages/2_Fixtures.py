import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import plotly.graph_objects as go
import streamlit as st

from allsvenskan_fantasy.dashboard.connection import get_dashboard_connection
from allsvenskan_fantasy.dashboard.queries import get_upcoming_fixtures_df

st.set_page_config(page_title="Fixtures", page_icon="📅", layout="wide")


@st.cache_data(ttl=300)
def load_fixtures(n_gameweeks: int):
    return get_upcoming_fixtures_df(get_dashboard_connection(), n_gameweeks=n_gameweeks)


st.title("📅 Fixture Difficulty")
st.caption(
    "Difficulty is a simple 1 (easiest) - 5 (hardest) rating of the opponent's goal "
    "difference per game so far this season -- a descriptive stat, not a model prediction. "
    "Teams are sorted by easiest average run of the fixtures shown."
)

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
            textfont={"size": 12},
            colorscale=[[0, "#2ecc71"], [0.5, "#f4f6f6"], [1, "#e74c3c"]],
            zmin=1,
            zmax=5,
            showscale=False,
            xgap=2,
            ygap=2,
        )
    )
    fig.update_layout(
        height=max(400, 28 * len(pivot_diff.index)),
        yaxis={"autorange": "reversed"},
        margin=dict(l=10, r=10, t=10, b=10),
    )
    st.plotly_chart(fig, use_container_width=True)
