"""DB -> pandas DataFrame queries for the dashboard. No Streamlit imports here, so these
are usable/testable independent of the UI layer.
"""
from __future__ import annotations

import sqlite3

import pandas as pd

POSITION_LABELS = {1: "GKP", 2: "DEF", 3: "MID", 4: "FWD"}

STATUS_LABELS = {
    "a": "Available",
    "i": "Injured",
    "d": "Doubtful",
    "s": "Suspended",
    "u": "Unavailable",
    "n": "Not registered",
}


def _display_name(first_name: str | None, second_name: str | None, web_name: str) -> str:
    """One combined name field, 'R. Ure' style -- first initial + surname, falling
    back to web_name when either part is missing (matches how fantasyguiden.se and
    similar sites display names, rather than splitting first/last into columns).
    """
    first_name, second_name = (first_name or "").strip(), (second_name or "").strip()
    if first_name and second_name:
        return f"{first_name[0]}. {second_name}"
    return second_name or first_name or web_name


def _apply_window(rows: pd.DataFrame, window_mode: str, n: int | None, minutes_col: str) -> pd.DataFrame:
    """Shared windowing rule for both player_gameweek_stats and player_advanced_stats:
    'games_played' first drops rows where the player didn't feature at all, then both
    modes keep each player's last N rows (rows must already be ordered chronologically
    per player -- see the ORDER BY in each caller's query).
    """
    if window_mode == "games_played":
        rows = rows[rows[minutes_col] > 0]
    if window_mode != "season" and n is not None:
        rows = rows.groupby("player_id", group_keys=False).tail(n)
    return rows


def get_player_form_df(
    conn: sqlite3.Connection, window_mode: str = "season", n: int | None = None
) -> pd.DataFrame:
    """Points/minutes within a window, computed from actual gameweek results rather
    than relying on the Fantasy Allsvenskan API's own (fixed-window) `form` and
    `points_per_game` fields, so the dashboard's window selector actually changes them.

    window_mode: 'gameweeks' (last N calendar gameweeks, including 0-point rows for
    games the player's team played but they didn't feature in) or 'games_played'
    (last N gameweeks the player actually had minutes in, skipping absences) or
    'season' (n is ignored, whole season).
    """
    rows = pd.read_sql_query(
        "SELECT player_id, round, total_points, minutes FROM player_gameweek_stats ORDER BY player_id, round",
        conn,
    )
    empty_cols = ["player_id", "points_total", "points_per_game", "minutes_total", "games"]
    if rows.empty:
        return pd.DataFrame(columns=empty_cols)

    rows = _apply_window(rows, window_mode, n, "minutes")
    if rows.empty:
        return pd.DataFrame(columns=empty_cols)

    agg = rows.groupby("player_id").agg(
        points_total=("total_points", "sum"),
        points_per_game=("total_points", "mean"),
        minutes_total=("minutes", "sum"),
        games=("round", "count"),
    )
    return agg.reset_index()


def get_player_advanced_totals_df(
    conn: sqlite3.Connection, window_mode: str = "season", n: int | None = None
) -> pd.DataFrame:
    """xG/xA within a window, aggregated from bolldata.se match data (see
    DATA_SOURCES.md). Only players successfully reconciled to a bolldata_player_id
    will have rows here -- that's an expected coverage gap, not a bug.
    """
    rows = pd.read_sql_query(
        """
        SELECT player_id, gameweek, xg_shot, xg_assist, minutes_on_field
        FROM player_advanced_stats
        WHERE player_id IS NOT NULL
        ORDER BY player_id, gameweek
        """,
        conn,
    )
    if rows.empty:
        return pd.DataFrame(columns=["player_id", "xg", "xa"])

    rows = _apply_window(rows, window_mode, n, "minutes_on_field")
    if rows.empty:
        return pd.DataFrame(columns=["player_id", "xg", "xa"])

    agg = rows.groupby("player_id").agg(xg=("xg_shot", "sum"), xa=("xg_assist", "sum")).reset_index()
    # sqlite3/pandas can leave these as object dtype with Python None (rather than
    # float NaN) when every summed row happened to be NULL -- force real floats so
    # missing values render as blank, not the literal string "None", downstream.
    agg["xg"] = pd.to_numeric(agg["xg"], errors="coerce")
    agg["xa"] = pd.to_numeric(agg["xa"], errors="coerce")
    return agg


def get_player_explorer_df(
    conn: sqlite3.Connection, form_window_mode: str = "season", form_window_n: int | None = None
) -> pd.DataFrame:
    df = pd.read_sql_query(
        """
        SELECT
            p.id, p.web_name, p.first_name, p.second_name,
            t.id AS team_id, t.name AS team_name, t.short_name AS team_short,
            p.element_type, p.now_cost, p.status, p.news,
            p.chance_of_playing_next_round, p.selected_by_percent
        FROM players p
        JOIN teams t ON t.id = p.team_id
        WHERE p.removed = 0
        """,
        conn,
    )
    df["position"] = df["element_type"].map(POSITION_LABELS)
    df["price_m"] = df["now_cost"] / 10.0
    df["availability"] = df["status"].map(STATUS_LABELS).fillna(df["status"])
    df["name"] = [
        _display_name(fn, sn, wn) for fn, sn, wn in zip(df["first_name"], df["second_name"], df["web_name"])
    ]

    # Points, minutes, xG and xA all come from the selected window, not season totals
    # -- so switching the window control actually changes every one of these columns.
    form = get_player_form_df(conn, form_window_mode, form_window_n)
    df = df.merge(form, left_on="id", right_on="player_id", how="left")
    df["points_per_game"] = df["points_per_game"].round(1)
    df["points_total"] = df["points_total"].fillna(0).astype(int)
    df["minutes_total"] = df["minutes_total"].fillna(0).astype(int)
    df["games"] = df["games"].fillna(0).astype(int)
    df["minutes_per_game"] = (df["minutes_total"] / df["games"].replace(0, float("nan"))).round(0)

    advanced = get_player_advanced_totals_df(conn, form_window_mode, form_window_n)
    df = df.merge(advanced, left_on="id", right_on="player_id", how="left", suffixes=("", "_adv"))
    return df


def get_active_team_ids(conn: sqlite3.Connection) -> list[int]:
    """The 16 teams actually competing this season (see DATA_SOURCES.md -- Fantasy
    Allsvenskan's team list includes historical/inactive teams; reconciliation with
    bolldata.se already filtered down to the real 16, reuse that here).
    """
    rows = conn.execute("SELECT id FROM teams WHERE bolldata_team_id IS NOT NULL").fetchall()
    return [r["id"] for r in rows]


def get_team_strength_df(conn: sqlite3.Connection) -> pd.DataFrame:
    """Simple descriptive-stats strength rating per team from finished fixtures this
    season: goal difference per game, ranked into a 1-5 difficulty scale (5 = toughest
    opponent). This is intentionally simple for the Phase 3 raw-stats dashboard -- the
    ML phase can replace it with a proper Elo/strength model.
    """
    active_ids = get_active_team_ids(conn)
    if not active_ids:
        return pd.DataFrame(
            columns=["team_id", "team_name", "played", "goals_for", "goals_against", "gd_per_game", "difficulty"]
        )
    placeholders = ",".join("?" * len(active_ids))
    fixtures = pd.read_sql_query(
        f"""
        SELECT team_h, team_a, team_h_score, team_a_score
        FROM fixtures
        WHERE finished = 1 AND team_h IN ({placeholders}) AND team_a IN ({placeholders})
        """,
        conn,
        params=active_ids + active_ids,
    )

    rows = []
    for team_id in active_ids:
        home = fixtures[fixtures["team_h"] == team_id]
        away = fixtures[fixtures["team_a"] == team_id]
        played = len(home) + len(away)
        goals_for = home["team_h_score"].sum() + away["team_a_score"].sum()
        goals_against = home["team_a_score"].sum() + away["team_h_score"].sum()
        rows.append({"team_id": team_id, "played": played, "goals_for": goals_for, "goals_against": goals_against})

    strength = pd.DataFrame(rows)
    strength["gd_per_game"] = (strength["goals_for"] - strength["goals_against"]) / strength["played"].replace(0, pd.NA)
    strength["gd_per_game"] = strength["gd_per_game"].fillna(0.0)

    # Rank into a 1-5 difficulty scale (5 = strongest/toughest opponent), quantile-based
    # so it stays meaningful regardless of how many games have been played so far.
    try:
        strength["difficulty"] = pd.qcut(strength["gd_per_game"], 5, labels=[1, 2, 3, 4, 5], duplicates="drop")
        strength["difficulty"] = strength["difficulty"].astype(int)
    except ValueError:
        # too few distinct values this early in the season to form 5 bins
        strength["difficulty"] = 3

    teams = pd.read_sql_query("SELECT id AS team_id, name AS team_name, short_name AS team_short FROM teams", conn)
    return strength.merge(teams, on="team_id", how="left")


def get_upcoming_fixtures_df(conn: sqlite3.Connection, n_gameweeks: int = 5) -> pd.DataFrame:
    """Each active team's next N gameweeks of fixtures, with an opponent difficulty
    rating (see get_team_strength_df) and home/away.
    """
    active_ids = get_active_team_ids(conn)
    strength = get_team_strength_df(conn)
    difficulty_by_team = dict(zip(strength["team_id"], strength["difficulty"]))
    team_names = dict(zip(strength["team_id"], strength["team_short"]))

    next_gw_row = conn.execute("SELECT id FROM gameweeks WHERE is_next = 1").fetchone()
    if next_gw_row is None:
        next_gw_row = conn.execute("SELECT MIN(id) AS id FROM gameweeks WHERE finished = 0").fetchone()
    if next_gw_row is None or next_gw_row["id"] is None:
        return pd.DataFrame(columns=["team_id", "team_short", "round", "opponent_short", "was_home", "difficulty"])
    start_gw = next_gw_row["id"]

    placeholders = ",".join("?" * len(active_ids))
    fixtures = pd.read_sql_query(
        f"""
        SELECT event AS round, team_h, team_a
        FROM fixtures
        WHERE event >= ? AND event < ? AND (team_h IN ({placeholders}) OR team_a IN ({placeholders}))
        ORDER BY event
        """,
        conn,
        params=[start_gw, start_gw + n_gameweeks] + active_ids + active_ids,
    )

    rows = []
    for _, f in fixtures.iterrows():
        for team_id, opponent_id, was_home in ((f["team_h"], f["team_a"], True), (f["team_a"], f["team_h"], False)):
            if team_id not in active_ids:
                continue
            rows.append(
                {
                    "team_id": team_id,
                    "team_short": team_names.get(team_id, "?"),
                    "round": f["round"],
                    "opponent_short": team_names.get(opponent_id, "?"),
                    "was_home": was_home,
                    "difficulty": difficulty_by_team.get(opponent_id, 3),
                }
            )
    return pd.DataFrame(rows)
