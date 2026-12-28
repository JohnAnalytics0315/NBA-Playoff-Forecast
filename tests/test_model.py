"""Quick checks on a made-up season. No download needed; they run in seconds."""
import json

import numpy as np
import pandas as pd
import pytest

import config as C
import forecast
from availability import player_ids
from backtest import logistic, season_interval
from features import add_elo, snapshot, srs, team_rows
from simulate import expected_missing, simulate, win_prob

SEASON = 2025
EFFECTS = {"rating": .9, "home": 45, "missing": 5.8, "b2b": 40, "sd": 60}


@pytest.fixture(scope="module")
def season():
    """Every team hosts every other team once. Teams early in the list are better."""
    rng, teams = np.random.default_rng(0), sorted(C.TEAMS)
    skill = {t: 8 - .55 * i for i, t in enumerate(teams)}
    pairs = [(h, a) for h in teams for a in teams if h != a]
    rng.shuffle(pairs)
    days = pd.date_range("2024-10-20", periods=len(pairs) // 8 + 1)
    margin = [round(skill[h] - skill[a] + 2.5 + rng.normal(0, 11)) or 1 for h, a in pairs]
    g = pd.DataFrame({"season": SEASON, "date": [days[i // 8] for i in range(len(pairs))], "home": [p[0] for p in pairs],
                      "away": [p[1] for p in pairs], "home_pts": [110.0 + m for m in margin], "away_pts": 110.0, "neutral": 0, "stage": "regular",
                      "h_miss": 0.0, "a_miss": 0.0, "b2b": 0})
    return g.sort_values(["date", "home"], kind="stable").reset_index(drop=True)


def at(games, cutoff):
    d, future = snapshot(team_rows(add_elo(games)), cutoff)
    return d.assign(exp_missing=0.0), future


@pytest.fixture(scope="module")
def halfway(season):
    return at(season, season["date"].iloc[len(season) // 2])


def test_later_results_do_not_change_a_forecast(season, halfway):
    cutoff, changed = halfway[0]["date"].iloc[0], season.copy()
    later = changed["date"] > cutoff
    changed.loc[later, ["home_pts", "away_pts"]] = changed.loc[later, ["away_pts", "home_pts"]].to_numpy()
    d, future = at(changed, cutoff)
    pd.testing.assert_frame_equal(d, halfway[0])
    a, b = simulate(d, future, EFFECTS, 500), simulate(*halfway, EFFECTS, 500)
    pd.testing.assert_series_equal(a["playoff_prob"], b["playoff_prob"])


def test_places_add_up(halfway):
    r, place = simulate(*halfway, EFFECTS, 2000, places=True)
    assert r["playoff_prob"].between(0, 1).all()
    np.testing.assert_allclose(r.groupby("conference")["playoff_prob"].sum(), C.SPOTS, atol=.02)
    np.testing.assert_allclose(r.groupby("conference")["top6_prob"].sum(), 6)
    np.testing.assert_allclose(r.groupby("conference")["play_in_prob"].sum(), 4)
    np.testing.assert_allclose(place.sum(axis=1), 1)
    assert (r.groupby("conference")["pick"].sum() == C.SPOTS).all()
    assert r["proj_wins"].sum() == pytest.approx(r["wins"].sum() + len(halfway[1]))


def test_no_play_in_before_2021(halfway):
    d, future = halfway
    r = simulate(d.assign(season=2019), future, EFFECTS, 500)
    np.testing.assert_allclose(r.groupby("conference")["playoff_prob"].sum(), C.SPOTS, atol=.05)


def test_missing_players_lower_the_chance(halfway):
    d, future = halfway
    before = simulate(d, future, EFFECTS, 4000).set_index("team")["playoff_prob"]
    team = (before - .5).abs().idxmin()
    after = simulate(d.assign(exp_missing=np.where(d["team"] == team, 15.0, 0.0)), future, EFFECTS, 4000).set_index("team")["playoff_prob"]
    assert after[team] < before[team] - .05


def test_elo_is_zero_sum_and_excuses_absences(season):
    e = add_elo(season)
    np.testing.assert_allclose(e["home_elo"] + e["away_elo"], e["home_elo_pre"] + e["away_elo_pre"])
    lost = season.index[season["home_pts"] < season["away_pts"]][0]
    short = season.copy()
    short.loc[lost, "h_miss"] = 20.0
    assert add_elo(short).loc[lost, "home_elo"] > e.loc[lost, "home_elo"]


def test_margin_rating_finds_the_better_team():
    past = pd.DataFrame({"team": ["A", "B", "B", "C", "A", "C"], "opp": ["B", "A", "C", "B", "C", "A"], "margin": [5, -5, 5, -5, 10, -10]})
    a, b, c = srs(past, ["A", "B", "C"])
    assert a > b > c and a + b + c == pytest.approx(0)


def test_helpers():
    assert win_prob(0) == .5 and win_prob(400) == pytest.approx(10 / 11)
    assert (expected_missing(pd.DataFrame({"missing_now": [0.0], "missing_so_far": [0.0]}), [-3, 1, 1]) == 0).all()
    x = np.random.default_rng(1).normal(size=(20000, 1))
    y = (np.random.default_rng(2).random(20000) < 1 / (1 + np.exp(-1.5 * x[:, 0]))).astype(float)
    assert logistic(x, y)[0] == pytest.approx(1.5, abs=.08)
    low, high = season_interval(pd.Series([.1] * 10), pd.Series(range(10)))
    assert low == pytest.approx(.1) and high == pytest.approx(.1)


def test_conferences():
    for s in (2005, 2027):
        teams = [C.conference(t, s) for t in C.TEAMS]
        assert teams.count("East") == teams.count("West") == 15


def test_the_log_never_changes_a_published_forecast(tmp_path):
    f, keys = tmp_path / "log.csv", ["as_of", "team"]
    forecast.append_log(pd.DataFrame({"as_of": ["2026-12-23"], "team": ["Heat"], "p": [.9]}), f, keys)
    forecast.append_log(pd.DataFrame({"as_of": ["2026-12-23", "2026-12-24"], "team": ["Heat", "Heat"], "p": [.1, .8]}), f, keys)
    assert pd.read_csv(f)["p"].tolist() == [.9, .8]


def test_a_player_keeps_his_id_in_every_season():
    names = pd.Series(["LeBron James", "No Id"])
    whole, decimal = player_ids(pd.Series(["1966", None]), names), player_ids(pd.Series([1966.0, np.nan]), names)
    assert whole.tolist() == decimal.tolist() == ["1966", "No Id"]


def test_old_settings_are_refused(monkeypatch):
    monkeypatch.setattr(forecast, "load_settings", lambda: {"season": C.CURRENT_SEASON - 1, "effects": {}, "absence": {}})
    with pytest.raises(SystemExit, match="backtest.py"):
        forecast.main()


def test_saved_settings_are_complete():
    s = json.loads((C.MODELS / "settings.json").read_text())
    assert set(s["effects"]) == set(EFFECTS) and set(s["absence"]) == {str(x) for x in C.STAGES}
