<p align="center"><img src="assets/nba_logo.png" width="180" alt="NBA logo"></p>
<h1 align="center">NBA Playoff Forecast</h1>
<p align="center">Which teams will make this season's playoffs? A forecast that updates itself every day, with a Power BI dashboard.</p>
<p align="center"><a href="https://github.com/JohnAnalytics0315/NBA-Playoff-Forecast/actions/workflows/update-forecast.yml"><img src="https://github.com/JohnAnalytics0315/NBA-Playoff-Forecast/actions/workflows/update-forecast.yml/badge.svg" alt="Daily update status"></a></p>

![Playoff picture page: both conferences on a court, with each team's playoff chance](docs/playoff-picture.jpg)

Every day the project downloads the latest NBA results, works out how strong each team is and who is
missing, plays the rest of the season 20,000 times, and counts how often each team reaches the
playoffs. The dashboard also compares this season with 24 past ones.

**Who it is for:** fans, writers and analysts who want to know how safe a team's position really is. A 16-14 record
does not say whether a team is likely to make it; this gives the chance, what is behind it, and how far to trust it.

```
ESPN results and box scores → Python: clean, rate, simulate → CSV tables → Power BI
                    repeated every day by GitHub Actions
```

**Built with:** Python (pandas, NumPy, scikit-learn), GitHub Actions, Power BI (DAX, Power Query, PBIP)

## The model
An **Elo rating model with a Monte Carlo simulation**, adjusted for missing players. Every step can be read and checked:

| Step | Method | What it does |
|---|---|---|
| 1. Team strength | Elo rating | Goes up after wins and down after losses, more for big margins. It allows for missing players and back-to-back games, so losing without your stars costs little. 75% carries over to the next season |
| 2. Missing players | Linear regression | Each player's value comes from his recent box scores. Absences so far predict how much a team will miss later |
| 3. Chance to win a game | Logistic regression | Learns from the previous 10 seasons how much rating, home court, missing players and rest count |
| 4. Rest of the season | Monte Carlo simulation | Plays every remaining game 20,000 times against the real opponent, then the play-in |
| 5. Forecast | Counting | A team that reaches the playoffs in 12,600 of 20,000 seasons has a 63% chance. The 8 most likely teams per conference are "In" |

The home team's chance to win a game:

```math
P(\text{home win}) = \frac{1}{1 + 10^{-d/400}}
```

```math
d = 0.90 \, (R_{\text{home}} - R_{\text{away}}) + 45 \, H + 5.8 \, (M_{\text{away}} - M_{\text{home}}) + 40 \, (B_{\text{away}} - B_{\text{home}})
```

*R* is the Elo rating, *H* is 1 unless the game is on neutral ground, *M* is the value of the missing players, and *B* is 1 for a team
that also played the day before. These are the 2026-27 weights; they are learned again each season. How good a team
really is stays uncertain, so each simulated season also shifts every team's strength at random (standard deviation 60 points).

- **Only what was known at the time:** a forecast for a date uses results up to that date and the published schedule, nothing later.
- **Real rules:** the top 6 qualify, and 7th to 10th play the play-in. NBA Cup finals are left out because they do not count in the standings.

## Results
The model was tested on 11 past seasons, 2015-16 to 2025-26. Each season was forecast using only
earlier seasons and the results up to that date, exactly as in live use.

| Games played | Model | Baseline: current top 8 | Difference, points (95% interval) | Confident calls* |
|---|---|---|---|---|
| 10 | **78.2%** | 69.7% | **+8.5** (+3.6 to +13.9) | 93.3% |
| 20 | **81.8%** | 79.4% | +2.4 (−1.2 to +6.7) | 93.9% |
| 30 | **84.8%** | 81.2% | +3.6 (0.0 to +7.3) | 95.8% |
| 40 | 86.7% | 86.7% | 0.0 (−3.0 to +3.6) | 96.7% |
| 50 | 88.5% | **89.1%** | −0.6 (−2.4 to +1.2) | 98.3% |
| 60 | 89.7% | **92.1%** | −2.4 (−5.5 to +0.6) | 98.4% |
| 70 | **93.3%** | 92.7% | +0.6 (−1.2 to +2.4) | 100.0% |

*Teams given a chance of at least 85% or at most 15%: 45% of teams after 10 games, 76% after 60.

**What this means**
- **It helps most early on.** After 10 games it clearly beats simply picking the current top 8. After 20 and 30 games
  it is ahead, but 11 seasons are too few to be sure. From about 40 games the standings are just as good.
- **The percentages are close to what happened.** On average they were within 2 points. The weakest group is around 35%,
  where 54% of teams made it, though that is only 24 cases.
- **It is not better everywhere.** Over 20, 40 and 60 games together, model and standings are level at 86.1%.
  In the last three seasons the standings did better: 89.6% against 84.4%.
- **It does not reach 95% overall at any stage.** One reason is the play-in tournament, where a few
  single games decide the last places.

### Is the model worth its complexity?
The same test for simpler and alternative models, over all stages. Log loss scores the percentages themselves; lower is better.

| Model | Correct calls | Log loss | Against the live model (95% interval) |
|---|---|---|---|
| **Live model:** Elo + missing players | **86.9%** | **0.264** | |
| Without missing players | 86.6% | 0.269 | worse by 0.005 (0.001 to 0.009) |
| Tuned alternative: Elo + point margin | 86.4% | 0.269 | worse by 0.005 (−0.002 to 0.013) |
| Point margin only | 84.8% | 0.300 | worse by 0.036 (0.012 to 0.061) |
| Current top 8 | 85.4% | – | gives no percentages |

The tuned alternative was clearly better on 2007-08 to 2014-15, the seasons it was designed on, but not on the test
seasons. So it is **not** used: `src/compare.py` keeps the evidence.

**What the data shows**
- Teams missing two or more top-30 players won 36% of their games, when 55% was expected. That is why the
  model tracks missing players.
- As of 23 December 2026, home teams had won 50.3% of games, the lowest share in 25 seasons.
- After 30 games, 57% of teams with 15 or 16 wins went on to make the playoffs.

## Dashboard

| Season in context | Team trend | How good is the model? |
|---|---|---|
| ![Season in context page](docs/eda.jpg) | ![Team trend page](docs/team-trend.jpg) | ![Model page](docs/model.jpg) |

1. **Playoff picture:** every team's chance, past forecasts by date, missing players, the biggest moves of the week, and the
   fight for the last spot. Point at a team in the standings for its details
2. **Season in context:** offence and defence, league trends since 2002-03, what goes with winning, and who leads the league
3. **Team trend:** one team's chance by week, likely final place, strengths, and next 8 games
4. **Model:** accuracy by stage and season, and whether the percentages come true

The pictures show results up to 23 December 2026. The live forecast moves on from there.

### Open it
You need a recent version of [Power BI Desktop](https://www.microsoft.com/power-platform/products/power-bi/desktop) (Windows, free).

1. Download this repository (**Code → Download ZIP**) and unzip all of it. The `.pbip` file needs the `.Report` and
   `.SemanticModel` folders next to it.
2. Open **`NBA Playoff Forecast.pbip`**. The charts are empty at first, because the data is not stored in the report.
3. Choose **Home → Refresh**. If asked how to sign in to the data, choose **Anonymous**.

The dashboard reads its tables from this repository, so a refresh always gets the latest forecast.
To put it online, choose **Publish** in Power BI Desktop, then switch on scheduled refresh in the
Power BI service.

To read the tables from your own folder instead, close Power BI and run `python build_dashboard.py --local`. This writes
your folder's path into the report, so run `python build_dashboard.py` again before sharing it.

## Daily update
[`update-forecast.yml`](.github/workflows/update-forecast.yml) runs at about 13:17 UTC, and again at
18:43 UTC in case the data was late. It runs the tests first and saves new tables only when there are new results. To run it by hand, open
**Actions → Update NBA forecast → Run workflow**.

To run it on a computer, double-click `update_forecast.bat` (Windows), or:

```bash
pip install -r requirements.txt
python src/update.py      # results, forecast and dashboard tables
python -m pytest          # quick checks, no download needed
```

The first update of a new season also re-tunes and re-tests the model (`backtest.py` and `compare.py`, about 5 minutes).

A new season's forecast starts once teams have played about 5 games. When the 16 playoff teams are
known, the real result replaces the chances.

### Live track record
The weekly history in the dashboard is worked out again on every run. Two log files are not: `outputs/forecast_log.csv`
and `outputs/game_log.csv` keep every forecast as it was first published, from 23 December 2026 on. They will show how
good the model really was.

## Files
| Path | What it is |
|---|---|
| `src/` | The pipeline. `update.py` runs `extract`, `forecast`, `eda` and `dashboard`; `backtest.py` tests the model and `compare.py` tests the alternatives |
| `tests/` | Quick checks: no use of later results, totals that add up, a dashboard that matches its tables |
| `outputs/` | Forecast, exploratory and test tables; `outputs/dashboard/` holds the 18 that Power BI reads |
| `models/` | The tuned model settings |
| `notebooks/analysis.ipynb` | The full analysis with charts (made by `build_notebook.py`) |
| `NBA Playoff Forecast.pbip` | The Power BI project, with its `.Report` and `.SemanticModel` folders |
| `build_dashboard.py` | Writes the Power BI project. Running it replaces changes made by hand in Power BI Desktop |
| `assets/`, `docs/` | Dashboard backgrounds, theme and logos; the pictures on this page |
| `.github/workflows/` | The daily update |
| `update_forecast.bat` | The same update on a Windows computer |

Downloaded results are kept in `data/`, which is not in this repository; the first update creates it.

## Limits
- Missing players come from box scores, not injury reports, so the reason and return date are unknown.
- A trade shows up only once the player appears for his new team.
- Since the play-in began in 2020-21 the model has been less accurate (82%) than the standings (84%) after 20, 40 and 60 games.
- The notebook includes a factor analysis of playing styles. Its sampling adequacy (KMO) is just under 0.50, too low to
  rely on, so neither the forecast nor the dashboard uses it.

## Data and credits
Results and box scores come from ESPN through
[SportsDataverse](https://github.com/sportsdataverse/sportsdataverse-data). Results before 2015-16 come from
[FiveThirtyEight](https://github.com/fivethirtyeight/data).

The code is under the [MIT licence](LICENSE); the data belongs to its sources. This is an independent portfolio project. It is not affiliated with or endorsed by the NBA. The NBA logo, here and in the dashboard, is a trademark of its owner and is not covered by the licence.
