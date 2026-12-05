# Undervisited Radar — Rank the Next Roblox Breakout

[![make.fun](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/c/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![make.fun rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/bal-mond/roblox-radar-01/rank.svg)](https://make.fun/c/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![make.fun reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/bal-mond/roblox-radar-01/reward.svg)](https://make.fun/c/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

A Python 3.13 program (standard library only) that reads one Roblox game
snapshot from `/input/<id>.in` and writes the games under 25,000 visits
most likely to pass 100,000 visits within the next 30 days to
`/output/<id>.out` as `{"ranked": ["g123", ...]}`.

## How it works

### Features (per eligible game)

From each game's 14 daily visits (split into an early and a recent half),
favorites, average session length and age:

1. `log(last-3-days mean + 1)` — current level
2. log-linear slope of `log(daily + 1)` over the non-zero span, capped
   to [-0.1, 0.3] — sustained growth, not a single-day spike
3. `log(recent-half / early-half)` capped to [-1, 2] — growth ratio
4. `favorites / visits` — staying power
5. average session length, minutes — staying power
6. `log(days since release)` — young + growing beats old + flat
7. `log(max daily / recent-half mean)` — one-day-spike penalty
8. `log(last-3-days mean / visits still needed per day)` — coverage of
   the 100k target: `(100000 - visits) / 30`
9. `last-3-days mean / recent-half mean` — end momentum
10. `log(median of recent half + 1)` — robust level, spike-resistant
11. `slope * favorites * 10` — growth that has staying power
12. `slope * session / 10` — growth that holds attention
13. **acceleration** — the log-slope over the recent half minus the
    log-slope over the early half: how the growth rate itself is
    changing. Each half slope is capped to [-0.1, 0.3], so acceleration
    is bounded to [-0.4, 0.4] before standardisation.

### Scoring

The 13 features are standardised within the snapshot (mean / population
std over the eligible games) and combined with fixed weights. The first
12 weights are the shipped fit (average of leave-one-snapshot-out linear
fits on the 12 public practice snapshots, so no single practice week
dominates), with two trims of 0.5 each: coverage 1.6445 → 1.1445 and end
momentum 2.0961 → 1.5961. Both re-count the recent level that the level,
slope, growth and median-level features already carry, so at their
shipped values they double-count it; trimming them raises practice
total DCG from 9.4570 to 9.4908 and raises the leave-one-case-out total
on 11 of 13 cases. The 13th weight is **-0.75**: the practice data say a
game whose growth is still accelerating ranks LOWER than one that grew
early and is now steady at a high level. A still-accelerating game is
more often a spike about to fade; an early grower that sustained is the
proven breakout shape. The weight was chosen by grid search and is
stable across folds — leave-one-snapshot-out refits pick -0.75 in 9 of
12 folds. Adding acceleration lifts leave-one-snapshot-out total DCG
from 5.83 to 7.25 under a ridge refit of the same procedure. Games are
ranked by that score, highest first, ties broken by game id for
determinism.

### Threshold / pick-count rule (the restraint that passes quiet weeks)

The median recent-vs-early log growth of the established games
(≥ 25,000 visits) measures the platform drift, which tracks the week
type: viral weeks drift up (~+0.2), quiet/normal weeks are near flat,
weeks where nothing breaks out drift down (~-0.15). The pick count
follows the drift:

| drift | picks |
|---|---|
| < -0.12 | 0 — empty list (the only passing answer when nothing breaks out) |
| -0.12 … -0.02 | 3 |
| -0.02 … +0.02 | 5 |
| +0.02 … +0.10 | 7 |
| > +0.10 | 10 |

Extra picks dilute the DCG score (the denominator grows with the longer
of picks / breakouts), so the list stays short. When the drift cannot be
measured reliably (fewer than 20 established games, e.g. the tiny example
snapshot) the program picks 5 and never answers empty on drift alone.

Two pick-count settings were compared on the practice set with the shipped
weights: the coarser map (3 / 5 / 7 / 10) passed 9/12 practice snapshots
(p02 scored 0.38, just under the 0.4 bar); the refined map above, which
splits the middle band at drift -0.02, passes 10/12 (p02: 0.53). A further
change (7 → 10 picks in the +0.02 … +0.10 band) was tested and REJECTED:
it flips p06 in-sample but lowers leave-one-snapshot-out total, so it is
overfitting to one week.

## Practice-set results (shipped checker, bar 0.4; example bar 1.0)

| snapshot | score | result | picks |
|---|---|---|---|
| ex1 | 1.0000 | pass | 1 (1 hit, rank 1) |
| p01 | 0.2961 | fail | 3 (1 hit, rank 2) |
| p02 | 0.5307 | pass | 3 (2 hits) |
| p03 | 0.7654 | pass | 3 (2 hits) |
| p04 | 0.6992 | pass | 5 (3 hits) |
| p05 | 0.5087 | pass | 5 (2 hits) |
| p06 | 0.3714 | fail | 7 (3 hits) |
| p07 | 0.6281 | pass | 10 (7 hits) |
| p08 | 0.9306 | pass | 10 (9 hits) |
| p09 | 0.7606 | pass | 10 (7 hits) |
| p10 | 1.0000 | pass | 0 (empty, nothing broke out) |
| p11 | 1.0000 | pass | 0 (empty, nothing broke out) |
| p12 | 1.0000 | pass | 0 (empty, nothing broke out) |

11 of 13 cases pass at their bars (10 of 12 practice snapshots); total
DCG 9.4908 of 13, up from 9.4570 for the untrimmed weights (p09 0.70 →
0.76 — the trim pulls breakout g91347 into the list in place of a miss;
p04 0.72 → 0.70 and p08 0.94 → 0.93, both negligible rank swaps).
Leave-one-snapshot-out validation of the 13-feature model scored 7.85
total DCG with 9 passes, against 6.3–7.1 with 7–9 passes for the
12-feature procedure, so the improvement is not in-sample only — but
the hidden set will still be harder than the practice set, and p01 and
p06 still fail.

Known limits, stated plainly: several practice breakouts are games that
are flat at the snapshot and only start rising inside the 30 days after
it (e.g. p04 g11256, ~70 visits/day flat, ended at 129k); nothing in the
snapshot predicts those, and p01's second breakout sits at full-order
rank 210 for exactly that reason. p06's two missed breakouts sit at
ranks 8 and 11, just outside the 7-pick cut for its drift band, while
widening the cut lowers the leave-one-out total — no real fix exists in
the pick count. A small population of "late igniters" — games with
almost no visits for most of the 14 days and a burst only on the last
day — breaks out at about 4x the base rate (11.5% vs 2.9%), but the
burst is also common among non-breakouts, so no feature for it survived
leave-one-snapshot-out validation (an indicator for the pattern, and the
last day's share of the last-7 sum, both failed to raise out-of-sample
DCG). The acceleration feature is the one addition that did survive.

## Verification

- Shipped checker (the kit's own `examples/reference/checker/pack/main.ts`,
  run with node against each case's reference) applied to the entry run
  grader-style on all 13 cases: see the table above.
- Two runs on the same input produce byte-identical output.
- `main.py` imports only `json`, `math`, `os`, `statistics` (stdlib);
  no network, no `eval`/`exec`, no randomness, no timestamps, no file
  reads outside the input directory.
- Grader simulation (fresh `/input`, `/output`, run as
  `python3 -P -s main.py` with stdin closed): output lands at
  `/output/<id>.out` as valid JSON; ~0.05 s per case against the 2 s cap.
- Note: the kit's `grade-local` could not run on this machine (it needs
  a `python3.13` binary or Docker, neither is installed here); the
  verification above runs the entry the same way the grader does and
  scores it with the kit's shipped checker itself, which reproduces the
  shipped 12-feature baseline table to 4 decimals.

## License

MIT — see `LICENSE`.
