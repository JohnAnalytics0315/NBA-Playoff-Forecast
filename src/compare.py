"""
Is the model worth its complexity? The same test as backtest.py for simpler and alternative models.

- Current top 8            no model at all
- Point margin only        this season's opponent-adjusted margin, no Elo
- Without missing players  the live model with everything about absences removed
- Elo + point margin       a tuned alternative: better on 2007-08 to 2014-15, where it was designed,
                           but not on the test seasons, so it is not used

Run after backtest.py. Nothing here changes the live forecast.
"""
import numpy as np
import pandas as pd
from sklearn.metrics import log_loss

import config as C
from backtest import ELO, absence_model, build_snapshots, game_effects, logistic, season_interval
from features import add_elo, rated_games, team_rows
from simulate import expected_missing, simulate

N_SIMS, SD, SD_GAMES = 4000, 60, 20
KEY = ["season", "games_stage", "team"]


def remaining_games(d, fut, won):
    """One row per remaining game: home minus away as known at the snapshot, and whether the home team won."""
    t = d.set_index("team")
    diff = lambda c: t[c].reindex(fut["home"]).to_numpy(float) - t[c].reindex(fut["away"]).to_numpy(float)
    y = won.reindex(pd.MultiIndex.from_frame(fut[["date", "home"]])).to_numpy(float)
    return pd.DataFrame({"rating": diff("elo"), "margin": diff("srs"), "home": 1.0 - fut["neutral"].to_numpy(),
                         "missing": -diff("exp_missing"), "b2b": fut["b2b"].to_numpy(float), "won": y}).dropna(subset=["won"])


def margin_model(snaps, won, inputs, shrink):
    """Weights learned from how the remaining games of the 10 seasons before turned out."""
    for season in range(C.FIRST_TEST_SEASON, C.CURRENT_SEASON):
        ab = {st: absence_model(snaps, season, st) for st in C.STAGES}
        g = pd.concat([remaining_games(d.assign(exp_missing=expected_missing(d, ab[st])), f, won) for s, st, d, f in snaps
                       if max(2005, season - C.GAME_WINDOW) <= s < season])
        p = dict(zip(inputs, logistic(g[inputs].to_numpy() * ELO, g["won"].to_numpy())))
        for s, st, d, f in snaps:
            if s == season:
                sd = SD * np.sqrt(2 * SD_GAMES / (SD_GAMES + d["games_played"].mean())) if shrink else SD
                yield simulate(d.assign(exp_missing=expected_missing(d, ab[st])), f, {**p, "sd": sd}, N_SIMS, C.SEED + s)


def no_absences(all_games):
    """Ratings that ignore who was missing, and no allowance for it later."""
    base = all_games.drop(columns=["home_elo_pre", "away_elo_pre", "home_elo", "away_elo"])
    plain = add_elo(base, missing_elo=0)
    snaps = build_snapshots(team_rows(plain), range(C.FIRST_TEST_SEASON, C.CURRENT_SEASON))
    games = plain[(plain["stage"] == "regular") & plain["home_pts"].notna()]
    weights = {s: game_effects(games, s, absences=False) for s in range(C.FIRST_TEST_SEASON, C.CURRENT_SEASON)}
    for s, st, d, f in snaps:
        yield simulate(d.assign(exp_missing=0.0), f, {**weights[s], "sd": SD}, N_SIMS, C.SEED + s)


def main():
    all_games = rated_games()
    snaps = build_snapshots(team_rows(all_games), range(2005, C.CURRENT_SEASON))
    g = all_games[(all_games["stage"] == "regular") & all_games["home_pts"].notna()]
    won = (g["home_pts"] > g["away_pts"]).astype(float).set_axis(pd.MultiIndex.from_frame(g[["date", "home"]]))
    live = pd.read_csv(C.OUTPUTS / "backtest_teams.csv")
    models = {"Model": live,
              "Without missing players": pd.concat(no_absences(all_games)),
              "Point margin only": pd.concat(margin_model(snaps, won, ["margin", "home", "b2b"], False)),
              "Elo + point margin": pd.concat(margin_model(snaps, won, ["rating", "margin", "home", "missing", "b2b"], True))}

    loss = lambda x: -np.log(np.where(x["made"] == 1, x["playoff_prob"], 1 - x["playoff_prob"]).clip(1e-4))
    out = []
    for stages, label in ((C.STAGES, "all"), (C.HEADLINE_STAGES, "20-40-60"), (C.STAGES[:3], "10-20-30")):
        base = live[live["games_stage"].isin(stages)].sort_values(KEY).reset_index(drop=True)
        out.append({"model": "Current top 8", "stages": label, "accuracy": base["standings_correct"].mean()})
        for k, x in models.items():
            x = x[x["games_stage"].isin(stages)].sort_values(KEY).reset_index(drop=True)
            assert (x[KEY] == base[KEY]).all(axis=None)
            d = pd.Series(loss(x) - loss(base))
            low, high = season_interval(d, x["season"])
            out.append({"model": k, "stages": label, "accuracy": (x["pick"] == x["made"]).mean(), "log_loss": log_loss(x["made"], x["playoff_prob"]),
                        "extra_loss": d.mean(), "extra_low": low, "extra_high": high})
    out = pd.DataFrame(out).round(4)
    out.to_csv(C.OUTPUTS / "backtest_comparison.csv", index=False)
    print("[compare] log loss: lower is better; extra_loss is against the live model, with a 95% interval")
    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
