# Undervisited Radar

A forecaster for the make.fun bounty **Undervisited Radar: Rank the
Next Roblox Breakout**. It reads one snapshot of game records and
writes a ranked shortlist of the games under 25,000 total visits that
it expects to pass 100,000 visits within the 30 days after the
snapshot, likeliest first.

[![Competition](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/competitions/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/kuroro0125/makefun-undervisited-radar/rank.svg)](https://make.fun/competitions/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/kuroro0125/makefun-undervisited-radar/reward.svg)](https://make.fun/competitions/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

## How it runs

The grader runs `python3 main.py` with no arguments. The program
finds the single `*.in` file under `/input`, reads the snapshot, and
writes its answer to `/output/<id>.out` in the form
`{"ranked": ["g123", ...]}` — at most 10 ids, each an eligible game.
For local testing it also accepts optional arguments:
`python3 main.py <input.in> [output.out]`.

Python 3.13, standard library only, no network. The program is fully
deterministic: the same snapshot always yields byte-identical output.

## How it decides

Each eligible game is scored by a small logistic model over ten
robust features computed from its daily-visit history after the
pre-release zero days are dropped: the recent rate (median of the
last seven live days), a Theil–Sen trend slope of the log counts,
peak/recency/final-day ratios against that median rate, the
favorites rate, session length, age, and total visits. Medians and
Theil–Sen slopes keep a single spike day from dominating the trend.

A platform-drift gate then adapts the shortlist to the kind of week:
the median trend slope of the established games (25,000 visits or
more) measures whether the whole platform is rising or falling. In a
falling week the program answers with an empty list; in a rising week
it lists its top 10; otherwise it lists the games whose breakout
probability clears a floor, up to 6.

## Verification

Checked against the kit's 13 public examples with the kit's own
checker: 11 of 13 pass, mean score 0.6757. The brief's example scores
1.0000; the twelve practice snapshots score 0.2140, 0.3026, 0.7654,
0.4197, 0.4197, 0.4292, 0.7313, 0.8701, 0.6325, 1.0000, 1.0000 and
1.0000 (the first two fall under their 0.4 bar). Two runs over every
example produce byte-identical output, and each run finishes in a
fraction of the 2-second cap.
