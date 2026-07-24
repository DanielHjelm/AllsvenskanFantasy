"""Rate-limited, caching JSON GET client shared by both data source modules.

One retry-and-backoff policy, one cache mechanism, one place to add e.g. a new
default header if a source starts rejecting requests -- see module docstrings in
fantasy_allsvenskan.py / bolldata.py for why this isolation matters.
"""
from __future__ import annotations

import logging
import threading
import time

import requests

from allsvenskan_fantasy.config import SourceConfig
from allsvenskan_fantasy.data_sources.cache import RawCache, slugify

logger = logging.getLogger(__name__)

_last_request_time: dict[str, float] = {}
_lock = threading.Lock()


class SourceUnavailableError(Exception):
    def __init__(self, source: str, detail: str):
        self.source = source
        self.detail = detail
        super().__init__(f"{source} unreachable or returned an unexpected response: {detail}")


def _respect_rate_limit(source_key: str, min_seconds_between_requests: float) -> None:
    with _lock:
        last = _last_request_time.get(source_key, 0.0)
        wait = min_seconds_between_requests - (time.monotonic() - last)
        if wait > 0:
            logger.debug("Rate limit: sleeping %.1fs before next %s request", wait, source_key)
            time.sleep(wait)
        _last_request_time[source_key] = time.monotonic()


class JsonClient:
    """One JsonClient per data source (fantasy_allsvenskan, bolldata)."""

    def __init__(self, source_key: str, config: SourceConfig, cache: RawCache):
        self.source_key = source_key
        self.config = config
        self.cache = cache

    def get_json(
        self,
        path: str,
        params: dict | None = None,
        extra_headers: dict | None = None,
        cache_slug_parts: tuple[str, ...] | None = None,
        max_cache_age_seconds: float | None = 3600,
        max_retries: int = 3,
    ):
        """Fetch JSON from `{base_url}/{path}`, using the disk cache when fresh enough.

        cache_slug_parts defaults to (path, str(params)) if not given.
        max_cache_age_seconds=None means "cache forever once written" (good for
        finished-gameweek data that won't change); 0 forces a live fetch every time.
        """
        slug = slugify(*(cache_slug_parts or (path, str(sorted((params or {}).items())))))

        if max_cache_age_seconds != 0:
            cached = self.cache.read(slug, max_cache_age_seconds)
            if cached is not None:
                return cached

        url = f"{self.config.base_url}/{path.lstrip('/')}"
        headers = {"User-Agent": self.config.user_agent, "Accept-Encoding": "gzip"}
        if self.config.referer:
            headers["Referer"] = self.config.referer
        headers.update(extra_headers or {})

        last_error: Exception | None = None
        for attempt in range(1, max_retries + 1):
            _respect_rate_limit(self.source_key, self.config.min_seconds_between_requests)
            try:
                resp = requests.get(
                    url, params=params, headers=headers, timeout=self.config.request_timeout_seconds
                )
                resp.raise_for_status()
                data = resp.json()
            except (requests.RequestException, ValueError) as exc:
                last_error = exc
                logger.warning("%s request failed (attempt %d/%d): %s", url, attempt, max_retries, exc)
                time.sleep(2**attempt)
                continue
            self.cache.write(slug, data)
            return data

        raise SourceUnavailableError(self.source_key, f"{url} failed after {max_retries} attempts: {last_error}")
