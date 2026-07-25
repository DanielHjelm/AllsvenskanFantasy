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


# Continuous gradient, muted enough for a dark background. Three earlier attempts
# missed: a bright fully-saturated gradient made anything above-average glow neon
# green; a discrete quintile-rank version collapsed magnitude entirely (an 8.8 and a
# 3.2 both landed in the "top 20% by rank" bucket, since there's a long tail of
# near-zero fringe players); a percentile-clipped (5th-95th) value scale over-clipped
# the top for this specific right-skewed stat distribution (median pts/game 1.4, but
# max a legitimate 8.8) -- everyone above the 95th percentile (~4.5) clamped to the
# same full green. This uses the column's actual min/max, unclipped: two players who
# scored similarly look similar, two who didn't, don't, and most players correctly
# read as below-average-red since most players' actual returns genuinely are modest.
_HEAT_RED = (122, 58, 52)
_HEAT_NEUTRAL = (22, 36, 30)  # close to pitch-elevated, keeps mid-range values quiet
_HEAT_GREEN = (52, 110, 74)


def _lerp(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> str:
    r = round(a[0] + (b[0] - a[0]) * t)
    g = round(a[1] + (b[1] - a[1]) * t)
    b_ = round(a[2] + (b[2] - a[2]) * t)
    return f"rgb({r},{g},{b_})"


def heat_color(t: float) -> str:
    """t in [0,1] (this value's position between the column's robust low/high),
    0=worst .. 0.5=middle-of-range .. 1=best.
    """
    if pd.isna(t):
        return ""
    if t <= 0.5:
        return _lerp(_HEAT_NEUTRAL, _HEAT_RED, (0.5 - t) / 0.5)
    return _lerp(_HEAT_NEUTRAL, _HEAT_GREEN, (t - 0.5) / 0.5)


def heat_style_column(series: pd.Series) -> list[str]:
    """For use with pandas Styler.apply(heat_style_column, subset=[...]): scales
    values by their position between the column's actual min and max (not rank) and
    returns a background-color per cell. NaN and columns with too little spread
    (common in small windows, e.g. many players tied at 0 minutes) fall back to no
    styling rather than raising.
    """
    numeric = pd.to_numeric(series, errors="coerce")
    valid = numeric.dropna()
    if len(valid) < 5:
        return ["" for _ in series]
    lo, hi = valid.min(), valid.max()
    if hi <= lo:
        return ["" for _ in series]
    scaled = ((numeric - lo) / (hi - lo)).clip(0, 1)
    return [f"background-color: {heat_color(t)}; color: {CHALK};" if pd.notna(t) else "" for t in scaled]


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
