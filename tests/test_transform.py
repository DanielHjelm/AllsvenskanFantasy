"""Tests for raw-JSON -> DB-row transforms. Small hand-crafted fixtures shaped like the
real API responses documented in DATA_SOURCES.md, not the full real payloads.
"""
from allsvenskan_fantasy.ingest import transform


def test_transform_teams():
    bootstrap = {"teams": [{"id": 1, "code": 993, "name": "Malmö FF", "short_name": "MFF", "strength": None}]}
    rows = transform.transform_teams(bootstrap, ingested_at="2026-01-01T00:00:00+00:00")
    assert rows == [
        {
            "id": 1, "code": 993, "name": "Malmö FF", "short_name": "MFF",
            "strength": None, "updated_at": "2026-01-01T00:00:00+00:00",
        }
    ]


def test_transform_gameweeks_coerces_booleans_to_int():
    bootstrap = {
        "events": [
            {
                "id": 13, "name": "Omgång 13", "deadline_time": "2026-07-17T16:55:00Z",
                "finished": True, "data_checked": True, "is_current": True, "is_next": False,
                "average_entry_score": 60, "highest_score": 119,
            }
        ]
    }
    rows = transform.transform_gameweeks(bootstrap, ingested_at="2026-01-01T00:00:00+00:00")
    row = rows[0]
    assert row["finished"] == 1
    assert row["is_current"] == 1
    assert row["is_next"] == 0
    assert isinstance(row["finished"], int)


def test_transform_players_converts_string_numerics_to_float():
    bootstrap = {
        "elements": [
            {
                "id": 1, "code": 111782, "first_name": "Robin", "second_name": "Olsen",
                "web_name": "Olsen", "team": 1, "element_type": 1, "now_cost": 59,
                "status": "a", "news": "", "chance_of_playing_next_round": 100,
                "total_points": 35, "form": "5.3", "points_per_game": "5.8",
                "selected_by_percent": "1.9", "minutes": 540, "birth_date": None,
                "opta_code": "p111782", "removed": False,
            }
        ]
    }
    rows = transform.transform_players(bootstrap, ingested_at="2026-01-01T00:00:00+00:00")
    row = rows[0]
    assert row["form"] == 5.3
    assert isinstance(row["form"], float)
    assert row["selected_by_percent"] == 1.9
    assert row["removed"] == 0


def test_transform_players_handles_missing_optional_numeric_string():
    bootstrap = {
        "elements": [
            {
                "id": 2, "code": 1, "first_name": "A", "second_name": "B", "web_name": "AB",
                "team": 1, "element_type": 4, "now_cost": 45, "status": "i", "news": "Skadad",
                "chance_of_playing_next_round": 0, "total_points": 0, "form": "",
                "points_per_game": "0.0", "selected_by_percent": "0.1", "minutes": 0,
                "birth_date": None, "opta_code": None, "removed": False,
            }
        ]
    }
    rows = transform.transform_players(bootstrap)
    assert rows[0]["form"] is None  # empty string, not 0.0 -- distinguishes "no data" from "zero form"


def test_transform_player_gameweek_stats_maps_history_rows():
    player_id = 1
    element_summary = {
        "history": [
            {
                "round": 1, "fixture": 5, "opponent_team": 25, "was_home": False,
                "kickoff_time": "2026-04-05T14:30:00Z", "total_points": 5, "minutes": 90,
                "goals_scored": 0, "assists": 0, "clean_sheets": 0, "goals_conceded": 1,
                "penalties_saved": 0, "penalties_missed": 0, "yellow_cards": 0, "red_cards": 0,
                "saves": 6, "own_goals": 0, "attacking_bonus": 0, "defending_bonus": 0,
                "winning_goals": 0, "key_passes": 0, "clearances_blocks_interceptions": 15,
                "value": 60, "selected": 896, "transfers_in": 0, "transfers_out": 0,
                "transfers_balance": 0,
            }
        ]
    }
    rows = transform.transform_player_gameweek_stats(player_id, element_summary, ingested_at="t")
    assert len(rows) == 1
    row = rows[0]
    assert row["player_id"] == 1
    assert row["round"] == 1
    assert row["fixture_id"] == 5
    assert row["was_home"] == 0
    assert row["clearances_blocks_interceptions"] == 15
    assert row["value"] == 60


def test_transform_player_gameweek_stats_empty_history():
    assert transform.transform_player_gameweek_stats(1, {"history": []}) == []
    assert transform.transform_player_gameweek_stats(1, {}) == []


def test_transform_advanced_stats_flattens_match_data():
    gw_data = {
        "hydra:member": [
            {
                "match": {"id": 7298, "gameweek": 13},
                "matchData": [
                    {
                        "PlayerTeam": {"player": {"id": 15223, "Name": "F. Ottosson"}},
                        "xgShot": 0.12,
                        "xgAssist": 0.0,
                        "keyPasses": 1,
                        "minutesOnField": 90,
                        "lineup": True,
                        "bench": False,
                    },
                    {
                        # a matchData entry with no player id should be skipped, not crash
                        "PlayerTeam": {"player": {}},
                        "xgShot": 0,
                    },
                ],
            }
        ]
    }
    rows = transform.transform_advanced_stats(gw_data, season_name="2026", ingested_at="t")
    assert len(rows) == 1
    row = rows[0]
    assert row["bolldata_player_id"] == 15223
    assert row["bolldata_match_id"] == 7298
    assert row["gameweek"] == 13
    assert row["xg_shot"] == 0.12
    assert row["lineup"] == 1
    assert row["bench"] == 0


def test_transform_advanced_stats_missing_fields_become_none():
    gw_data = {
        "hydra:member": [
            {
                "match": {"id": 1, "gameweek": 1},
                "matchData": [{"PlayerTeam": {"player": {"id": 99}}}],
            }
        ]
    }
    rows = transform.transform_advanced_stats(gw_data, season_name="2026")
    assert rows[0]["xg_shot"] is None
    assert rows[0]["key_passes"] is None


def test_transform_squad_picks():
    picks_data = {
        "picks": [
            {"element": 306, "position": 1, "multiplier": 1, "is_captain": False, "is_vice_captain": False},
            {"element": 69, "position": 10, "multiplier": 3, "is_captain": True, "is_vice_captain": False},
        ]
    }
    rows = transform.transform_squad_picks(11588, 13, picks_data, ingested_at="t")
    assert len(rows) == 2
    assert rows[1]["is_captain"] == 1
    assert rows[1]["multiplier"] == 3
    assert rows[0]["entry_id"] == 11588
    assert rows[0]["gameweek"] == 13


def test_transform_price_and_ownership_snapshots_skip_missing_values():
    bootstrap = {
        "elements": [
            {"id": 1, "now_cost": 59, "selected_by_percent": "1.9"},
            {"id": 2, "now_cost": None, "selected_by_percent": "0.0"},
        ]
    }
    price_rows = transform.transform_price_snapshot(bootstrap, recorded_at="t")
    ownership_rows = transform.transform_ownership_snapshot(bootstrap, recorded_at="t")
    assert len(price_rows) == 1  # player 2 has no now_cost
    assert price_rows[0]["player_id"] == 1
    assert len(ownership_rows) == 2
    assert ownership_rows[1]["selected_by_percent"] == 0.0
