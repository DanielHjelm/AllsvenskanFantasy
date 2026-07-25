from allsvenskan_fantasy.ingest.reconcile import (
    build_bolldata_player_index,
    match_players,
    match_teams,
    normalize_name,
)


def test_normalize_name_strips_diacritics_and_punctuation():
    assert normalize_name("Örgryte IS") == "orgryteis"
    assert normalize_name("F. Ottosson") == "fottosson"
    assert normalize_name("Malmö FF") == "malmoff"


def test_match_teams_by_name_within_fixture_participants():
    fantasy_teams = [
        {"id": 1, "name": "Malmö FF"},
        {"id": 2, "name": "Örebro SK"},  # not in fixtures -- should be excluded
        {"id": 21, "name": "BP"},        # needs the alias to match Brommapojkarna
    ]
    fixture_team_ids = {1, 21}
    bolldata_teams = [
        {"id": 482, "Name": "Malmö FF", "OfficialName": "Malmö FF"},
        {"id": 490, "Name": "Brommapojkarna", "OfficialName": "IF Brommapojkarna"},
    ]
    result = match_teams(fantasy_teams, fixture_team_ids, bolldata_teams)
    assert result[1]["id"] == 482
    assert result[21]["id"] == 490
    assert 2 not in result  # excluded: not a fixture participant this season


def test_build_bolldata_player_index_flattens_teams():
    team_advanced = [
        {
            "id": 482,
            "players": [
                {"playerId": 100, "Name": "A. Test", "firstName": "Alex", "lastName": "Test"},
            ],
        }
    ]
    flat = build_bolldata_player_index(team_advanced)
    assert flat == [
        {"bolldata_player_id": 100, "bolldata_team_id": 482, "name": "A. Test", "first_name": "Alex", "last_name": "Test"}
    ]


def test_match_players_high_confidence_auto_match():
    fantasy_players = [{"id": 1, "first_name": "Robin", "second_name": "Olsen", "web_name": "Olsen", "team_id": 1}]
    bolldata_players = [
        {"bolldata_player_id": 900, "bolldata_team_id": 482, "name": "R. Olsen", "first_name": "Robin", "last_name": "Olsen"}
    ]
    rows = match_players(fantasy_players, bolldata_players, {1: 482})
    assert rows == [
        {"fantasy_player_id": 1, "bolldata_player_id": 900, "match_confidence": 100.0, "match_method": "auto", "notes": None}
    ]


def test_match_players_flags_unmatched_team():
    fantasy_players = [{"id": 1, "first_name": "A", "second_name": "B", "web_name": "AB", "team_id": 99}]
    rows = match_players(fantasy_players, [], fantasy_to_bolldata_team={})
    assert rows[0]["match_method"] == "unmatched"
    assert rows[0]["bolldata_player_id"] is None
    assert "no bolldata.se counterpart" in rows[0]["notes"]


def test_match_players_flags_low_confidence_below_threshold():
    fantasy_players = [{"id": 1, "first_name": "Completely", "second_name": "Different", "web_name": "CD", "team_id": 1}]
    bolldata_players = [
        {"bolldata_player_id": 900, "bolldata_team_id": 482, "name": "X. Unrelated", "first_name": "Xavier", "last_name": "Unrelated"}
    ]
    rows = match_players(fantasy_players, bolldata_players, {1: 482}, confidence_threshold=85.0)
    assert rows[0]["match_method"] == "unmatched"
    assert rows[0]["match_confidence"] < 85.0


def test_match_players_does_not_cross_match_between_teams():
    # Two identically-named players on different teams -- must not cross-match.
    fantasy_players = [{"id": 1, "first_name": "John", "second_name": "Smith", "web_name": "Smith", "team_id": 1}]
    bolldata_players = [
        {"bolldata_player_id": 900, "bolldata_team_id": 999, "name": "J. Smith", "first_name": "John", "last_name": "Smith"},
    ]
    # team 1 maps to bolldata team 482, but the only candidate named "Smith" is on team 999
    rows = match_players(fantasy_players, bolldata_players, {1: 482})
    assert rows[0]["match_method"] == "unmatched"
    assert rows[0]["notes"] == "no candidates on reconciled team"


def test_match_players_resolves_collision_when_two_players_claim_the_same_bolldata_id():
    # "B. Hegland" and "V. Bergh" both fuzzy-match a single bolldata candidate above
    # threshold (the real bug this guards against) -- only the stronger claim should
    # survive as 'auto'; the loser must not silently keep the same bolldata_player_id
    # as an 'auto' match, or downstream code would link its stats to the wrong player.
    fantasy_players = [
        {"id": 167, "first_name": "Bo", "second_name": "Hegland", "web_name": "Hegland", "team_id": 1},
        {"id": 443, "first_name": "Viktor", "second_name": "Bergh", "web_name": "Bergh", "team_id": 1},
    ]
    bolldata_players = [
        {"bolldata_player_id": 15217, "bolldata_team_id": 482, "name": "B. Hegland", "first_name": "Bo", "last_name": "Hegland"},
    ]
    rows = match_players(fantasy_players, bolldata_players, {1: 482}, confidence_threshold=40.0)
    by_id = {r["fantasy_player_id"]: r for r in rows}

    auto_rows = [r for r in rows if r["match_method"] == "auto"]
    assert len(auto_rows) == 1
    assert auto_rows[0]["fantasy_player_id"] == 167  # exact name match wins

    assert by_id[443]["match_method"] == "unmatched"
    assert "lost tie-break" in by_id[443]["notes"]
