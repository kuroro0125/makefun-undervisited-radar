#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot of Roblox game records from /input/<id>.in and writes
a ranked shortlist of at most 10 game ids to /output/<id>.out as JSON
{"ranked": [...]}.

Method (fitted on the kit's 12 public practice snapshots, whose outcomes
are public; the weights below are constants fitted from that public data):

- A small logistic model scores each eligible game (total visits < 25,000)
  on ten snapshot-only features: recent level, trend, spikiness, recency,
  favorite rate, session length, age, total visits, recent trend and the
  last day's ratio. One-day spikes are penalised hard (a spike decoy's
  max/median ratio), steady growers score high.
- A week-level gate uses the platform drift: the median trend of the
  established games (visits >= 25,000). When the whole platform drifts
  down hard, no game is picked at all (a week where nothing breaks out
  scores 1 only for an empty list). When it drifts up hard (a viral
  week), the top 10 by score are emitted. Otherwise only games whose
  breakout probability clears 0.15 are emitted, at most 6.

Deterministic: fixed arithmetic only, no randomness, no wall clock, no
network. The output is a pure function of the input file.
"""

import json
import math
import os
import statistics

INPUT_DIR = os.environ.get("RADAR_INPUT_DIR", "/input")
OUTPUT_DIR = os.environ.get("RADAR_OUTPUT_DIR", "/output")

# Logistic model fitted on the 12 public practice snapshots (2,325 eligible
# games, 68 breakouts). Features, in order:
#   0 log10(median last-7 daily + 1)
#   1 Theil-Sen slope of log(daily + 1), clamped to [-0.3, 0.5]
#   2 log10(max daily / median last-7) -- spike detector
#   3 median last-3 / median last-7, clamped to [0, 3]
#   4 favorites / visits
#   5 avg session minutes / 30
#   6 log10(days since release)
#   7 log10(visits + 1)
#   8 Theil-Sen slope of log(daily + 1) over the last 4 days,
#     clamped to [-0.3, 0.5]
#   9 last daily / median last-7, clamped to [0, 3]
WEIGHTS = [1.4570, 0.9225, -1.5504, 0.2767, 0.4158,
           0.2443, 0.0797, 0.2071, -0.7544, 1.3816]
BIAS = -5.5422
MEANS = [2.0185, 0.0085, 0.2631, 1.0653, 0.0525,
         0.4633, 1.5516, 3.5005, 0.0026, 1.1053]
SCALES = [0.6476, 0.0892, 0.2923, 0.3738, 0.0298,
          0.2583, 0.6869, 0.5711, 0.1540, 0.4966]

GATE_EMPTY = -0.015   # platform drift below this: emit nothing
GATE_VIRAL = 0.015    # platform drift above this: emit top 10
# Empirical basis for the cutoffs (12 public practice weeks): the
# no-breakout weeks drift at -0.023..-0.024, quiet weeks at
# -0.011..-0.001, normal weeks at +0.001..+0.004 and viral weeks at
# +0.025..+0.026, so both cutoffs sit in wide empty bands.
PROB_CUT = 0.15       # quiet/normal weeks: minimum probability to list
QUIET_CAP = 6         # quiet/normal weeks: at most this many picks
MAX_PICKS = 10


def median(values):
    return statistics.median(values) if values else 0.0


def theil_sen_log(values):
    """Median pairwise slope of log(v + 1): a spike-proof trend."""
    if len(values) < 2:
        return 0.0
    logs = [math.log(v + 1) for v in values]
    slopes = []
    for i in range(len(logs)):
        li = logs[i]
        for j in range(i + 1, len(logs)):
            slopes.append((logs[j] - li) / (j - i))
    return statistics.median(slopes)


def clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def features(game):
    raw_daily = game.get("daily_visits") or []
    # Defensive: the spec promises non-negative integers; clamp anything
    # else so one malformed count cannot break the whole snapshot.
    daily = [v if isinstance(v, int) and v >= 0 else 0 for v in raw_daily]
    visits = game.get("visits") or 0
    age = game.get("days_since_release") or len(daily)
    age = max(1, age)
    real = daily[-age:] if age < len(daily) else list(daily)
    last7 = real[-7:]
    last3 = real[-3:]
    last4 = real[-4:]
    r7 = median(last7)
    r3 = median(last3)
    top = max(real) if real else 0
    slope = clamp(theil_sen_log(real), -0.3, 0.5)
    slope4 = clamp(theil_sen_log(last4), -0.3, 0.5)
    fav = (game.get("favorites") or 0) / visits if visits else 0.0
    ses = (game.get("avg_session_min") or 0.0) / 30.0
    return [
        math.log10(r7 + 1),
        slope,
        math.log10(max(top, 1) / max(r7, 1)),
        clamp(r3 / max(r7, 1), 0.0, 3.0),
        fav,
        ses,
        math.log10(age),
        math.log10(visits + 1),
        slope4,
        clamp((daily[-1] if daily else 0) / max(r7, 1), 0.0, 3.0),
    ]


def breakout_probability(game):
    x = features(game)
    z = BIAS
    for w, m, s, v in zip(WEIGHTS, MEANS, SCALES, x):
        z += w * (v - m) / s
    z = max(-30.0, min(30.0, z))
    return 1.0 / (1.0 + math.exp(-z))


def platform_drift(games):
    """Median trend of the established games (>= 25,000 visits).

    A viral week lifts the whole platform, a dead week drags it down;
    the drift separates the two from quiet/normal weeks. With too few
    established games to read, assume a neutral week.
    """
    established = [g for g in games if (g.get("visits") or 0) >= 25000]
    if len(established) < 20:
        return 0.0
    return median([theil_sen_log(g.get("daily_visits") or [])
                   for g in established])


def rank_snapshot(snapshot):
    games = snapshot.get("games") or []
    drift = platform_drift(games)
    if drift < GATE_EMPTY:
        return []
    scored = []
    for game in games:
        visits = game.get("visits") or 0
        if visits >= 25000:
            continue
        gid = game.get("id")
        if not isinstance(gid, str):
            continue
        scored.append((gid, breakout_probability(game)))
    scored.sort(key=lambda item: (-item[1], item[0]))
    if drift > GATE_VIRAL:
        return [gid for gid, _ in scored[:MAX_PICKS]]
    return [gid for gid, p in scored if p >= PROB_CUT][:QUIET_CAP]


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    names = sorted(n for n in os.listdir(INPUT_DIR) if n.endswith(".in"))
    for name in names:
        case_id = name[:-3]
        with open(os.path.join(INPUT_DIR, name), "r",
                  encoding="utf-8") as fh:
            snapshot = json.load(fh)
        ranked = rank_snapshot(snapshot)
        out_path = os.path.join(OUTPUT_DIR, case_id + ".out")
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump({"ranked": ranked}, fh)
            fh.write("\n")


if __name__ == "__main__":
    main()
