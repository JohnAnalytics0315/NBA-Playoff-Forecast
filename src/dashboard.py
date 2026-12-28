"""
Tidy tables for the Power BI dashboard, written to outputs/dashboard. Runs after forecast and eda.
The report reads only these files; wording that depends on the numbers is prepared here.
"""
import numpy as np
import pandas as pd

import config as C

OUT = C.OUTPUTS / "dashboard"
WEEKS_SHOWN = 8

# Perspective of the court in the page background: floor position in metres -> pixel on the 1600 x 900 page.
COURT_TO_PAGE = np.array([[28.41622, 13.367235, 800.000013],
                          [0.0, -9.859499, 299.568686],
                          [-0.0, 0.016709, 1.0]])

STATS = [("off_rtg", "Offence (points per 100)", 1, True), ("def_rtg", "Defence (allowed per 100)", 1, False),
         ("efg_pct", "Shooting (eFG%)", 100, True), ("opp_efg_pct", "Opponent shooting", 100, False),
         ("orb_pct", "Offensive rebounds, %", 100, True), ("drb_pct", "Defensive rebounds, %", 100, True),
         ("tov_pct", "Turnovers, %", 100, False), ("opp_tov_pct", "Forced turnovers, %", 100, True)]
LEAGUE = [("fg3a_rate", "Shots taken from three", 100, "%"), ("off_rtg", "Points per 100 possessions", 1, ""),
          ("pace", "Possessions per game", 1, ""), ("orb_pct", "Offensive rebounds", 100, "%"),
          ("tov_pct", "Turnovers", 100, "%"), ("home_win_pct", "Home wins", 100, "%")]
WINNING = {"efg_pct": "Shooting (eFG%)", "drb_pct": "Defensive rebounds", "blk_pct": "Blocks",
           "fg3a_rate": "Three-point share", "stl_pct": "Steals", "opp_tov_pct": "Forced turnovers",
           "orb_pct": "Offensive rebounds", "tov_pct": "Turnovers", "opp_efg_pct": "Opponent shooting"}
# Best team in each season: (statistic, label, multiplier, unit, is a high value good?)
LEADERS = [("net_rtg", "Point margin per 100", 1, "", True), ("off_rtg", "Offence, points per 100", 1, "", True),
           ("def_rtg", "Defence, allowed per 100", 1, "", False), ("efg_pct", "Shooting (eFG%)", 100, "%", True),
           ("tov_pct", "Fewest turnovers", 100, "%", False), ("opp_tov_pct", "Forced turnovers", 100, "%", True),
           ("orb_pct", "Offensive rebounds", 100, "%", True), ("drb_pct", "Defensive rebounds", 100, "%", True)]


def name(t):
    return "Trail Blazers" if t == "Trailblazers" else t


def pct(p):
    return ">99%" if p > .995 else "<1%" if p < .01 else f"{p:.0%}"


def nth(n):
    return f"{n}{'th' if n % 100 in (11, 12, 13) else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def day(d):
    d = pd.Timestamp(d)
    return f"{d:%b} {d.day}"


def read(f):
    return pd.read_csv(C.OUTPUTS / f"{f}.csv")


def save(df, f):
    df.to_csv(OUT / f"{f}.csv", index=False)


def court_layout(d):
    """Pixel positions for one date: x follows the playoff chance, rows are chosen so labels do not overlap."""
    def at(conf, p, y):
        q = COURT_TO_PAGE @ [(-1 if conf == "West" else 1) * 12.725 * p, y, 1]
        return q[0] / q[2], q[1] / q[2]

    d = d.sort_values(["conference", "playoff_prob"], ascending=[True, False]).reset_index(drop=True)
    kind = np.where(d["playoff_prob"] >= .95, "top", np.where(d["playoff_prob"] <= .05, "bottom", "label"))
    pos, taken = {}, []
    for c in ("West", "East"):
        for k in ("top", "bottom"):
            for n, i in enumerate(d.index[(d["conference"] == c) & (kind == k)]):
                if k == "top":
                    p, y = d.at[i, "playoff_prob"] - .06 * (n // 3), -2.6 - 1.15 * (n % 3)
                else:
                    p, y = max(d.at[i, "playoff_prob"], .035) + .055 * (n // 4), -5.6 + 1.15 * (n % 4)
                pos[i] = at(c, p, y)
                taken.append((*pos[i], 18, 18))
    rows = [5.9, 4.1, 2.35, .6, -1.1, -2.8]
    ids = list(d.index[kind == "label"])
    width = {i: 34 + 6.9 * len(f"{name(d.at[i, 'team'])} {pct(d.at[i, 'playoff_prob'])}") for i in ids}
    if ids:
        n, k = len(ids), len(rows)
        box = np.array([[(*at(d.at[i, "conference"], d.at[i, "playoff_prob"], y), width[i], 24) for y in rows] for i in ids]).reshape(-1, 4)

        def clash(a, b):
            """Overlap area of every box in a with every box in b, with a little air between them."""
            dx, dy = (np.abs(a[:, None, m] - b[None, :, m]) for m in (0, 1))
            return (np.clip((a[:, None, 2] + b[None, :, 2]) / 2 + 4 - dx, 0, None)
                    * np.clip((a[:, None, 3] + b[None, :, 3]) / 2 + 1 - dy, 0, None))

        pair = clash(box, box)
        fixed = np.tile(.5 * np.abs(np.arange(k) - 2.0), n) + (3 * clash(box, np.array(taken, float)).sum(1) if taken else 0)
        rng, best, best_cost = np.random.default_rng(C.SEED), None, np.inf
        for _ in range(60):
            pick = rng.integers(0, k, n)
            for _ in range(20):
                before = pick.copy()
                for i in rng.permutation(n):
                    others = np.delete(np.arange(n) * k + pick, i)
                    pick[i] = np.argmin(pair[i * k:(i + 1) * k][:, others].sum(1) + fixed[i * k:(i + 1) * k])
                if (pick == before).all():
                    break
            at_ = np.arange(n) * k + pick
            total = (pair[np.ix_(at_, at_)].sum() - pair[at_, at_].sum()) / 2 + fixed[at_].sum()
            if total < best_cost:
                best, best_cost = at_, total
        for i, j in zip(ids, best):
            pos[i] = box[j, :2]
    return pd.DataFrame({"team": d["team"], "court_kind": kind, "court_x": [round(pos[i][0]) for i in d.index],
                         "court_y": [round(pos[i][1]) for i in d.index],
                         "court_width": [round(width.get(i, 0)) for i in d.index]})


def forecast_table(now, trend):
    f = trend.sort_values(["as_of", "team"]).copy()
    dates = sorted(f["as_of"].unique())
    f["order"] = f.groupby(["as_of", "conference"])["playoff_prob"].rank(ascending=False, method="first").astype(int)
    f["change"] = f["playoff_prob"] - f.groupby("team")["playoff_prob"].shift(1)
    f = f.merge(pd.concat([court_layout(g).assign(as_of=d) for d, g in f.groupby("as_of")]), on=["as_of", "team"])
    last = f["as_of"] == dates[-1]
    back = f["team"].map(now.set_index("team")["prob_if_back"])
    return pd.DataFrame({
        "date": f["as_of"], "date_label": np.where(last, "Latest", f["as_of"].map(day)),
        "recent_week": f["as_of"].isin(dates[-WEEKS_SHOWN:]).astype(int), "is_latest": last.astype(int),
        "team": f["team"].map(name), "conference": f["conference"], "order": f["order"], "place": f["conf_rank"],
        "record": f["wins"].astype(str) + "-" + f["losses"].astype(str), "projected_wins": f["proj_wins"].round(1),
        "likely_range": f["wins_low"].round().astype(int).astype(str) + "-" + f["wins_high"].round().astype(int).astype(str),
        "playoff_chance": f["playoff_prob"], "top_6_chance": f["top6_prob"], "play_in_chance": f["play_in_prob"],
        "change_7_days": f["change"].round(4), "last_10_wins": (f["last10_win_pct"] * 10).round().astype(int),
        "games_left": f["games_remaining"], "forecast": np.where(f["pick"] == 1, "In", "Out"),
        "chance_if_back": back.where(last), "week": f["as_of"].map(day), "place_text": f["conf_rank"].map(nth),
        "chance_text": f["playoff_prob"].map(pct), "top_6_text": f["top6_prob"].map(pct), "play_in_text": f["play_in_prob"].map(pct),
        "back_text": [pct(v) if n else "–" for v, n in zip(back, last)],
        "change_text": f["change"].map(lambda v: "–" if pd.isna(v) or abs(v) < .005 else f"{'▲' if v > 0 else '▼'}{abs(v) * 100:.0f}"),
        "court_kind": f["court_kind"], "court_x": f["court_x"],
        "court_y": f["court_y"], "court_width": f["court_width"]})


def strengths(profiles, season):
    p = profiles[profiles["season"] == season]
    out = []
    for i, (k, label, m, high) in enumerate(STATS):
        r = p[k].rank(ascending=not high, method="min").astype(int)
        out.append(pd.DataFrame({"team": p["team"].map(name), "statistic": label, "order": i + 1, "value": (p[k] * m).round(1),
                                 "rank": r, "rank_text": r.map(nth),
                                 "band": np.where(r <= 10, "Top 10", np.where(r <= 20, "Middle", "Bottom 10"))}))
    return pd.concat(out)


def league_table(lg):
    out, n = [], len(lg)
    for i, (k, label, m, unit) in enumerate(LEAGUE):
        r, change = lg[k].rank(ascending=False, method="min").astype(int), (lg[k] - lg[k].shift(1)) * m
        out.append(pd.DataFrame({
            "season": lg["season"], "statistic": label, "order": i + 1, "value": (lg[k] * m).round(2),
            "value_text": (lg[k] * m).map(lambda v: f"{v:.1f}{unit}"), "rank_text": r.map(nth) + f" of {n}",
            "change_text": change.map(lambda v: "–" if pd.isna(v) else f"{'+' if v >= 0 else '−'}{abs(v):.1f}")}))
    return pd.concat(out)


def correlations(profiles):
    out = []
    for s, g in profiles.groupby("season"):
        out.append(pd.DataFrame({"season": s, "statistic": list(WINNING.values()),
                                 "correlation": [round(g[k].corr(g["win_pct"]), 3) for k in WINNING]}))
    d = pd.concat(out)
    order = d.groupby("statistic")["correlation"].mean().rank(ascending=False, method="first").astype(int)
    return d.assign(order=d["statistic"].map(order))


def season_leaders(profiles):
    out = []
    for i, (k, label, m, unit, high) in enumerate(LEADERS):
        g = profiles.sort_values([k, "team"], ascending=[not high, True]).groupby("season").head(1)
        out.append(pd.DataFrame({"season": g["season"], "statistic": label, "order": i + 1, "best_team": g["team"].map(name),
                                 "value_text": (g[k] * m).map(lambda v: f"{v:+.1f}" if k == "net_rtg" else f"{v:.1f}{unit}")}))
    return pd.concat(out).sort_values(["season", "order"])


def model_notes(bt, comparison):
    """The notes on the Model page. The wording follows the numbers."""
    head = bt[bt["games_stage"].isin(C.HEADLINE_STAGES)]
    right = lambda x: f"{x['correct'].mean():.0%}"
    ten, sure = bt[bt["games_stage"] == 10], head[head["confident"] == 1]
    recent = head[head["season"] > bt["season"].max() - 3]
    g = head.groupby(np.minimum(head["playoff_prob"] * 10, 9).astype(int)).agg(said=("playoff_prob", "mean"), came=("made", "mean"), n=("made", "size"))
    off = (g["said"] - g["came"]).abs()
    worst = g.loc[off.idxmax()]
    near = max(1, round(100 * np.average(off, weights=g['n'])))
    by = bt.groupby("games_stage")[["correct", "standings_correct"]].mean()
    late = by.index[by["standings_correct"] >= by["correct"] - .0005]
    c = comparison[(comparison["stages"] == "all") & (comparison["model"] == "Without missing players")].iloc[0]
    notes = [("Trust", "Confident calls", f"Right {right(sure)} of the time after 20, 40 and 60 games."),
             ("Trust", "The percentages", f"Within {near} point{'s' * (near > 1)} of what happened, on average."),
             ("Trust", "Early forecasts", f"After 10 games: model {right(ten)}, standings {ten['standings_correct'].mean():.0%}.")]
    if c["extra_low"] > 0:
        notes.append(("Trust", "Who is missing", "Leaving this out makes the forecasts worse."))
    notes += [("Careful", "Return dates", "It sees who is missing, not when he comes back."),
              ("Careful", "Late season", f"From about {late[0]} games, the standings are just as accurate." if len(late) else "The standings catch up as the season goes on."),
              ("Careful", "Recent seasons", f"Last 3: standings {recent['standings_correct'].mean():.0%} right, model {right(recent)}."),
              ("Careful", f"Chances near {worst['said']:.0%}", f"{worst['came']:.0%} of these teams made it ({worst['n']:.0f} cases).")]
    return pd.DataFrame([(i + 1, *n) for i, n in enumerate(notes)], columns=["order", "side", "topic", "note"])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    now, trend, missing, games = (read(f"current_{f}") for f in ("forecast", "trend", "missing_players", "games"))
    profiles, lg, bt = read("eda_team_profiles"), read("eda_league_trends"), read("backtest_teams")
    season = int(now["season"].iloc[0])
    as_of = pd.Timestamp(now["as_of"].iloc[0])

    fc = forecast_table(now, trend)
    save(fc, "forecast")

    # One row per team, with who is missing
    names = missing.groupby("team")["player"].apply(lambda s: ", ".join(p.split(" ", 1)[-1] for p in s))
    t = now[["team", "conference", "playoff_prob", "prob_if_back"]].copy()
    gain = t["prob_if_back"] - t["playoff_prob"]
    t = pd.DataFrame({"team": t["team"].map(name), "conference": t["conference"], "players_missing": t["team"].map(names).fillna(""),
                      "chance_now_text": t["playoff_prob"].map(pct), "chance_back_text": t["prob_if_back"].map(pct),
                      "gain_if_back": gain.round(4), "gain_rank": gain.rank(ascending=False, method="first").astype(int)})
    save(t.sort_values("team"), "teams")
    save(pd.DataFrame({"team": missing["team"].map(name), "player": missing["player"], "last_played": missing["last_played"],
                       "last_played_text": missing["last_played"].map(day), "games_missed": missing["games_missed"],
                       "value": missing["value"], "is_star": missing["is_star"]}), "missing_players")

    # Every game, numbered so "last 8" and "next 8" are simple filters
    g = games.sort_values(["team", "date"], kind="stable").copy()
    played = g["result"].notna()
    g["game"] = g.groupby("team").cumcount() + 1
    g["games_ago"] = g[played].groupby("team")["game"].rank(ascending=False)
    g["games_ahead"] = g[~played].groupby("team")["game"].rank()
    num = lambda c: g[c].fillna(0).astype(int).astype(str)
    save(pd.DataFrame({"team": g["team"].map(name), "game": g["game"], "date": g["date"], "date_text": g["date"].map(day),
                       "opponent": np.where(g["is_home"] == 1, "vs ", "at ") + g["opp"].map(name),
                       "score": (g["result"].fillna("") + " " + num("pts") + "-" + num("opp_pts")).where(played, ""),
                       "result": g["result"], "margin": g["margin"], "win_chance": g["win_chance"],
                       "win_chance_text": g["win_chance"].map(lambda v: "" if pd.isna(v) else f"{v:.0%}"),
                       "games_ago": g["games_ago"].astype("Int64"), "games_ahead": g["games_ahead"].astype("Int64")}), "games")

    pl = read("current_places")
    zone = np.select([pl["place"] <= 6, pl["place"] <= 10], ["Straight into the playoffs", "Play-in"], "Season over")
    save(pl.assign(team=pl["team"].map(name), zone=zone, zone_order=np.select([pl["place"] <= 6, pl["place"] <= 10], [1, 2], 3), probability_text=pl["probability"].map(pct)), "final_places")
    save(strengths(profiles, season), "team_strengths")

    # Exploratory analysis, every season
    pick = now.set_index("team")["forecast"]
    status = np.where(profiles["season"] == season, "Forecast " + profiles["team"].map(pick).str.lower(),
                      np.where(profiles["made_playoffs"] == 1, "Made the playoffs", "Missed the playoffs"))
    save(pd.DataFrame({"season": profiles["season"], "team": profiles["team"].map(name), "status": status,
                       "offence": profiles["off_rtg"].round(1), "defence": profiles["def_rtg"].round(1),
                       "win_pct": profiles["win_pct"], "in_or_out": np.where(np.char.find(status.astype(str), "Forecast in") == 0, "In",
                       np.where(np.char.find(status.astype(str), "Made") == 0, "In", "Out"))}), "team_profiles")
    save(league_table(lg), "league_stats")
    save(correlations(profiles), "win_correlations")
    save(season_leaders(profiles), "season_leaders")
    rec = read("eda_record_to_playoffs")
    save(rec.assign(order=range(1, len(rec) + 1)), "record_odds")
    save(read("eda_star_absence").assign(order=[1, 2, 3]), "star_absence")

    # Seasons and stages for the slicers. "This season" and "Now" keep the saved selections right as time passes.
    s = pd.DataFrame({"season": sorted(set(profiles["season"]) | set(bt["season"]))})
    s["season_label"] = s["season"].map(C.season_label)
    s["short_label"] = s["season_label"].str[2:]
    s["choice"] = np.where(s["season"] == season, "This season", s["season_label"])
    s["is_current"], s["is_tested"] = (s["season"] == season).astype(int), s["season"].isin(bt["season"]).astype(int)
    s["newest_first"] = -s["season"]
    save(s, "seasons")
    gp = now["wins"].add(now["losses"]).mean()
    stage = min(C.STAGES, key=lambda x: abs(x - gp))
    save(pd.DataFrame({"stage": C.STAGES, "stage_label": ["Now" if x == stage else f"{x} games" for x in C.STAGES],
                       "is_now": [int(x == stage) for x in C.STAGES]}), "stages")
    save(bt.assign(team=bt["team"].map(name), chance_band=np.minimum(bt["playoff_prob"] * 10, 9).astype(int) / 10 + .05).round(4), "backtest")

    # Labels for the team panel, and the notes on the Model page
    facts = ["Record", "Last 10 games", "Projected wins (likely range)", "Top 6, no play-in needed",
             "Goes through the play-in", "If missing players were back", "Change in 7 days", "Games left"]
    save(pd.DataFrame({"order": range(1, 9), "fact": facts, "on_first_page": [1, 0, 1, 1, 0, 1, 0, 0],
                       "on_team_page": [1, 1, 1, 1, 1, 0, 1, 1]}), "team_facts")
    save(model_notes(bt, read("backtest_comparison")), "model_notes")

    info = {"season_label": C.season_label(season), "as_of": as_of.date(), "as_of_text": f"{as_of.day} {as_of:%b %Y}",
            "games_played": round(gp), "nearest_stage": stage, "record_games": int(rec["after_games"].iloc[0]),
            "seasons_compared": len(lg) - 1, "first_season": C.season_label(int(lg["season"].min())),
            "tested_seasons": bt["season"].nunique(), "tested_from": C.season_label(int(bt["season"].min())),
            "tested_to": C.season_label(int(bt["season"].max()))}
    save(pd.DataFrame([info]), "info")
    print(f"[dashboard] {len(list(OUT.glob('*.csv')))} tables, {len(fc)} forecast rows")


if __name__ == "__main__":
    main()
