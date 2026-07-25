"""Reconcile Fantasy Allsvenskan identities with bolldata.se identities.

No shared ID exists between the two sources (see DATA_SOURCES.md). Two separate
reconciliation problems:

1. Teams: Fantasy Allsvenskan's `teams` list has 32 historical entries with no division
   marker; the actual 16 competing clubs are whichever team IDs appear in `fixtures`.
   Those 16 match bolldata.se's 16 teams by name, except one abbreviation ("BP" vs.
   "Brommapojkarna") that needs a manual alias.
2. Players: matched by normalized name within a team, since bolldata only covers this
   season's 16 Allsvenskan clubs -- a Fantasy Allsvenskan player on a non-Allsvenskan-
   this-season team (e.g. a team relegated in a prior season, if such players remain
   selectable) will never have a bolldata match, which is expected, not a bug.
"""
from __future__ import annotations

import re
import unicodedata

from rapidfuzz import fuzz

# Name mismatches between the two sources that aren't fuzzy-matchable (abbreviation,
# not misspelling). Extend this if new seasons reveal more.
TEAM_NAME_ALIASES = {
    "bp": "brommapojkarna",
}

AUTO_MATCH_CONFIDENCE_THRESHOLD = 85.0


def normalize_name(name: str) -> str:
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", name.lower())


def match_teams(fantasy_teams: list[dict], fixture_team_ids: set[int], bolldata_teams: list[dict]) -> dict[int, dict]:
    """Returns {fantasy_team_id: bolldata_team_dict} for the current season's 16 clubs only.

    fantasy_teams: rows from bootstrap['teams']. fixture_team_ids: distinct team_h/team_a
    values from bootstrap['fixtures'] (identifies which 16 of the 32 listed teams are
    actually playing this season). bolldata_teams: bolldata.se team-advanced hydra:member list.
    """
    bd_by_name = {}
    for t in bolldata_teams:
        bd_by_name[normalize_name(t["Name"])] = t
        bd_by_name[normalize_name(t["OfficialName"])] = t

    result: dict[int, dict] = {}
    for t in fantasy_teams:
        if t["id"] not in fixture_team_ids:
            continue
        key = normalize_name(t["name"])
        key = TEAM_NAME_ALIASES.get(key, key)
        match = bd_by_name.get(key)
        if match:
            result[t["id"]] = match
    return result


def build_bolldata_player_index(bolldata_team_advanced: list[dict]) -> list[dict]:
    """Flattens team-advanced's nested players[] into a flat list with team context."""
    flat = []
    for team in bolldata_team_advanced:
        for p in team.get("players", []):
            flat.append(
                {
                    "bolldata_player_id": p["playerId"],
                    "bolldata_team_id": team["id"],
                    "name": p.get("Name", ""),
                    "first_name": p.get("firstName", ""),
                    "last_name": p.get("lastName", ""),
                }
            )
    return flat


def match_players(
    fantasy_players: list[dict],
    bolldata_players: list[dict],
    fantasy_to_bolldata_team: dict[int, int],
    confidence_threshold: float = AUTO_MATCH_CONFIDENCE_THRESHOLD,
) -> list[dict]:
    """Returns one row per fantasy player: {fantasy_player_id, bolldata_player_id,
    match_confidence, match_method, notes} ready for player_id_map.

    Only matches within the same reconciled team (see match_teams) to avoid cross-team
    false positives on common surnames. Players whose team has no bolldata counterpart
    (not in this season's Allsvenskan per bolldata) are recorded as 'unmatched' with a
    clear note, not silently dropped -- that's an expected coverage gap, not a bug.
    """
    by_team: dict[int, list[dict]] = {}
    for bp in bolldata_players:
        by_team.setdefault(bp["bolldata_team_id"], []).append(bp)

    rows = []
    for fp in fantasy_players:
        bolldata_team_id = fantasy_to_bolldata_team.get(fp["team_id"])
        if bolldata_team_id is None:
            rows.append(
                {
                    "fantasy_player_id": fp["id"],
                    "bolldata_player_id": None,
                    "match_confidence": None,
                    "match_method": "unmatched",
                    "notes": "player's team has no bolldata.se counterpart this season",
                }
            )
            continue

        candidates = by_team.get(bolldata_team_id, [])
        fantasy_full_name = normalize_name(f"{fp.get('first_name', '')} {fp.get('second_name', '')}")
        best, best_score = None, -1.0
        for cand in candidates:
            cand_full_name = normalize_name(f"{cand['first_name']} {cand['last_name']}")
            score = max(
                fuzz.token_sort_ratio(fantasy_full_name, cand_full_name),
                fuzz.token_sort_ratio(normalize_name(fp.get("web_name", "")), normalize_name(cand["name"])),
            )
            if score > best_score:
                best, best_score = cand, score

        if best is not None and best_score >= confidence_threshold:
            rows.append(
                {
                    "fantasy_player_id": fp["id"],
                    "bolldata_player_id": best["bolldata_player_id"],
                    "match_confidence": round(best_score, 1),
                    "match_method": "auto",
                    "notes": None,
                }
            )
        else:
            rows.append(
                {
                    "fantasy_player_id": fp["id"],
                    "bolldata_player_id": best["bolldata_player_id"] if best else None,
                    "match_confidence": round(best_score, 1) if best else None,
                    "match_method": "unmatched",
                    "notes": "below confidence threshold, needs manual review"
                    if best
                    else "no candidates on reconciled team",
                }
            )

    _resolve_auto_match_collisions(rows)
    return rows


def _resolve_auto_match_collisions(rows: list[dict]) -> None:
    """A bolldata player can only be one real person. Two fantasy players can each
    independently score >= the confidence threshold against the same bolldata
    candidate (e.g. two similarly-named teammates) -- without this, downstream code
    that trusts every 'auto' row would non-deterministically link one or the other's
    stats to the wrong player. Keep the higher-confidence claim as 'auto', demote the
    rest to 'unmatched' (mutates rows in place).
    """
    by_bolldata_id: dict[int, list[dict]] = {}
    for row in rows:
        if row["match_method"] == "auto":
            by_bolldata_id.setdefault(row["bolldata_player_id"], []).append(row)

    for bolldata_id, claimants in by_bolldata_id.items():
        if len(claimants) <= 1:
            continue
        claimants.sort(key=lambda r: r["match_confidence"], reverse=True)
        winner = claimants[0]
        for loser in claimants[1:]:
            loser["match_method"] = "unmatched"
            loser["notes"] = (
                f"lost tie-break to fantasy_player_id={winner['fantasy_player_id']} "
                f"(confidence {winner['match_confidence']} vs {loser['match_confidence']}) "
                f"for the same bolldata player"
            )
