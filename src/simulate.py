"""
Play out the rest of the season many times and count who reaches the playoffs.

Every remaining game is played against the real opponent, allowing for home court,
back-to-backs and the players each team is likely to be missing. Since 2020-21 the top 6 in
each conference qualify directly and 7th-10th meet in the play-in tournament.
"""
import numpy as np

import config as C


def win_prob(diff):
    return 1 / (1 + 10 ** (-diff / 400))


def expected_missing(d, coef):
    """Missing value to expect for the rest of the season, from absences now and so far."""
    return np.clip(coef[0] + coef[1] * d["missing_now"] + coef[2] * d["missing_so_far"], 0, None)


def strength(d, p):
    """Rating points against an average team. `margin` is only used by the alternatives in compare.py."""
    return (p.get("rating", 0) * (d["elo"].to_numpy() - 1500) + p.get("margin", 0) * d["srs"].to_numpy()
            - p.get("missing", 0) * d["exp_missing"].to_numpy())


def simulate(d, future, p, n_sims=C.N_SIMS, seed=C.SEED, places=False):
    """`d` needs exp_missing. Returns d with probabilities; with places=True also P(final place)."""
    rng = np.random.default_rng(seed)
    d = d.reset_index(drop=True).copy()
    n, ix = len(d), {t: i for i, t in enumerate(d["team"])}
    # How good a team really is stays uncertain: one shift per team per simulation.
    s = strength(d, p)[:, None] + p["sd"] * rng.standard_normal((n, n_sims))
    wins = np.repeat(d["wins"].to_numpy(float)[:, None], n_sims, axis=1)
    if len(future):
        h, a = future["home"].map(ix).to_numpy(), future["away"].map(ix).to_numpy()
        adj = p["home"] * (1 - future["neutral"].to_numpy()) + p["b2b"] * future["b2b"].to_numpy()
        hw = (rng.random((len(h), n_sims)) < win_prob(s[h] - s[a] + adj[:, None])).astype(np.float32)
        H = np.zeros((n, len(h)), np.float32)
        A = np.zeros_like(H)
        H[h, np.arange(len(h))] = A[a, np.arange(len(h))] = 1
        wins += H @ hw + A @ (1 - hw)
        # Ties: mostly random, leaning to the better conference record.
        key = wins + 0.4 * d["conf_win_pct"].to_numpy()[:, None] + 0.5 * rng.random((n, n_sims))
    else:
        key = -np.repeat(d["conf_rank"].to_numpy(float)[:, None], n_sims, axis=1)

    made, top6, play_in = (np.zeros((n, n_sims), bool) for _ in range(3))
    place = np.zeros((n, 15))
    has_play_in = int(d["season"].iloc[0]) >= C.FIRST_PLAY_IN_SEASON
    sims = np.arange(n_sims)

    def game(better, other):
        """The better seed hosts. Returns (winner, loser) as team indices."""
        w = rng.random(n_sims) < win_prob(s[better, sims] - s[other, sims] + p["home"])
        return np.where(w, better, other), np.where(w, other, better)

    for c in ("East", "West"):
        r = np.where(d["conference"] == c)[0]
        seeds = r[np.argsort(-key[r], axis=0)]           # seeds[k] = team in place k+1
        for k in range(len(r)):
            place[:, k] += np.bincount(seeds[k], minlength=n) / n_sims
        top6[seeds[:6], sims] = True
        if has_play_in:
            made[seeds[:6], sims] = True
            play_in[seeds[6:10], sims] = True
            seventh, loser = game(seeds[6], seeds[7])
            winner, _ = game(seeds[8], seeds[9])
            eighth, _ = game(loser, winner)
            made[seventh, sims] = made[eighth, sims] = True
        else:
            made[seeds[:C.SPOTS], sims] = True
    d["playoff_prob"] = (made.sum(1) + 0.5) / (n_sims + 1)
    d["top6_prob"], d["play_in_prob"] = top6.mean(1), play_in.mean(1)
    d["proj_wins"] = wins.mean(1)
    d["wins_low"], d["wins_high"] = np.percentile(wins, 10, axis=1), np.percentile(wins, 90, axis=1)
    rank = d.groupby("conference")["playoff_prob"].rank(ascending=False, method="first")
    d["pick"] = (rank <= C.SPOTS).astype(int)            # exactly 8 per conference qualify
    d["standings_pick"] = (d["conf_rank"] <= C.SPOTS).astype(int)
    return (d, place) if places else d
