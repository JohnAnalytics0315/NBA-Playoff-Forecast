"""
Set up the model and test it the way it is used live.

- Game effects (rating gap, home court, missing players, rest) for a season are estimated
  on the 10 seasons before it.
- Uncertainty is tuned on 2004-05 to 2014-15. The test seasons, 2015-16 on, play no part in it.
"""
import json

import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score

import config as C
from features import playoff_teams, rated_games, snapshot, stage_dates, team_rows
from simulate import expected_missing, simulate

ELO = np.log(10) / 400


def logistic(X, y):
    """Plain logistic regression without intercept (Newton's method)."""
    b = np.zeros(X.shape[1])
    for _ in range(30):
        q = 1 / (1 + np.exp(-X @ b))
        b += np.linalg.solve((X.T * (q * (1 - q))) @ X, X.T @ (y - q))
    return b


def game_effects(games, season, absences=True):
    """Weights in rating points, learned from the 10 seasons before `season`."""
    g = games[games["season"].between(max(2005, season - C.GAME_WINDOW), season - 1)]
    X = np.c_[(g["home_elo_pre"] - g["away_elo_pre"]) * ELO, 1 - g["neutral"], g["a_miss"] - g["h_miss"], g["b2b"]]
    b = np.zeros(4)
    use = [0, 1, 2, 3] if absences else [0, 1, 3]
    b[use] = logistic(X[:, use].astype(float), (g["home_pts"] > g["away_pts"]).to_numpy(float))
    return {"rating": b[0], "home": b[1] / ELO, "missing": b[2] / ELO, "b2b": b[3] / ELO}


def absence_model(snaps, season, stage):
    """Later absences explained by absences now (last 5 games) and so far this season."""
    d = pd.concat([x for s, st, x, _ in snaps if st == stage and season - C.ABSENCE_WINDOW <= s < season])
    d = d.dropna(subset=["missing_later"])
    X = np.c_[np.ones(len(d)), d["missing_now"], d["missing_so_far"]]
    return np.linalg.lstsq(X, d["missing_later"], rcond=None)[0].tolist()


def build_snapshots(rows, seasons):
    made, out = playoff_teams(rows), []
    for season in seasons:
        reg = rows[(rows["season"] == season) & (rows["stage"] == "regular")]
        for stage, cutoff in stage_dates(reg).items():
            d, fut = snapshot(reg, cutoff)
            d["missing_later"] = d["team"].map(reg[reg["date"] > cutoff].groupby("team")["missing"].mean())
            d["games_stage"], d["made"] = stage, d["team"].isin(made[season]).astype(int)
            out.append((season, stage, d, fut))
    return out


def season_interval(diff, season, n=5000):
    """95% interval for a mean difference. Whole seasons are redrawn, because teams within one are not independent."""
    g = diff.groupby(season).agg(["sum", "size"]).to_numpy(float)
    i = np.random.default_rng(C.SEED).integers(0, len(g), (n, len(g)))
    return np.percentile(g[i, 0].sum(1) / g[i, 1].sum(1), [2.5, 97.5])


BACKTEST_COLS = ["season", "games_stage", "team", "conference", "playoff_prob", "pick", "standings_pick", "made",
                 "correct", "standings_correct", "confident"]


def main():
    all_games = rated_games()
    games = all_games[(all_games["stage"] == "regular") & all_games["home_pts"].notna()]
    snaps = build_snapshots(team_rows(all_games), range(2005, C.CURRENT_SEASON))

    # Uncertainty, on the tuning seasons only
    base = game_effects(games, C.FIRST_TEST_SEASON)
    early = {st: absence_model(snaps, C.FIRST_TEST_SEASON, st) for st in C.HEADLINE_STAGES}
    loss = {}
    for sd in range(0, 121, 20):
        r = pd.concat([simulate(d.assign(exp_missing=expected_missing(d, early[st])), f, {**base, "sd": sd}, C.N_SIMS_TUNE, s)
                       for s, st, d, f in snaps if s in C.SD_TUNE_SEASONS and st in C.HEADLINE_STAGES])
        loss[sd] = log_loss(r["made"], r["playoff_prob"])
    sd = min(loss, key=loss.get)
    print("[backtest] uncertainty:", sd, {k: round(v, 4) for k, v in loss.items()})

    out = []
    for s, st, d, f in snaps:
        if s >= C.FIRST_TEST_SEASON:
            d = d.assign(exp_missing=expected_missing(d, absence_model(snaps, s, st)))
            out.append(simulate(d, f, {**game_effects(games, s), "sd": sd}, C.N_SIMS, C.SEED + s))
    r = pd.concat(out)
    r["correct"] = (r["pick"] == r["made"]).astype(int)
    r["standings_correct"] = (r["standings_pick"] == r["made"]).astype(int)
    r["confident"] = ((r["playoff_prob"] >= C.CONFIDENT) | (r["playoff_prob"] <= 1 - C.CONFIDENT)).astype(int)
    r[BACKTEST_COLS].round(4).to_csv(C.OUTPUTS / "backtest_teams.csv", index=False)

    def score(name, x):
        c = x[x["confident"] == 1]
        gap = x["correct"] - x["standings_correct"]
        low, high = season_interval(gap, x["season"])
        return {"games_stage": name, "model_accuracy": x["correct"].mean(), "standings_accuracy": x["standings_correct"].mean(),
                "gap": gap.mean(), "gap_low": low, "gap_high": high,
                "confident_accuracy": c["correct"].mean(), "confident_share": x["confident"].mean(),
                "auc": roc_auc_score(x["made"], x["playoff_prob"]), "log_loss": log_loss(x["made"], x["playoff_prob"]),
                "brier": brier_score_loss(x["made"], x["playoff_prob"]), "forecasts": len(x)}
    head = r[r["games_stage"].isin(C.HEADLINE_STAGES)]
    m = pd.DataFrame([score("20-40-60", head)] + [score(s, x) for s, x in r.groupby("games_stage")]).round(6)
    m.to_csv(C.OUTPUTS / "backtest_accuracy.csv", index=False)
    print(m.to_string(index=False), "\ncorrect calls:", head["correct"].sum(), "of", len(head))
    by = head.groupby("season")[["correct", "standings_correct"]].mean().round(4).reset_index()
    by["season_label"] = by["season"].map(C.season_label)
    by.to_csv(C.OUTPUTS / "backtest_by_season.csv", index=False)
    print(by.to_string(index=False))
    head = head.assign(bin=pd.cut(head["playoff_prob"], np.linspace(0, 1, 11), include_lowest=True, labels=False))
    cal = head.groupby("bin").agg(forecast=("playoff_prob", "mean"), actual=("made", "mean"), teams=("team", "size"))
    cal.round(4).reset_index().to_csv(C.OUTPUTS / "backtest_calibration.csv", index=False)
    print(cal.round(3).to_string())

    # Settings for the live forecast, from the most recent completed seasons
    live = {**game_effects(games, C.CURRENT_SEASON), "sd": sd}
    absence = {str(st): absence_model(snaps, C.CURRENT_SEASON, st) for st in C.STAGES}
    (C.MODELS / "settings.json").write_text(json.dumps({"season": C.CURRENT_SEASON, "version": C.MODEL_VERSION, "effects": live, "absence": absence}, indent=2))
    print("[backtest] live settings:", {k: round(float(v), 2) for k, v in live.items()})


if __name__ == "__main__":
    main()
