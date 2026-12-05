# Undervisited Radar — Rank the Next Roblox Breakout

A Python 3.13 (standard library only) program that reads one Roblox game
snapshot from `/input/<id>.in` and writes a ranked shortlist of the games
under 25,000 visits most likely to pass 100,000 visits within the next
30 days to `/output/<id>.out` as `{"ranked": ["g123", ...]}`.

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

### Scoring

The 12 features are standardised within the snapshot (mean / population
std over the eligible games) and combined with fixed weights fitted on the
12 public practice snapshots (average of 36 leave-one-snapshot-out linear
fits, so no single practice week dominates). Games are ranked by that
score, highest first, ties broken by game id for determinism.

### Threshold / pick-count rule (the restraint that passes quiet weeks)

The median recent-vs-early log growth of the established games
(≥ 25,000 visits) measures the platform drift, which tracks the week
type: viral weeks drift up (~+0.2), quiet/normal weeks are near flat,
weeks where nothing breaks out drift down (~-0.15). The pick count
follows the drift:

| drift | picks |
|---|---|
| < -0.12 | 0 — empty list (the only passing answer when nothing breaks out) |
| -0.12 … -0.05 | 3 |
| -0.05 … -0.02 | 3 |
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
splits the middle band at drift -0.02, passes 10/12 (p02: 0.53). Their
leave-one-snapshot-out totals were tied (~6.6 of 12), so the refined map
was kept for the extra practice pass and because it follows the monotone
drift → breakout-count relationship in the data.

## Practice-set results (shipped checker, bar 0.4; example bar 1.0)

| snapshot | score | result | picks |
|---|---|---|---|
| ex1 | 1.0000 | pass | `["g114"]` |
| p01 | 0.2961 | fail | 3 (1 hit, rank 2) |
| p02 | 0.5307 | pass | 3 (2 hits) |
| p03 | 0.5307 | pass | 3 (2 hits) |
| p04 | 0.6164 | pass | 5 (3 hits) |
| p05 | 0.5087 | pass | 5 (3 hits) |
| p06 | 0.3812 | fail | 7 (2 hits) |
| p07 | 0.6281 | pass | 10 (6 hits) |
| p08 | 0.9364 | pass | 10 (9 hits) |
| p09 | 0.6365 | pass | 10 (6 hits) |
| p10 | 1.0000 | pass | 0 (empty, nothing broke out) |
| p11 | 1.0000 | pass | 0 (empty, nothing broke out) |
| p12 | 1.0000 | pass | 0 (empty, nothing broke out) |

10 of 12 practice snapshots pass at bar 0.4; the example passes at bar 1.0.
Leave-one-snapshot-out validation of the same fitting procedure scored
6.3–7.1 total DCG with 7–9 passes, so the in-sample 10/12 is optimistic
— the hidden set will be harder. Known limits, stated plainly: several
practice breakouts are games that are flat at the snapshot and only start
rising inside the 30 days after it (e.g. p04 g11256, ~70 visits/day flat,
ended at 129k); nothing in the snapshot predicts those, and p01's two
breakouts are of that hard kind.

## Verification

- Shipped checker on all 13 cases: see the table above.
- Two runs on the same input produce byte-identical output.
- `main.py` imports only `json`, `math`, `os`, `statistics` (stdlib);
  no network, no `eval`/`exec`, no randomness, no timestamps, no file
  reads outside the input directory.
- Grader simulation (fresh `/input`, `/output`, run as
  `python3 -P -s main.py` with stdin closed): output lands at
  `/output/<id>.out` as valid JSON; ~0.05 s per case against the 2 s cap.

## License

MIT — see `LICENSE`.
