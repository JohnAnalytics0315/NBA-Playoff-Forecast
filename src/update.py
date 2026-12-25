"""
The full update: download the latest results, then rebuild the forecast, the exploratory
tables and the tables for Power BI. The first update of a new season also re-tunes and re-tests the model.
Safe to run every day of the year. Before each team has played about 5 games there is too little
to go on, so the last forecast is kept.
"""
import pandas as pd

import backtest
import compare
import config as C
import dashboard
import eda
import extract
import forecast

MIN_GAMES = 5


def main():
    extract.main()
    g = pd.read_csv(C.PROCESSED / "games.csv")
    g = g[(g["season"] == C.CURRENT_SEASON) & (g["stage"] == "regular") & g["home_pts"].notna()]
    per_team = 2 * len(g) / len(C.TEAMS)
    if per_team < MIN_GAMES:
        print(f"[update] {C.season_label(C.CURRENT_SEASON)}: {per_team:.1f} games per team so far. "
              f"The new forecast starts at {MIN_GAMES}; the last one is kept.")
        return
    if forecast.load_settings()["season"] != C.CURRENT_SEASON:
        print("[update] new season: testing the model again and updating its settings (a few minutes)")
        backtest.main()
        compare.main()
    forecast.main()
    eda.main()
    dashboard.main()


if __name__ == "__main__":
    main()
