#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads a snapshot from /input/<id>.in and writes {"ranked": [...]} to
/output/<id>.out. Only Python's standard library is used. The program is
fully deterministic: no randomness, no wall-clock or environment input, so
two runs over the same snapshot write identical bytes.

How it predicts
---------------
For every game under 25,000 total visits, a score is computed from its
14 days of daily visits:

    score = last3 * slope * last_ratio / spike
            * (1 + 3 * favorites_rate) * (0.5 + rises)

  * last3: mean visits over the last 3 days (recent level).
  * slope: slope of a log-linear fit over the nonzero daily counts
    (sustained daily growth). One-day spikes inflate this, so they are
    corrected below; a slope at or below zero scores zero.
  * last_ratio: last day / max of the last 4 days. A spike that already
    faded (last day well below the recent peak) scores low.
  * spike: max of the last 7 days / median of the other 6 days. A game
    that sat flat and then jumped for a day looks like a spike, not a
    breakout, and is divided down.
  * favorites_rate: favorites / visits. Games people favorite tend to
    keep their players, so their growth lasts longer.
  * rises: share of day-over-day rises over the last 7 days. Steady
    climbers beat jumpy ones.

Games with 4 or fewer nonzero days are new launches: their first days say
almost nothing about the next 30 days (in the practice data they break
out about as often as chance), so they score zero and are never picked.

How many to list
----------------
The number of breakouts depends on the kind of week, which shows in the
platform itself: in a viral week the established games (25,000+ visits)
drift up, in a quiet week they drift down, and a week where nothing
breaks out is slower and weaker still. Two week signals are measured:

  * drift: established games' total visits over the last 3 days divided
    by their total over the first 3 days of the window.
  * sfrac: share of eligible games whose log-slope is above 0.10.

  * drift < 0.93 and sfrac < 0.12: a week where nothing breaks out, so
    the answer is the empty list. (Any pick scores 0 there, while the
    empty list scores 1.)
  * drift >= 1.20 or sfrac >= 0.25: a viral week, list up to 10.
  * drift >= 1.02 or sfrac >= 0.16: a normal week, list up to 3.
  * otherwise: a quiet week, list up to 2.

Short lists on purpose: the score divides by the larger of the number of
picks and the number of breakouts, so extra picks past the likely number
of breakouts only cost points. The top picks are the ones the score is
surest of, so the list stops where the ranking stops being reliable.
"""

import json
import math
import os
import statistics

INPUT_DIR = "/input"
OUTPUT_DIR = "/output"

ELIGIBLE_MAX_VISITS = 25000
MAX_PICKS = 10

# Week-classification cutoffs (tuned on the 12 public practice snapshots).
ZERO_DRIFT = 0.93
ZERO_SFRAC = 0.12
VIRAL_DRIFT = 1.20
VIRAL_SFRAC = 0.25
NORMAL_DRIFT = 1.02
NORMAL_SFRAC = 0.16

QUIET_CAP = 2
NORMAL_CAP = 3
VIRAL_CAP = 10


def log_slope(daily):
    """Slope of log(daily visits) against day, over nonzero days only.

    Returns (slope, nonzero_count). Needs at least 3 nonzero days.
    """
    xs = []
    ys = []
    for i, v in enumerate(daily):
        if v > 0:
            xs.append(i)
            ys.append(math.log(v))
    if len(xs) < 3:
        return 0.0, len(xs)
    mx = sum(xs) / len(xs)
    my = sum(ys) / len(ys)
    den = sum((x - mx) ** 2 for x in xs)
    if den <= 0:
        return 0.0, len(xs)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    return num / den, len(xs)


def game_score(game):
    """Forecast score for one eligible game; 0.0 means 'do not pick'."""
    daily = game["daily_visits"]
    if not daily:
        return 0.0
    slope, nonzero = log_slope(daily)
    if nonzero <= 4 or slope <= 0.0:
        # Too little history to judge, or not growing at all.
        return 0.0

    n = len(daily)
    last3 = sum(daily[-3:]) / min(3, n)

    # Last day against the recent peak: a faded spike scores low.
    recent4 = daily[-4:] if n >= 4 else daily
    peak4 = max(recent4)
    last_ratio = daily[-1] / peak4 if peak4 > 0 else 0.0

    # One-day spike vs. sustained level.
    last7 = daily[-7:] if n >= 7 else daily
    peak7 = max(last7)
    others = sorted(last7)[:-1]
    spike = peak7 / max(statistics.median(others), 1) if others else 1.0

    visits = game["visits"]
    fav_rate = game["favorites"] / visits if visits > 0 else 0.0

    # Share of day-over-day rises over the last 7 days.
    seg = last7
    if len(seg) >= 2:
        rises = sum(1 for i in range(len(seg) - 1) if seg[i + 1] > seg[i])
        rises /= len(seg) - 1
    else:
        rises = 0.0

    return (
        last3
        * slope
        * last_ratio
        / max(spike, 1.0)
        * (1.0 + 3.0 * fav_rate)
        * (0.5 + rises)
    )


def week_signals(games):
    """(drift, sfrac): how the platform as a whole is moving this week."""
    established = [g for g in games if g["visits"] >= ELIGIBLE_MAX_VISITS]
    first3 = sum(sum(g["daily_visits"][:3]) for g in established)
    last3 = sum(sum(g["daily_visits"][-3:]) for g in established)
    drift = last3 / first3 if first3 > 0 else 1.0

    eligible = [g for g in games if g["visits"] < ELIGIBLE_MAX_VISITS]
    if eligible:
        growing = sum(
            1 for g in eligible if log_slope(g["daily_visits"])[0] > 0.10
        )
        sfrac = growing / len(eligible)
    else:
        sfrac = 0.0
    return drift, sfrac


def forecast(snapshot):
    """Ranked list of at most 10 eligible game ids, likeliest first."""
    games = snapshot["games"]
    drift, sfrac = week_signals(games)

    if drift < ZERO_DRIFT and sfrac < ZERO_SFRAC:
        # A week where nothing breaks out: only the empty list scores.
        return []

    if drift >= VIRAL_DRIFT or sfrac >= VIRAL_SFRAC:
        cap = VIRAL_CAP
    elif drift >= NORMAL_DRIFT or sfrac >= NORMAL_SFRAC:
        cap = NORMAL_CAP
    else:
        cap = QUIET_CAP

    scored = []
    for game in games:
        if game["visits"] >= ELIGIBLE_MAX_VISITS:
            continue
        scored.append((game_score(game), game["id"]))
    # Highest score first; id breaks ties so the order is deterministic.
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [gid for _, gid in scored[:cap]]


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    for name in sorted(os.listdir(INPUT_DIR)):
        if not name.endswith(".in"):
            continue
        case_id = name[:-3]
        with open(os.path.join(INPUT_DIR, name), "r", encoding="utf-8") as f:
            snapshot = json.load(f)
        ranked = forecast(snapshot)
        out_path = os.path.join(OUTPUT_DIR, case_id + ".out")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(json.dumps({"ranked": ranked}) + "\n")


if __name__ == "__main__":
    main()
