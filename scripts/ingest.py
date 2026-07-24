#!/usr/bin/env python3
"""CLI for data ingestion.

    python scripts/ingest.py backfill   # full historical pull (first run; also safe to re-run)
    python scripts/ingest.py refresh    # incremental: core data + latest gameweek's advanced stats
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from allsvenskan_fantasy.config import load_config  # noqa: E402
from allsvenskan_fantasy.data_sources.bolldata import BolldataClient  # noqa: E402
from allsvenskan_fantasy.data_sources.fantasy_allsvenskan import FantasyAllsvenskanClient  # noqa: E402
from allsvenskan_fantasy.db.connection import get_connection, init_schema  # noqa: E402
from allsvenskan_fantasy.ingest import pipeline  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=["backfill", "refresh"])
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    config = load_config()
    conn = get_connection(config.db_path)
    init_schema(conn)

    if args.mode == "backfill":
        pipeline.run_backfill(conn, config)
    else:
        fa = FantasyAllsvenskanClient(config)
        bd = BolldataClient(config)
        # short TTL so "refresh" actually pulls anything new since the last run
        pipeline.refresh_core(conn, fa, max_cache_age_seconds=0)
        pipeline.refresh_team_and_player_reconciliation(conn, fa, bd, config.current_season_name, max_cache_age_seconds=0)
        pipeline.refresh_player_history(conn, fa, max_cache_age_seconds=0)
        current_gws = [
            row["id"]
            for row in conn.execute("SELECT id FROM gameweeks WHERE finished = 1 OR is_current = 1 ORDER BY id")
        ]
        # only the most recent couple of gameweeks need a live re-pull; older ones are
        # cached forever once settled (see refresh_advanced_stats docstring)
        recent_gws = current_gws[-2:] if current_gws else []
        pipeline.refresh_advanced_stats(conn, bd, config.current_season_name, recent_gws, max_cache_age_seconds=0)
        if config.entry_id:
            pipeline.refresh_my_squad(conn, fa, config.entry_id, recent_gws, max_cache_age_seconds=0)

    conn.close()


if __name__ == "__main__":
    main()
