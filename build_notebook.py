"""Build notebooks/analysis.ipynb. Run after the pipeline; then run the notebook."""
import nbformat as nbf
from pathlib import Path

C = []
md = lambda t: C.append(nbf.v4.new_markdown_cell(t))
code = lambda t: C.append(nbf.v4.new_code_cell(t))

md("""# NBA playoff race: this season against history

Part 1 explores the data (EDA), part 2 is an exploratory factor analysis (EFA), part 3 tests the forecast model on past seasons, and part 4 forecasts the **current season**.

Data: ESPN results and box scores (via SportsDataverse) and, before 2015-16, FiveThirtyEight game results.""")
code("""import pathlib
import numpy as np, pandas as pd, matplotlib.pyplot as plt
ROOT = pathlib.Path.cwd().parent if pathlib.Path.cwd().name == "notebooks" else pathlib.Path.cwd()
read = lambda f: pd.read_csv(ROOT / "outputs" / f"{f}.csv")
plt.rcParams.update({"figure.figsize": (9, 4.6), "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.alpha": .22, "font.size": 10.5})
OR, BL, GY = "#e8590c", "#1f6fd6", "#8b95a7"
now, trend, teams, league = read("current_forecast"), read("current_trend"), read("eda_team_profiles"), read("eda_league_trends")
SEASON = league.season_label.iloc[-1]
print("Current season:", SEASON, "| results up to", now.as_of.iloc[0], "| games per team:", f"{(now.wins + now.losses).min()}-{(now.wins + now.losses).max()}")""")
md("# 1. EDA\n## 1.1 How the league has changed\nThe orange dot is the current season so far.")
code("""items = [("fg3a_rate", "Share of shots from three", 100), ("off_rtg", "Points per 100 possessions", 1), ("pace", "Possessions per game", 1),
         ("orb_pct", "Offensive rebound %", 100), ("tov_pct", "Turnover %", 100), ("home_win_pct", "Home win %", 100)]
fig, ax = plt.subplots(2, 3, figsize=(13, 6.6))
for a, (c, t, k) in zip(ax.flat, items):
    a.plot(league.season, league[c] * k, color=GY, lw=2); a.plot(league.season.iloc[-1], league[c].iloc[-1] * k, "o", color=OR, ms=9)
    a.annotate(f"{league[c].iloc[-1] * k:.1f}", (league.season.iloc[-1], league[c].iloc[-1] * k), xytext=(-6, 9), textcoords="offset points", ha="right", weight="bold"); a.set_title(t); a.margins(y=.18)
plt.tight_layout(); plt.show()""")
code("""p, c = league.iloc[:-1], league.iloc[-1]
for col, name, k in items:
    r = (p[col] < c[col]).sum() + 1
    print(f"{name:32s} {c[col]*k:6.1f}   last season {p[col].iloc[-1]*k:6.1f}   rank {len(league) - r + 1} of {len(league)} (1 = highest)")""")
md("## 1.2 This season's teams: offence against defence\nUp and to the right is better on both ends.")
code("""t = teams[teams.is_current == 1].merge(now[["team", "forecast", "playoff_prob"]], on="team")
fig, ax = plt.subplots(figsize=(10, 6.6))
for f, col in (("In", OR), ("Out", GY)):
    d = t[t.forecast == f]; ax.scatter(d.off_rtg, d.def_rtg, s=60, color=col, label=f"Forecast {f.lower()}", edgecolor="white", zorder=3)
for _, r in t.iterrows(): ax.annotate(r.team, (r.off_rtg, r.def_rtg), xytext=(5, 4), textcoords="offset points", fontsize=8.5)
ax.axvline(t.off_rtg.mean(), color="k", lw=.7, alpha=.5); ax.axhline(t.def_rtg.mean(), color="k", lw=.7, alpha=.5)
ax.invert_yaxis(); ax.set(xlabel="Points scored per 100 possessions", ylabel="Points allowed per 100 (lower is better)", title=f"{SEASON} team ratings"); ax.legend(); plt.show()""")
md("## 1.3 Which statistics go with winning?\nCorrelation with win%. Past seasons are averaged within season; this season has only 30 teams and a partial schedule, so its values are noisier.")
code("""c = read("eda_win_correlations").sort_values("past_seasons"); y = np.arange(len(c))
fig, ax = plt.subplots(figsize=(9, 5.6)); ax.barh(y - .2, c.past_seasons, .38, color=GY, label="2002-03 to 2025-26"); ax.barh(y + .2, c.this_season, .38, color=OR, label=SEASON)
ax.set_yticks(y, c.statistic); ax.axvline(0, color="k", lw=.8); ax.set_title("Correlation with win%"); ax.legend(); plt.show()""")
md("## 1.4 What does a record at this point usually mean?\nEvery team since 2004-05, grouped by wins after the same number of games.")
code("""e = read("eda_record_to_playoffs"); fig, ax = plt.subplots(figsize=(9, 4.2))
b = ax.bar(e.wins, e.playoff_rate * 100, color=BL); ax.bar_label(b, [f"{v:.0%}\\n(n={n})" for v, n in zip(e.playoff_rate, e.teams)], fontsize=9)
ax.set(title=f"Made the playoffs, by wins after {e.after_games.iloc[0]} games", ylabel="%", ylim=(0, 122)); plt.show()""")
md("## 1.5 Do missing stars matter?\nTeams with at least one star (a top-30 player on earlier games), 2015-16 to 2025-26. The grey bar is the win rate their rating alone would suggest.")
code("""s = read("eda_star_absence"); y = np.arange(len(s)); fig, ax = plt.subplots(figsize=(8, 4.2))
a = ax.bar(y - .2, s.expected * 100, .38, color=GY, label="Expected from rating"); b = ax.bar(y + .2, s.win_rate * 100, .38, color=OR, label="Actual")
ax.bar_label(a, fmt="%.0f%%"); ax.bar_label(b, fmt="%.0f%%"); ax.set_xticks(y, [f"{k}\\n({n:,} team games)" for k, n in zip(s.situation, s.team_games)]); ax.set(title="Win rate with and without stars", ylim=(0, 72)); ax.legend(); plt.show()""")
md("# 2. Exploratory factor analysis\nCan the 12 team statistics be reduced to a few underlying styles? Values are standardised within season; the number of factors comes from parallel analysis; rotation is varimax.")
code("""s = read("efa_summary").iloc[0]; L = read("efa_loadings").set_index("statistic")
print(f"Team seasons: {s.teams:.0f}   KMO: {s.kmo:.2f}   Bartlett chi2: {s.bartlett_chi2:.0f} (p < .001)   Factors: {s.factors:.0f}   Variance explained: {s.variance_explained:.0%}")
fig, ax = plt.subplots(1, 2, figsize=(13, 5), gridspec_kw={"width_ratios": [1, 1.25]}); g = read("efa_eigenvalues")
ax[0].plot(g.component, g.eigenvalue, "o-", color=OR, label="Data"); ax[0].plot(g.component, g.random_95th, "--", color=GY, label="Random data (95th pct.)"); ax[0].set(title="Parallel analysis", xlabel="Component", ylabel="Eigenvalue"); ax[0].legend()
im = ax[1].imshow(L, cmap="RdBu_r", vmin=-1, vmax=1, aspect="auto"); ax[1].set_xticks(range(L.shape[1]), L.columns); ax[1].set_yticks(range(len(L)), L.index); ax[1].grid(False)
for i in range(L.shape[0]):
    for j in range(L.shape[1]): ax[1].text(j, i, f"{L.iloc[i, j]:.2f}", ha="center", va="center", fontsize=9, color="white" if abs(L.iloc[i, j]) > .6 else "black")
ax[1].set_title("Loadings"); plt.tight_layout(); plt.show()""")
code("""f = read("efa_scores").merge(teams[["season", "team", "win_pct"]]); k = [x for x in f if x.startswith("factor")]; last = f.season.max()
print("Correlation with win% (past seasons):"); print(f[f.season < last][k].corrwith(f[f.season < last].win_pct).round(2).to_string())
f[f.season == last].set_index("team")[k].style.background_gradient(cmap="RdBu_r", vmin=-2.5, vmax=2.5).format("{:.1f}")""")
md("""**Reading it.** KMO is just under 0.50, the usual minimum, so these statistics share too little common structure for a factor analysis to say much. It is kept here as an exploratory result only: the dashboard and the forecast do not use it.""")
md("# 3. Is the forecast any good?\nEach season from 2015-16 on is forecast using effects estimated on earlier seasons only, exactly as in live use. The model knows who has been missing so far, never who will be missing later. The baseline picks the current top 8 in each conference.")
code("""a = read("backtest_accuracy"); show = a.copy()
for col in ("model_accuracy", "standings_accuracy", "gap", "gap_low", "gap_high", "confident_accuracy", "confident_share"): show[col] = (show[col] * 100).round(1)
show""")
code("""x = a[a.games_stage != "20-40-60"]; g = x.games_stage.astype(int); cal = read("backtest_calibration")
fig, ax = plt.subplots(1, 2, figsize=(12.5, 4.6))
for col, n, cc in (("model_accuracy", "Model", OR), ("standings_accuracy", "Current top 8", GY), ("confident_accuracy", "Model, confident calls", BL)): ax[0].plot(g, x[col] * 100, "o-", color=cc, label=n)
ax[0].set(title="Accuracy by stage of the season, 2015-16 to 2025-26", xlabel="Games played", ylabel="%"); ax[0].legend()
ax[1].plot([0, 1], [0, 1], "--", color=GY); ax[1].plot(cal.forecast, cal.actual, "o-", color=OR); ax[1].set(title="Calibration (20, 40 and 60 games)", xlabel="Forecast chance", ylabel="Actually made it"); plt.tight_layout(); plt.show()""")
md("""**Reading it.** `gap` is the model minus the standings, with a 95% interval that redraws whole seasons. The model is clearly better after 10 games. After 20 and 30 games it is ahead, but the interval reaches zero. From about 40 games the two are level, and over the last three seasons (2023-24 to 2025-26) the standings did better: 89.6% against 84.4% over 20, 40 and 60 games. The percentages are close to what happened on average; the weakest group is around 35%, where 54% of only 24 cases made it.""")
md("""## Is the model worth its complexity?
The same test for simpler models, and for a tuned alternative that adds this season's point margin. `extra_loss` is the log loss against the live model, so above zero means worse; the last two columns are its 95% interval.""")
code("""read("backtest_comparison").style.hide(axis="index").format({"accuracy": "{:.1%}", "log_loss": "{:.3f}", "extra_loss": "{:+.4f}", "extra_low": "{:+.4f}", "extra_high": "{:+.4f}"}, na_rep="")""")
md("""**Reading it.** Leaving out missing players makes the forecasts slightly but reliably worse over all stages. Point margin without Elo is much worse. The tuned alternative was clearly better on 2007-08 to 2014-15, the seasons it was designed on, but not on the test seasons, so it is not used. That is why a model should be judged on seasons it was not designed on.""")
md("# 4. The current season")
code("""fig, ax = plt.subplots(1, 2, figsize=(13.5, 6))
for a, c in zip(ax, ("West", "East")):
    d = now[now.conference == c].sort_values("playoff_prob"); b = a.barh(d.team, d.playoff_prob * 100, color=d.forecast.map({"In": OR, "Out": GY}))
    a.bar_label(b, [f"{v:.0%}" if .01 < v < .995 else (">99%" if v > .5 else "<1%") for v in d.playoff_prob], padding=3, fontsize=9); a.set(title=f"{c}: chance to make the playoffs", xlim=(0, 112)); a.grid(axis="y", visible=False)
plt.suptitle(f"{SEASON} forecast, results up to {now.as_of.iloc[0]} (orange = forecast in)"); plt.tight_layout(); plt.show()""")
code("""cols = ["conf_rank", "team", "wins", "losses", "proj_wins", "wins_low", "wins_high", "playoff_prob", "top6_prob", "play_in_prob", "change_7d", "forecast"]
now[cols + ["conference"]].sort_values(["conference", "playoff_prob"], ascending=[False, False]).style.hide(axis="index").format({"proj_wins": "{:.1f}", "wins_low": "{:.0f}", "wins_high": "{:.0f}", "playoff_prob": "{:.0%}", "top6_prob": "{:.0%}", "play_in_prob": "{:.0%}", "change_7d": "{:+.0%}"})""")
md("## Key players missing\nPlayers who missed their team's latest game. 'If back' is what the team's chance would be if they all returned now. The data shows who did not play, not why or for how long.")
code("""m = read("current_missing_players"); b = now[now.prob_if_back - now.playoff_prob > .03].sort_values("prob_if_back")
fig, ax = plt.subplots(figsize=(9, 4.8)); ax.hlines(b.team, b.playoff_prob * 100, b.prob_if_back * 100, color=GY, lw=2); ax.plot(b.playoff_prob * 100, b.team, "o", color=OR, ms=9, label="Now"); ax.plot(b.prob_if_back * 100, b.team, "o", color=BL, ms=9, label="If missing players were back")
ax.set(title="Playoff chance now and with missing players back", xlabel="%", xlim=(0, 102)); ax.legend(); plt.show()
m.head(12)""")
code("""close = now[(now.playoff_prob > .15) & (now.playoff_prob < .9)]
fig, ax = plt.subplots(1, 2, figsize=(13.5, 4.8), sharey=True); cm = plt.get_cmap("tab10")
for a, c in zip(ax, ("West", "East")):
    ends = []
    for i, t in enumerate(close[close.conference == c].team):
        d = trend[trend.team == t]; a.plot(pd.to_datetime(d.as_of), d.playoff_prob * 100, "o-", ms=3.5, color=cm(i), label=t)
    a.set(title=f"{c}: teams still in doubt"); a.legend(fontsize=8.5, ncol=2); a.tick_params(axis="x", rotation=30)
ax[0].set_ylabel("Playoff chance, %"); plt.tight_layout(); plt.show()""")
md("""## Limits
- Missing players are seen from box scores, not injury reports: the model does not know why a player is out or when he will return.
- Trades and signings only show up once the player appears for his new team.
- Projected win ranges cover 80% of simulations, not every outcome.
- The forecast changes with every game. Run `update_forecast.bat` for the latest.""")
nb = nbf.v4.new_notebook(cells=C); nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
Path("notebooks").mkdir(exist_ok=True); nbf.write(nb, "notebooks/analysis.ipynb")
