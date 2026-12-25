"""
Extract: download results, schedules, team and player box scores, then build one clean games table.

Source: ESPN data published daily by the SportsDataverse project on GitHub (no key needed).
Finished seasons are downloaded once; the current season is refreshed on every run.
Seasons up to 2014-15 come from the FiveThirtyEight file, downloaded once to data/raw.
"""
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pandas as pd
import requests

import config as C

BASE = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"
KINDS = {"schedule": ("espn_nba_schedules/nba_schedule_{}.parquet", C.LIVE_FROM),
         "box": ("espn_nba_team_boxscores/team_box_{}.parquet", C.BOX_FROM),
         "player": ("espn_nba_player_boxscores/player_box_{}.parquet", C.BOX_FROM)}
HISTORY_URL = "https://raw.githubusercontent.com/fivethirtyeight/data/master/nba-elo/nbaallelo.csv"
RENAME = {"76ers": "Sixers", "Trail Blazers": "Trailblazers"}


def fetch(url, path, check):
    """Download to a temporary file and replace the old one only if it can be read. False if not published."""
    for attempt in range(4):
        try:
            r = requests.get(url, timeout=60)
            if r.status_code == 404:
                return False
            r.raise_for_status()
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(r.content)
            check(tmp)
            tmp.replace(path)
            return True
        except Exception as e:
            print(f"[extract] {path.name}: attempt {attempt + 1} failed ({type(e).__name__})")
            time.sleep(2 ** attempt)
    if not path.exists():
        sys.exit(f"[extract] could not download {url}")
    print(f"[extract] WARNING: using the previously downloaded {path.name}")
    return True


def download(kind, season):
    path = C.RAW / f"{kind}_{season}.parquet"
    # A file saved before mid-July may miss the end of its season, so it is downloaded again.
    if path.exists() and date.fromtimestamp(path.stat().st_mtime) >= date(season, 7, 15):
        return
    if not fetch(BASE + KINDS[kind][0].format(season), path, pd.read_parquet) and not path.exists():
        if season < C.CURRENT_SEASON:
            sys.exit(f"[extract] {path.name} is not available")
        print(f"[extract] {path.name} is not published yet")


def history_games():
    d = pd.read_csv(C.HISTORY_CSV)
    d = d[(d["year_id"] >= C.FIRST_SEASON) & (d["year_id"] < C.LIVE_FROM) & (d["_iscopy"] == 0)]
    away_first = d["game_location"] == "A"
    pick = lambda a, b: d[a].where(~away_first, d[b])
    return pd.DataFrame({
        "season": d["year_id"], "date": pd.to_datetime(d["date_game"], format="%m/%d/%Y"),
        "home": pick("fran_id", "opp_fran"), "away": pick("opp_fran", "fran_id"),
        "home_pts": pick("pts", "opp_pts"), "away_pts": pick("opp_pts", "pts"),
        "neutral": (d["game_location"] == "N").astype(int),
        "stage": d["is_playoffs"].map({0: "regular", 1: "playoffs"})})


def espn_games(season):
    d = pd.read_parquet(C.RAW / f"schedule_{season}.parquet")
    d[["home_name", "away_name"]] = d[["home_name", "away_name"]].replace(RENAME)
    # Leave out All-Star and exhibition games, postponed games (replayed later under a new id) and the
    # NBA Cup final, which does not count in the standings.
    keep = (d["season_type"].isin([2, 3, 5]) & d["home_name"].isin(C.TEAMS) & d["away_name"].isin(C.TEAMS)
            & (d["type_abbreviation"] != "ALLSTAR")
            & d["status_type_name"].isin(["STATUS_FINAL", "STATUS_SCHEDULED"])
            & ~d["notes_headline"].fillna("").str.contains("Cup Championship|Tournament Championship"))
    d = d[keep].drop_duplicates("game_id")
    done = d["status_type_name"] == "STATUS_FINAL"
    pts = {s: pd.to_numeric(d[f"{s}_score"], errors="coerce").where(done) for s in ("home", "away")}
    return pd.DataFrame({
        "season": season, "date": pd.to_datetime(d["game_date"].astype(str)),
        "home": d["home_name"], "away": d["away_name"],
        "home_pts": pts["home"], "away_pts": pts["away"],
        "neutral": d["neutral_site"].fillna(False).astype(int),
        "stage": d["season_type"].map({2: "regular", 5: "play-in", 3: "playoffs"})})


def main():
    if not C.HISTORY_CSV.exists():
        fetch(HISTORY_URL, C.HISTORY_CSV, lambda f: pd.read_csv(f, nrows=5))
    wanted = [(kind, season) for kind, (_, first) in KINDS.items() for season in range(first, C.CURRENT_SEASON + 1)]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda w: download(*w), wanted))      # list() raises any error from the threads
    seasons = [s for s in range(C.LIVE_FROM, C.CURRENT_SEASON + 1) if (C.RAW / f"schedule_{s}.parquet").exists()]
    games = pd.concat([history_games()] + [espn_games(s) for s in seasons],
                      ignore_index=True).sort_values(["date", "home"], kind="stable")
    games.to_csv(C.PROCESSED / "games.csv", index=False)
    cur = games[games["season"] == C.CURRENT_SEASON]
    played = cur[cur["home_pts"].notna()]
    print(f"[extract] {len(games):,} games, {C.season_label(C.CURRENT_SEASON)}: {len(played)} played, "
          f"{len(cur) - len(played)} to play" + (f", latest {played['date'].max():%Y-%m-%d}" if len(played) else ""))


if __name__ == "__main__":
    main()
