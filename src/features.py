"""
Transform: team ratings and as-of-date team snapshots.

Ratings are Elo ratings that allow for missing players and tired legs: losing without your
stars costs little, so a rating describes the team at full strength. A snapshot for a date uses only results up to
that date. The remaining schedule is public in advance, so it is allowed; later results never are.
"""
import numpy as np
import pandas as pd

import config as C
from availability import add_availability

K, HOME_ELO, CARRY, MEAN = 20, 80, 0.75, 1505
_cache = {}


def load_games():
    return pd.read_csv(C.PROCESSED / "games.csv", parse_dates=["date"])


def rated_games(with_missing=False):
    """Games with availability and ratings before and after each game."""
    if "games" not in _cache:
        g, now = add_availability(load_games())
        _cache["games"], _cache["missing"] = add_elo(g), now
    return (_cache["games"], _cache["missing"]) if with_missing else _cache["games"]


def add_elo(games, missing_elo=C.MISSING_ELO):
    """75% of a rating carries over to the next season. Play-in and playoff games count too."""
    elo, last = {}, {}
    n = len(games)
    pre_h, pre_a, post_h, post_a = (np.full(n, np.nan) for _ in range(4))
    for i, g in enumerate(games.itertuples(index=False)):
        for t in (g.home, g.away):
            if last.get(t) != g.season:
                elo[t] = CARRY * elo[t] + (1 - CARRY) * MEAN if t in elo else (1500 if g.season == C.FIRST_SEASON else 1300)
                last[t] = g.season
        h, a = elo[g.home], elo[g.away]
        pre_h[i], pre_a[i] = h, a
        if np.isnan(g.home_pts):
            continue
        m = g.home_pts - g.away_pts
        d = (h - a + (0 if g.neutral else HOME_ELO)
             + missing_elo * (g.a_miss - g.h_miss) + C.BACK_TO_BACK_ELO * g.b2b)
        exp = 1 / (1 + 10 ** (-d / 400))
        mult = (abs(m) + 3) ** 0.8 / (7.5 + 0.006 * (d if m > 0 else -d))
        ch = K * mult * ((m > 0) - exp)
        elo[g.home], elo[g.away] = h + ch, a - ch
        post_h[i], post_a[i] = elo[g.home], elo[g.away]
    return games.assign(home_elo_pre=pre_h, away_elo_pre=pre_a, home_elo=post_h, away_elo=post_a)


def team_rows(games):
    """Two rows per game, one from each team's point of view."""
    a = games.rename(columns={"home": "team", "away": "opp", "home_pts": "pts", "away_pts": "opp_pts",
                              "home_elo": "elo", "away_elo_pre": "opp_elo_pre", "h_miss": "missing"}).assign(is_home=1)
    b = games.rename(columns={"away": "team", "home": "opp", "away_pts": "pts", "home_pts": "opp_pts",
                              "away_elo": "elo", "home_elo_pre": "opp_elo_pre", "a_miss": "missing"}).assign(is_home=0)
    cols = ["season", "date", "stage", "team", "opp", "pts", "opp_pts", "elo", "opp_elo_pre", "is_home", "neutral", "missing", "b2b"]
    t = pd.concat([a[cols], b[cols]], ignore_index=True).sort_values(["date", "team"], kind="stable")
    t["margin"] = t["pts"] - t["opp_pts"]
    t["win"] = (t["margin"] > 0).astype(float).where(t["pts"].notna())
    return t


def srs(past, teams):
    """Point margin adjusted for opponents, shrunk slightly so early dates are stable."""
    ix = {t: i for i, t in enumerate(teams)}
    A, b = np.eye(len(teams)) * 3.0, np.zeros(len(teams))
    i, j = past["team"].map(ix).to_numpy(), past["opp"].map(ix).to_numpy()
    np.add.at(A, (i, i), 1.0)
    np.add.at(A, (i, j), -1.0)
    np.add.at(b, i, past["margin"].to_numpy(float))
    r = np.linalg.solve(A, b)
    return r - r.mean()


def snapshot(reg, cutoff):
    """Team table and remaining games as of the end of `cutoff`. `reg` = one season, team rows."""
    season = int(reg["season"].iloc[0])
    teams = sorted(reg["team"].unique())
    conf = {t: C.conference(t, season) for t in teams}
    past = reg[(reg["date"] <= cutoff) & reg["win"].notna()]
    future = reg.loc[((reg["date"] > cutoff) | reg["win"].isna()) & (reg["is_home"] == 1),
                     ["date", "team", "opp", "neutral", "b2b"]].rename(columns={"team": "home", "opp": "away"})
    g = past.groupby("team")
    d = pd.DataFrame({"team": teams}).set_index("team")
    d["season"], d["conference"], d["date"] = season, pd.Series(conf), cutoff
    d["games_played"] = g.size()
    d["wins"] = g["win"].sum()
    d["losses"] = d["games_played"] - d["wins"]
    d["win_pct"] = g["win"].mean()
    d["ppg"], d["opp_ppg"], d["point_diff"] = g["pts"].mean(), g["opp_pts"].mean(), g["margin"].mean()
    d["elo"] = g["elo"].last()
    d["last10_win_pct"] = g["win"].apply(lambda s: s.tail(10).mean())
    d["sos_elo"] = g["opp_elo_pre"].mean()
    same = past[past["team"].map(conf) == past["opp"].map(conf)]
    d["conf_win_pct"] = same.groupby("team")["win"].mean()
    d["conf_win_pct"] = d["conf_win_pct"].fillna(d["win_pct"])
    d["srs"] = srs(past, teams)
    d["missing_now"] = g["missing"].apply(lambda s: s.tail(5).mean())     # last 5 games
    d["missing_so_far"] = g["missing"].mean()
    d["games_remaining"] = (future["home"].value_counts().reindex(teams, fill_value=0)
                            + future["away"].value_counts().reindex(teams, fill_value=0))
    # Standings: win%, then head-to-head among tied teams, then conference record.
    d["h2h"] = 0.0
    for _, tied in d.groupby(["conference", "win_pct"]):
        if len(tied) > 1:
            m = past[past["team"].isin(tied.index) & past["opp"].isin(tied.index)]
            d.loc[tied.index, "h2h"] = m.groupby("team")["win"].mean().reindex(tied.index).fillna(.5)
    order = d.sort_values(["win_pct", "h2h", "conf_win_pct", "point_diff"], ascending=False)
    d["conf_rank"] = order.groupby("conference").cumcount() + 1
    d = d.drop(columns="h2h").reset_index()
    d[["wins", "losses"]] = d[["wins", "losses"]].astype(int)
    return d, future


def stage_dates(reg):
    """First date on which the average team has played N games, for each stage."""
    done = reg[reg["win"].notna()]
    avg = done.groupby("date").size().cumsum() / reg["team"].nunique()
    out = {}
    for s in C.STAGES:
        hit = avg[avg >= s]
        if len(hit) and hit.index[0] < reg["date"].max():
            out[s] = hit.index[0]
    return out


def playoff_teams(rows):
    return rows[rows["stage"] == "playoffs"].groupby("season")["team"].agg(set).to_dict()
