"""Settings for the NBA playoff forecast."""
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW, PROCESSED = ROOT / "data" / "raw", ROOT / "data" / "processed"
MODELS, OUTPUTS = ROOT / "models", ROOT / "outputs"
for _p in (RAW, PROCESSED, MODELS, OUTPUTS):
    _p.mkdir(parents=True, exist_ok=True)

# Seasons are named by the year they end in: 2027 = 2026-27.
_t = date.today()
CURRENT_SEASON = _t.year + (_t.month >= 10)
FIRST_SEASON = 1984              # first season with 8 playoff teams per conference
FIRST_PLAY_IN_SEASON = 2021      # 7th-10th play for the last two places
SPOTS = 8

HISTORY_CSV = RAW / "nbaallelo.csv"    # FiveThirtyEight, used up to 2014-15
LIVE_FROM = 2016                       # ESPN data (via SportsDataverse) from here on
BOX_FROM = 2003                        # first season with full box scores

STAGES = [10, 20, 30, 40, 50, 60, 70, 75]   # average games played per team
HEADLINE_STAGES = [20, 40, 60]
FIRST_TEST_SEASON = 2016                    # backtest: 2015-16 up to last season
SD_TUNE_SEASONS = range(2005, 2016)         # uncertainty is tuned on these, before the test seasons
GAME_WINDOW = 10                            # game effects use the previous 10 seasons
ABSENCE_WINDOW = 12                         # typical later absences use the previous 12 seasons

# Rating points a team loses per unit of missing player value, and on a back-to-back.
# Estimated on 2004-05 to 2014-15 only. They only keep the Elo rating fair; how much absences and rest matter
# for the forecast itself is estimated again for every season in backtest.py.
MISSING_ELO, BACK_TO_BACK_ELO = 5.69, 40.4

CONFIDENT = 0.85
SEED = 42
N_SIMS_TUNE, N_SIMS = 1500, 20000
MODEL_VERSION = "1.0"           # written to the forecast log; raise it whenever the method changes

EAST_ALWAYS = {"Celtics", "Knicks", "Sixers", "Nets", "Wizards", "Cavaliers",
               "Hawks", "Pacers", "Pistons", "Bulls", "Bucks", "Raptors", "Hornets"}

TEAMS = EAST_ALWAYS | {"Heat", "Magic", "Mavericks", "Nuggets", "Warriors", "Rockets", "Clippers",
                       "Lakers", "Grizzlies", "Timberwolves", "Pelicans", "Thunder", "Suns",
                       "Trailblazers", "Kings", "Spurs", "Jazz"}


def conference(team, season):
    """Conference by franchise and season, including past realignments."""
    if team in EAST_ALWAYS:
        return "East"
    if team == "Heat":
        return "West" if season == 1989 else "East"
    if team == "Magic":
        return "West" if season == 1991 else "East"
    if team == "Pelicans":                    # Charlotte until 2002, then New Orleans
        return "West" if season == 1990 or season >= 2005 else "East"
    return "West"


def season_label(s):
    return f"{s - 1}-{str(s)[-2:]}"
