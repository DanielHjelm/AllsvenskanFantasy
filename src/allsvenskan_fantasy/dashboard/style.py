"""Visual identity for the dashboard: 'matchday dossier' -- a scout's data terminal
crossed with a stadium scoreboard at night. One deliberate accent (floodlight amber);
the difficulty heatmap's green/red stays semantic, not brand chrome.

Token reference:
  pitch-night   #0B1512   page background
  pitch-elevated #12211C  card/sidebar surfaces
  chalk-line    #24382F   hairline borders
  chalk         #F3F1E7   primary text
  sage          #8FA69B   secondary text
  floodlight    #F4B400   the one accent -- headers, active states, key numbers

Display face: Big Shoulders Display (condensed stadium-signage character).
Body face: IBM Plex Sans. Data face: IBM Plex Mono (tabular figures).
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

PITCH_NIGHT = "#0B1512"
PITCH_ELEVATED = "#12211C"
CHALK_LINE = "#24382F"
CHALK = "#F3F1E7"
SAGE = "#8FA69B"
FLOODLIGHT = "#F4B400"

PLOTLY_TEMPLATE = {
    "layout": {
        "paper_bgcolor": PITCH_NIGHT,
        "plot_bgcolor": PITCH_NIGHT,
        "font": {"family": "IBM Plex Mono, monospace", "color": CHALK, "size": 12},
    }
}

_CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Big+Shoulders+Display:wght@600;800&family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500;600&display=swap');

html, body, [class*="css"] {{
    font-family: 'IBM Plex Sans', sans-serif;
}}

/* Eyebrow + display headline, used at the top of every page */
.dossier-eyebrow {{
    font-family: 'IBM Plex Mono', monospace;
    font-size: 0.78rem;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: {FLOODLIGHT};
    margin-bottom: 0.3rem;
}}
.dossier-title {{
    font-family: 'Big Shoulders Display', sans-serif;
    font-weight: 800;
    font-size: 3.2rem;
    line-height: 1;
    letter-spacing: 0.01em;
    color: {CHALK};
    margin: 0 0 0.2rem 0;
    text-transform: uppercase;
}}
.dossier-subtitle {{
    font-family: 'IBM Plex Sans', sans-serif;
    font-size: 1.05rem;
    color: {SAGE};
    margin-bottom: 1.6rem;
}}

/* Scoreboard stat strip -- the signature element */
.scoreboard-row {{
    display: flex;
    gap: 0.9rem;
    flex-wrap: wrap;
    margin-bottom: 1.8rem;
}}
.scoreboard-cell {{
    background: {PITCH_ELEVATED};
    border: 1px solid {CHALK_LINE};
    border-radius: 2px;
    padding: 0.9rem 1.4rem;
    min-width: 140px;
}}
.scoreboard-value {{
    font-family: 'IBM Plex Mono', monospace;
    font-variant-numeric: tabular-nums;
    font-weight: 600;
    font-size: 2rem;
    color: {FLOODLIGHT};
    line-height: 1;
}}
.scoreboard-label {{
    font-family: 'IBM Plex Mono', monospace;
    font-size: 0.72rem;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: {SAGE};
    margin-top: 0.35rem;
}}

/* Nav tiles on the home page */
.nav-tile {{
    display: block;
    background: {PITCH_ELEVATED};
    border: 1px solid {CHALK_LINE};
    border-radius: 2px;
    padding: 1.1rem 1.3rem;
    text-decoration: none !important;
    transition: border-color 0.15s ease, transform 0.15s ease;
    height: 100%;
}}
.nav-tile:hover {{
    border-color: {FLOODLIGHT};
    transform: translateY(-1px);
}}
.nav-tile:focus-visible {{
    outline: 2px solid {FLOODLIGHT};
    outline-offset: 2px;
}}
.nav-tile-title {{
    display: block;
    font-family: 'Big Shoulders Display', sans-serif;
    font-weight: 800;
    font-size: 1.3rem;
    text-transform: uppercase;
    color: {CHALK};
}}
.nav-tile-desc {{
    display: block;
    font-family: 'IBM Plex Sans', sans-serif;
    font-size: 0.88rem;
    color: {SAGE};
    margin-top: 0.2rem;
}}
.nav-tile-arrow {{
    font-family: 'IBM Plex Mono', monospace;
    color: {FLOODLIGHT};
}}

/* Tabular figures throughout dataframes */
[data-testid="stDataFrame"] * {{
    font-variant-numeric: tabular-nums;
}}

hr {{
    border-color: {CHALK_LINE};
}}
</style>
"""


def inject_css() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)


def page_header(eyebrow: str, title: str, subtitle: str) -> None:
    st.markdown(
        f'<div class="dossier-eyebrow">{eyebrow}</div>'
        f'<div class="dossier-title">{title}</div>'
        f'<div class="dossier-subtitle">{subtitle}</div>',
        unsafe_allow_html=True,
    )


def scoreboard_row(cells: list[tuple[str, str]]) -> None:
    """cells: list of (value, label) pairs."""
    items = "".join(
        f'<div class="scoreboard-cell">'
        f'<div class="scoreboard-value">{value}</div>'
        f'<div class="scoreboard-label">{label}</div>'
        f"</div>"
        for value, label in cells
    )
    st.markdown(f'<div class="scoreboard-row">{items}</div>', unsafe_allow_html=True)


# Five discrete tiers (worst -> best), muted enough for a dark background -- a
# continuous red-to-green gradient made *any* above-average value glow bright green,
# which was overwhelming on a table sorted best-first (every correlated column lit up
# at once). Reusing a 5-tier quintile scale also matches the Fixtures difficulty
# heatmap's visual language elsewhere in the app, instead of inventing a second system.
_HEAT_TIER_COLORS = [
    "#4A2A28",  # 1 -- bottom 20%, muted brick red
    "#2E241F",  # 2 -- below average, faint red tint
    None,  # 3 -- middle 20%, no override: let the row's own background show
    "#1E2E24",  # 4 -- above average, faint green tint
    "#2A4636",  # 5 -- top 20%, muted green
]


def heat_style_column(series: pd.Series) -> list[str]:
    """For use with pandas Styler.apply(heat_style_column, subset=[...]): buckets
    values into quintiles within the column and returns a background-color per cell.
    NaN and columns with too few distinct values (common in small windows, e.g. many
    players tied at 0 minutes) fall back to no styling rather than raising.
    """
    numeric = pd.to_numeric(series, errors="coerce")
    if numeric.notna().sum() < 5:
        return ["" for _ in series]
    try:
        tiers = pd.qcut(numeric.rank(method="first"), 5, labels=False, duplicates="drop")
    except ValueError:
        return ["" for _ in series]

    styles = []
    for tier, value in zip(tiers, numeric):
        if pd.isna(value) or pd.isna(tier):
            styles.append("")
            continue
        color = _HEAT_TIER_COLORS[int(tier)]
        styles.append(f"background-color: {color}; color: {CHALK};" if color else f"color: {CHALK};")
    return styles


def nav_tile_html(title: str, desc: str, href: str) -> str:
    # spans, not divs: Streamlit's markdown renderer splits block-level children
    # nested inside an inline <a> into separate elements, so title/desc must be
    # inline elements (display:block via CSS) to stay inside one anchor.
    return (
        f'<a class="nav-tile" href="{href}" target="_self">'
        f'<span class="nav-tile-title">{title} <span class="nav-tile-arrow">&rarr;</span></span>'
        f'<span class="nav-tile-desc">{desc}</span>'
        f"</a>"
    )
