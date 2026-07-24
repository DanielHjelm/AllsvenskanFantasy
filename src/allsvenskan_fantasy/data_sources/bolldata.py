"""All raw access to bolldata.se's undocumented JSON-LD API lives here and nowhere else.

Requires Accept: application/ld+json (plain application/json gets a 406) and a Referer
header -- see DATA_SOURCES.md. robots.txt asks for a 100s crawl-delay; that's enforced
centrally in http_client.py via config.bolldata.min_seconds_between_requests, so callers
don't need to think about it -- just don't bypass this module to hit bolldata directly.
"""
from __future__ import annotations

from allsvenskan_fantasy.config import Config
from allsvenskan_fantasy.data_sources.cache import RawCache
from allsvenskan_fantasy.data_sources.http_client import JsonClient

_LD_JSON_HEADERS = {"Accept": "application/ld+json"}


class BolldataClient:
    def __init__(self, config: Config):
        self._client = JsonClient(
            source_key="bolldata",
            config=config.bolldata,
            cache=RawCache(config.raw_cache_dir, "bolldata"),
        )

    def teams(self, season_name: str | None = None, max_cache_age_seconds: float | None = 86400) -> dict:
        params = {"season_name": season_name} if season_name else None
        return self._client.get_json(
            "team",
            params=params,
            extra_headers=_LD_JSON_HEADERS,
            cache_slug_parts=("team", season_name or "current"),
            max_cache_age_seconds=max_cache_age_seconds,
        )

    def team_advanced(self, season_name: str | None = None, max_cache_age_seconds: float | None = 86400) -> dict:
        params = {"season_name": season_name} if season_name else None
        return self._client.get_json(
            "team-advanced/",
            params=params,
            extra_headers=_LD_JSON_HEADERS,
            cache_slug_parts=("team-advanced", season_name or "current"),
            max_cache_age_seconds=max_cache_age_seconds,
        )

    def gameweek_player_stats(
        self, gameweek: int, season_name: str, max_cache_age_seconds: float | None = None
    ) -> dict:
        """Per-match player stats (xG, xA, key passes, defensive actions, ...) for one GW.

        max_cache_age_seconds=None (cache forever once written) by default: a finished
        gameweek's advanced stats don't change, and re-fetching costs a 100s crawl-delay
        wait, so callers should pass a short TTL only for the current in-progress GW.
        """
        return self._client.get_json(
            "matches/player/stats",
            params={"gameweek": gameweek, "season_name": season_name},
            extra_headers=_LD_JSON_HEADERS,
            cache_slug_parts=("gw-player-stats", season_name, str(gameweek)),
            max_cache_age_seconds=max_cache_age_seconds,
        )

    def gameweek_team_stats(
        self, gameweek: int, season_name: str, max_cache_age_seconds: float | None = None
    ) -> dict:
        return self._client.get_json(
            "matches/team/stats",
            params={"gameweek": gameweek, "season_name": season_name},
            extra_headers=_LD_JSON_HEADERS,
            cache_slug_parts=("gw-team-stats", season_name, str(gameweek)),
            max_cache_age_seconds=max_cache_age_seconds,
        )

    def player_statuses(self, locale: str = "sv", max_cache_age_seconds: float | None = 3600) -> dict:
        return self._client.get_json(
            "player/statuses",
            params={"_locale": locale},
            extra_headers=_LD_JSON_HEADERS,
            cache_slug_parts=("player-statuses", locale),
            max_cache_age_seconds=max_cache_age_seconds,
        )
