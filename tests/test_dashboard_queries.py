"""Tests for the team-strength/difficulty calculation -- the one piece of real logic
in the dashboard query layer (goal-difference math, qcut edge cases).
"""
import sqlite3

import pytest

from allsvenskan_fantasy.dashboard.queries import get_team_strength_df
from allsvenskan_fantasy.db.connection import init_schema


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    init_schema(c)
    yield c
    c.close()


def _insert_team(conn, team_id, name, bolldata_team_id):
    conn.execute(
        "INSERT INTO teams (id, name, short_name, bolldata_team_id, updated_at) VALUES (?, ?, ?, ?, 't')",
        (team_id, name, name[:3].upper(), bolldata_team_id),
    )
    conn.execute(
        "INSERT OR IGNORE INTO gameweeks (id, name, finished, updated_at) VALUES (1, 'GW1', 1, 't')"
    )


def _insert_fixture(conn, fid, team_h, team_a, h_score, a_score, finished=1):
    conn.execute(
        "INSERT INTO fixtures (id, event, team_h, team_a, team_h_score, team_a_score, finished, updated_at) "
        "VALUES (?, 1, ?, ?, ?, ?, ?, 't')",
        (fid, team_h, team_a, h_score, a_score, finished),
    )


def test_only_active_teams_included(conn):
    _insert_team(conn, 1, "Active", 100)
    _insert_team(conn, 2, "Inactive", None)  # no bolldata_team_id -> not this season
    conn.commit()

    df = get_team_strength_df(conn)
    assert set(df["team_id"]) == {1}


def test_goal_difference_per_game_computed_correctly(conn):
    _insert_team(conn, 1, "TeamA", 100)
    _insert_team(conn, 2, "TeamB", 200)
    _insert_fixture(conn, 1, team_h=1, team_a=2, h_score=3, a_score=1)  # TeamA +2, TeamB -2
    _insert_fixture(conn, 2, team_h=2, team_a=1, h_score=0, a_score=0)  # draw
    conn.commit()

    df = get_team_strength_df(conn).set_index("team_id")
    assert df.loc[1, "played"] == 2
    assert df.loc[1, "goals_for"] == 3
    assert df.loc[1, "goals_against"] == 1
    assert df.loc[1, "gd_per_game"] == pytest.approx(1.0)
    assert df.loc[2, "gd_per_game"] == pytest.approx(-1.0)


def test_team_with_no_finished_fixtures_does_not_crash(conn):
    _insert_team(conn, 1, "NoGames", 100)
    conn.commit()
    df = get_team_strength_df(conn).set_index("team_id")
    assert df.loc[1, "played"] == 0
    assert df.loc[1, "gd_per_game"] == 0.0


def test_unfinished_fixtures_excluded_from_strength(conn):
    _insert_team(conn, 1, "TeamA", 100)
    _insert_team(conn, 2, "TeamB", 200)
    _insert_fixture(conn, 1, team_h=1, team_a=2, h_score=5, a_score=0, finished=0)
    conn.commit()
    df = get_team_strength_df(conn).set_index("team_id")
    assert df.loc[1, "played"] == 0


def test_no_active_teams_returns_empty_frame_with_expected_columns(conn):
    df = get_team_strength_df(conn)
    assert df.empty
    assert "difficulty" in df.columns
