"""
Forecast the current season from the latest results. Also writes the weekly history (each
date uses only what was known then), key missing players, likely final places and team games.

The weekly history is worked out again on every run. The two log files are not: they keep every forecast exactly
as it was first published, so the model can be judged on what it really said.
"""
import json

import numpy as np
import pandas as pd

import config as C
from availability import REPLACEMENT
from features import playoff_teams, rated_games, snapshot, team_rows
from simulate import expected_missing, simulate, strength, win_prob


LOG_DAYS = 7            # each run also logs the win chances of the games in the next 7 days


def load_settings():
    return json.loads((C.MODELS / "settings.json").read_text())


def append_log(new, path, keys):
    """Add rows to a log. Rows already there are never changed."""
    if path.exists():
        old = pd.read_csv(path)
        both = pd.concat([old.astype({k: str for k in keys}), new.astype({k: str for k in keys})], ignore_index=True)
        new = both.drop_duplicates(keys, keep="first")
    new.to_csv(path, index=False)


def write_logs(now, games, latest):
    """`games` = one row per team and game, as in current_games.csv."""
    d = now[["as_of", "season", "team", "wins", "losses", "proj_wins", "playoff_prob", "forecast"]].assign(model=C.MODEL_VERSION)
    append_log(d, C.OUTPUTS / "forecast_log.csv", ["as_of", "team"])
    dates = pd.to_datetime(games["date"])
    soon = games[(games["is_home"] == 1) & games["win_chance"].notna() & (dates > latest) & (dates <= latest + pd.Timedelta(days=LOG_DAYS))]
    g = pd.DataFrame({"as_of": f"{latest:%Y-%m-%d}", "date": soon["date"].astype(str), "home": soon["team"], "away": soon["opp"],
                      "home_win_chance": soon["win_chance"], "model": C.MODEL_VERSION})
    append_log(g, C.OUTPUTS / "game_log.csv", ["as_of", "date", "home"])


def main():
    s = C.CURRENT_SEASON
    settings = load_settings()
    if settings["season"] != s:
        raise SystemExit(f"[forecast] the model settings are for {C.season_label(settings['season'])}. Run: python src/backtest.py")
    p = settings["effects"]

    def absence_coef(d):
        stage = min(C.STAGES, key=lambda x: abs(x - d["games_played"].mean()))
        return settings["absence"][str(stage)]

    games, missing = rated_games(with_missing=True)
    rows = team_rows(games)
    reg = rows[(rows["season"] == s) & (rows["stage"] == "regular")]
    latest = reg.loc[reg["win"].notna(), "date"].max()
    if pd.isna(latest):
        raise SystemExit("[forecast] the season has not started")

    # Weekly points once every team has a few games, always ending on the latest date.
    per_team = reg[reg["win"].notna()].groupby("date").size().cumsum() / 30
    start = per_team[per_team >= 5].index[0]
    dates = sorted(set(pd.date_range(latest, start, freq="-7D")))
    trend = []
    for dt in dates:
        d, fut = snapshot(reg, dt)
        d["exp_missing"] = expected_missing(d, absence_coef(d))
        r, place = simulate(d, fut, p, places=True)
        r["as_of"] = dt.date()
        trend.append(r)
    # Once all 16 playoff teams are known, show the real result instead of a chance.
    field = playoff_teams(rows).get(s, set())
    decided = len(field) == 2 * C.SPOTS
    if decided:
        r["pick"] = r["team"].isin(field).astype(int)
        r["playoff_prob"] = r["pick"].astype(float)
    now = r.copy()

    # What if a team's missing key players came back now?
    lost = (missing["value"] - REPLACEMENT).groupby(missing["team"]).sum()
    back = {}
    for t, v in ({} if decided else lost).items():
        w = d.copy()
        w.loc[w["team"] == t, ["missing_now", "missing_so_far"]] -= v
        w[["missing_now", "missing_so_far"]] = w[["missing_now", "missing_so_far"]].clip(lower=0)
        w["exp_missing"] = expected_missing(w, absence_coef(w))
        back[t] = simulate(w, fut, p).set_index("team")["playoff_prob"][t]
    now["prob_if_back"] = now["team"].map(back).fillna(now["playoff_prob"]).clip(lower=now["playoff_prob"])

    now["chance_rank"] = now.groupby("conference")["playoff_prob"].rank(ascending=False, method="first").astype(int)
    now["forecast"] = now["pick"].map({1: "In", 0: "Out"})
    prev = trend[-2 if len(trend) > 1 else -1].set_index("team")["playoff_prob"]
    now["change_7d"] = now["playoff_prob"] - now["team"].map(prev)
    cols = ["season", "as_of", "team", "conference", "conf_rank", "chance_rank", "wins", "losses", "win_pct",
            "point_diff", "srs", "elo", "last10_win_pct", "games_remaining", "proj_wins", "wins_low", "wins_high",
            "playoff_prob", "change_7d", "top6_prob", "play_in_prob", "forecast", "missing_now", "prob_if_back"]
    now = now.sort_values(["conference", "playoff_prob"], ascending=[True, False])[cols].round(4)
    now.to_csv(C.OUTPUTS / "current_forecast.csv", index=False)
    pd.concat(trend)[["as_of", "team", "conference", "wins", "losses", "conf_rank", "elo", "proj_wins",
                      "playoff_prob", "top6_prob", "play_in_prob", "wins_low", "wins_high", "last10_win_pct",
                      "games_remaining", "pick"]].round(4).to_csv(C.OUTPUTS / "current_trend.csv", index=False)
    missing.assign(value=missing["value"].round(1)).to_csv(C.OUTPUTS / "current_missing_players.csv", index=False)

    pd.DataFrame([{"team": t, "place": k + 1, "probability": round(place[i, k], 4)}
                  for i, t in enumerate(r["team"]) for k in range(15)]).to_csv(C.OUTPUTS / "current_places.csv", index=False)

    # Every team's games: results so far and the chance to win each remaining game
    st = pd.Series(strength(d, p), index=d["team"])
    g = reg.copy()
    diff = g["team"].map(st).to_numpy() - g["opp"].map(st).to_numpy() + np.where(g["is_home"] == 1, 1, -1) * (
        p["home"] * (1 - g["neutral"]) + p["b2b"] * g["b2b"]).to_numpy()
    g["win_chance"] = np.where(g["win"].isna(), win_prob(diff), np.nan).round(3)
    g["result"] = g["win"].map({1.0: "W", 0.0: "L"})
    g["date"] = g["date"].dt.date
    g = g[["date", "team", "opp", "is_home", "result", "pts", "opp_pts", "margin", "win_chance"]].sort_values(["team", "date"])
    g.to_csv(C.OUTPUTS / "current_games.csv", index=False)
    if not decided:
        write_logs(now, g, latest)

    print(f"[forecast] {C.season_label(s)} as of {latest:%Y-%m-%d}, {len(dates)} weekly points")
    print(now[["team", "conference", "conf_rank", "wins", "losses", "proj_wins", "playoff_prob", "change_7d",
               "forecast", "prob_if_back"]].to_string(index=False))


if __name__ == "__main__":
    main()
