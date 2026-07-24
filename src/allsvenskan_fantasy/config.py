"""Loads config.yaml + .env into a single Config object. One place to change settings."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class SourceConfig:
    base_url: str
    user_agent: str
    request_timeout_seconds: float
    min_seconds_between_requests: float
    referer: str | None = None


@dataclass(frozen=True)
class Config:
    fantasy_allsvenskan: SourceConfig
    bolldata: SourceConfig
    db_path: Path
    raw_cache_dir: Path
    current_season_name: str
    entry_id: int | None


def load_config(config_path: Path | None = None, env_path: Path | None = None) -> Config:
    config_path = config_path or PROJECT_ROOT / "config.yaml"
    load_dotenv(env_path or PROJECT_ROOT / ".env")

    with open(config_path, encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    fa = raw["fantasy_allsvenskan"]
    bd = raw["bolldata"]

    entry_id_str = os.environ.get("FANTASY_ALLSVENSKAN_ENTRY_ID", "").strip()

    return Config(
        fantasy_allsvenskan=SourceConfig(
            base_url=fa["base_url"],
            user_agent=fa["user_agent"],
            request_timeout_seconds=fa["request_timeout_seconds"],
            min_seconds_between_requests=fa["min_seconds_between_requests"],
        ),
        bolldata=SourceConfig(
            base_url=bd["base_url"],
            user_agent=bd["user_agent"],
            request_timeout_seconds=bd["request_timeout_seconds"],
            min_seconds_between_requests=bd["min_seconds_between_requests"],
            referer=bd.get("referer"),
        ),
        db_path=PROJECT_ROOT / raw["database"]["path"],
        raw_cache_dir=PROJECT_ROOT / raw["cache"]["raw_response_dir"],
        current_season_name=str(raw["season"]["current_season_name"]),
        entry_id=int(entry_id_str) if entry_id_str else None,
    )
