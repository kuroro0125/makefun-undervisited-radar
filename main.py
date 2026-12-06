#!/usr/bin/env python3
"""Undervisited Radar: rank the games likeliest to break out next.

Reads one snapshot JSON (the single *.in file under /input), scores
every eligible game (total visits under 25,000) with a small logistic
model over robust trend features, applies a platform-drift gate, and
writes the ranked shortlist to /output/<id>.out as {"ranked": [...]}.

Python 3.13, standard library only, fully deterministic: the same
snapshot always produces byte-identical output.
"""

import glob
import json
import math
import os
import sys

WEIGHTS = [1.4570, 0.9225, -1.5504, 0.2767, 0.4158,
           0.2443, 0.0797, 0.2071, -0.7544, 1.3816]
BIAS = -5.5422
MEANS = [2.0185, 0.0085, 0.2631, 1.0653, 0.0525,
         0.4633, 1.5516, 3.5005, 0.0026, 1.1053]
SCALES = [0.6476, 0.0892, 0.2923, 0.3738, 0.0298,
          0.2583, 0.6869, 0.5711, 0.1540, 0.4966]

ELIGIBLE_CAP = 25000
DRIFT_MIN_GAMES = 20
DRIFT_DOWN = -0.015
DRIFT_UP = 0.015
PICK_FLOOR = 0.15
PICK_CAP = 6
SURGE_CAP = 10


def median(values):
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def theil_sen_slope(series):
    """Median pairwise slope of log(count + 1) across the series."""
    logs = [math.log(v + 1.0) for v in series]
    n = len(logs)
    if n < 2:
        return 0.0
    slopes = []
    for i in range(n - 1):
        for j in range(i + 1, n):
            slopes.append((logs[j] - logs[i]) / (j - i))
    return median(slopes)


def clamp(value, low, high):
    if value < low:
        return low
    if value > high:
        return high
    return value


def live_series(game):
    """Daily counts with the pre-release zero days dropped."""
    daily = [float(v) for v in game["daily_visits"]]
    while len(daily) > 1 and daily[0] == 0.0:
        daily.pop(0)
    return daily


def sane(game):
    """True when a record carries every field the model reads, typed
    as the brief promises. A malformed record is skipped by the
    caller, never allowed to sink the whole snapshot's run."""
    if not isinstance(game, dict):
        return False
    try:
        float(game["visits"])
        float(game["favorites"])
        float(game["avg_session_min"])
        float(game["days_since_release"])
        daily = game["daily_visits"]
        if not isinstance(daily, list) or not daily:
            return False
        for v in daily:
            float(v)
        return isinstance(game["id"], str)
    except (KeyError, TypeError, ValueError):
        return False


def features(game):
    daily = live_series(game)
    visits = float(game["visits"])
    r7 = median(daily[-7:])
    r3 = median(daily[-3:])
    peak = max(daily)
    last = daily[-1]
    slope = clamp(theil_sen_slope(daily), -0.3, 0.5)
    if r7 > 0:
        peak_ratio = peak / r7
        recent_ratio = r3 / r7
        last_ratio = last / r7
    else:
        peak_ratio = 1.0
        recent_ratio = 1.0
        last_ratio = 0.0
    fav_rate = (float(game["favorites"]) / visits) if visits > 0 else 0.0
    age = float(game["days_since_release"])
    return [
        math.log10(r7 + 1.0),
        slope,
        math.log10(peak_ratio),
        clamp(recent_ratio, 0.0, 3.0),
        fav_rate,
        float(game["avg_session_min"]) / 30.0,
        math.log10(max(age, 1.0)),
        math.log10(visits + 1.0),
        clamp(theil_sen_slope(daily[-4:]), -0.3, 0.5),
        clamp(last_ratio, 0.0, 3.0),
    ]


def probability(game):
    feats = features(game)
    logit = BIAS
    for i in range(10):
        logit += WEIGHTS[i] * (feats[i] - MEANS[i]) / SCALES[i]
    if logit >= 0:
        return 1.0 / (1.0 + math.exp(-logit))
    e = math.exp(logit)
    return e / (1.0 + e)


def platform_drift(games):
    """Median trend slope of the established (ineligible) games."""
    slopes = []
    for game in games:
        if float(game["visits"]) >= ELIGIBLE_CAP:
            slopes.append(theil_sen_slope(live_series(game)))
    if len(slopes) < DRIFT_MIN_GAMES:
        return 0.0
    return median(slopes)


def rank(snapshot):
    if isinstance(snapshot, list):
        records = snapshot
    else:
        records = snapshot.get("games") or []
    games = [g for g in records if sane(g)]
    drift = platform_drift(games)
    scored = []
    for game in games:
        if float(game["visits"]) < ELIGIBLE_CAP:
            scored.append((probability(game), game["id"]))
    scored.sort(key=lambda item: (-item[0], item[1]))
    if drift < DRIFT_DOWN:
        return []
    if drift > DRIFT_UP:
        return [gid for _, gid in scored[:SURGE_CAP]]
    return [gid for p, gid in scored if p >= PICK_FLOOR][:PICK_CAP]


def main(argv):
    if len(argv) > 1:
        in_path = argv[1]
    else:
        found = sorted(glob.glob(os.path.join("/input", "*.in")))
        in_path = found[0]
    with open(in_path, "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    picks = rank(snapshot)
    if len(argv) > 2:
        out_path = argv[2]
    else:
        stem = os.path.splitext(os.path.basename(in_path))[0]
        out_path = os.path.join("/output", stem + ".out")
    out_dir = os.path.dirname(out_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"ranked": picks}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
