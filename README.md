# Undervisited Radar

Rank the next breakout: given one snapshot of small Roblox games, pick
the games with under 25,000 total visits most likely to pass 100,000
visits within the following 30 days.

![make.fun bounty](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)
![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/kuroro0125/makefun-undervisited-radar/rank.svg)
![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/kuroro0125/makefun-undervisited-radar/reward.svg)

Bounty: https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4

## How it works

`main.py` (Python 3.13, standard library only) reads the snapshot from
`/input/<id>.in` and writes `{"ranked": [...]}` to `/output/<id>.out`.
Run with two arguments — input path, output path — to check it against
any local snapshot file instead.

Each eligible game is scored by a logistic model over ten features
computed from the snapshot alone:

- the recent daily rate (median of the last seven days since release,
  so one spike day cannot inflate it),
- a robust Theil–Sen trend of log daily visits, overall and over the
  freshest four days,
- spike, recency and final-day ratios against that usual rate,
- staying-power proxies (favourite rate, average session length),
- the game's age and its size so far.

A platform-drift gate — the median trend of the established games
(25,000+ visits) — then adapts the shortlist to the kind of week the
snapshot was taken in: a falling week yields an empty list, a rising
week the full ten picks, and a flat week only the picks the model is
confident in (probability at least 0.15, at most six).

The program is deterministic: the same snapshot always produces the
same answer, byte for byte.

## Verification

Against the kit's 13 public examples the entry passes 11 (the brief's
example at a perfect 1.0, and 10 of the 12 practice snapshots at their
0.4 bar), with a mean score of 0.676. The two misses are quiet weeks
whose breakouts include games that sit flat through the snapshot and
only start rising afterwards — nothing in the snapshot shows them.
