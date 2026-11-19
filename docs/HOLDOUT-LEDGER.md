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

### Result: HELD. The holdout was NOT opened.

Hypothesis 2 failed, which the decision rule says vetoes on its own, so the holdout was never
touched. Verified rather than asserted: neither experiment bundle's `metrics.json` carries a
holdout block (the keys are `validation`, `validation_elo`, `validation_per_season` only),
both record `ship_decision: "not assessed"`, and `artifacts/CURRENT` still names
`20261118T162425Z_c08071d`. Nothing scored a season after 2020.

| Hypothesis | Result |
|---|---|
| 1, validation not worse by 2 SE | **HOLDS.** Paired over 8 validation seasons, 9,519 games: mean delta **+0.000267**, SE 0.000196, t +1.358, 95 percent CI [-0.000118, +0.000651]. The module's own verdict is "inside the noise". The 2 SE threshold was 0.000392. Brier and accuracy also inside the noise. |
| 2, mark-out ordering ranks SGA first | **FAILS.** He moves from third to second, and the gap to the leader closes from +0.0326 to +0.0066 log-odds, but he is not first. |
| 3, contamination falls from 0.8442 | **HOLDS, better than target.** `corr(pm_weighted, pre-game Elo)` falls **0.8442 to 0.3771** on the published window and 0.8446 to 0.3535 on the holdout-free one. `D_pm`'s standardised coefficient falls 0.1170 to 0.0376 while `D_elo` rises 0.4281 to 0.5023, which is what it should look like if the channel stopped duplicating Elo. |

The prediction written above, that log loss would land inside the noise rather than better
because `D_elo` already carries team strength, is what happened. That is the one part of
this entry that came out as designed.

### Two defects in this pre-registration, found by measuring it

Recorded because an entry whose errors are quietly fixed is worth nothing.

**1. The zero-sum property claimed "by construction" is false for this dataset.** The
identity `sum(pm_played) == 5 * margin` does hold: `M` equals the real margin exactly in
94.82 percent of 74,102 team-games, mean residual +0.0085. But `pm_rel` does not sum to
zero. The residual is exactly `M * (5 - S / 48)`, where `S` is the team-game's total
recorded minutes, verified to a maximum difference of 3.7e-14 over every team-game. It
vanishes only when `S == 240`, and `S` is not 240: the source truncates minutes to whole
numbers before season 2024, losing about five minutes per team-game, so the median `S` is
**235** in every season from 1996 to 2023 and **240** from 2024. The consequence is
measurable: regressed on `M`, the residual has slope **0.1015** and correlation 0.8168, so
about **2 percent of the raw team-margin signal survives** a transform whose stated purpose
was to remove it entirely. Dividing by the team-game's own `S` closes the residual to
1.97e-15.

So the sentence above claiming the change "removes team quality ENTIRELY rather than
reducing it" is not what the specified formula does. The formula reduces it by roughly
98 percent, which is still most of the way, and the measured drop in contamination from
0.8442 to 0.3771 is real. But the justification overstated the mechanism, and I wrote it.

**2. The acceptance test is confounded by a transient.** In the promoted serving state
Gilgeous-Alexander carries a participation rate of **0.800**, because he missed one of
Oklahoma City's previous five games, against 1.000 for both players ranked near him. A
slot's weight is `exp_min * part` and both the talent and availability channels scale with
it, so his minute share is 0.1074 against Holmgren's 0.1364 on nearly identical projected
minutes. Raise only his participation to 1.000 and **he ranks first on both the old and the
new rating** (0.4970 against 0.4324 before, 0.4988 against 0.4068 after). The criterion
therefore answers differently depending on which day the snapshot was taken, and as written
it would have passed a week earlier on the unchanged raw rating. The ordering defect on the
state actually being served is real, but this test is not a clean instrument for the rating
alone.

### Why the residual blocker is the thing this entry deliberately excluded

Decomposed by channel, Holmgren still leads Gilgeous-Alexander by 0.0066 log-odds after the
change: talent favours SGA by 0.0368, plus-minus favours Holmgren by 0.0144, and
**availability favours Holmgren by 0.0290**. `avail_share` prices an absence by projected
minutes alone.

That is exactly the quality-weighted availability penalty this entry excluded on the sound
ground that two changes in one opening makes attribution impossible. The arithmetic is what
the exclusion cost, and it is a clean result rather than a failure of the method: the
de-bundling is precisely what makes it possible to say that plus-minus contributed what it
was supposed to and that availability is what remains.

### Disposition: held, not reverted

The branch stays unmerged and unpromoted rather than being thrown away. On its own terms the
change measured as correct, and reverting would discard a verified result so that the next
attempt can spend the same effort reaching the same place. Nothing it produced can reach the
product by accident: `release.promote` refuses a bundle with no holdout block, so an
unopened build is structurally unpromotable.

One interaction to re-derive before any second attempt, which this entry did not anticipate.
It asserts that `REPLACEMENT_PM36 = -2.0` becomes better founded because the new league mean
is 0. The mean did move toward zero (played-game `pm36_post` since 2020: -0.451 to -0.118),
but the **scale collapsed**, sd 2.879 to 1.603, so -2.0 moves from the 28.1st percentile to
the **9.8th**. The constant is materially more punitive on the new scale and it feeds the
mark-out arithmetic this entry is measured on. It did not decide hypothesis 2, but it must
be re-derived rather than inherited.

---

## Opening 6, 2026-11-19: the corrected transform, with availability

Written before the work, as opening 5's was, and before any number from it exists.

### What changes relative to opening 5, and why this is not variant shopping

Opening 5 produced a measured result and a measured defect in its own specification. The
distinction that makes the following legitimate, stated plainly so a reader can judge it:

**The specification is not changing. The implementation is being corrected to meet it.**
Opening 5 specified a transform that removes team quality from the plus-minus channel. It
named a divisor of 48 and claimed that achieved it by construction. Measurement showed the
divisor of 48 leaves about 2 percent of the team-margin signal, and that the team-game's own
recorded minutes `S` is the divisor that delivers the stated property, closing the residual
from a standard deviation of 1.72 to 2e-15. Adopting `S` is therefore correcting an
arithmetic error against an unchanged goal.

What would NOT be legitimate, and is not being done: trying several divisors and keeping the
one with the best validation log loss. Only one divisor is being tried, it is selected on the
arithmetic argument alone before any fit, and its validation result will be reported here
whatever it says, under the same rule.

Two further changes, both consequences of opening 5's measurements rather than new ideas:

1. **The quality-weighted availability penalty is now included.** Opening 5 excluded it to
   keep attribution clean, and that worked: plus-minus is now known to contribute a 0.0144
   log-odds move in the right direction and availability a 0.0290 move in the wrong one. With
   that attribution established, bundling is no longer blind. `avail_share` becomes weighted
   by each slot's rating rather than by its minutes alone, so that missing a star costs more
   than missing a bench player on the same minutes. The feature count stays at nine: this
   redefines an existing channel rather than adding one.
2. **`REPLACEMENT_PM36` is re-derived on the new scale** rather than inherited, per the note
   above.

### Pre-registered hypotheses

1. **Validation.** Same rule as before: not worse than the current shipped model by more than
   two standard errors on the project's own paired per-season test. I again predict inside
   the noise rather than better, for the same reason, and I note that opening 5 came in at
   +0.000267 against a 0.000392 threshold, so there is less headroom than it looks.
2. **The ordering, restated to remove the confound opening 5 exposed.** On a
   participation-normalised roster, where every slot's participation is set to 1.000 so the
   measurement is about the ratings rather than about who happened to miss a game last week,
   marking out each of Oklahoma City's twelve slots must rank Gilgeous-Alexander first. It
   must also hold on the roster as actually served. Both are required; the normalised one is
   the statement about the model and the served one is the statement about the product.
3. **Contamination** stays at or below opening 5's 0.3771.
4. **The zero-sum residual** is below 1e-9 on every team-game, which is the property opening
   5 claimed and did not have.

### Decision rule

Unchanged from opening 5, and it keeps its teeth: hypothesis 2 failing vetoes the ship on its
own, whatever log loss did. If all four hold, the holdout is opened ONCE, the per-game
predictions are persisted, and the targets are not widened to accommodate the result.

### Result: OPENED. Build `20261119T003555Z_specc08071dc`, promoted.

All four hypotheses held on validation, so the holdout was opened once, as the rule said, and
what follows is what came out. Nothing was retuned afterwards and neither target was widened.

| Holdout, 4,913 games | shipped before | this build | change |
|---|---|---|---|
| accuracy | 0.6609 | **0.6574** | **-0.0035** |
| log loss | 0.6173 | 0.6176 | +0.0003 |
| Brier | 0.2144 | 0.2145 | +0.0001 |
| AUC | 0.7086 | 0.7082 | -0.0004 |
| ECE (pooled) | 0.0120 | 0.0129 | +0.0009 |
| per-season ECE | 0.0201 to 0.0494 | **0.0159 to 0.0474** | narrower at both ends |

Paired over the four holdout seasons by the project's own rule:

| metric | delta | SE | t | seasons better | verdict |
|---|---|---|---|---|---|
| log loss | +0.000300 | 0.000319 | +0.94 | 1 of 4 | inside the noise |
| Brier | +0.000125 | 0.000125 | +1.00 | 1 of 4 | inside the noise |
| ECE | -0.001500 | 0.001364 | -1.10 | 3 of 4 | inside the noise |
| AUC | -0.000475 | 0.000511 | -0.93 | 1 of 4 | inside the noise |
| **accuracy** | **-0.003450** | **0.000628** | **-5.50** | **0 of 4** | **WORSE** |

### The cost, stated first because it is the thing that is easy to bury

**Accuracy fell by 0.345 percentage points and it is not noise.** It fell in every one of the
four holdout seasons, which is why the paired standard error is small enough to resolve it at
t = -5.50 even though the drop is tiny against the pooled binomial standard error of 0.0068.
On 4,913 games it is about **17 games** called differently, and the headline figure moves
**66.1 percent to 65.7 percent**.

Every other measure is unchanged. Log loss, Brier, ECE and AUC are all inside the noise, and
the per-season calibration spread narrowed at both ends. So the probability quality, which is
what a calibrated model exists to produce and what three of those four measure, did not move.
What moved is the thresholded view of those same probabilities.

The build still clears the accuracy target (0.6574 against 0.655), still misses the log loss
target by the same margin as its predecessor, and still beats the raw Elo formula, which is
the one binding condition.

### Why it ships anyway, as a decision rather than an automatic promotion

Because the change was never justified on accuracy and this entry said so before any number
existed. It was justified on correctness, and the correctness result is large:

- The player plus-minus channel stopped re-measuring team strength. `corr(pm_weighted, Elo)`
  fell **0.8442 to 0.3151**, and the fit rebalanced accordingly, with `D_pm`'s standardised
  coefficient falling 0.1170 to 0.0351 while `D_elo` rose 0.4281 to 0.5081.
- The product's only interactive feature now gives the right answer. Sitting
  Gilgeous-Alexander went from **third at -0.0348 log-odds to first at +0.0277** on the
  roster as actually served, and league wide the rank of each team's best-rated player in its
  own mark-out ordering improved from a median of 2.0 to 1.0.
- The zero-sum residual the previous opening claimed and did not have is now real: **0 of
  74,102** team-games above 1e-9, against 71,493 before.

Trading 17 calls out of 4,913 for a player channel that is no longer substantially a copy of
Elo is a trade worth making, and the figures above are published so a reader can disagree.

### The durable half landed, which closes a separate finding

`track_record.json` is now `source: per_game` with the holdout's **4,913 per-game predictions
persisted**, `by_tier.available` and `biggest_misses.available` both true, and a
Spiegelhalter z of **-0.6675** where the field was previously null. That is round 2's F4,
which seven lenses filed and which three front-door documents promised and the artifact could
not serve. It also removes the pressure that produced this opening at all: every future
backtest artifact, tier table, misses list and paired comparison is now rebuildable without
rescoring anything.

The validation segment's 9,519 rows exceed the artifact's 6,000-row cap and are excluded with
a stated reason, which is the right behaviour rather than a gap.

### A defect this opening found in the measuring instrument itself

`nba/experiments/paired.py` documented a lower-is-better sign convention and applied it to
every metric. Feeding it accuracy therefore reported a **drop** of 0.00345 as `"better"`. The
figure was right and the word attached to it was backwards, and this ledger's own numbers are
the only reason it was caught: an accuracy result labelled "better" sat beside four other
rows that plainly were not.

Fixed rather than noted: `paired_delta` and `verdict` now take `lower_is_better`, the
`seasons_better` count respects it, and the result carries the flag so a reader can see which
convention produced the word. Everything above was recomputed with the correct direction.

### Still open after this opening, recorded so it is not lost

`REPLACEMENT_GS36` is now inconsistent with its sibling. `REPLACEMENT_PM36` was re-derived
here as the measured mean of the 0.5-to-10 projected-minute band (-0.509 over 341,453 slots,
shipped as **-0.5**), while `REPLACEMENT_GS36` stays at **7.5** against a measured band mean
of **9.946**, which puts it near that band's lower tail rather than its centre. The two
constants are now derived on different principles.

This did not block the opening and could not have: both constants bind only when
`is_forced_out` is set, which never happens in the training path, verified rather than taken
from the comment. So neither can move a trained feature, and settling `REPLACEMENT_GS36` is a
serving-side change that needs no further holdout opening.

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
