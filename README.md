# Undervisited Radar: Rank the Next Roblox Breakout

`main.py` reads one snapshot (`/input/<id>.in`) of Roblox games and writes
a ranked list of at most 10 game ids (`/output/<id>.out`) that are expected
to pass 100,000 total visits within the 30 days after the snapshot. Only
games under 25,000 visits are eligible.

## How it predicts

Each eligible game gets a score from its 14 days of daily visits:

```
score = last3 * slope * last_ratio / spike
        * (1 + 3 * favorites_rate) * (0.5 + rises)
```

- **last3** — mean visits over the last 3 days (recent level).
- **slope** — slope of a log-linear fit over the nonzero daily counts
  (sustained daily growth). One-day spikes inflate it, so they are
  corrected by the next two factors.
- **last_ratio** — last day / max of the last 4 days. A spike that already
  faded scores low.
- **spike** — max of the last 7 days / median of the other 6 days. A game
  that sat flat and then jumped for a day is a spike, not a breakout.
- **favorites_rate** — favorites / visits. Games people favorite tend to
  keep their players, so their growth lasts longer.
- **rises** — share of day-over-day rises over the last 7 days. Steady
  climbers beat jumpy ones.

Games with 4 or fewer nonzero days are new launches: their first days say
almost nothing about the next 30 days, so they are never picked.

## How many to list

The kind of week shows in the platform itself: established games
(25,000+ visits) drift up in a viral week and down in a quiet week, and a
week where nothing breaks out is slower and weaker still. The program
measures the established games' drift (last 3 days vs first 3 days) and the
share of eligible games growing fast, then:

- drift < 0.93 and few fast growers: nothing breaks out, so the answer is
  the empty list (any pick scores 0 there, the empty list scores 1).
- viral week: up to 10 picks.
- normal week: up to 3 picks.
- quiet week: up to 2 picks.

Short lists on purpose: the score divides by the larger of the number of
picks and the number of breakouts, so extra picks past the likely number
of breakouts only cost points.

## Results on the practice snapshots

| case | score | bar 0.4 |
|------|-------|---------|
| ex1  | 1.000 | pass |
| p01  | 0.613 | pass |
| p02  | 0.469 | pass |
| p03  | 0.765 | pass |
| p04  | 0.723 | pass |
| p05  | 0.637 | pass |
| p06  | 0.586 | pass |
| p07  | 0.537 | pass |
| p08  | 0.795 | pass |
| p09  | 0.615 | pass |
| p10  | 1.000 | pass |
| p11  | 1.000 | pass |
| p12  | 1.000 | pass |

Total 9.740 / 13. All 13 cases pass the 0.4 bar (ex1 needs 1.0).

## Running it

```sh
python3 main.py   # reads /input/*.in, writes /output/*.out
```

Python 3.13, standard library only. No network, no randomness: two runs
over the same snapshot write identical bytes.
