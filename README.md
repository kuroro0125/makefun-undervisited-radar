[![make.fun](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/kuroro0125/makefun-undervisited-radar/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/kuroro0125/makefun-undervisited-radar/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

# Undervisited Radar — rank the next Roblox breakout

A small offline forecaster for the make.fun bounty
`u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4`.
It reads one snapshot of Roblox game records from `/input/<id>.in` and
writes a ranked shortlist of at most 10 game ids to `/output/<id>.out`.

## How it works

Two ideas, both fitted on the kit's 12 public practice snapshots (whose
30-day outcomes are public):

1. **A per-game breakout model.** A logistic model over ten
   snapshot-only features scores each game under 25,000 visits: recent
   level (median of the last 7 daily visits), trend (a Theil–Sen slope
   of log daily visits, so one spike day cannot tilt it), spikiness
   (max day over the recent median — spike decoys are penalised hard),
   recency (last-3 median over last-7 median), favorite rate, session
   length, age, total visits, the recent 4-day trend, and the last
   day's ratio. A breakout needs roughly +75,000 visits in 30 days
   from under 25,000, so the model is really estimating a robust
   forward daily rate and whether the growth will last — the favorite
   rate and session length are the staying-power signals.
2. **A week-level gate from the platform drift.** The median trend of
   the established games (25,000+ visits) tells the week's kind: when
   the whole platform drifts down hard, nothing is picked at all (a
   week where nothing breaks out scores 1 only for an empty list);
   when it drifts up hard (a viral week, 11–18 breakouts), the top 10
   by score are emitted; otherwise only games clearing a 0.15
   probability are listed, at most 6, so a quiet week is not diluted
   by long-shot picks.

## Local results (kit practice set, dev bar 0.4)

Leave-one-week-out evaluation of the same policy: mean score 0.63,
7 of 12 practice weeks pass the 0.4 bar, and all three no-breakout
weeks score 1.0 with an empty list. Viral weeks score 0.64–0.86.

## Files

- `main.py` — the whole entry (Python 3.13 standard library only).
  No network, no randomness, no wall clock: the output is a pure
  function of the input file, so two runs write identical bytes.
- `LICENSE` — MIT.
