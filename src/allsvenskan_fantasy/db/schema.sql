-- SQLite schema for AllsvenskanFantasy.
-- IDs for teams/players/gameweeks/fixtures use Fantasy Allsvenskan's own element/event/fixture
-- IDs directly as primary keys -- that API is the source of truth for identity.
-- bolldata.se data is reconciled onto these via player_id_map (see DATA_SOURCES.md).

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS teams (
    id              INTEGER PRIMARY KEY,   -- Fantasy Allsvenskan team id
    code            INTEGER,
    name            TEXT NOT NULL,
    short_name      TEXT,
    strength        INTEGER,
    bolldata_team_id INTEGER,              -- nullable until reconciled
    updated_at      TEXT NOT NULL          -- ISO timestamp of last refresh
);

CREATE TABLE IF NOT EXISTS gameweeks (
    id                   INTEGER PRIMARY KEY,  -- "event" id / round number
    name                 TEXT NOT NULL,
    deadline_time        TEXT,
    finished             INTEGER NOT NULL DEFAULT 0,
    data_checked         INTEGER NOT NULL DEFAULT 0,
    is_current           INTEGER NOT NULL DEFAULT 0,
    is_next              INTEGER NOT NULL DEFAULT 0,
    average_entry_score  INTEGER,
    highest_score        INTEGER,
    updated_at           TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS players (
    id                      INTEGER PRIMARY KEY,  -- Fantasy Allsvenskan element id
    code                    INTEGER,               -- stable across seasons
    first_name              TEXT,
    second_name             TEXT,
    web_name                TEXT NOT NULL,
    team_id                 INTEGER NOT NULL REFERENCES teams(id),
    element_type            INTEGER NOT NULL,      -- 1=GKP 2=DEF 3=MID 4=FWD
    now_cost                INTEGER,               -- 0.1M units, e.g. 59 = 5.9M
    status                  TEXT,                  -- a/i/d/s/u/n
    news                    TEXT,
    chance_of_playing_next_round INTEGER,
    total_points            INTEGER,
    form                    REAL,
    points_per_game         REAL,
    selected_by_percent     REAL,
    minutes                 INTEGER,
    birth_date              TEXT,
    opta_code               TEXT,
    removed                 INTEGER NOT NULL DEFAULT 0,
    updated_at              TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_players_team ON players(team_id);

-- Reconciliation between Fantasy Allsvenskan player IDs and bolldata.se player IDs.
-- No shared key exists between the two sources (see DATA_SOURCES.md); this table is
-- populated by fuzzy name+team matching, with manual overrides for anything ambiguous.
CREATE TABLE IF NOT EXISTS player_id_map (
    fantasy_player_id   INTEGER PRIMARY KEY REFERENCES players(id),
    bolldata_player_id  INTEGER,
    match_confidence    REAL,          -- 0..1 fuzzy match score; NULL for manual
    match_method        TEXT NOT NULL, -- 'auto' | 'manual' | 'unmatched'
    notes               TEXT,
    updated_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fixtures (
    id              INTEGER PRIMARY KEY,  -- Fantasy Allsvenskan fixture id
    event           INTEGER REFERENCES gameweeks(id),
    team_h          INTEGER NOT NULL REFERENCES teams(id),
    team_a          INTEGER NOT NULL REFERENCES teams(id),
    team_h_score    INTEGER,
    team_a_score    INTEGER,
    kickoff_time    TEXT,
    finished        INTEGER NOT NULL DEFAULT 0,
    minutes         INTEGER,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_fixtures_event ON fixtures(event);

-- Actual per-gameweek results, one row per player per fixture they were involved in.
-- Sourced from Fantasy Allsvenskan's element-summary/{id}/history.
CREATE TABLE IF NOT EXISTS player_gameweek_stats (
    id                              INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id                       INTEGER NOT NULL REFERENCES players(id),
    round                           INTEGER NOT NULL REFERENCES gameweeks(id),
    fixture_id                      INTEGER REFERENCES fixtures(id),
    opponent_team                   INTEGER REFERENCES teams(id),
    was_home                        INTEGER,
    kickoff_time                    TEXT,
    total_points                    INTEGER,
    minutes                         INTEGER,
    goals_scored                    INTEGER,
    assists                         INTEGER,
    clean_sheets                    INTEGER,
    goals_conceded                  INTEGER,
    penalties_saved                 INTEGER,
    penalties_missed                INTEGER,
    yellow_cards                    INTEGER,
    red_cards                       INTEGER,
    saves                           INTEGER,
    own_goals                       INTEGER,
    attacking_bonus                 INTEGER,
    defending_bonus                 INTEGER,
    winning_goals                   INTEGER,
    key_passes                      INTEGER,
    clearances_blocks_interceptions INTEGER,  -- combined defensive actions incl. tackles/recoveries
    value                           INTEGER,   -- price at the time, 0.1M units
    selected                        INTEGER,   -- ownership count
    transfers_in                    INTEGER,
    transfers_out                   INTEGER,
    transfers_balance               INTEGER,
    ingested_at                     TEXT NOT NULL,
    UNIQUE(player_id, fixture_id)
);
CREATE INDEX IF NOT EXISTS idx_pgs_round ON player_gameweek_stats(round);
CREATE INDEX IF NOT EXISTS idx_pgs_player ON player_gameweek_stats(player_id);

-- Advanced/xG stats from bolldata.se, one row per player per match.
-- player_id is resolved via player_id_map; bolldata_player_id is kept regardless so
-- unmatched rows aren't lost and can be backfilled once a match is added.
CREATE TABLE IF NOT EXISTS player_advanced_stats (
    id                          INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id                   INTEGER REFERENCES players(id),  -- nullable until matched
    bolldata_player_id          INTEGER NOT NULL,
    bolldata_match_id           INTEGER NOT NULL,
    season_name                 TEXT NOT NULL,
    gameweek                    INTEGER,
    minutes_on_field            INTEGER,
    lineup                      INTEGER,
    bench                       INTEGER,
    xg_shot                     REAL,
    xg_assist                   REAL,
    post_shot_xg                REAL,
    goals                       INTEGER,
    assists                     INTEGER,
    key_passes                  INTEGER,
    shot_assists                INTEGER,
    shots                       INTEGER,
    shots_on_target              INTEGER,
    shots_blocked                INTEGER,
    interceptions                INTEGER,
    recoveries                   INTEGER,
    sliding_tackles              INTEGER,
    successful_sliding_tackles   INTEGER,
    defensive_duels               INTEGER,
    defensive_duels_won           INTEGER,
    aerial_duels                  INTEGER,
    aerial_duels_won               INTEGER,
    offensive_index                REAL,
    defensive_index                REAL,
    progressive_passes             INTEGER,
    progressive_run                INTEGER,
    touch_in_box                   INTEGER,
    passes_to_penalty_area         INTEGER,
    crosses                        INTEGER,
    dribbles                       INTEGER,
    passes                         INTEGER,
    successful_passes              INTEGER,
    ingested_at                    TEXT NOT NULL,
    UNIQUE(bolldata_player_id, bolldata_match_id)
);
CREATE INDEX IF NOT EXISTS idx_pas_player ON player_advanced_stats(player_id);
CREATE INDEX IF NOT EXISTS idx_pas_gw ON player_advanced_stats(season_name, gameweek);

-- My squad picks per gameweek (from entry/{id}/event/{gw}/picks).
CREATE TABLE IF NOT EXISTS my_squad (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    entry_id        INTEGER NOT NULL,
    gameweek        INTEGER NOT NULL REFERENCES gameweeks(id),
    player_id       INTEGER NOT NULL REFERENCES players(id),
    squad_position  INTEGER,   -- 1-15, slot order returned by the API
    multiplier      INTEGER,   -- 0=bench, 1=starting, 2=captain, 3=triple captain
    is_captain      INTEGER NOT NULL DEFAULT 0,
    is_vice_captain INTEGER NOT NULL DEFAULT 0,
    ingested_at     TEXT NOT NULL,
    UNIQUE(entry_id, gameweek, player_id)
);

-- Higher-frequency snapshots than player_gameweek_stats -- recorded every ingestion run,
-- so intra-gameweek price/ownership drift is captured, not just the once-per-GW value.
CREATE TABLE IF NOT EXISTS price_history (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id     INTEGER NOT NULL REFERENCES players(id),
    recorded_at   TEXT NOT NULL,   -- ISO timestamp
    price         INTEGER NOT NULL, -- 0.1M units
    UNIQUE(player_id, recorded_at)
);
CREATE INDEX IF NOT EXISTS idx_price_history_player ON price_history(player_id);

CREATE TABLE IF NOT EXISTS ownership_history (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    player_id           INTEGER NOT NULL REFERENCES players(id),
    recorded_at         TEXT NOT NULL,
    selected_by_percent REAL NOT NULL,
    UNIQUE(player_id, recorded_at)
);
CREATE INDEX IF NOT EXISTS idx_ownership_history_player ON ownership_history(player_id);
