"""Upserts row dicts (from transform.py) into SQLite. One function per table."""
from __future__ import annotations

import sqlite3


def _upsert(conn: sqlite3.Connection, table: str, rows: list[dict], conflict_cols: list[str]) -> int:
    if not rows:
        return 0
    cols = list(rows[0].keys())
    placeholders = ", ".join(f":{c}" for c in cols)
    update_cols = [c for c in cols if c not in conflict_cols]
    update_clause = ", ".join(f"{c}=excluded.{c}" for c in update_cols)
    sql = (
        f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({placeholders}) "
        f"ON CONFLICT({', '.join(conflict_cols)}) DO UPDATE SET {update_clause}"
    )
    conn.executemany(sql, rows)
    return len(rows)


def upsert_teams(conn: sqlite3.Connection, rows: list[dict]) -> int:
    return _upsert(conn, "teams", rows, ["id"])


def upsert_gameweeks(conn: sqlite3.Connection, rows: list[dict]) -> int:
    return _upsert(conn, "gameweeks", rows, ["id"])


def upsert_players(conn: sqlite3.Connection, rows: list[dict]) -> int:
    return _upsert(conn, "players", rows, ["id"])


def upsert_fixtures(conn: sqlite3.Connection, rows: list[dict]) -> int:
    return _upsert(conn, "fixtures", rows, ["id"])


def upsert_player_gameweek_stats(conn: sqlite3.Connection, rows: list[dict]) -> int:
    return _upsert(conn, "player_gameweek_stats", rows, ["player_id", "fixture_id"])


def upsert_advanced_stats(conn: sqlite3.Connection, rows: list[dict]) -> int:
    return _upsert(conn, "player_advanced_stats", rows, ["bolldata_player_id", "bolldata_match_id"])


def upsert_squad_picks(conn: sqlite3.Connection, rows: list[dict]) -> int:
    return _upsert(conn, "my_squad", rows, ["entry_id", "gameweek", "player_id"])


def insert_price_snapshot(conn: sqlite3.Connection, rows: list[dict]) -> int:
    # INSERT OR IGNORE: re-running ingestion within the same recorded_at is a no-op,
    # not an update -- price_history is an append-only log, not a current-state table.
    if not rows:
        return 0
    conn.executemany(
        "INSERT OR IGNORE INTO price_history (player_id, recorded_at, price) "
        "VALUES (:player_id, :recorded_at, :price)",
        rows,
    )
    return len(rows)


def insert_ownership_snapshot(conn: sqlite3.Connection, rows: list[dict]) -> int:
    if not rows:
        return 0
    conn.executemany(
        "INSERT OR IGNORE INTO ownership_history (player_id, recorded_at, selected_by_percent) "
        "VALUES (:player_id, :recorded_at, :selected_by_percent)",
        rows,
    )
    return len(rows)


def upsert_player_id_map(conn: sqlite3.Connection, rows: list[dict]) -> int:
    return _upsert(conn, "player_id_map", rows, ["fantasy_player_id"])


def update_team_bolldata_ids(conn: sqlite3.Connection, fantasy_to_bolldata_team: dict[int, int]) -> int:
    conn.executemany(
        "UPDATE teams SET bolldata_team_id = :bolldata_team_id WHERE id = :fantasy_team_id",
        [
            {"fantasy_team_id": fid, "bolldata_team_id": bid}
            for fid, bid in fantasy_to_bolldata_team.items()
        ],
    )
    return len(fantasy_to_bolldata_team)


def apply_player_id_map_to_advanced_stats(conn: sqlite3.Connection) -> int:
    """Backfills player_advanced_stats.player_id for rows ingested before a match existed.

    Only trusts match_method IN ('auto', 'manual') -- 'unmatched' rows can still carry
    a bolldata_player_id (the best-but-rejected candidate, kept for manual review), and
    joining on those would silently link a player's stats to someone else entirely.
    """
    cur = conn.execute(
        """
        UPDATE player_advanced_stats
        SET player_id = (
            SELECT fantasy_player_id FROM player_id_map
            WHERE player_id_map.bolldata_player_id = player_advanced_stats.bolldata_player_id
              AND player_id_map.match_method IN ('auto', 'manual')
        )
        WHERE player_id IS NULL
          AND bolldata_player_id IN (
              SELECT bolldata_player_id FROM player_id_map WHERE match_method IN ('auto', 'manual')
          )
        """
    )
    return cur.rowcount
