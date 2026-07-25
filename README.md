# Allsvenskan Fantasy

A personal analytics and decision-support tool for [Fantasy Allsvenskan](https://fantasy.allsvenskan.se) —
player/team monitoring, transfer planning, and (eventually) an ML-based expected-points (xP)
model. Runs entirely locally: SQLite for storage, Streamlit for the dashboard.

## Status

Built so far (see `DATA_SOURCES.md` for the research behind these choices):

- **Data sources**: Fantasy Allsvenskan's own undocumented JSON API (players, prices,
  ownership, fixtures, scoring rules, your squad) + bolldata.se's undocumented JSON-LD API
  (xG, xA, and per-match defensive/attacking action counts).
- **SQLite schema + ingestion pipeline**: isolated raw-fetching modules, disk-backed response
  caching, rate limiting (bolldata.se's 100s crawl-delay is respected automatically), and a
  fuzzy-name player/team reconciliation step between the two sources.
- **Backfill**: full current-season history pulled and verified.
- **Dashboard (Phase 3)**: Streamlit app with a Player Explorer (sortable/filterable table) and
  a Fixtures view (FDR-style difficulty heatmap, derived from goal difference per game so far
  this season — a descriptive stat, not a model prediction).

Not yet built: squad import + transfer planner, the ML xP model, chip advisor, model insight
view. These follow in that order — see the phases in the project's original brief.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and fill in your Fantasy Allsvenskan entry ID (find it in the
site's URL when viewing your team, e.g. `fantasy.allsvenskan.se/entry/<ID>/...`):

```bash
cp .env.example .env
```

Non-secret settings (API URLs, cache paths, rate limits, current season) live in `config.yaml`
and generally don't need changing.

## Ingesting data

```bash
python scripts/ingest.py backfill   # first run: full historical pull
python scripts/ingest.py refresh    # subsequent runs: incremental update
```

`backfill` pulls full season history from both sources and is safe to re-run (everything is
upsert-based). It's slow on a first run — bolldata.se asks for a 100-second delay between
requests (`robots.txt: Crawl-delay: 100`), so pulling advanced stats for a full season of
gameweeks takes roughly `(finished gameweeks) × 100s`. `refresh` only re-pulls what's likely to
have changed (current data + the last couple of gameweeks) and is much faster.

Data lands in `data/db/allsvenskan_fantasy.sqlite`. Raw API responses are cached under
`data/raw_cache/` so re-running ingestion doesn't hit the sources unnecessarily.

## Running the dashboard

```bash
streamlit run dashboard/Home.py
```

Opens at `http://localhost:8501`. Reads from the SQLite DB, so run ingestion first.

## Running tests

```bash
pytest
```

Covers the data-transformation logic (raw API JSON → DB rows) and the player/team
reconciliation (fuzzy matching between the two data sources) — not the ML model, which doesn't
exist yet.

## Project layout

```
src/allsvenskan_fantasy/
  config.py              # loads config.yaml + .env
  data_sources/           # all raw HTTP access — isolated so an API change is a one-file fix
    fantasy_allsvenskan.py
    bolldata.py
    http_client.py         # shared rate-limited, caching GET client
    cache.py
  db/
    schema.sql
    connection.py
  ingest/
    transform.py           # raw JSON -> DB row dicts (pure functions, unit tested)
    reconcile.py            # fuzzy player/team matching between sources
    upsert.py                # DB writes
    pipeline.py               # orchestrates the above
  dashboard/
    connection.py            # shared cached DB connection for Streamlit pages
    queries.py                 # DB -> pandas DataFrame queries, no Streamlit imports (testable)
scripts/
  ingest.py                # CLI: backfill / refresh
  verify_data_sources.py    # throwaway script confirming both APIs are reachable
dashboard/
  Home.py                  # Streamlit entry point
  pages/
    1_Player_Explorer.py
    2_Fixtures.py
tests/
DATA_SOURCES.md            # Phase 0 research: what each source exposes, and why these two
```

## A note on the unofficial APIs

Both data sources are undocumented and could change shape without notice. All raw
request-building and response-parsing is isolated in `data_sources/` — if either API changes,
that's the only place that needs fixing.
