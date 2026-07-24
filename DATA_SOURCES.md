# Data Sources — Phase 0 Research

Findings from live-probing candidate data sources on 2026-07-23. All requests were made
with `curl` (see raw responses saved during research; not committed — see note at bottom).

## Decision

**Primary source: Fantasy Allsvenskan's own API** (`https://fantasy.allsvenskan.se/api/`) for
everything fantasy-specific (players, prices, ownership, points, fixtures, my squad).

**Supplementary source: bolldata.se's undocumented JSON-LD API** (`https://bolldata.se/api/`)
for advanced stats (xG, xA, and a full set of underlying defensive/attacking actions).

This satisfies the brief's goal of "one reliable source" for each concern: one platform for
fantasy data (there's no alternative — it's the only place your squad/price/ownership data
exists), one platform for stats. Two sources total, not three, and both are clean JSON APIs —
no HTML scraping required anywhere in the pipeline.

---

## 1. Fantasy Allsvenskan API

### It exists, and it's the full FPL-style API

`fantasy.allsvenskan.se` is a Vite/React SPA (same tech pattern as the current FPL site) backed
by a JSON API at `/api/*`. No auth, no API key, no cookies required for any read endpoint tested.
Responses are gzip-compressed (`curl --compressed` needed) and cached at the edge — 5 rapid
repeat requests all returned in ~20ms, suggesting a CDN in front of it, so normal use won't be
rate-limited in practice.

Confirmed working endpoints (all `GET`, all public):

| Endpoint | Purpose |
|---|---|
| `/api/bootstrap-static/` | All players, teams, gameweeks (events), scoring rules, chips |
| `/api/element-summary/{player_id}/` | Per-player gameweek history + prior-season totals |
| `/api/fixtures/` | All fixtures, with per-fixture stat breakdowns by player |
| `/api/event/{gw}/live/` | Live/final per-player stats for a specific gameweek |
| `/api/entry/{entry_id}/` | A manager's public profile + season summary |
| `/api/entry/{entry_id}/history/` | A manager's gameweek-by-gameweek score history |
| `/api/entry/{entry_id}/event/{gw}/picks/` | A manager's squad picks for a given gameweek |
| `/api/leagues-classic/{league_id}/standings/` | Classic league standings |

An older legacy host (`https://en.fantasy.allsvenskan.se/drf/...`, found via the
`fantasy-premier-league-stats` PyPI package's source — see below) also still resolves, but the
current site uses the `fantasy.allsvenskan.se/api/` paths above, which match FPL's modern
`fantasy.premierleague.com/api/` shape exactly. Use the modern paths.

### `bootstrap-static` covers almost everything

Top-level keys: `chips`, `events`, `game_settings`, `game_config`, `phases`, `teams`,
`total_players`, `element_stats`, `element_types`, `elements`.

- **463 players** (`elements`), **32 teams** (`teams`), **4 positions** (`element_types`:
  GKP/DEF/MID/FWD, same as FPL).
- **Important correction from initial research**: the 32 entries in `teams` are *not* "16
  Allsvenskan + 16 Superettan" as first assumed, and team ID order does **not** indicate
  division — it's a historical list including teams no longer in the top flight (e.g. Örebro SK,
  IFK Norrköping, Östersunds FK, Varbergs BoIS appear but aren't in the current season). The
  correct way to get the actual 16 competing clubs is to take the **distinct `team_h`/`team_a`
  values that appear in `/api/fixtures/`** — confirmed this yields exactly 16 teams, and those 16
  match bolldata.se's team list 1:1 by name (one exception: Fantasy Allsvenskan calls one club
  `BP`, bolldata calls it `Brommapojkarna` — same club, needs a manual name-alias, not a fuzzy
  match). This mapping is now fully resolved (see `player_id_map`/team mapping in the ingestion
  code) — don't re-derive it from ID ranges.
- Each player (`elements[i]`) includes: `now_cost` (price, in 0.1M units like FPL),
  `selected_by_percent` (ownership %), `total_points`, `form`, `points_per_game`, `status`
  (availability code), `news`, `chance_of_playing_next_round`, plus full per-season cumulative
  stats (`minutes`, `goals_scored`, `assists`, `clean_sheets`, `saves`, cards, etc.).
- `status` uses the **same codes as FPL**: `a`=available, `i`=injured, `d`=doubtful,
  `s`=suspended, `u`=unavailable (e.g. left the club), `n`=not registered/loaned out. Confirmed
  by inspecting live data (44 `i`, 36 `u`, 5 `s`, 4 `d`, 9 `n`, 365 `a` out of 463 players).
- `events` = gameweeks, with `deadline_time`, `finished`, `is_current`, `is_next`,
  `average_entry_score`, `highest_score`, `chip_plays` (chip usage counts per GW), etc.
- Sample player record and full field list are in the appendix below.

### Per-gameweek history (`element-summary/{id}/`)

Returns `history` (list of per-fixture stat lines for the current season — exactly what's
needed for the `player_gameweek_stats` table) and `history_past` (prior-season totals, useful
as a cold-start prior). Each `history` entry includes `round` (gameweek), `opponent_team`,
`was_home`, `total_points`, `minutes`, `value` (price at that point), `selected` (ownership
count), and every scoring stat — **including the two fields below**.

### Bonus points: a different threshold system from FPL's CBIT/CBIRT — now fully confirmed

The official rules page (`fantasy.allsvenskan.se/help/rules`) is a client-rendered SPA with no
server-rendered content, but its text is loaded from a static JSON file
(`/locales/en/rules.json` — the localized copy; the actual numeric constants ship hardcoded in
`/assets/Rules-*.js`, extracted below). This **is** a threshold-based bonus system, just not the
same shape as FPL's 2025/26 CBIT/CBIRT, and — unlike FPL — it does **not** differentiate
defenders from midfielders/forwards.

**Goalkeepers receive no attacking or defending bonus at all.**

**Attacking bonus** — a continuous rate, not a single threshold:
- `+1 point for every 2 key passes` (`key_passes_limit: 2`), i.e. `floor(key_passes / 2)`
- Capped at **2 points max** per player per match (cap reached at 4+ key passes)

**Defending bonus** — a two-tier threshold on one combined stat:
- Reach **10** combined defensive actions in a match → **+1 point**
- Reach **16** combined defensive actions in a match → **+2 points (max — replaces the +1, not
  additive)**
- "Combined defensive actions" = clearances + blocks + interceptions + tackles + ball recoveries
  summed together. The underlying API field is confusingly still named just
  `clearances_blocks_interceptions`, but the official rules text explicitly lists tackles and
  recoveries as part of it too — functionally the same idea as FPL's CBIT, just **one uniform
  10/16 threshold pair for every outfield position**, not separate defender vs.
  midfielder/forward thresholds.

Exact constants, extracted directly from the production JS bundle
(`assets/Rules-BcRbxzmE.js`) shipped on the rules page as of 2026-07-24:

```js
scoring: {
  short_play: 1, long_play: 2, short_play_limit: 59, long_play_limit: 60,
  goals_scored: {1: 6, 3: 5, 4: 5},  // position 2 (DEF) omitted here; confirmed = 6 via live API
  assists: 3,
  clean_sheets: {1: 5, 2: 4, 3: 1},  // position 4 (FWD) omitted here; confirmed = 0 via live API
  saves_limit: 2, saves: 1,          // 1 pt per 2 saves — NOT per 3 like FPL
  penalties_saved: 5, penalties_missed: -2,
  concede_limit: 2, goals_conceded: -1,   // DEF: -1 per 2 conceded (see GKP exception below)
  yellow_cards: -1, red_cards: -3, own_goals: -2,
  key_passes: 1, key_passes_limit: 2,
  clearances_blocks_interceptions: 1, clearances_blocks_interceptions_limit: 10,
  defensive_stats: 2, defensive_stats_limit: 16,
  winning_goals: 1
}
```

Two more things this surfaced that the live `bootstrap-static` API doesn't expose at all:

- **Goalkeepers have a different goals-conceded rule than defenders.** The rules text says GKP
  loses 1 point "for every goal conceded **except the first**" (i.e. first goal free, then −1
  per goal — a harsher, linear rule), whereas DEF follows the bucketed `concede_limit: 2` rule
  (−1 per 2 goals conceded). This distinction exists only in the rules-page text/JS, not in the
  live scoring payload, so it's worth hardcoding into the points-calculation logic rather than
  trying to infer it from data.
- **"Winning goal" bonus (+1)**: whoever scores the match-winning goal gets an extra point. No
  equivalent in FPL.
- **Assist adjudication window**: the rules explicitly say points (particularly assists) "may be
  adjusted up to 14 hours after kickoff of the final match of the gameweek," with the final call
  made by the data provider (Stats Perform). **Ingestion implication**: don't treat a gameweek's
  stats as final immediately after the last match ends — wait ~14h (or re-pull and diff) before
  caching that gameweek as settled training data.

The live `game_config.scoring` payload (`attacking_bonus: 1`, `defending_bonus: 1`) is consistent
with all of this — it just expresses the *already-computed* per-match bonus units at a flat 1
point/unit, while the threshold logic above (extracted from the rules page bundle) is what
produces those units in the first place. For the ML model this means the CBIT-style intermediate
sub-model the brief anticipated is directly implementable now, using the real 10/16 thresholds
and the 2-per-key-pass rate, rather than something to approximate.

### Fields confirmed present: `key_passes`, `clearances_blocks_interceptions`

Both exist at three granularities: season cumulative (`elements[i]`), per-gameweek
(`element-summary/{id}/history[j]`), and per-match with player attribution
(`fixtures[i].stats`, live event). No separate `tackles` or `recoveries` fields exist in this
API (those come from bolldata.se instead, see below) — Fantasy Allsvenskan's own
"defensive actions" stat is the combined `clearances_blocks_interceptions` count, not broken out
further.

### xG / xA: absent

Nothing resembling expected goals/assists anywhere in `bootstrap-static`, `element-summary`, or
`fixtures`. This is the one gap that forces a second source.

### My squad / entry data

`entry/{id}/`, `entry/{id}/history/`, and `entry/{id}/event/{gw}/picks/` are all public reads —
no login required to fetch your own team by ID, same as FPL. `game_config.rules.squad_team_limit`
confirms **max 3 players per real team**, `squad_squadsize: 15`, `squad_total_spend: 1000`
(=100.0M at the 0.1M unit scale), `transfers_cap: 20`, `max_extra_free_transfers: 4` — useful
constants to pull live rather than hardcode.

### Rate limits / politeness

No documented limits, no auth wall, responses are edge-cached. Treat it like the FPL convention:
poll `bootstrap-static` and `fixtures` at most a few times a day, and only re-pull
`element-summary`/`live` for the current gameweek after it finishes. No special headers needed
beyond a normal `User-Agent` (tested with a plain desktop UA string).

---

## 2. Advanced stats: bolldata.se

### It has an undocumented JSON-LD API, not just server-rendered HTML

The site is built on Symfony + **API Platform** — its data pages are server-rendered, but the
interactive widgets (radar charts, scatter plots, squad tables) pull from a real backend API at
`bolldata.se/api/*`. Confirmed by reading the site's own JS bundles (`main.js`,
`team-squad-widget.js`, `matches-page.js`).

Requests must send `Accept: application/ld+json` (plain `application/json` gets a `406`) and
`Referer: https://bolldata.se/` is advisable. No auth required.

Confirmed working endpoints:

| Endpoint | Purpose |
|---|---|
| `/api/team` | All 16 teams with season aggregate advanced stats |
| `/api/team/stats?id={id}` | Single team stat detail |
| `/api/team-advanced/` | Team-level advanced metrics |
| `/api/matches/team/stats?gameweek={gw}&season_name={year}` | Per-match team stats for a GW |
| `/api/matches/player/stats?gameweek={gw}&season_name={year}` | **Per-match player stats for a GW — this is the one that matters** |
| `/api/player/statuses` | Player status/availability info |
| `/api/matches` | Match list |

### The gameweek player-stats endpoint has everything

`GET /api/matches/player/stats?gameweek=13&season_name=2026` returns one entry per match played
that gameweek, each with a `matchData` array of every player who featured, and **each player
entry carries Wyscout-derived advanced stats including**:

- `xgShot` (xG), `xgAssist` (xA), `postShotXG`
- `keyPasses`, `shotAssists`, `shots`, `shotsOnTarget`, `shotsBlocked`
- `interceptions`, `recoveries`, `slidingTackles`, `successfulSlidingTackles`
- `defensiveDuels`, `defensiveDuelsWon`, `aerialDuels`, `aerialDuelsWon`
- `offensiveIndex`, `defensiveIndex` (Wyscout's own composite ratings)
- `progressivePasses`, `progressiveRun`, `touchInBox`, `passesToPenaltyArea`, `crosses`, `dribbles`
- `minutesOnField`, `lineup`, `bench`, `substitutionsIn`, `minuteIn`/`minuteOut`
- Nested `player` object with `id`, `Name`, `roleName`/`roleCode2` (position), birth info

This is a full match-event-derived feature set — richer than what the brief asked for. It's the
single best signal source in this whole project for the "set-piece involvement," "chance
creation," and "defensive contribution" features the model needs, since it has the *raw* actions
(shots, tackles, interceptions) rather than Fantasy Allsvenskan's already-aggregated
attacking/defending bonus points.

**Important — bolldata.se's own player IDs are Wyscout IDs, not Fantasy Allsvenskan's `element`
IDs.** No shared key exists between the two APIs. This is exactly the fuzzy-name-matching problem
the brief anticipated — match on `Name`/`firstName`/`lastName` + team, with a manual override
table for ambiguous cases (common surnames, nickname vs. full name, etc.).

### Politeness constraint — this one matters

`robots.txt` on bolldata.se specifies **`Crawl-delay: 100`** (100 seconds) for `User-agent: *`.
This is a real constraint on the ingestion pipeline: don't poll player-level endpoints in a tight
loop. In practice this is easy to respect because a single `gameweek=` query returns the *entire*
gameweek's player data in one call — the ingestion pipeline should fetch one page per gameweek
after it finishes, not one page per player, so it naturally needs only a handful of requests per
week.

### Update cadence

The brief's premise (~24h after each match) roughly matches what's observable: gameweek 13
finished 2026-07-17–2026-07-18 and its full advanced-stats breakdown was already available when
tested on 2026-07-23, so data is available well before the next deadline in practice.

### Why bolldata.se over the other two candidates

- **Twelve Football**: checked `/pricing` — it's a chat/WhatsApp-driven "Decision Scientist"
  product, not a self-serve API. Cheapest tier is €20/seat/month, credit-based, clearly built for
  scouts/analysts asking questions through a chat UI, not for programmatic ingestion. No public
  API tier exists. Ruled out — not worth paying for a personal project, and it isn't the kind of
  product I could point a script at anyway.
- **FBref**: `https://fbref.com/en/comps/29/Allsvenskan-Stats` returned **HTTP 403** even with a
  normal browser `User-Agent` and `Accept-Language` header — consistent with FBref's known
  Cloudflare-backed anti-scraping stance. It would require scraping HTML (their tables have no
  API) through anti-bot measures, which is both fragile and explicitly the kind of "requires
  scraping HTML rather than a clean API" downside the brief said to flag. Ruled out in favor of
  bolldata.se, which is Allsvenskan-specific, richer (Wyscout match-event data vs. FBref's
  StatsBomb-lite aggregates), and returns clean JSON.

---

## 3. Player identity reconciliation (Fantasy Allsvenskan ↔ bolldata.se)

No shared ID exists between the two sources, so the ingestion pipeline needs a small matching
step:

1. Fuzzy-match on normalized name (strip diacritics, lowercase, handle "First Last" vs.
   "F. Last") + team, using something like `rapidfuzz`.
2. Anything below a confidence threshold (or any 1-to-many collision) goes into a manual
   override table (`player_id_map` — Fantasy Allsvenskan `element` id ↔ bolldata `player` id)
   that a human (me) resolves once and the pipeline then trusts permanently.
3. Because squads only change a handful of times per season (transfers between clubs, new
   signings), this table should be small and stable after an initial backfill pass — not
   something that needs re-solving every gameweek.

---

## Appendix — sample responses

**`bootstrap-static` player record:**
```json
{
  "id": 1, "web_name": "Olsen", "first_name": "Robin", "second_name": "Olsen",
  "element_type": 1, "team": 1, "now_cost": 59, "total_points": 35,
  "selected_by_percent": "1.9", "form": "5.3", "points_per_game": "5.8",
  "status": "a", "chance_of_playing_next_round": 100, "news": "",
  "minutes": 540, "clean_sheets": 3, "saves": 21, "key_passes": 0,
  "clearances_blocks_interceptions": 56, "attacking_bonus": 0, "defending_bonus": 0
}
```

**`game_config.scoring` (authoritative rules payload):**
```json
{
  "short_play": 1, "long_play": 2,
  "goals_scored": {"1": 6, "2": 6, "3": 5, "4": 5},
  "assists": 3,
  "clean_sheets": {"1": 5, "2": 4, "3": 1, "4": 0},
  "penalties_missed": -2,
  "goals_conceded": {"1": -1, "2": -1, "3": 0, "4": 0},
  "yellow_cards": -1, "red_cards": -3, "saves": 1, "penalties_saved": 5,
  "own_goals": -2, "attacking_bonus": 1, "defending_bonus": 1, "winning_goals": 1
}
```
(Keys `"1"`–`"4"` in `goals_scored`/`clean_sheets`/`goals_conceded` are `element_type` — position
— IDs: 1=GKP, 2=DEF, 3=MID, 4=FWD.)

**bolldata.se `matches/player/stats` entry (trimmed):**
```json
{
  "id": 239538,
  "PlayerTeam": {"Team": {"Name": "IFK Göteborg"}, "player": {"Name": "A. Jallow", "roleCode2": "DF"}},
  "xgShot": 0, "xgAssist": 0.18, "keyPasses": 1, "interceptions": 3, "recoveries": 12,
  "slidingTackles": 1, "successfulSlidingTackles": 1, "defensiveDuels": 6, "defensiveDuelsWon": 2,
  "minutesOnField": 76, "lineup": true, "bench": false
}
```

---

## Note on raw responses

Raw JSON responses fetched during this research are on disk at
`/private/tmp/claude-501/.../scratchpad/api_probe/` (session scratchpad, not part of the repo).
Phase 1 (ingestion pipeline) will implement the actual caching-to-disk behavior the brief asks
for (cache raw responses under something like `data/raw_cache/`) as part of the app itself,
rather than relying on these throwaway research files.
