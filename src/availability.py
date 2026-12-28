"""
Who was missing? Player values, absences and rest days, using only earlier games.

A player's value is a decayed average of his Game Score (a box-score summary) in earlier
games. A team's players are those who have appeared for it this season and not since moved.
Anyone among them who does not play counts as missing. No official injury reports are used,
so the reason and the return date are unknown.
"""
import numpy as np
import pandas as pd

import config as C

DECAY = 0.5 ** (1 / 20)          # the last 20 games carry half the weight
PRIOR, PRIOR_GAMES = 4.0, 6      # new players start near a typical bench player
REPLACEMENT = 5.0                # value above this is what a team loses
KEY_PLAYER, N_STARS, MIN_GAMES = 11.0, 30, 15


def franchise(names, season):
    """Names used in the games table: Seattle -> Thunder, Bobcats -> Hornets,
    and the New Orleans Hornets (to 2012-13) -> Pelicans."""
    old = {"76ers": "Sixers", "Trail Blazers": "Trailblazers", "SuperSonics": "Thunder", "Bobcats": "Hornets"}
    if season <= 2013:
        old["Hornets"] = "Pelicans"
    return names.map(lambda t: old.get(t, t))


def player_ids(ids, names):
    """The same text for a player in every season. Some files store 3192 as 3192.0; without an id the name is used."""
    n = pd.to_numeric(ids, errors="coerce").astype("Int64")
    return n.astype("string").fillna(names.astype("string")).astype(object)


def load_players():
    out = []
    for s in range(C.BOX_FROM, C.CURRENT_SEASON + 1):
        d = pd.read_parquet(C.RAW / f"player_{s}.parquet")
        d = d[d["season_type"] == 2]
        n = lambda c: pd.to_numeric(d[c], errors="coerce").fillna(0)
        score = (n("points") + .4 * n("field_goals_made") - .7 * n("field_goals_attempted")
                 - .4 * (n("free_throws_attempted") - n("free_throws_made")) + .7 * n("offensive_rebounds")
                 + .3 * n("defensive_rebounds") + n("steals") + .7 * n("assists") + .7 * n("blocks")
                 - .4 * n("fouls") - n("turnovers"))
        out.append(pd.DataFrame({"season": s, "date": pd.to_datetime(d["game_date"].astype(str)),
                                 "player_id": player_ids(d["athlete_id"], d["athlete_display_name"]), "player": d["athlete_display_name"],
                                 "team": franchise(d["team_name"], s), "opp": franchise(d["opponent_team_name"], s),
                                 "minutes": n("minutes"), "score": score}))
    p = pd.concat(out, ignore_index=True)
    p = p[p["team"].isin(C.TEAMS) & p["opp"].isin(C.TEAMS) & (p["minutes"] > 0)]
    return p.drop_duplicates(["player_id", "date", "team"]).sort_values(["date", "team"]).reset_index(drop=True)


def back_to_backs(games):
    """+1 when only the visitors played yesterday, -1 when only the home team did."""
    last, out = {}, []
    for g in games.itertuples():
        tired = [(g.date - last.get(t, pd.Timestamp(1900, 1, 1))).days == 1 for t in (g.home, g.away)]
        last[g.home] = last[g.away] = g.date
        out.append(int(tired[1]) - int(tired[0]))
    return out


def add_availability(games):
    """Add missing player value and rest to regular-season games; also return who is missing now."""
    games = games.sort_values(["date", "home"], kind="stable").reset_index(drop=True)
    games[["h_miss", "a_miss"]] = 0.0
    games[["h_stars", "a_stars", "h_stars_out", "a_stars_out", "b2b"]] = 0
    reg = games[(games["stage"] == "regular") & (games["season"] >= C.BOX_FROM)]
    games.loc[reg.index, "b2b"] = back_to_backs(reg)

    p = load_players()
    played = {k: (list(g["player_id"]), list(g["score"])) for k, g in p.groupby(["date", "team"])}
    num, den, count = {}, {}, {}
    roster, home_of, season_of = {t: set() for t in C.TEAMS}, {}, {}
    streak, last_date = {}, {}

    def value(i):
        return (num.get(i, 0) + PRIOR * PRIOR_GAMES) / (den.get(i, 0) + PRIOR_GAMES)

    def star_line():
        v = sorted((value(i) for t in C.TEAMS for i in roster[t] if count.get(i, 0) >= MIN_GAMES), reverse=True)
        return v[N_STARS - 1] if len(v) > 2 * N_STARS else 99

    rec = {}
    for date, day in reg[reg["home_pts"].notna()].groupby("date"):
        line = star_line()
        for g in day.itertuples():
            row = []
            for t in (g.home, g.away):
                if season_of.get(t) != g.season:
                    roster[t], season_of[t] = set(), g.season
                on = set(played.get((date, t), ([], []))[0])
                out = [i for i in roster[t] if i not in on] if on else []
                star = lambda i: value(i) >= line and count.get(i, 0) >= MIN_GAMES
                row += [sum(max(value(i) - REPLACEMENT, 0) for i in out),
                        sum(map(star, roster[t] | on)), sum(map(star, out))]
            rec[g.Index] = [row[0], row[3], row[1], row[4], row[2], row[5]]
        for g in day.itertuples():
            for t in (g.home, g.away):
                ids, scores = played.get((date, t), ([], []))
                if not ids:
                    continue
                for i, sc in zip(ids, scores):
                    num[i], den[i] = num.get(i, 0) * DECAY + sc, den.get(i, 0) * DECAY + 1
                    count[i] = count.get(i, 0) + 1
                    if home_of.get(i) not in (None, t):
                        roster[home_of[i]].discard(i)
                    home_of[i] = t
                    roster[t].add(i)
                    streak[i], last_date[i] = 0, date
                for i in roster[t] - set(ids):
                    streak[i] = streak.get(i, 0) + 1
    cols = ["h_miss", "a_miss", "h_stars", "a_stars", "h_stars_out", "a_stars_out"]
    r = pd.DataFrame.from_dict(rec, orient="index", columns=cols)
    games.loc[r.index, cols] = r.astype({c: games[c].dtype for c in cols})

    names, line = p.drop_duplicates("player_id", keep="last").set_index("player_id")["player"], star_line()
    now = pd.DataFrame([{"team": t, "player": names[i], "value": value(i), "games_missed": streak[i],
                         "last_played": last_date[i].date(), "is_star": int(value(i) >= line)}
                        for t in sorted(C.TEAMS) if season_of.get(t) == C.CURRENT_SEASON
                        for i in roster[t] if streak[i] > 0 and value(i) >= KEY_PLAYER],
                       columns=["team", "player", "value", "games_missed", "last_played", "is_star"])
    return games, now.sort_values("value", ascending=False).reset_index(drop=True)
