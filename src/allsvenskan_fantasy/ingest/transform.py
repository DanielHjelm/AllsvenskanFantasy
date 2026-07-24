"""Pure functions: raw source JSON -> DB row dicts. No network, no DB connection.

Kept separate from upsert.py so these can be unit tested directly against fixture
JSON (see tests/test_transform.py) without needing a live API or a database.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    return float(value)


def transform_teams(bootstrap: dict, ingested_at: str | None = None) -> list[dict]:
    ingested_at = ingested_at or now_iso()
    return [
        {
            "id": t["id"],
            "code": t.get("code"),
            "name": t["name"],
            "short_name": t.get("short_name"),
            "strength": t.get("strength"),
            "updated_at": ingested_at,
        }
        for t in bootstrap["teams"]
    ]


def transform_gameweeks(bootstrap: dict, ingested_at: str | None = None) -> list[dict]:
    ingested_at = ingested_at or now_iso()
    return [
        {
            "id": e["id"],
            "name": e["name"],
            "deadline_time": e.get("deadline_time"),
            "finished": int(bool(e.get("finished"))),
            "data_checked": int(bool(e.get("data_checked"))),
            "is_current": int(bool(e.get("is_current"))),
            "is_next": int(bool(e.get("is_next"))),
            "average_entry_score": e.get("average_entry_score"),
            "highest_score": e.get("highest_score"),
            "updated_at": ingested_at,
        }
        for e in bootstrap["events"]
    ]


def transform_players(bootstrap: dict, ingested_at: str | None = None) -> list[dict]:
    ingested_at = ingested_at or now_iso()
    return [
        {
            "id": p["id"],
            "code": p.get("code"),
            "first_name": p.get("first_name"),
            "second_name": p.get("second_name"),
            "web_name": p["web_name"],
            "team_id": p["team"],
            "element_type": p["element_type"],
            "now_cost": p.get("now_cost"),
            "status": p.get("status"),
            "news": p.get("news"),
            "chance_of_playing_next_round": p.get("chance_of_playing_next_round"),
            "total_points": p.get("total_points"),
            "form": _to_float(p.get("form")),
            "points_per_game": _to_float(p.get("points_per_game")),
            "selected_by_percent": _to_float(p.get("selected_by_percent")),
            "minutes": p.get("minutes"),
            "birth_date": p.get("birth_date"),
            "opta_code": p.get("opta_code"),
            "removed": int(bool(p.get("removed"))),
            "updated_at": ingested_at,
        }
        for p in bootstrap["elements"]
    ]


def transform_fixtures(fixtures: list[dict], ingested_at: str | None = None) -> list[dict]:
    ingested_at = ingested_at or now_iso()
    return [
        {
            "id": f["id"],
            "event": f.get("event"),
            "team_h": f["team_h"],
            "team_a": f["team_a"],
            "team_h_score": f.get("team_h_score"),
            "team_a_score": f.get("team_a_score"),
            "kickoff_time": f.get("kickoff_time"),
            "finished": int(bool(f.get("finished"))),
            "minutes": f.get("minutes"),
            "updated_at": ingested_at,
        }
        for f in fixtures
    ]


_PGS_STAT_FIELDS = [
    "goals_scored", "assists", "clean_sheets", "goals_conceded", "penalties_saved",
    "penalties_missed", "yellow_cards", "red_cards", "saves", "own_goals",
    "attacking_bonus", "defending_bonus", "winning_goals", "key_passes",
    "clearances_blocks_interceptions",
]


def transform_player_gameweek_stats(
    player_id: int, element_summary: dict, ingested_at: str | None = None
) -> list[dict]:
    """From element-summary/{id}/'s `history` list (per-fixture actual results)."""
    ingested_at = ingested_at or now_iso()
    rows = []
    for h in element_summary.get("history", []):
        row = {
            "player_id": player_id,
            "round": h["round"],
            "fixture_id": h.get("fixture"),
            "opponent_team": h.get("opponent_team"),
            "was_home": int(bool(h.get("was_home"))),
            "kickoff_time": h.get("kickoff_time"),
            "total_points": h.get("total_points"),
            "minutes": h.get("minutes"),
            "value": h.get("value"),
            "selected": h.get("selected"),
            "transfers_in": h.get("transfers_in"),
            "transfers_out": h.get("transfers_out"),
            "transfers_balance": h.get("transfers_balance"),
            "ingested_at": ingested_at,
        }
        for field in _PGS_STAT_FIELDS:
            row[field] = h.get(field)
        rows.append(row)
    return rows


_ADV_STAT_FIELDS = {
    "minutes_on_field": "minutesOnField",
    "lineup": "lineup",
    "bench": "bench",
    "xg_shot": "xgShot",
    "xg_assist": "xgAssist",
    "post_shot_xg": "postShotXG",
    "goals": "goals",
    "assists": "assists",
    "key_passes": "keyPasses",
    "shot_assists": "shotAssists",
    "shots": "shots",
    "shots_on_target": "shotsOnTarget",
    "shots_blocked": "shotsBlocked",
    "interceptions": "interceptions",
    "recoveries": "recoveries",
    "sliding_tackles": "slidingTackles",
    "successful_sliding_tackles": "successfulSlidingTackles",
    "defensive_duels": "defensiveDuels",
    "defensive_duels_won": "defensiveDuelsWon",
    "aerial_duels": "aerialDuels",
    "aerial_duels_won": "aerialDuelsWon",
    "offensive_index": "offensiveIndex",
    "defensive_index": "defensiveIndex",
    "progressive_passes": "progressivePasses",
    "progressive_run": "progressiveRun",
    "touch_in_box": "touchInBox",
    "passes_to_penalty_area": "passesToPenaltyArea",
    "crosses": "crosses",
    "dribbles": "dribbles",
    "passes": "passes",
    "successful_passes": "successfulPasses",
}
_ADV_BOOL_FIELDS = {"lineup", "bench"}


def transform_advanced_stats(
    gw_player_stats: dict, season_name: str, ingested_at: str | None = None
) -> list[dict]:
    """From bolldata.se's matches/player/stats?gameweek=N response.

    Returns rows keyed by bolldata_player_id -- player_id (Fantasy Allsvenskan id) is
    filled in later by the reconciliation step, not here.
    """
    ingested_at = ingested_at or now_iso()
    rows = []
    for match_entry in gw_player_stats.get("hydra:member", []):
        match = match_entry.get("match", {})
        gameweek = match.get("gameweek")
        for p in match_entry.get("matchData", []):
            player = p.get("PlayerTeam", {}).get("player", {})
            if not player.get("id"):
                continue
            row = {
                "bolldata_player_id": player["id"],
                "bolldata_match_id": match.get("id"),
                "season_name": season_name,
                "gameweek": gameweek,
                "ingested_at": ingested_at,
            }
            for db_field, src_field in _ADV_STAT_FIELDS.items():
                value = p.get(src_field)
                if db_field in _ADV_BOOL_FIELDS and value is not None:
                    value = int(bool(value))
                row[db_field] = value
            rows.append(row)
    return rows


def transform_squad_picks(
    entry_id: int, gameweek: int, picks_data: dict, ingested_at: str | None = None
) -> list[dict]:
    ingested_at = ingested_at or now_iso()
    return [
        {
            "entry_id": entry_id,
            "gameweek": gameweek,
            "player_id": pick["element"],
            "squad_position": pick.get("position"),
            "multiplier": pick.get("multiplier"),
            "is_captain": int(bool(pick.get("is_captain"))),
            "is_vice_captain": int(bool(pick.get("is_vice_captain"))),
            "ingested_at": ingested_at,
        }
        for pick in picks_data.get("picks", [])
    ]


def transform_price_snapshot(bootstrap: dict, recorded_at: str | None = None) -> list[dict]:
    recorded_at = recorded_at or now_iso()
    return [
        {"player_id": p["id"], "recorded_at": recorded_at, "price": p["now_cost"]}
        for p in bootstrap["elements"]
        if p.get("now_cost") is not None
    ]


def transform_ownership_snapshot(bootstrap: dict, recorded_at: str | None = None) -> list[dict]:
    recorded_at = recorded_at or now_iso()
    rows = []
    for p in bootstrap["elements"]:
        pct = _to_float(p.get("selected_by_percent"))
        if pct is not None:
            rows.append({"player_id": p["id"], "recorded_at": recorded_at, "selected_by_percent": pct})
    return rows
