"""Tests for the team-strength/difficulty calculation and the form-window aggregation --
the two pieces of real logic in the dashboard query layer.
"""
import sqlite3

import pytest

from allsvenskan_fantasy.dashboard.queries import (
    get_player_advanced_totals_df,
    get_player_form_df,
    get_team_strength_df,
)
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


def _insert_player(conn, player_id, team_id=1):
    conn.execute(
        "INSERT OR IGNORE INTO teams (id, name, short_name, updated_at) VALUES (?, 'T', 'T', 't')", (team_id,)
    )
    conn.execute(
        "INSERT INTO players (id, web_name, team_id, element_type, updated_at) VALUES (?, 'P', ?, 3, 't')",
        (player_id, team_id),
    )


def _insert_gws(conn, rounds):
    conn.executemany(
        "INSERT OR IGNORE INTO gameweeks (id, name, finished, updated_at) VALUES (?, ?, 1, 't')",
        [(r, f"GW{r}") for r in rounds],
    )


def _insert_pgs(conn, player_id, round_, points, minutes):
    conn.execute(
        "INSERT INTO player_gameweek_stats (player_id, round, total_points, minutes, ingested_at) "
        "VALUES (?, ?, ?, ?, 't')",
        (player_id, round_, points, minutes),
    )


class TestPlayerFormWindow:
    def test_whole_season_averages_all_gameweeks(self, conn):
        _insert_player(conn, 1)
        _insert_gws(conn, [1, 2, 3])
        for r, pts, mins in [(1, 2, 90), (2, 8, 90), (3, 5, 90)]:
            _insert_pgs(conn, 1, r, pts, mins)
        conn.commit()

        df = get_player_form_df(conn, "season", None).set_index("player_id")
        assert df.loc[1, "points_total"] == 15
        assert df.loc[1, "points_per_game"] == pytest.approx(5.0)
        assert df.loc[1, "games"] == 3

    def test_last_n_gameweeks_includes_zero_point_absences(self, conn):
        # player missed round 3 entirely (injured) -- team still played, so the row
        # exists with 0 points/0 minutes, and 'gameweeks' mode must still count it.
        _insert_player(conn, 1)
        _insert_gws(conn, [1, 2, 3])
        _insert_pgs(conn, 1, 1, 10, 90)
        _insert_pgs(conn, 1, 2, 10, 90)
        _insert_pgs(conn, 1, 3, 0, 0)
        conn.commit()

        df = get_player_form_df(conn, "gameweeks", 2).set_index("player_id")
        assert df.loc[1, "games"] == 2
        assert df.loc[1, "points_total"] == 10  # rounds 2 and 3 only
        assert df.loc[1, "points_per_game"] == pytest.approx(5.0)

    def test_games_played_mode_skips_absences(self, conn):
        _insert_player(conn, 1)
        _insert_gws(conn, [1, 2, 3])
        _insert_pgs(conn, 1, 1, 10, 90)
        _insert_pgs(conn, 1, 2, 10, 90)
        _insert_pgs(conn, 1, 3, 0, 0)  # didn't play -- must be skipped, not counted
        conn.commit()

        df = get_player_form_df(conn, "games_played", 2).set_index("player_id")
        assert df.loc[1, "games"] == 2
        assert df.loc[1, "points_total"] == 20  # rounds 1 and 2, round 3 excluded
        assert df.loc[1, "points_per_game"] == pytest.approx(10.0)

    def test_empty_table_returns_empty_frame_not_error(self, conn):
        df = get_player_form_df(conn, "season", None)
        assert df.empty
        assert list(df.columns) == ["player_id", "points_total", "points_per_game", "minutes_total", "games"]


class TestAdvancedStatsWindow:
    def _insert_adv(self, conn, bolldata_id, player_id, gw, xg, minutes):
        conn.execute(
            "INSERT INTO player_advanced_stats "
            "(bolldata_player_id, bolldata_match_id, season_name, gameweek, player_id, xg_shot, "
            "minutes_on_field, ingested_at) VALUES (?, ?, '2026', ?, ?, ?, ?, 't')",
            (bolldata_id, gw, gw, player_id, xg, minutes),
        )

    def test_xg_windowed_by_last_n_gameweeks(self, conn):
        _insert_player(conn, 1)
        for gw, xg, mins in [(1, 0.3, 90), (2, 0.5, 90), (3, 0.2, 90)]:
            self._insert_adv(conn, bolldata_id=900, player_id=1, gw=gw, xg=xg, minutes=mins)
        conn.commit()

        season = get_player_advanced_totals_df(conn, "season", None).set_index("player_id")
        assert season.loc[1, "xg"] == pytest.approx(1.0)

        last_two = get_player_advanced_totals_df(conn, "gameweeks", 2).set_index("player_id")
        assert last_two.loc[1, "xg"] == pytest.approx(0.7)  # gws 2 and 3 only

    def test_unmatched_players_excluded(self, conn):
        # player_id NULL -- not yet reconciled to a fantasy player, must not appear
        conn.execute(
            "INSERT INTO player_advanced_stats "
            "(bolldata_player_id, bolldata_match_id, season_name, gameweek, player_id, xg_shot, ingested_at) "
            "VALUES (999, 1, '2026', 1, NULL, 0.5, 't')"
        )
        conn.commit()
        df = get_player_advanced_totals_df(conn, "season", None)
        assert df.empty
