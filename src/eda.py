"""
Exploratory analysis tables: league trends, team profiles, early-season records and an
exploratory factor analysis of team statistics. Current season next to history.
"""
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.decomposition import FactorAnalysis

import config as C
from availability import franchise
from features import playoff_teams, rated_games, team_rows

STATS = {"field_goals_made": "fgm", "field_goals_attempted": "fga", "three_point_field_goals_made": "fg3m",
         "three_point_field_goals_attempted": "fg3a", "free_throws_made": "ftm", "free_throws_attempted": "fta",
         "offensive_rebounds": "orb", "defensive_rebounds": "drb", "total_turnovers": "tov", "assists": "ast",
         "steals": "stl", "blocks": "blk", "team_score": "pts"}
PROFILE = ["off_rtg", "def_rtg", "net_rtg", "pace", "efg_pct", "tov_pct", "orb_pct", "ft_rate", "opp_efg_pct",
           "opp_tov_pct", "drb_pct", "fg3a_rate", "ast_pct", "stl_pct", "blk_pct"]


def box_scores():
    """One row per team and game, with the opponent's numbers alongside."""
    keep = ["game_id", "season", "season_type", "game_date", "team_name", "team_home_away", "opponent_team_name"]
    out = []
    for s in range(C.BOX_FROM, C.CURRENT_SEASON + 1):
        d = pd.read_parquet(C.RAW / f"box_{s}.parquet")
        # Total turnovers include team turnovers; some 2017-18 rows lack the total.
        tov = [pd.to_numeric(d[c], errors="coerce") for c in ("total_turnovers", "turnovers", "team_turnovers")]
        d["total_turnovers"] = tov[0].fillna(tov[1] + tov[2].fillna(0))
        for col in ("team_name", "opponent_team_name"):
            d[col] = franchise(d[col], s)
        if s >= C.LIVE_FROM:                                # NBA Cup finals do not count
            g = pd.read_parquet(C.RAW / f"schedule_{s}.parquet", columns=["game_id", "notes_headline"])
            cup = g.loc[g["notes_headline"].fillna("").str.contains("Cup Championship|Tournament Championship"), "game_id"]
            d = d[~d["game_id"].astype(str).isin(cup.astype(str))]
        out.append(d[keep + list(STATS)])
    d = pd.concat(out, ignore_index=True).rename(columns=STATS)
    d = d[(d["season_type"] == 2) & d["team_name"].isin(C.TEAMS) & d["opponent_team_name"].isin(C.TEAMS)]
    num = list(STATS.values())
    d[num] = d[num].apply(pd.to_numeric, errors="coerce")
    d = d[(d["fga"] > 0) & (d["pts"] > 0)].drop_duplicates(["game_id", "team_name"])
    o = d[["game_id", "team_name"] + num].rename(columns={"team_name": "opponent_team_name", **{c: "o_" + c for c in num}})
    return d.merge(o, on=["game_id", "opponent_team_name"])


def profile(x):
    """Pace, ratings and the four factors from summed box scores."""
    def poss(p):
        return x[p + "fga"] - x[p + "orb"] + x[p + "tov"] + 0.44 * x[p + "fta"]
    n = (poss("") + poss("o_")) / 2
    return pd.DataFrame({
        "games": x["games"], "pace": n / x["games"], "off_rtg": 100 * x["pts"] / n, "def_rtg": 100 * x["o_pts"] / n,
        "net_rtg": 100 * (x["pts"] - x["o_pts"]) / n, "ppg": x["pts"] / x["games"],
        "efg_pct": (x["fgm"] + .5 * x["fg3m"]) / x["fga"], "tov_pct": x["tov"] / n,
        "orb_pct": x["orb"] / (x["orb"] + x["o_drb"]), "ft_rate": x["ftm"] / x["fga"],
        "opp_efg_pct": (x["o_fgm"] + .5 * x["o_fg3m"]) / x["o_fga"], "opp_tov_pct": x["o_tov"] / n,
        "drb_pct": x["drb"] / (x["drb"] + x["o_orb"]), "fg3a_rate": x["fg3a"] / x["fga"],
        "fg3_pct": x["fg3m"] / x["fg3a"], "ast_pct": x["ast"] / x["fgm"], "stl_pct": x["stl"] / n,
        "blk_pct": x["blk"] / x["o_fga"]})


def factor_analysis(teams):
    """EFA on standardised team-season statistics; varimax rotation."""
    v = ["pace", "efg_pct", "tov_pct", "orb_pct", "ft_rate", "opp_efg_pct", "opp_tov_pct", "drb_pct",
         "fg3a_rate", "ast_pct", "stl_pct", "blk_pct"]
    past = teams[teams["season"] < C.CURRENT_SEASON]
    # Compare teams with their own season, so the league-wide shift to threes is not a "factor".
    z = lambda t: t.groupby("season")[v].transform(lambda c: (c - c.mean()) / c.std(ddof=0))
    X = z(past).to_numpy()
    R, n, p = np.corrcoef(X.T), len(X), len(v)
    inv = np.linalg.inv(R)
    P = -inv / np.sqrt(np.outer(np.diag(inv), np.diag(inv)))
    off = ~np.eye(p, dtype=bool)
    kmo = (R[off] ** 2).sum() / ((R[off] ** 2).sum() + (P[off] ** 2).sum())
    chi2 = -(n - 1 - (2 * p + 5) / 6) * np.log(np.linalg.det(R))
    eig = np.sort(np.linalg.eigvalsh(R))[::-1]
    rng = np.random.default_rng(C.SEED)
    rand = np.percentile([np.sort(np.linalg.eigvalsh(np.corrcoef(rng.standard_normal((n, p)).T)))[::-1]
                          for _ in range(200)], 95, axis=0)
    k = int(np.argmax(eig < rand))                      # parallel analysis
    fa = FactorAnalysis(k, rotation="varimax", random_state=C.SEED).fit(X)
    L = pd.DataFrame(fa.components_.T, index=v, columns=[f"factor_{i + 1}" for i in range(k)])
    order = (L ** 2).sum().sort_values(ascending=False).index
    sign = np.sign(L.loc[L.abs().idxmax()].to_numpy().diagonal())
    L = (L * sign)[order]
    info = {"teams": n, "kmo": kmo, "bartlett_chi2": chi2, "bartlett_p": stats.chi2.sf(chi2, p * (p - 1) / 2),
            "factors": k, "variance_explained": (L ** 2).sum().sum() / p}
    S = pd.DataFrame(fa.transform(z(teams).to_numpy()) * sign, columns=[f"factor_{i + 1}" for i in range(k)], index=teams.index)[order]
    L.columns = S.columns = [f"factor_{i + 1}" for i in range(k)]
    eigen = pd.DataFrame({"component": range(1, p + 1), "eigenvalue": eig, "random_95th": rand})
    return info, L.rename_axis("statistic").reset_index(), eigen, pd.concat([teams[["season", "team"]], S], axis=1)


def main():
    cur = C.CURRENT_SEASON
    rows = team_rows(rated_games())
    reg = rows[(rows["stage"] == "regular") & rows["win"].notna()]
    made = playoff_teams(rows)
    box = box_scores()
    num = list(STATS.values())
    sums = num + ["o_" + c for c in num]

    # 1. Team-season profiles
    g = box.groupby(["season", "team_name"])
    teams = profile(g[sums].sum().assign(games=g.size())).reset_index().rename(columns={"team_name": "team"})
    wp = reg.groupby(["season", "team"])["win"].mean().rename("win_pct").reset_index()
    teams = teams.merge(wp, on=["season", "team"])
    teams["conference"] = [C.conference(t, s) for t, s in zip(teams["team"], teams["season"])]
    teams["made_playoffs"] = [np.nan if s == cur else int(t in made[s]) for t, s in zip(teams["team"], teams["season"])]
    teams["season_label"] = teams["season"].map(C.season_label)
    teams["is_current"] = (teams["season"] == cur).astype(int)
    teams.round(4).to_csv(C.OUTPUTS / "eda_team_profiles.csv", index=False)

    # 2. League trends
    lg = profile(box.groupby("season")[sums].sum().assign(games=box.groupby("season").size()))
    home = reg[(reg["is_home"] == 1) & (reg["neutral"] == 0)]
    lg["home_win_pct"] = home.groupby("season")["win"].mean()
    lg["avg_margin"] = home.groupby("season")["margin"].apply(lambda m: m.abs().mean())
    lg = lg[["pace", "off_rtg", "ppg", "efg_pct", "fg3a_rate", "fg3_pct", "tov_pct", "orb_pct", "ft_rate",
             "home_win_pct", "avg_margin"]].reset_index()
    lg["season_label"], lg["is_current"] = lg["season"].map(C.season_label), (lg["season"] == cur).astype(int)
    lg.round(4).to_csv(C.OUTPUTS / "eda_league_trends.csv", index=False)

    # 3. What goes with winning: correlation with win%, past seasons and this one
    b = teams[teams["season"] == cur]
    c = pd.DataFrame({"statistic": [x for x in PROFILE if x not in ("off_rtg", "def_rtg", "net_rtg")]})
    # Average of the within-season correlations, so league-wide changes over time do not blur the picture.
    past = teams[teams["season"] < cur].groupby("season")
    c["past_seasons"] = [np.mean([g[x].corr(g["win_pct"]) for _, g in past]) for x in c["statistic"]]
    c["this_season"] = [b[x].corr(b["win_pct"]) for x in c["statistic"]]
    c.round(3).to_csv(C.OUTPUTS / "eda_win_correlations.csv", index=False)

    # 4. How often did teams make the playoffs from each record at this point of the season?
    n = int(reg[reg["season"] == cur].groupby("team").size().median())
    first = reg[(reg["season"] >= 2005)].sort_values("date").groupby(["season", "team"]).head(n)
    w = first.groupby(["season", "team"])["win"].agg(["sum", "size"]).reset_index()
    w = w[(w["size"] == n) & (w["season"] < cur)]
    w["made"] = [int(t in made[s]) for t, s in zip(w["team"], w["season"])]
    edges = sorted({-1, n, *(round(n * q) for q in (.25, .35, .42, .48, .54, .6, .7))})   # no repeats early on
    w["wins"] = pd.cut(w["sum"], edges, labels=[f"{x + 1}-{y}" if y > x + 1 else str(y) for x, y in zip(edges, edges[1:])])
    e = w.groupby("wins", observed=False)["made"].agg(playoff_rate="mean", teams="size").reset_index()
    e.insert(0, "after_games", n)
    e.round(4).to_csv(C.OUTPUTS / "eda_record_to_playoffs.csv", index=False)

    # 5. Win rate with and without stars, against what the ratings expect (last 10+ seasons)
    x = rated_games()
    x = x[(x["stage"] == "regular") & x["home_pts"].notna() & x["season"].between(C.FIRST_TEST_SEASON, cur - 1)]
    exp = 1 / (1 + 10 ** (-(0.9 * (x["home_elo_pre"] - x["away_elo_pre"]) + 50 * (1 - x["neutral"])) / 400))
    won = (x["home_pts"] > x["away_pts"]).astype(float)
    st = pd.concat([pd.DataFrame({"stars": x["h_stars"], "out": x["h_stars_out"], "win": won, "expected": exp}),
                    pd.DataFrame({"stars": x["a_stars"], "out": x["a_stars_out"], "win": 1 - won, "expected": 1 - exp})])
    st = st[st["stars"] > 0]
    st["situation"] = np.select([st["out"] == 0, st["out"] == 1], ["All stars play", "1 star out"], "2+ stars out")
    st = st.groupby("situation").agg(win_rate=("win", "mean"), expected=("expected", "mean"), team_games=("win", "size"))
    st.loc[["All stars play", "1 star out", "2+ stars out"]].round(4).reset_index().to_csv(C.OUTPUTS / "eda_star_absence.csv", index=False)

    # 6. Factor analysis
    info, load, eigen, scores = factor_analysis(teams)
    pd.DataFrame([info]).round(4).to_csv(C.OUTPUTS / "efa_summary.csv", index=False)
    load.round(3).to_csv(C.OUTPUTS / "efa_loadings.csv", index=False)
    eigen.round(3).to_csv(C.OUTPUTS / "efa_eigenvalues.csv", index=False)
    scores.round(3).to_csv(C.OUTPUTS / "efa_scores.csv", index=False)
    fcols = [x for x in scores if x.startswith("factor")]
    m = scores.merge(teams[["season", "team", "win_pct"]])
    print(st.round(3).to_string())
    print("[eda]", len(box), "team games;", len(teams), "team seasons")
    print(lg.round(3).to_string(index=False)); print(c.round(2).to_string(index=False)); print(e.round(3).to_string(index=False))
    print({k: round(float(v), 3) for k, v in info.items()}); print(load.round(2).to_string(index=False)); print(eigen.round(2).T.to_string())
    print("factor vs win%:", {f: round(m[m.season < cur][f].corr(m[m.season < cur]["win_pct"]), 2) for f in fcols})
    print(b.sort_values("net_rtg", ascending=False)[["team", "games", "off_rtg", "def_rtg", "net_rtg", "pace", "fg3a_rate"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
