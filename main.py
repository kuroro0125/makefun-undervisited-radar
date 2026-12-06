#!/usr/bin/env python3
"""Undervisited Radar -- rank the next breakout games.

Reads one snapshot of game records (a JSON object with a "games" list)
and writes a ranked list of the eligible games -- those with total
visits under 25,000 -- most likely to pass 100,000 total visits within
the 30 days after the snapshot.

The model is a logistic regression over ten features computed from the
snapshot alone (recent rate, robust log-trend, spike and recency
ratios, staying-power proxies, age and size).  A platform-wide drift
gate, the median trend of the established games, adapts the shortlist
to the kind of week: in a falling week nothing is picked, in a rising
week the list runs to the full ten, and in a flat week only the
confident picks are listed.

Run with no arguments, the program finds the single "*.in" file under
/input and writes its answer to /output/<id>.out.  Two arguments
(input path, output path) override both ends, which is how the kit's
public examples are checked locally.  The program is deterministic:
the same snapshot always produces the same bytes.
"""

import json
import math
import os
import sys

ELIGIBILITY_LIMIT = 25000          # eligible: visits strictly below this
DRIFT_GAMES_MIN = 20               # established games needed for a drift
DRIFT_DOWN = -0.015                # below this drift: pick nothing
DRIFT_UP = 0.015                   # above this drift: pick the full ten
FLAT_MIN_PROB = 0.15               # flat week: minimum pick probability
FLAT_MAX_PICKS = 6                 # flat week: shortlist cap
SLOPE_CLAMP = (-0.3, 0.5)          # believable daily log-growth range

# Logistic model fitted on the twelve public practice snapshots.
WEIGHTS = (1.4570, 0.9225, -1.5504, 0.2767, 0.4158,
           0.2443, 0.0797, 0.2071, -0.7544, 1.3816)
BIAS = -5.5422
MEANS = (2.0185, 0.0085, 0.2631, 1.0653, 0.0525,
         0.4633, 1.5516, 3.5005, 0.0026, 1.1053)
SCALES = (0.6476, 0.0892, 0.2923, 0.3738, 0.0298,
          0.2583, 0.6869, 0.5711, 0.1540, 0.4966)


def clamp(value, low, high):
    if value < low:
        return low
    if value > high:
        return high
    return value


def median(values):
    ordered = sorted(values)
    count = len(ordered)
    middle = count // 2
    if count % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def live_series(daily, days_since_release):
    """The daily counts since release: the snapshot pads the days
    before a game's release with zeros, and those padded days say
    nothing about the game, so they are dropped."""
    span = min(days_since_release, len(daily))
    if span <= 0:
        return list(daily)
    return list(daily[len(daily) - span:])


def theil_sen_log_slope(series):
    """Median pairwise slope of log(count + 1) per day, clamped.

    Theil-Sen is used because a single spike day cannot tilt a median
    of slopes the way it tilts a fitted line."""
    logs = [math.log(count + 1.0) for count in series]
    slopes = []
    for i in range(len(logs)):
        for j in range(i + 1, len(logs)):
            slopes.append((logs[j] - logs[i]) / (j - i))
    if not slopes:
        return 0.0
    return clamp(median(slopes), SLOPE_CLAMP[0], SLOPE_CLAMP[1])


def game_features(game):
    """The ten model features for one game, in model order."""
    daily = game.get("daily_visits") or [0]
    visits = game.get("visits", 0)
    age = game.get("days_since_release", len(daily))
    live = live_series(daily, age)
    # The usual recent day: the median of the last seven live days.
    # A median, not a mean, so one spike day cannot inflate the rate.
    rate7 = median(live[-7:])
    med3 = median(live[-3:])

    if rate7 > 0:
        spike_ratio = math.log10(max(live) / rate7)
        recent_ratio = clamp(med3 / rate7, 0.0, 3.0)
        last_ratio = clamp(live[-1] / rate7, 0.0, 3.0)
    else:
        spike_ratio = 0.0
        recent_ratio = 1.0
        last_ratio = 1.0
    fav_rate = (game.get("favorites", 0) / visits) if visits > 0 else 0.0

    return (
        math.log10(rate7 + 1.0),                    # recent daily rate
        theil_sen_log_slope(live),                  # robust trend
        spike_ratio,                                # biggest day vs usual
        recent_ratio,                               # last 3 days vs last 7
        fav_rate,                                   # staying power: favourites
        game.get("avg_session_min", 0.0) / 30.0,    # staying power: sessions
        math.log10(max(age, 1)),                    # age
        math.log10(visits + 1),                     # size so far
        theil_sen_log_slope(live[-4:]),             # freshest trend
        last_ratio,                                 # final day vs usual
    )


def breakout_probability(game):
    """Logistic probability that the game passes 100,000 visits."""
    total = BIAS
    for value, weight, mean, scale in zip(
            game_features(game), WEIGHTS, MEANS, SCALES):
        total += weight * (value - mean) / scale
    if total >= 0:
        return 1.0 / (1.0 + math.exp(-total))
    exp_total = math.exp(total)
    return exp_total / (1.0 + exp_total)


def platform_drift(games):
    """Median trend of the established games (visits >= the limit).

    The kind of week is not written in the snapshot; it shows in how
    the whole platform, established games included, is drifting."""
    slopes = []
    for game in games:
        if game.get("visits", 0) >= ELIGIBILITY_LIMIT:
            daily = game.get("daily_visits") or [0]
            age = game.get("days_since_release", len(daily))
            slopes.append(theil_sen_log_slope(live_series(daily, age)))
    if len(slopes) < DRIFT_GAMES_MIN:
        return 0.0
    return median(slopes)


def choose_picks(games):
    """The ranked shortlist of game ids for one snapshot."""
    scored = []
    for game in games:
        # A record without an id can never be named in the answer;
        # skipping it beats crashing the whole run on a bad record.
        if game.get("id") is not None and \
                game.get("visits", 0) < ELIGIBILITY_LIMIT:
            scored.append((game["id"], breakout_probability(game)))
    # Highest probability first; the id breaks ties so the ordering
    # never depends on the snapshot's own ordering.
    scored.sort(key=lambda item: (-item[1], item[0]))

    drift = platform_drift(games)
    if drift < DRIFT_DOWN:
        return []
    if drift > DRIFT_UP:
        return [game_id for game_id, _ in scored[:10]]
    confident = [game_id for game_id, prob in scored if prob >= FLAT_MIN_PROB]
    return confident[:FLAT_MAX_PICKS]


def find_input_file():
    """The single snapshot file the grader mounted under /input."""
    names = sorted(name for name in os.listdir("/input")
                   if name.endswith(".in"))
    if not names:
        raise FileNotFoundError("no .in file under /input")
    return os.path.join("/input", names[0])


def main(argv):
    if len(argv) >= 3:
        input_path, output_path = argv[1], argv[2]
    elif len(argv) == 2:
        input_path = argv[1]
        stem = os.path.splitext(os.path.basename(input_path))[0]
        output_path = os.path.join("/output", stem + ".out")
    else:
        input_path = find_input_file()
        stem = os.path.splitext(os.path.basename(input_path))[0]
        output_path = os.path.join("/output", stem + ".out")

    with open(input_path, "r", encoding="utf-8-sig") as handle:
        snapshot = json.load(handle)

    # The snapshot is one object holding a "games" list; accept a bare
    # list of games too, so a differently wrapped snapshot still ranks.
    if isinstance(snapshot, dict):
        games = snapshot.get("games", [])
    elif isinstance(snapshot, list):
        games = snapshot
    else:
        games = []
    picks = choose_picks(games)
    answer = json.dumps({"ranked": picks}) + "\n"

    directory = os.path.dirname(output_path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write(answer)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
