"""Orchestrates: data_sources clients -> transform -> upsert. This is the only module
that should call both a data_sources client and the DB in the same function.
"""
from __future__ import annotations

import logging
import sqlite3

from allsvenskan_fantasy.config import Config
from allsvenskan_fantasy.data_sources.bolldata import BolldataClient
from allsvenskan_fantasy.data_sources.fantasy_allsvenskan import FantasyAllsvenskanClient
from allsvenskan_fantasy.ingest import reconcile, transform, upsert

logger = logging.getLogger(__name__)


def refresh_core(conn: sqlite3.Connection, fa: FantasyAllsvenskanClient, max_cache_age_seconds: float | None = 1800) -> dict:
    """Teams, gameweeks, players, fixtures, and a price/ownership snapshot."""
    bootstrap = fa.bootstrap_static(max_cache_age_seconds=max_cache_age_seconds)
    fixtures = fa.fixtures(max_cache_age_seconds=max_cache_age_seconds)

    ingested_at = transform.now_iso()
    n_teams = upsert.upsert_teams(conn, transform.transform_teams(bootstrap, ingested_at))
    n_gws = upsert.upsert_gameweeks(conn, transform.transform_gameweeks(bootstrap, ingested_at))
    n_players = upsert.upsert_players(conn, transform.transform_players(bootstrap, ingested_at))
    n_fixtures = upsert.upsert_fixtures(conn, transform.transform_fixtures(fixtures, ingested_at))
    n_price = upsert.insert_price_snapshot(conn, transform.transform_price_snapshot(bootstrap, ingested_at))
    n_own = upsert.insert_ownership_snapshot(conn, transform.transform_ownership_snapshot(bootstrap, ingested_at))
    conn.commit()

    logger.info(
        "refresh_core: teams=%d gws=%d players=%d fixtures=%d price_rows=%d ownership_rows=%d",
        n_teams, n_gws, n_players, n_fixtures, n_price, n_own,
    )
    return {
        "teams": n_teams, "gameweeks": n_gws, "players": n_players,
        "fixtures": n_fixtures, "price_history": n_price, "ownership_history": n_own,
    }


def refresh_player_history(
    conn: sqlite3.Connection,
    fa: FantasyAllsvenskanClient,
    player_ids: list[int] | None = None,
    max_cache_age_seconds: float | None = 1800,
) -> int:
    """Per-gameweek actual results for each player, via element-summary (full season in
    one call per player, so this doubles as the backfill mechanism -- no per-GW loop needed
    for this table).
    """
    if player_ids is None:
        player_ids = [row["id"] for row in conn.execute("SELECT id FROM players WHERE removed = 0")]

    total = 0
    for i, player_id in enumerate(player_ids, start=1):
        summary = fa.element_summary(player_id, max_cache_age_seconds=max_cache_age_seconds)
        rows = transform.transform_player_gameweek_stats(player_id, summary)
        total += upsert.upsert_player_gameweek_stats(conn, rows)
        if i % 50 == 0:
            conn.commit()
            logger.info("refresh_player_history: %d/%d players done", i, len(player_ids))
    conn.commit()
    logger.info("refresh_player_history: %d gameweek-stat rows upserted across %d players", total, len(player_ids))
    return total


def refresh_team_and_player_reconciliation(
    conn: sqlite3.Connection,
    fa: FantasyAllsvenskanClient,
    bd: BolldataClient,
    season_name: str,
    max_cache_age_seconds: float | None = 1800,
) -> dict:
    """Maps Fantasy Allsvenskan teams/players onto bolldata.se teams/players. See
    reconcile.py for why this is two steps (teams first, then players within team).
    """
    bootstrap = fa.bootstrap_static(max_cache_age_seconds=max_cache_age_seconds)
    fixtures = fa.fixtures(max_cache_age_seconds=max_cache_age_seconds)
    bd_team_advanced = bd.team_advanced(season_name=season_name)

    fixture_team_ids = set()
    for f in fixtures:
        fixture_team_ids.add(f["team_h"])
        fixture_team_ids.add(f["team_a"])

    team_map = reconcile.match_teams(bootstrap["teams"], fixture_team_ids, bd_team_advanced["hydra:member"])
    fantasy_to_bolldata_team = {fid: t["id"] for fid, t in team_map.items()}
    upsert.update_team_bolldata_ids(conn, fantasy_to_bolldata_team)

    bd_players = reconcile.build_bolldata_player_index(bd_team_advanced["hydra:member"])
    fantasy_players = [
        {
            "id": p["id"], "first_name": p["first_name"], "second_name": p["second_name"],
            "web_name": p["web_name"], "team_id": p["team"],
        }
        for p in bootstrap["elements"]
    ]
    match_rows = reconcile.match_players(fantasy_players, bd_players, fantasy_to_bolldata_team)
    ingested_at = transform.now_iso()
    for row in match_rows:
        row["updated_at"] = ingested_at
    upsert.upsert_player_id_map(conn, match_rows)
    n_fixed = upsert.apply_player_id_map_to_advanced_stats(conn)
    conn.commit()

    n_auto = sum(1 for r in match_rows if r["match_method"] == "auto")
    logger.info(
        "reconciliation: %d/%d teams matched, %d/%d players auto-matched, %d advanced_stats rows linked",
        len(team_map), len(fixture_team_ids), n_auto, len(match_rows), n_fixed,
    )
    return {"teams_matched": len(team_map), "players_auto_matched": n_auto, "players_total": len(match_rows)}


def refresh_advanced_stats(
    conn: sqlite3.Connection,
    bd: BolldataClient,
    season_name: str,
    gameweeks: list[int],
    max_cache_age_seconds: float | None = None,
) -> int:
    """Advanced stats (xG/xA/etc) for the given gameweeks. Each call not served from
    cache costs bolldata's 100s crawl-delay -- pass only the gameweeks you actually need
    (e.g. the current one with a short TTL; finished ones default to caching forever).
    """
    total = 0
    for gw in gameweeks:
        data = bd.gameweek_player_stats(gw, season_name, max_cache_age_seconds=max_cache_age_seconds)
        rows = transform.transform_advanced_stats(data, season_name)
        # resolve player_id inline where we already have a map, so freshly-ingested rows
        # aren't left NULL until the next reconciliation run
        # only trust auto/manual matches -- see apply_player_id_map_to_advanced_stats
        # docstring for why joining on rejected 'unmatched' candidates is unsafe
        id_map = {
            r["bolldata_player_id"]: r["fantasy_player_id"]
            for r in conn.execute(
                "SELECT fantasy_player_id, bolldata_player_id FROM player_id_map "
                "WHERE match_method IN ('auto', 'manual')"
            )
        }
        for row in rows:
            row["player_id"] = id_map.get(row["bolldata_player_id"])
        total += upsert.upsert_advanced_stats(conn, rows)
        conn.commit()
        logger.info("refresh_advanced_stats: gw=%d rows=%d", gw, len(rows))
    return total


def refresh_my_squad(
    conn: sqlite3.Connection,
    fa: FantasyAllsvenskanClient,
    entry_id: int,
    gameweeks: list[int],
    max_cache_age_seconds: float | None = 1800,
) -> int:
    total = 0
    for gw in gameweeks:
        picks = fa.entry_picks(entry_id, gw, max_cache_age_seconds=max_cache_age_seconds)
        rows = transform.transform_squad_picks(entry_id, gw, picks)
        total += upsert.upsert_squad_picks(conn, rows)
    conn.commit()
    logger.info("refresh_my_squad: %d pick rows across %d gameweeks", total, len(gameweeks))
    return total


def finished_gameweek_ids(conn: sqlite3.Connection) -> list[int]:
    return [row["id"] for row in conn.execute("SELECT id FROM gameweeks WHERE finished = 1 ORDER BY id")]


def run_backfill(conn: sqlite3.Connection, config: Config) -> None:
    """Full historical pull. Safe to re-run -- everything is upsert/cache-backed."""
    fa = FantasyAllsvenskanClient(config)
    bd = BolldataClient(config)

    logger.info("Backfill step 1/5: core data (teams, gameweeks, players, fixtures)")
    refresh_core(conn, fa)

    logger.info("Backfill step 2/5: team + player reconciliation with bolldata.se")
    refresh_team_and_player_reconciliation(conn, fa, bd, config.current_season_name)

    logger.info("Backfill step 3/5: per-player gameweek history (Fantasy Allsvenskan)")
    refresh_player_history(conn, fa)

    gws = finished_gameweek_ids(conn)
    logger.info("Backfill step 4/5: advanced stats for %d finished gameweeks (bolldata.se, ~100s each)", len(gws))
    refresh_advanced_stats(conn, bd, config.current_season_name, gws)

    if config.entry_id:
        logger.info("Backfill step 5/5: my squad history for entry %d", config.entry_id)
        refresh_my_squad(conn, fa, config.entry_id, gws)
    else:
        logger.info("Backfill step 5/5: skipped (no FANTASY_ALLSVENSKAN_ENTRY_ID configured)")
