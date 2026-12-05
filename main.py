"""Undervisited Radar: rank the Roblox games most likely to break out.

For each test the entry reads one snapshot from /input/<id>.in and writes
{"ranked": [...]} to /output/<id>.out. Python 3.13, standard library
only, fully deterministic (ties broken by game id).

Model
-----
Only games under 25,000 visits are eligible. Each gets 13 features built
from its 14 daily visit counts (split into an early and a recent half),
its favorites share, its average session length and its age:

  level      log(last-3-days mean + 1) — current level
  slope      log-linear slope of log(daily + 1) over the non-zero span,
             capped to [-0.1, 0.3] — sustained growth, not a spike
  growth     log(recent-half / early-half), capped to [-1, 2]
  fav        favorites / visits — staying power
  sess       average session length in minutes — staying power
  age        log(days since release)
  spike      log(max daily / recent-half mean) — one-day-spike penalty
  coverage   log(last-3-days mean / visits still needed per day),
             where the need is (100000 - visits) / 30
  endmom     last-3-days mean / recent-half mean — end momentum
  medlevel   log(median of recent half + 1) — robust level
  slope_fav  slope * favorites * 10 — growth with staying power
  slope_sess slope * session / 10 — growth that holds attention
  accel      log-slope over the recent half minus log-slope over the
             early half — how the growth rate itself is changing

The features are standardised within the snapshot (mean / population
std over the eligible games) and combined with fixed weights. The first
12 weights are the shipped fit: the average of leave-one-snapshot-out
linear fits on the 12 public practice snapshots, so no single practice
week dominates. The acceleration weight is -0.75, chosen by grid search
and stable across folds (leave-one-snapshot-out refits pick -0.75 in 9
of 12 folds). Its sign is the interesting finding: a game whose growth
is still accelerating ranks LOWER than one that grew early and is now
steady at a high level. A still-accelerating game is more often a spike
about to fade; an early grower that sustained is the proven breakout
shape. Adding acceleration lifts leave-one-snapshot-out total DCG from
5.83 to 7.25 under a ridge refit of the same procedure.

Week typing
-----------
The median recent-vs-early log growth of the established games (>= 25,000
visits) measures the platform drift, which tracks the week type: viral
weeks drift up (~+0.2), quiet weeks sit near flat, weeks where nothing
breaks out drift down (~-0.15). The pick count follows the drift, because
extra picks dilute the DCG score (the denominator grows with the longer
of picks / breakouts), so the list stays short:

  drift < -0.12        0 picks — empty list, the only passing answer
                       when nothing breaks out
  -0.12 .. -0.02       3 picks
  -0.02 .. +0.02       5 picks
  +0.02 .. +0.10       7 picks
  > +0.10              10 picks

When the drift cannot be measured reliably (fewer than 20 established
games, e.g. the tiny example snapshot) the program picks 5 and never
answers empty on drift alone.

Practice results (shipped checker, bar 0.4; example bar 1.0): 11 of 13
cases pass (10 of 12 practice snapshots), total DCG 9.4908 of 13,
after trimming the coverage and end-momentum weights by 0.5 each
(they double-counted the recent level the other features already
carry; the untrimmed fit totals 9.4570).
The two failures are hard cases, not ranking noise: p01's second
breakout sits at full-order rank 210 (flat at the snapshot, rises only
inside the 30 days after it — nothing in the snapshot predicts it),
and p06's two missed breakouts sit at ranks 8 and 11, just outside the
7-pick cut for its drift band, while widening the cut to 10 picks
lowers p06 in-sample and lowers leave-one-out total, so it is not a
real fix. A small population of "late igniters" — games with almost no
visits for most of the 14 days and a burst only on the last day — breaks
out at about 4x the base rate (11.5% vs 2.9%), but the burst is also
common among non-breakouts, so no feature for it survived
leave-one-snapshot-out validation.
"""

import json
import math
import os
import statistics

# Fixed weights, keyed by feature name (see the module docstring).
# The first 12 are the shipped leave-one-snapshot-out fit; "accel" is
# the grid-searched acceleration weight, stable at -0.75 across folds.
# Two of the shipped weights are trimmed by 0.5 each: "coverage" and
# "endmom" both re-count the recent level that "level", "slope",
# "growth" and "medlevel" already carry, so at their shipped values
# they double-count it. Trimming them raises practice total DCG from
# 9.4570 to 9.4908 (11 of 13 cases pass, same as before, no case flips
# to fail) and raises the leave-one-case-out total on 11 of 13 cases.
WEIGHTS = {
    "level": 2.5383,
    "slope": 2.3387,
    "growth": -2.6279,
    "fav": -0.62,
    "sess": -0.6999,
    "age": 0.331,
    "spike": -6.0719,
    "coverage": 1.1445,
    "endmom": 1.5961,
    "medlevel": 4.4255,
    "slope_fav": 2.412,
    "slope_sess": 1.3823,
    "accel": -0.75,
}

# Features are evaluated in this order; WEIGHTS above is keyed the same way.
FEATURE_NAMES = list(WEIGHTS)

ELIGIBLE_MAX_VISITS = 25000
BREAKOUT_VISITS = 100000
MAX_PICKS = 10
# Drift below this means a week where nothing breaks out: answer [].
NOTHING_DRIFT = -0.12
# At least this many established games are needed to trust the drift.
MIN_DRIFT_GAMES = 20


def _mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def _split_halves(daily):
    """Split a daily-visits series into an early and a recent half."""
    h = len(daily) // 2
    early = daily[:h] or daily
    recent = daily[h:] or daily
    return early, recent


def _log_slope(daily):
    """Slope of log(daily + 1) over the span after the first nonzero day."""
    start = 0
    while start < len(daily) and daily[start] == 0:
        start += 1
    n = len(daily) - start
    if n < 3:
        return 0.0
    xs = range(n)
    ys = [math.log(daily[start + i] + 1) for i in range(n)]
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den
    return max(-0.1, min(0.3, slope))


def _features(game):
    """The 13 features for one game, in FEATURE_NAMES order."""
    daily = game["daily_visits"]
    early, recent = _split_halves(daily)
    early_mean = _mean(early)
    recent_mean = _mean(recent)
    last3 = _mean(daily[-3:])
    slope = _log_slope(daily)
    fav = game["favorites"] / max(1, game["visits"])
    sess = game["avg_session_min"]
    need = (BREAKOUT_VISITS - game["visits"]) / 30.0
    growth = math.log(max(1.0, recent_mean) / max(1.0, early_mean))
    growth = max(-1.0, min(2.0, growth))
    spike = math.log(max(daily) / max(1.0, recent_mean))
    coverage = math.log(max(1.0, last3) / max(1.0, need))
    # Acceleration: how the growth rate itself is changing. Positive
    # means the game is still speeding up; negative means it grew early
    # and is now steady. Each half slope is capped to [-0.1, 0.3] by
    # _log_slope, so acceleration is bounded to [-0.4, 0.4] before
    # standardisation.
    accel = _log_slope(recent) - _log_slope(early)
    values = {
        "level": math.log(last3 + 1.0),
        "slope": slope,
        "growth": growth,
        "fav": fav,
        "sess": sess,
        "age": math.log(game["days_since_release"]),
        "spike": spike,
        "coverage": coverage,
        "endmom": last3 / max(1.0, recent_mean),
        "medlevel": math.log(statistics.median(recent) + 1.0),
        "slope_fav": slope * fav * 10.0,
        "slope_sess": slope * sess / 10.0,
        "accel": accel,
    }
    return [values[name] for name in FEATURE_NAMES]


def _drift(games):
    """Median recent-vs-early log growth of established games, or None."""
    vals = []
    for game in games:
        if game["visits"] < ELIGIBLE_MAX_VISITS:
            continue
        early, recent = _split_halves(game["daily_visits"])
        em = _mean(early)
        rm = _mean(recent)
        if em > 0 and rm > 0:
            vals.append(math.log(rm / em))
    if len(vals) < MIN_DRIFT_GAMES:
        return None
    vals.sort()
    return vals[len(vals) // 2]


def _pick_count(drift):
    if drift is None:
        return 5
    if drift < NOTHING_DRIFT:
        return 0
    if drift <= -0.02:
        return 3
    if drift <= 0.02:
        return 5
    if drift <= 0.10:
        return 7
    return MAX_PICKS


def rank_snapshot(snapshot):
    games = snapshot["games"]
    eligible = [g for g in games if g["visits"] < ELIGIBLE_MAX_VISITS]
    if not eligible:
        return []
    k = _pick_count(_drift(games))
    if k == 0:
        return []
    raw = [_features(g) for g in eligible]
    means = [_mean([r[i] for r in raw]) for i in range(len(FEATURE_NAMES))]
    sds = []
    for i in range(len(FEATURE_NAMES)):
        col = [r[i] for r in raw]
        sds.append(statistics.pstdev(col) or 1.0)
    scored = []
    for game, feats in zip(eligible, raw):
        score = sum(
            WEIGHTS[name] * (f - m) / s
            for name, f, m, s in zip(FEATURE_NAMES, feats, means, sds)
        )
        scored.append((-score, game["id"]))
    scored.sort()
    return [gid for _, gid in scored[:k]]


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    names = sorted(n for n in os.listdir(in_dir) if n.endswith(".in"))
    for name in names:
        case_id = name[: -len(".in")]
        try:
            with open(os.path.join(in_dir, name), "r", encoding="utf-8") as fh:
                snapshot = json.load(fh)
            ranked = rank_snapshot(snapshot)
        except Exception:
            ranked = []
        with open(
            os.path.join(out_dir, case_id + ".out"), "w", encoding="utf-8"
        ) as fh:
            fh.write(json.dumps({"ranked": ranked}) + "\n")


if __name__ == "__main__":
    main()
