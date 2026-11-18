# Holdout ledger

Every opening of the holdout block, written down BEFORE it is opened, with what was
changed, what was predicted, and what the decision rule was. A number measured after the
fact is not evidence of anything if the hypothesis was written after the fact too.

The holdout is `config.HOLDOUT_SEASONS = (2021, 2022, 2023, 2024)`, 4,913 regular season
games. Exploration happens on seasons up to 2012, all tuning happens on the validation
block 2013 to 2020, and this file exists so that "opened once" stops being a claim nobody
can check.

A row is added BEFORE the run, not after. If a row has no result, the run has not happened
yet or it failed, and both of those are facts worth keeping.

---

## Opening 5, 2026-11-19: team-relative plus-minus

### Why this is being opened at all

Two reviewers converged on the same defect from different directions, and it is the only
place in round 2 where two lenses asked for a model change rather than a disclosure.

`Back-End/nba/features/player_index.py:115` computes a player's career rating as

```
pm36 = 36 * cum_pm / (cum_min + K)
```

where `cum_pm` is RAW career plus-minus. Raw plus-minus is dominated by team context: a
good player on a bad team accumulates a bad number, and the feature is correlated 0.8442
with pre-game Elo on the training window, which means the "player quality" channel is
substantially re-measuring team strength that `D_elo` already carries.

The measured symptom, reproduced by two reviewers: marking out each of Oklahoma City's
twelve rotation slots in turn ranks Chet Holmgren and Jalen Williams ABOVE Shai
Gilgeous-Alexander, because SGA's OKC career began on a tanking roster. The talent channel
alone ranks him first by a clear margin, so the arithmetic is not broken. The composition
is.

### The change, stated precisely enough to be checked

Plus-minus becomes TEAM-RELATIVE. Within one (gameId, teamId), five players are on court at
every moment and each is credited with the margin movement during his stint, so

```
sum over the team's players of pm_i  ==  5 * (team margin)
```

which means the team's margin is recoverable from the player rows alone, with no extra
join. A player who played all 48 minutes would, on a uniformly-contributing team, post
exactly the margin, so his expected plus-minus given his minutes is `M * minutes / 48`.

```
M        = sum(pm_played) over (gameId, teamId) / 5
pm_rel   = pm_played - M * minutes / 48
pm36     = 36 * cum_pm_rel / (cum_min + K)
```

The decomposition is zero-sum within a team-game by construction: the relative figures sum
to `5M - 5M = 0`. That is the property that makes this the right fix rather than a tweak,
because it removes team quality from the channel ENTIRELY rather than reducing it. What
survives is purely how the team did with this player on the floor against its own average.

Note a consequence for a constant that was derived independently: `REPLACEMENT_PM36` is
-2.0, chosen as "modestly below" a league mean of about 0. Under the new definition the
league mean is 0 by construction rather than approximately, so that constant becomes better
founded, not worse. It is not being changed.

### What is NOT being changed, and why

The chair's Q4 also proposed a quality-weighted availability penalty, on the grounds that
`avail_share` prices an absence by projected minutes alone, so for 9 of 12 OKC slots
availability is the largest single channel. That is NOT in this opening, deliberately.

It would add a feature or redefine an existing one, and bundling two changes into one
irreversible holdout opening makes attribution impossible: if the result moves, nothing
tells you which change moved it. One change, one measurement. The availability composition
question is recorded as open, and the disclosure half of that recommendation (saying in the
panel that per-player impact is driven mostly by projected minutes) does not need a retrain
and is being done separately.

### Pre-registered hypotheses, written before any number was looked at

1. **Primary, and the one that decides whether this ships.** Validation log loss will not be
   worse than the shipped model's by more than two standard errors on the paired
   per-season test (`nba/experiments/paired.py`, the project's own rule). I predict it lands
   INSIDE THE NOISE rather than better, because `D_elo` already carries team strength and
   removing a correlated re-measurement of it should mostly be neutral to the fit.
2. **The reason for the change, which is correctness rather than accuracy.** Marking out
   each of Oklahoma City's twelve slots in turn will rank Shai Gilgeous-Alexander FIRST by
   probability impact. This is the acceptance test and it is not negotiable: a change that
   improves log loss and leaves the ordering wrong has not fixed the thing it was made for.
3. **Secondary, informational.** The correlation between the player plus-minus channel and
   pre-game Elo will fall substantially from 0.8442.

### Decision rule, fixed before the run

- Hypothesis 1 fails (validation worse by more than 2 SE): **revert, do not open the
  holdout**, and record the result here.
- Hypothesis 2 fails: **revert, do not open the holdout.** The change exists to fix the
  ordering; if it does not, it has no justification, whatever log loss did.
- Both hold: open the holdout ONCE, report whatever comes out, and do not retune
  afterwards. The acceptance targets at `config.TARGET_HOLDOUT_LOGLOSS` and
  `TARGET_HOLDOUT_ACCURACY` are targets, not gates, and will NOT be widened to accommodate
  whatever this produces. The one binding condition remains beating the raw Elo formula.

Validation is measured first and the holdout is not touched until the two hypotheses above
have been resolved on it. That ordering is the whole point.

### The durable half, so this never needs repeating

This run also persists the per-game holdout predictions into the bundle: game id, season,
outcome, raw and calibrated probability for all 4,913 games. The arrays are already in
memory in the trainer, it is a few hundred kilobytes, and it makes every future backtest
artifact, tier table, biggest-misses list and paired comparison rebuildable WITHOUT
rescoring. Six reviewers asked for it independently, and it permanently removes the
pressure that produced this opening: the round 2 track record could only be built by
reopening the holdout, which is the tension the chair called the most important thing any
skeptic surfaced.

### Result

Pending. This section is filled in after the run, whatever it says.

---

## Openings 1 to 4, before this ledger existed

Recorded here from the repository rather than from memory, and marked as reconstructed
because that is what they are. `docs/REBUILD_NOTES.md` and the bundle metadata are the
sources.

| # | When | What it was for |
|---|---|---|
| 1 to 3 | 2026-09-08 | The original rebuild. Three bundles carry that date, two of which no longer load. |
| 4 | 2026-11-18 | The refit after two features were found to be measuring the wrong thing: the back-to-back rule counted elapsed hours and miscoded 29.4 percent of real back-to-backs, and the possession formula put league pace at 86.4 against an actual 99. |

Opening 4 is worth a note, because it is the reason this file exists. Its commit message
claimed "Calibration is the real gain, ECE down 19 percent". Fed to the project's own
paired test, the log loss delta was -0.00033 (SE 0.00027) and the ECE delta -0.00290
(SE 0.00208), both inside the noise by that module's own rule, and accuracy moved exactly
0.00000. The refit was justified on correctness and did not need a performance claim.
Attaching an unsupported one spent credibility the correctness argument had already earned.
