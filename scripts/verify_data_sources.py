"""
Throwaway Phase 0 script: confirms the endpoints documented in DATA_SOURCES.md
still work and prints a quick summary. Not part of the real ingestion pipeline
(that comes in Phase 2) — stdlib only, no dependencies required.

Usage: python3 scripts/verify_data_sources.py
"""
import gzip
import json
import urllib.request

UA = "Mozilla/5.0 (compatible; AllsvenskanFantasyResearch/0.1)"


def get_json(url: str, extra_headers: dict | None = None) -> dict:
    headers = {"User-Agent": UA, "Accept-Encoding": "gzip"}
    headers.update(extra_headers or {})
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw = resp.read()
        if resp.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
        return json.loads(raw)


def check_fantasy_allsvenskan() -> None:
    print("=== Fantasy Allsvenskan API ===")
    data = get_json("https://fantasy.allsvenskan.se/api/bootstrap-static/")
    players = data["elements"]
    teams = data["teams"]
    events = data["events"]
    current_gw = next((e for e in events if e["is_current"]), None)
    next_gw = next((e for e in events if e["is_next"]), None)
    print(f"  Players: {len(players)}  Teams: {len(teams)}  Gameweeks: {len(events)}")
    if current_gw:
        print(f"  Current GW: {current_gw['name']} (finished={current_gw['finished']})")
    if next_gw:
        print(f"  Next GW: {next_gw['name']} deadline={next_gw['deadline_time']}")

    sample = players[0]
    print(f"  Sample player: {sample['web_name']} price={sample['now_cost']/10}M "
          f"status={sample['status']} pts={sample['total_points']}")

    scoring = data["game_config"]["scoring"]
    print(f"  attacking_bonus worth {scoring['attacking_bonus']} pt/unit, "
          f"defending_bonus worth {scoring['defending_bonus']} pt/unit")

    history = get_json(f"https://fantasy.allsvenskan.se/api/element-summary/{sample['id']}/")
    print(f"  element-summary OK: {len(history['history'])} GW rows for {sample['web_name']}")

    fixtures = get_json("https://fantasy.allsvenskan.se/api/fixtures/")
    print(f"  fixtures OK: {len(fixtures)} total fixtures")


def check_bolldata() -> None:
    print("\n=== bolldata.se API ===")
    headers = {"Accept": "application/ld+json", "Referer": "https://bolldata.se/"}
    teams = get_json("https://bolldata.se/api/team", headers)
    print(f"  Teams: {teams['hydra:totalItems']}")

    gw_stats = get_json(
        "https://bolldata.se/api/matches/player/stats?gameweek=13&season_name=2026",
        headers,
    )
    n_matches = len(gw_stats["hydra:member"])
    n_players = sum(len(m["matchData"]) for m in gw_stats["hydra:member"])
    print(f"  GW13: {n_matches} matches, {n_players} player-match rows")
    sample = gw_stats["hydra:member"][0]["matchData"][0]
    name = sample["PlayerTeam"]["player"]["Name"]
    print(f"  Sample: {name} xgShot={sample['xgShot']} xgAssist={sample['xgAssist']} "
          f"keyPasses={sample.get('keyPasses', 'n/a')}")


if __name__ == "__main__":
    check_fantasy_allsvenskan()
    check_bolldata()
    print("\nAll endpoints reachable.")
