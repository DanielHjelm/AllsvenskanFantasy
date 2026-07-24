"""All raw access to the Fantasy Allsvenskan API lives here and nowhere else.

If fantasy.allsvenskan.se changes its (undocumented) API shape, this is the one file
that needs fixing -- nothing downstream should build a URL or parse a raw response
outside this module. See DATA_SOURCES.md for how these endpoints were discovered.
"""
from __future__ import annotations

from allsvenskan_fantasy.config import Config
from allsvenskan_fantasy.data_sources.cache import RawCache
from allsvenskan_fantasy.data_sources.http_client import JsonClient


class FantasyAllsvenskanClient:
    def __init__(self, config: Config):
        self._client = JsonClient(
            source_key="fantasy_allsvenskan",
            config=config.fantasy_allsvenskan,
            cache=RawCache(config.raw_cache_dir, "fantasy_allsvenskan"),
        )

    def bootstrap_static(self, max_cache_age_seconds: float | None = 1800) -> dict:
        """Players, teams, gameweeks, scoring config. Changes often -- short TTL."""
        return self._client.get_json(
            "bootstrap-static/",
            cache_slug_parts=("bootstrap-static",),
            max_cache_age_seconds=max_cache_age_seconds,
        )

    def element_summary(self, player_id: int, max_cache_age_seconds: float | None = 1800) -> dict:
        """Per-gameweek history + prior-season totals for one player."""
        return self._client.get_json(
            f"element-summary/{player_id}/",
            cache_slug_parts=("element-summary", str(player_id)),
            max_cache_age_seconds=max_cache_age_seconds,
        )

    def fixtures(self, max_cache_age_seconds: float | None = 1800) -> list[dict]:
        return self._client.get_json(
            "fixtures/", cache_slug_parts=("fixtures",), max_cache_age_seconds=max_cache_age_seconds
        )

    def event_live(self, gameweek: int, max_cache_age_seconds: float | None = 300) -> dict:
        """Live/final per-player stats for one gameweek. Short TTL while a GW is live."""
        return self._client.get_json(
            f"event/{gameweek}/live/",
            cache_slug_parts=("event-live", str(gameweek)),
            max_cache_age_seconds=max_cache_age_seconds,
        )

    def entry(self, entry_id: int, max_cache_age_seconds: float | None = 1800) -> dict:
        return self._client.get_json(
            f"entry/{entry_id}/",
            cache_slug_parts=("entry", str(entry_id)),
            max_cache_age_seconds=max_cache_age_seconds,
        )

    def entry_history(self, entry_id: int, max_cache_age_seconds: float | None = 1800) -> dict:
        return self._client.get_json(
            f"entry/{entry_id}/history/",
            cache_slug_parts=("entry-history", str(entry_id)),
            max_cache_age_seconds=max_cache_age_seconds,
        )

    def entry_picks(self, entry_id: int, gameweek: int, max_cache_age_seconds: float | None = 1800) -> dict:
        return self._client.get_json(
            f"entry/{entry_id}/event/{gameweek}/picks/",
            cache_slug_parts=("entry-picks", str(entry_id), str(gameweek)),
            max_cache_age_seconds=max_cache_age_seconds,
        )
