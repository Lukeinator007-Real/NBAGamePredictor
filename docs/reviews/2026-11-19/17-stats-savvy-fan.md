# Review round 2: 17-stats-savvy-fan (analytics-literate fan)

## Grade: 6.5/10 (round 1: 6)

The grade moved half a point, and only half a point, for two reasons I could measure rather
than read about.

First, the round 1 urgent defect is genuinely gone from the model. `RosterState.aggregates`
now keeps the full minutes vector in the denominator and backfills a sat player's slot with a
replacement-level body (`Back-End/nba/features/state.py:105-122`,
`Back-End/nba/config.py:118`). I swept every single mark-out available through the HTTP layer,
356 of them across all 30 teams: **0 raise the home team's talent number**, against 250 of 410
in round 1. Fourteen tests in `Back-End/tests/test_roster_math.py:79-305` pin the property,
including the sub-replacement edge case and the all-out floor. The Denver ordering I complained
about has stopped being an arithmetic artifact: Spencer Jones (26.3 minutes) now costs 3.65
points of win probability and Jonas Valanciunas (12.5 minutes) 3.72, and the near-tie is now a
genuine consequence of a 9-point rating gap rather than a sign flip.

Second, the honesty layer is now doing real work. The rest placeholder is labelled as assumed
in the API, in the limitations array and as a greyed bar in the UI
(`Back-End/api/app.py:1312-1316`, `Front-End/src/components/KeyFactorsPanel.js:177-202`). The
reliability curve is finally drawn (`Front-End/src/components/ModelHonestyPanel.js:121-128`).
Out-of-range line-ups are flagged before the number is read: four players out of Golden State
puts `max_abs_sigma` at 8.14 and sets `is_extrapolated`. The bucket statement I asked for in
round 1 ships, with counts and a season range, and the 95 percent interval behind it was
**measured and refused** at 0.857 leave-one-season-out coverage
(`Back-End/artifacts/20261118T162425Z_c08071d/probability_intervals.json`, `verdict.decision`
"neither"), with the in-sample scale scan explicitly marked unshippable. That is better
statistical conduct than most published models manage, and the README now states plainly that
the shipped weights saw the holdout and that the holdout figures estimate the recipe rather
than that fit (`README.md:41-45`).

It did not move further because the thing this product sells is still the thing it is worst at,
and because the defect I rated urgent in round 1 did not disappear so much as relocate.

`Back-End/nba/features/player_index.py:79-87` has not changed by one character. The rating is
still a plain career cumulative sum with no recency weight and no aging curve, shrunk toward a
flat 8.0 at K=400 minutes. Re-measured on the shipped serving state today: Chris Paul is still
the 14th-best player in the league on 5.2 projected minutes, Russell Westbrook 15th, Anthony
Edwards 24th on 37.9 minutes, Kevin Love still the Jazz's highest-rated slot at 16.55 against
Markkanen's 15.99. Nothing in the limitations array, in the honesty panel or in
`docs/REBUILD_NOTES.md` mentions aging, recency or career averaging at all. The skeptic
narrowed this in round 1 to should-fix, correctly, and at should-fix severity it is fully open.

And the arithmetic defect moved into the panel built to explain the arithmetic. `aggregates`
was fixed; `Back-End/api/app.py:1288-1296` was not, so the served `players` list still shares
minutes on the availability weight (zero for a sat player) and still multiplies by the raw
`gs36` instead of `effective_gs36`. Mark Jokic out of Denver, a 12-slot team where every single
player is on screen, and the Players tab reads "the 12 players listed account for 12.09 of the
11.42 rating, and -0.67 comes from players outside this list", while every one of the eleven
remaining Denver players has his displayed Rating points rise by 17.3 percent. The model says
Denver got 2.51 worse. The panel says every teammate got better and the roster now exceeds
itself. That is the round 1 urgent finding, logic intact, one layer up.

So: scaffolding and disclosure up a clear half point, the product's core claim about players
flat, and one new user-facing falsehood where round 1 had only a developer comment. 6.5.

### What would raise this by 1 point (to 7.5)

- The Players tab agrees with the model under a mark-out. Share from `nominal_weight`, rating
  from `effective_gs36`, and the sat player's row never dropped. Then the test I asked for in
  round 1 and nobody wrote: `sum(minute_share * rating) == rotation.<side>.talent` to 1e-6 for
  all 30 teams, with and without mark-outs. Checkable: the residual in the caption is never
  negative, and the per-row figures of a player whose minutes did not change do not move.
- Aging disclosed in one sentence, in the `limitations` array and in the Players tab copy: the
  rating is a whole-career average with no recency or aging weight, and here is a current
  example. The expensive half-life sweep can wait; the cheap half is a sentence.
- The `rest_schedule` group stops moving the probability when it is admitted to be assumed.
  Today it contributes a fixed -0.0452 log-odds against the home team on 100 percent of UI
  predictions, and that penalty grew 26 percent since round 1 (see Regressions).
- One sentence under the Why bars saying the strength measures overlap heavily, quoting a
  correlation written into `metadata.json` at training time so it cannot go stale.
  `corr(D_elo, D_std_net)` is 0.882 and `corr(D_elo, D_pm)` is 0.849, re-measured today.
- The honesty panel stops claiming the holdout seasons are ones "the model never saw during
  training", which the project's own README contradicts at `README.md:41-45`.

### What would raise this by 3 points (to 9.5)

- A recency-weighted or aging-adjusted player rating, gated on a paired validation log-loss
  delta with an SE, exactly the way continuity was measured and dropped. The infrastructure for
  this now exists (`Back-End/nba/experiments/sweeps.py`), which is why this is no longer a
  research project.
- The per-game backtest record actually emitted, so `by_confidence_tier`, `biggest_misses` and a
  browsable per-team view fill in. The endpoint, the artifact schema and the UI tables all
  exist and all render nothing today.
- An opponent-adjusted form term reported beside the raw net rating, so `D_std_net` stops being
  Elo under another name at r=0.882.
- A served margin estimate from the same model family, validated against actual margins.
- `avail_share` on a fixed 240-minute denominator with availability applied once, so the feature
  measures health rather than roster churn. It correlates -0.72 with how many bodies a team has
  used, which is not what the panel says it is.

## Round 1 findings, re-checked

### Strengths (checked for regression, none found)

| Finding | Verdict | Evidence |
| --- | --- | --- |
| Leakage discipline is real and testable | Fixed/held | `Back-End/tests/test_no_leakage.py:83` now asserts Elo is strictly pre-game, the test round 1 said did not exist. Full suite 532 passed, 5 skipped. |
| GS/36 is a defensible shrunk estimator with explicit shrinkage | Held | `Back-End/nba/features/player_index.py:84-86`, range guard at `:111-114` unchanged. |
| The pre-1996 plus-minus guard | Held | `Back-End/nba/features/player_index.py:126-137`, share-of-team-games test unchanged. |
| Attributions in log-odds, identity asserted per request | Held | `explanation.reconciles` present on every payload; `Back-End/tests/test_bundle_format.py:577` pins the sum to the served logit. |
| Confidence measured from the home base rate, not 50 percent | Held | `probability.baseline_distance` with `baseline` 0.553 and label "always-pick-home holdout rate". |

### Urgent

| Finding | Verdict | Evidence |
| --- | --- | --- |
| U1. Mark-out raises team talent and the panel narrates the improvement | **Fixed in the model, Regressed into the panel** | `state.py:105-122` conserves minutes; swept 356 single mark-outs through `/api/predict`, 0 raise talent (was 250 of 410). The Denver `player_talent` sentence with Jones out now reads 13.9, unchanged, instead of narrating an improvement. But `app.py:1288-1296` was not updated: 238 of those 356 mark-outs raise the panel's listed rating total. See Regression R1. |
| U2. No aging curve, so retired-level veterans rate as stars (narrowed to should-fix) | **Open** | `player_index.py:79-87` byte-identical; no half-life in `config.py`. Re-measured: Chris Paul rank 14 of 410 slots on 5.2 projected minutes, Westbrook 15, Edwards 24 on 37.9 minutes, Kevin Love 16.55 still above Markkanen 15.99. Grep for aging/recency/career-average across the limitations array, `ModelHonestyPanel.js` and `docs/` returns nothing. |
| U3. Players tab totals for 24 of 30 teams, and the vanishing checkbox (narrowed to should-fix) | **Partly** | Chip now reads `rotation.<side>.talent` (`PlayerImpactPanel.js:58`, `:75-77`), so the cross-tab discrepancy is Fixed. The override is now recoverable through a removable chip and a per-side reset (`:85-104`), so the dead-end state is Fixed. The `[:12]` truncation is unchanged at `app.py:1289` and still bites 24 of 30 teams (Phoenix, Toronto and Washington at 16 slots). The sat player's row still vanishes in 288 of 356 mark-outs because sorting is still by `weight`. |

### Should fix

| Finding | Verdict | Evidence |
| --- | --- | --- |
| SF1. `D_pm` is billed as player quality but is mostly team strength | **Open** | Still grouped `player_talent` at `spec.py:45`, still raw `plusMinusPoints` at `player_index.py:87`. Re-measured on the 4,913-game holdout: `corr(D_pm, D_elo)` 0.849, `corr(D_pm, D_std_net)` 0.749, `corr(D_pm, D_talent)` 0.674. Mean absolute contribution 0.1103 log-odds, fourth largest. |
| SF2. Four collinear strength measures shown as separate exact factors | **Open** | `KeyFactorsPanel.js:77` still reads "Each bar is that factor's exact contribution in log-odds" with no overlap caveat; a grep for overlap, correlat, collinear across `Front-End/src` and `Back-End/nba/explain` returns only that line. Correlations re-measured and unchanged from round 1. |
| SF3. Rest and schedule shows the same constant on every served prediction | **Partly, and worse in magnitude** | Honesty is done: `schedule.assumed` true, a dedicated limitation, `g.assumed` on the group and a greyed bar. The arithmetic is not: no `gameDate` appears anywhere in `Front-End/src`, so the group still contributes a fixed -0.0452 log-odds against the home team on every UI prediction, up from -0.036 in round 1. See Regression R2. |
| SF4. Season-to-date net rating is not schedule-adjusted and the sentence states it as fact | **Open** | `team_form.py:31-33` still a plain shifted expanding mean; `narrative.py:175` still prints it to two decimals as a quality measure; `corr(D_std_net, D_elo)` still 0.882. |
| SF5. The raw-Elo baseline is handicapped by a 1990s home-court constant | **Open, and now measured** | `config.py:35` still `ELO_HFA = 65.0`. The 20-configuration sweep recorded at `config.py:26-33` measured the MODEL's validation log loss and correctly found HFA inert there, because the home term lives in the intercept. It does not touch the baseline. Measured from `metrics.json`: the raw-Elo baseline's mean prediction on the holdout is 0.5807 against a mean outcome of 0.5530, a +2.77 point home bias, where the model's is -0.09. No second "HFA fitted on the training window" baseline exists. I also correct my own round 1 overstatement: at this bias the quadratic cost is about 0.0016 log loss, roughly 16 percent of the 0.0100 gap over raw Elo, not a third. |
| SF6. Availability is applied twice, and a long-term injury makes a team read 100 percent healthy | **Open, and now measured** | `rotation.py:75` still `w = exp_min * part` with `exp_min` already absence-weighted. Across the 30 shipped states, `avail_share` correlates **-0.72** (Pearson, -0.66 Spearman) with the number of roster slots, range 0.8418 to 1.0000. Minnesota and Sacramento, the only two 10-slot teams, both read exactly 1.000. Oklahoma City, 23-1 and top of the league at 1792 Elo, reads 0.842 on 15 slots, and the panel narrates it: "Oklahoma City Thunder is missing more of its regular rotation." |
| SF7. README still advertises the deleted XGBoost model | **Fixed** | No "xgboost" or "62%" anywhere in `README.md` or `START_HERE.md`. The performance table at `README.md:28-34` matches `metrics.json`, and `Back-End/tests/test_docs_truth.py:218` pins it against regression. |

### Nice to fix

| Finding | Verdict | Evidence |
| --- | --- | --- |
| NF1. `D_n_rot` is as inert as the feature the project dropped for being inert | **Open** | Still shipped at `spec.py:49-50`. Coefficient is now -0.0037 (was +0.0019) and mean absolute contribution 0.0029 log-odds, re-measured. The `rotation_shape` sentence at `narrative.py:164-165` still leads with the player count, which is the part that does nothing. |
| NF2. The pooled ECE in the honesty panel is better than any single season's | **Partly** | Pooled holdout ECE is 0.0120 against per-season 0.0241, 0.0494, 0.0327 and 0.0201, mean 0.0316. The gap is wider than round 1, not narrower (ratio 2.6x against 2.3x). The panel does now add "In its worst range it was off by X points" (`ModelHonestyPanel.js:52-53`), which is a real improvement over a bare average, but there is still no per-season row and no interval, and `holdout_per_season` is already in `metrics.json`. |
| NF3. `calibration_method` says "platt_prior_season" but the shipped calibrator used a partial season | **Open** | `app.py:1353` still hardcodes the string; `run_training.py:256` still falls back only below 200 games; `metadata.json` still says `calibration_season: 2025` against `train_window.to_season: 2024`, so Platt was fitted on the roughly seven weeks of 2025 in the snapshot. The fitted slope 1.0677 still multiplies every bar in the Why panel. |

### Improvements to existing systems

| Finding | Verdict | Evidence |
| --- | --- | --- |
| I1. Four factors and pace computed, shifted, stored, then thrown away | **Open** | `team_form.py:23` still computes all seven (`net_rtg`, `ortg`, `drtg`, `eFG`, `TOVpct`, `ORBpct`, `FTr`); `assemble.py:73` still joins only `std_net_rtg`; `TeamState.display` at serve time carries `['last_game_date','r10_pd','record','rest_days','schedule_known','team_city','team_name','top5_share','vintage']` and none of the four factors. |
| I2. The reliability table is computed, served and never drawn | **Fixed** | `ReliabilityCurve.js` is rendered from `ModelHonestyPanel.js:121-128` with thin-bin marking at `THIN_BIN`, and Wilson bounds per bin ship in the coverage artifact. |
| I3. Player rows show a positive contribution for players who drag the team down | **Open, and now also inflated** | `app.py:1296` still `share * s.gs36`, non-negative for every slot. There is still no signed "pulls the rating up or down" column. The same expression is now the vehicle for Regression R1. |
| I4. Serving snapshot stale, and the Elo season boundary never crossed | **Partly** | The carryover half is Fixed: `state_store.py:334-351` `next_game_elo` applies `1505 + 0.75*(elo-1505)` per intervening season and reports `elo_carryover_applied`. The staleness is also now on the headline with a caution colour (`ProbabilitySplitBar.js:89-91`, `:163-167`), which closes my round 1 note. The snapshot itself still ends 2025-12-07, now about 11.5 months old. |

### New things to add

| Finding | Verdict | Evidence |
| --- | --- | --- |
| N1. A point spread and a total, derived and validated | **Open** | No margin model anywhere under `Back-End/nba/train` or `Back-End/nba/evaluate`. |
| N2. Per-team and per-season accuracy, served and displayed | **Partly** | Per-season ships in `metrics.json` `holdout_per_season` and in `track_record.json` `segments[].per_season`. Per-team exists nowhere; a grep for `per_team`/`by_team` across the backend and front end returns only unrelated hits. |
| N3. A browsable backtest: pick a game, see what the model said before it | **Open as data, built as plumbing** | `/api/track-record` returns 200 and `available: true`, but `by_confidence_tier.available` is **false**, `biggest_misses.available` is **false** and `games.included` is **false**, for both the holdout and validation segments, with the honest reason "this segment was rebuilt from the aggregates in metrics.json, which hold no per-game probability, outcome, team or date". `TrackRecordPanel.js:134` and `:178` gate the tier table and the misses table on a non-empty array, so both render nothing. The panel's own docstring at `:44-47` calls the tier table "the part people came for". |
| N4. A probability interval from the holdout, plus head-to-head context | **Partly, and the interval half is a credit** | The bucket statement ships and renders (`BucketCheck.js:42-55`), with counts, a Wilson interval and the per-season range, which is exactly the construction I asked for. The interval on the estimate was built, measured at 0.857 against a 0.95 nominal and refused, and the refusal carries its own reasoning. Head-to-head is still absent: no prior-meeting block in the predict payload. |
| N5. A way to mark a player IN | **Open** | Only an Out checkbox (`PlayerImpactPanel.js:161-167`); no `projected_in` flag, no minutes input, and slots below 0.5 projected minutes are still dropped at `config.py:68`. |

### Notes-for-next-review items

| Item | Verdict | Evidence |
| --- | --- | --- |
| The three urgent items are testable without retraining; I ran (a) and (b) and both failed | (a) **Fixed**, (b) **Open** | (a) is now 14 tests in `test_roster_math.py` and 0 of 356 violations through the HTTP layer. (b), the assertion that `sum(minute_share * gs36)` equals `rotation.<side>.talent`, was never written, and the regression below lives in exactly that gap. |
| `test_elo.py` does not exist although `elo.py:9` cites it | **Fixed in substance, stale citation** | The invariant is covered by `test_no_leakage.py:83`. `elo.py:9` still names a file that does not exist. |
| The holdout numbers describe a sibling of the deployed model, not the deployed model | **Partly** | `README.md:41-45` now says it plainly and well. The UI does not: `ModelHonestyPanel.js:73-76` says "seasons the model never saw during training or tuning", and `glossary.js:94-101` defines holdout as "kept completely out of the model's learning". Both are false for the shipped weights, by the README's own account. |

## Regressions

### R1. The Players tab's arithmetic now contradicts the model on every mark-out, and the copy describing it is false

- Where: `Back-End/api/app.py:1288-1296` against `Back-End/nba/features/state.py:105-122`;
  displayed at `Front-End/src/components/PlayerImpactPanel.js:57-59` and `:176-182`, with the
  user-facing claim at `:204-206`.
- What and why: `aggregates` was corrected to divide by `nominal_weight` and to rate a sat
  slot at `effective_gs36`. The served `players` list was not. It still computes
  `sw = sum(s.weight ...)`, which excludes a sat player entirely, and
  `contribution = share * s.gs36`, which ignores the replacement backfill. So the panel kept
  the exact arithmetic the fix removed, while the chip beside it now shows the fixed number.
  Measured over 356 single mark-outs across all 30 teams:
  - **238 raise the panel's listed rating total** while the model's talent falls.
  - **338 produce a negative residual** in the caption, which then reads "and -0.65 comes from
    players outside this list".
  - **288 drop the sat player's row** from the response, because sorting is still by `weight`.

  The clearest case needs no truncation at all. Denver has exactly 12 slots, so every player is
  listed. Mark Jokic out: model talent falls 13.93 to 11.42 (correct), the rows sum to 12.092,
  and the caption reads "the 12 players listed account for 12.09 of the 11.42 rating, and -0.67
  comes from players outside this list" when there are no players outside the list. Every one of
  the eleven remaining players has his Rating points rise by 17.3 percent: Cameron Johnson 1.998
  to 2.343, Jamal Murray 2.317 to 2.718, on unchanged projected minutes. A fan who sits the
  reigning MVP is told his ten teammates each got 17 percent better. The user-facing sentence
  at `:204-206`, "the rows add up to most of the team rating rather than all of it", is false
  under any mark-out; in round 1 the skeptic narrowed my equivalent claim on the grounds that
  only a developer comment was wrong, and that narrowing no longer applies.

  Worst residual measured: Los Angeles Clippers with Ivica Zubac out, rows 14.189 against a
  13.15 rating. The largest row-total jump is Denver with Spencer Jones out, 13.926 to 14.712,
  which is the identical pair of numbers my round 1 report recorded as the defect. The share
  is also reported inconsistently: `minute_share` for a sat player is 0.0000 while the model
  gives his slot full nominal weight at 7.5, so the only row that tells the truth about the
  backfill is the one that is usually deleted.
- Why it matters: the mark-out is the single interactive feature in the product, the Players tab
  is where its effect is read, and the panel's own docstring at `:15-21` lists "it must not
  print a rating it computed itself" as a defect it has fixed. It still does, one line down.
- Fix: in `app.py:1288-1296`, use `sw = sum(s.nominal_weight ...)`, `share = s.nominal_weight / sw`
  and `contribution = share * s.effective_gs36`; sort by `exp_min` so a sat player keeps his
  position; and either return every slot or add an explicit "others" row carrying the residual
  weight and its weighted rating. Then add the test from my round 1 notes:
  `sum(minute_share * rating) == rotation.<side>.talent` to 1e-6 for all 30 teams, with and
  without mark-outs, and the residual in the caption never negative. The front end needs no
  change once the payload is right, except that the caption should read "all of it" when the
  residual is zero.

### R2. The one factor the product cannot measure is now the one whose fixed penalty grew

- Where: `Back-End/nba/config.py:90-91` (`ASSUMED_REST_C`, `ASSUMED_B2B`),
  `Back-End/artifacts/20261118T162425Z_c08071d/metadata.json` (`coefficients.D_b2b`), and the
  absence of any `gameDate` in `Front-End/src`.
- What and why: the refit changed `D_b2b` from -0.095 to -0.1458 once back-to-backs were
  measured in calendar days, which is a genuine improvement to the model. But the front end
  still never sends a game date, so both rest features sit at exactly 0 on every UI prediction,
  and the mean-centring turns that into a constant penalty against the home team. Arithmetic,
  reproduced exactly: `D_rest` gives `0.023734*(0-0.230969)/1.077342 = -0.005089`, `D_b2b` gives
  `-0.145776*(0+0.134357)/0.525435 = -0.037270`, and the Platt slope 1.0677 scales the sum to
  **-0.0452 log-odds**, which the API reports verbatim as the `rest_schedule` group's value. In
  round 1 the same calculation gave -0.036. So the fixed, meaningless penalty against the home
  team grew 26 percent, from about 0.9 to about 1.1 points of win probability.

  Measured on the holdout, `D_b2b`'s mean absolute contribution rose from 0.054 to **0.1029**
  log-odds, making it the fifth largest factor in the model, and `corr(D_rest, D_b2b)` moved
  from -0.526 to -0.700. The product now discards a factor carrying more real signal than it
  used to, and substitutes a larger bias.
- Why it matters: this is not a disclosure problem, because the disclosure is good now. It is
  that the honest label sits beside a number the label says is meaningless, which is still being
  added to the headline probability. A reader who trusts the label cannot reconcile the bars with
  the total unless the bar is zero.
- Fix: send the intended date from the front end, which the backend already handles correctly
  (I passed `gameDate: 2025-12-09` and got real derived rest of 2 and 2 with
  `schedule.source: "measured"`). Until then, when `schedule_assumed` is true, set both rest
  features to their training means rather than to zero, so the group contributes exactly 0.000
  and the greyed bar tells the truth. Add a test asserting that an assumed-schedule prediction
  has `rest_schedule` log-odds of exactly 0.

### R3. The replacement-level floor meets the un-aged rating, and seven starters now cost their team nothing

- Where: `Back-End/nba/config.py:118` (`REPLACEMENT_GS36 = 7.5`),
  `Back-End/nba/features/state.py:41-53` (`effective_gs36`, with the `min` cap),
  `Back-End/nba/features/player_index.py:86` (shrinkage prior 8.0 at K=400 minutes).
- What and why: this is a consequence of the R1-era fix rather than a defect in it, but it is new
  behaviour and it reaches the user. Because the rating shrinks every short career toward 8.0 and
  the backfill sits at 7.5, a young starter is indistinguishable from the body replacing him.
  Of the 180 slots projected for 20 or more minutes a night in the shipped state, **7 cost their
  team less than 0.05 of a talent point when sat**: Sidy Cissoko at 22.8 minutes costs exactly
  0.000 (his 7.46 rating is below replacement, so the `min` cap makes him his own backfill),
  Kobe Sanders 0.013 on 20.9 minutes, Spencer Jones 0.018 on 26.3 minutes, Sion James 0.023 on
  25.9, Ben Saraf 0.030, Kris Murray 0.044, Micah Peavy 0.050. Eighteen of the 180 cost under
  0.20. For comparison Jokic costs 2.509 and Durant 1.900. In round 1 the same players produced a
  wrong ordering; now they produce a defensible ordering built on a rating that says a
  26-minute starter is a replacement-level body.
- Why it matters: the mark-out is the feature a fan will test first, and "my team's starting
  three sits out and nothing changes" is the answer most likely to lose a reader's confidence.
  It is also the cleanest available demonstration that the player rating needs a recency weight:
  nine of these players are rookies or second-year players whose rating is the prior, not a
  measurement.
- Fix: this is the aging finding (U2) with a concrete, measurable consequence, so fix it there.
  In the interim, flag a slot whose rating is within, say, 1.0 of `REPLACEMENT_GS36` while
  projecting over 15 minutes as "rating is mostly the league prior, not this player's record",
  which is true and checkable from `cum_min`, already carried in the player index.

## What I looked at

Read in full today: `Back-End/nba/features/state.py`, `player_index.py`, `spec.py`,
`team_form.py`, `config.py`; `Back-End/api/app.py` (the predict payload, the players loop, the
limitations block, the route table); `Back-End/nba/explain/contributions.py` and `narrative.py`
(the parts that changed); `Back-End/nba/evaluate/intervals.py` verdict block;
`Front-End/src/components/PlayerImpactPanel.js`, `KeyFactorsPanel.js`, `ModelHonestyPanel.js`,
`BucketCheck.js`, `TrackRecordPanel.js` (tier and miss gating), `lib/glossary.js`,
`lib/shareText.js`, `hooks/useModelInfo.js`; `README.md` performance section;
`docs/REBUILD_NOTES.md` still-open block; `Back-End/tests/test_roster_math.py`,
`test_no_leakage.py`, `test_docs_truth.py`.

Measured read-only against the shipped bundle `artifacts/20261118T162425Z_c08071d`, through
`api.app.app.test_client()` and `nba.api.bundle.load_current`, with no writes:

- Swept 356 single mark-outs across all 30 teams and recorded, for each, the model's talent, the
  panel's row total, the caption residual and whether the sat player's row survived.
- Reproduced the Denver and Utah tables from round 1 player by player.
- Recomputed the 9x9 holdout feature correlation matrix (n=4,913, regular season 2021-2024) via
  `build_training_frame` plus `matrix_from_frame`, reads only, no fitting, and the mean absolute
  standardised contribution per feature including the Platt slope 1.0677.
- Computed `avail_share` against slot count for all 30 teams, and the per-slot talent cost of
  sitting each of the 180 twenty-minute starters.
- Derived the baseline's home bias from the `holdout_elo` reliability bins.
- Verified the rest path with and without a supplied `gameDate`, and the extrapolation flag at
  1, 4, 6, 10 and 12 players out.
- Ran both suites: backend 532 passed, 5 skipped (all five on "no complete pickled bundle under
  artifacts/CURRENT"); front end 18 suites, 224 passed.

Deliberately not covered, as in round 1: code organisation, API surface design, styling,
accessibility, devops, security, and the generic uncertainty-quantification argument. I retrained
nothing and wrote nothing outside this file.

## Strengths

### The minutes-conservation fix is correct, and it is pinned by tests that would have caught the old defect

- Where: `Back-End/nba/features/state.py:105-122`, `Back-End/tests/test_roster_math.py:79-305`
- What and why: `nominal_weight` keeps the denominator fixed and `effective_gs36` fills the slot
  at `min(REPLACEMENT_GS36, gs36)`, so the drop is exactly `share * (rating - replacement)` and
  cannot be negative. The tests assert single-mark-out monotonicity, cumulative monotonicity, the
  share-times-gap identity, the sub-replacement flat case, the all-out floor and bit-identity
  with the old implementation when nothing is marked out, which is what keeps the trained model
  valid. The docstring states the three consequences, including that `n_rot`, `hhi` and
  `top5_share` deliberately stop moving. I verified that last point: Golden State's
  `minutes_hhi` holds at 0.094 with four players out.
- Fix: nothing. Propagate it to `app.py:1288-1296` and it is done.

### The probability interval was built, measured and refused, and the refusal shows its working

- Where: `Back-End/artifacts/20261118T162425Z_c08071d/probability_intervals.json`,
  `Back-End/nba/evaluate/intervals.py`
- What and why: leave-one-season-out coverage of 0.8571 over 28 bucket-season pairs against a
  0.95 nominal, below a pre-stated 0.90 floor, so nothing ships. Three constructions are reported
  side by side (Wilson-only 0.536, season-widened 0.857, realization-widened 1.000) with an
  explicit note on which one a held-out season's rate is a fair draw from. The scale scan that
  would reach nominal is included and labelled `in_sample: true, shippable: false`. The
  per-bucket 3-of-4 rule passes in all seven buckets and the artifact says so and then says why
  that is not the gate. I have seen very few public models decline to ship an interval on this
  evidence, and fewer still publish the near-miss they rejected.
- Fix: nothing.

### The bucket statement is the right frequentist claim, and the UI knows when not to make it

- Where: `Front-End/src/components/BucketCheck.js:32-55`, `Back-End/api/app.py` `/api/coverage`
- What and why: "Of the 484 backtest games this model put near 23 percent, 23.3 percent went that
  way", with the four-season range beside it, is exactly the sentence I asked for in round 1, and
  the component returns null when the probability falls outside every measured bucket or when the
  prediction is an extrapolation. That second condition is the one most products get wrong.
- Fix: nothing.

### The README now distinguishes the recipe from the fit

- Where: `README.md:41-45`, enforced by `Back-End/tests/test_docs_truth.py:98-228`
- What and why: "Holdout games are therefore in-sample for the final weights: the holdout numbers
  estimate the recipe, measured walk-forward, not that particular fit." That is the sentence my
  round 1 notes asked for, and the gate miss (0.6173 against a pre-registered 0.615) is disclosed
  in the same section rather than quietly dropped. The docs-truth tests then pin the table
  against the artifact so it cannot drift.
- Fix: say the same thing in the UI, which currently says the opposite. See Should fix below.

### The sweeps were run, came back negative, and were recorded as negative

- Where: `Back-End/nba/config.py:26-33`, `:41-64`
- What and why: 20 Elo configurations and the player-shrinkage grid both concluded no change, and
  the comments record the two findings worth keeping: HFA is nearly inert for the model because
  the home term is absorbed by the intercept, and `ELO_MOV_EXPONENT` is the load-bearing one
  (+0.0035 at t 3.79 when switched off). The `LEAGUE_GS36` note at `:48-63` is the best thing in
  the file: a reviewer proposed correcting 8.0 to the measured league mean 11.91, it was measured,
  it was worse by +0.00069 at t 5.00 with 0 of 8 seasons dissenting, and the conclusion recorded
  is "the old comment was a documentation defect, not a value defect". That is how a tuning
  constant should be defended.
- Fix: nothing, except that `docs/REBUILD_NOTES.md:270` still says HFA was "never tuned".

## Urgent (fix now)

### The Players tab reports an arithmetic that contradicts the model under every mark-out

See Regression R1 above for the full measurement, the mechanism and the fix. Stated urgent, not
should-fix, because it is a false statement reaching a user in the product's only interactive
feature, it was the round 1 urgent finding, and the one-line fix is already written three files
away in `state.py`.

## Should fix

### The player rating's lack of any aging or recency weight is undisclosed anywhere a user can read it

- Where: `Back-End/nba/features/player_index.py:79-87` and `:94-98`;
  `Back-End/api/app.py:1300-1310` (the limitations array);
  `Front-End/src/components/PlayerImpactPanel.js:204`;
  `Front-End/src/lib/predictionFields.js:247`
- What and why: this is U2, unchanged, and the cheap half is still undone. The limitations array
  lists four real limitations and says nothing about the rating being a career average. The
  Players tab copy says "career offensive production per 36 minutes", which is accurate but does
  not tell a reader that a 2009 minute weighs as much as last week's, and the glossary entry for
  Game Score does not either. Meanwhile `D_talent` is the second largest factor in the model at
  0.2089 log-odds of mean absolute contribution. A reader who notices Chris Paul at rank 14 on
  5.2 projected minutes has no way to learn from the product that this is a known property rather
  than a bug.
- Fix: one entry in the limitations array, something like "Each player's rating is his whole
  career averaged together, shrunk toward a league prior. There is no aging curve and no recency
  weight, so a long-career veteran is pinned near his career figure and a rookie is pinned near
  the prior." Then one clause in the Players tab copy. The half-life sweep is separate work and
  belongs behind a paired validation delta with an SE, as the continuity feature was.

### The honesty panel and the glossary tell a user the opposite of what the README says

- Where: `Front-End/src/components/ModelHonestyPanel.js:73-76`,
  `Front-End/src/lib/glossary.js:94-101`, against `README.md:41-45`
- What and why: the panel reads "Measured on 4,913 games from seasons the model never saw during
  training or tuning, scored once", and the glossary defines a holdout as "Seasons kept
  completely out of the model's learning and tuning". For the weights that produce the number on
  screen, both are false: `metadata.json` `train_window` is 2000 to 2024 and the holdout seasons
  are 2021 to 2024. The README states this correctly and well. This is the only place I found in
  the product where a user-facing claim is contradicted by the project's own documentation, which
  makes it worth more than its size.
- Fix: change the panel sentence to the README's framing, roughly "Measured on 4,913 games by
  refitting the same recipe season by season, each season scored once before it was ever trained
  on. The weights now serving predictions were then fitted on all of those seasons, so these
  figures describe the recipe rather than this exact fit." Adjust the glossary entry to match and
  add a front-end test asserting the panel does not claim the shipped model never saw the holdout.

### The explanation panel still presents mutually collinear strength measures as exact independent factors

- Where: `Front-End/src/components/KeyFactorsPanel.js:77`,
  `Back-End/nba/features/spec.py:41-57`, `Back-End/nba/config.py:102` (`LOGIT_C = 0.05`)
- What and why: SF1 and SF2 together, unchanged and re-measured. `corr(D_elo, D_std_net)` 0.882,
  `corr(D_elo, D_pm)` 0.849, `corr(D_pm, D_std_net)` 0.749, `corr(D_elo, D_talent)` 0.634,
  `corr(D_talent, D_pm)` 0.674, `corr(D_talent, D_std_net)` 0.548. Under C=0.05 the shared signal
  is split across those features roughly in proportion to the penalty, not to any basketball
  fact. The decomposition is exact for this model and the project is right to say so, but
  "exact contribution" with no further words invites a causal reading, and `D_pm` sitting inside
  a bar labelled "Minutes-weighted player quality" while correlating 0.849 with Elo overstates how
  much of the pick is about players by 0.1103 log-odds.
- Fix: compute the correlation matrix at training time, write it into `metadata.json`, serve it at
  `/api/model`, and add one sentence under the bars quoting the Elo-against-net-rating figure.
  Separately, either drop `D_pm` on a measured paired delta or move it out of `player_talent` into
  a group labelled "On-court margin of the projected rotation (team-dependent, not adjusted for
  teammates or opponents)".

### Projected availability measures roster churn, and says so about the best team in the league

- Where: `Back-End/nba/features/rotation.py:75`, `Back-End/nba/features/state.py:118`,
  `Back-End/nba/features/state_store.py:375-382`, `Back-End/nba/explain/narrative.py` availability
  sentence
- What and why: SF6, unchanged, now with a number. `exp_min` is already the mean over the team's
  calendar with absences as zero, so multiplying by `part` applies the discount twice and
  `avail_share` is `sum(q^2 M) / sum(q M)`. Dropping slots below 0.5 projected minutes then pulls
  the ratio back toward 1 for a team with a short rotation. Across the 30 shipped states the
  feature correlates -0.72 with slot count. Minnesota and Sacramento, the only 10-slot teams, both
  read exactly 1.000; Oklahoma City at 23-1 and 1792 Elo reads 0.842 and is narrated as "missing
  more of its regular rotation" against Sacramento's "100.0% of its usual rotation minutes
  available". That is a plainly wrong statement about two specific teams, reaching a user, from a
  feature carrying 0.0721 log-odds.
- Fix: define `base_min` as minutes per game in games actually played, keep `part` as the
  participation rate, use `w = base_min * part` so availability is applied once, and compute
  `avail_share` against a fixed 240-minute denominator so a dropped player reads as missing
  minutes rather than vanishing. Label the panel column "minutes when available". This changes a
  model feature, so re-measure on validation with a paired delta before shipping.

### Season-to-date net rating is still unadjusted for schedule, and the sentence states it as fact

- Where: `Back-End/nba/features/team_form.py:31-33`, `Back-End/nba/explain/narrative.py:175`
- What and why: SF4, unchanged. A raw shifted expanding mean of per-100 net rating, correlated
  0.882 with Elo, carrying 0.1301 log-odds, reported to two decimals as a quality measure. The
  shipped snapshot sits about 24 games into a season, which is exactly where schedule imbalance
  dominates raw net rating.
- Fix: as in round 1. Subtract the shifted expanding mean of opponent pre-game Elo mapped to an
  expected margin (Elo difference over 25), or run an SRS over games to date, and show the raw
  figure beside the adjusted one so the correction is visible.

### The raw-Elo baseline the project is judged against is 2.77 points too home-leaning

- Where: `Back-End/nba/config.py:35`, `Back-End/nba/train/run_training.py:227-239`,
  `README.md:28-34`
- What and why: SF5, unchanged, now measured rather than estimated. From the `holdout_elo`
  reliability bins, the baseline's mean prediction is 0.5807 against a mean outcome of 0.5530.
  The model's own bias is -0.0009. So the comparison the README table, the training gate and the
  honesty panel all lean on is against a baseline that is systematically mis-calibrated in the
  home direction. The Elo sweep at `config.py:26-33` correctly found HFA inert for the MODEL,
  because the home term is absorbed by the intercept; that measurement does not transfer to the
  baseline, where there is no intercept to absorb it. To be fair to the project, the cost is
  smaller than I claimed in round 1: the quadratic approximation puts it at about 0.0016 log loss
  of the 0.0100 gap, so roughly a sixth, not a third.
- Fix: add a second baseline, "Elo with the home term fitted on the training window", report it
  in `metrics.json` and at `/api/model`, and make the harder of the two the gate at
  `run_training.py:235`. Keep raw Elo as well so the comparison to the public formula survives.

## Nice to fix

### The track record's two headline tables are empty in the shipped bundle

- Where: `Back-End/artifacts/20261118T162425Z_c08071d/track_record.json`
  (`segments[].by_tier.available: false`, `segments[].biggest_misses.available: false`,
  `segments[].games.included: false`), `Front-End/src/components/TrackRecordPanel.js:134,178`
- What and why: both segments were rebuilt from the aggregates in `metrics.json`, which carry no
  per-game probability, outcome, team or date, and the artifact says so honestly and names the
  command that would fix it. The effect is that the panel whose own docstring calls the tier table
  "the part people came for" renders only the per-season and per-bin blocks. The calibration block
  that does ship is good (Wilson bounds and a bias z per bin), so this is a missing input rather
  than missing code.
- Fix: persist the walk-forward per-game predictions during `run_training` (gameId, date, season,
  team codes, p_home, outcome) into `artifacts/<build_id>/`, which the loop already has in hand,
  and rebuild the artifact from those. That one change fills `by_confidence_tier`,
  `biggest_misses`, `games` and `trailing_windows`, and it is the prerequisite for the per-team
  and browsable views in round 1's N2 and N3.

### Pooled ECE is still shown alone, and it is better than every season behind it

- Where: `Front-End/src/components/ModelHonestyPanel.js:88-89`,
  `metrics.json` `holdout_per_season`
- What and why: NF2. Pooled 0.0120 against 0.0241, 0.0494, 0.0327, 0.0201. The worst-bin note is a
  real improvement, but the per-season rows are already in the artifact and already served at
  `/api/model`, and 2022 remains the interesting season: ECE 0.0494 on a home rate of 0.5805
  against roughly 0.544 in the other three, which is a home-advantage regime the fixed `ELO_HFA`
  cannot track and which ties this item to SF5.
- Fix: render the four `holdout_per_season` rows under the curve, and add a bootstrap interval on
  the pooled figure (resample games, 1,000 draws) so a reader can see that its sampling noise is
  comparable to its value.

### `D_n_rot` is still shipped and still does nothing

- Where: `Back-End/nba/features/spec.py:49-50`, `Back-End/nba/explain/narrative.py:164-165`
- What and why: NF1. Coefficient -0.0037, mean absolute contribution 0.0029 log-odds, about 0.07
  points of win probability. The project removed `is_playoff` on the stated principle that a
  near-zero coefficient puts an empty bar in the UI (`spec.py:61-66`), and this one fails the same
  test by a factor of a thousand against `D_elo`. The `rotation_shape` sentence still leads with
  the rotation-player count, which is the inert half, before mentioning concentration, which is
  the half carrying 0.0351.
- Fix: drop it on the project's own rule, or keep it and rewrite the sentence to lead with
  concentration and note that depth was measured and is near zero once concentration is present.

### `calibration_method` is a hardcoded string that is wrong for the shipped bundle

- Where: `Back-End/api/app.py:1353`, `Back-End/nba/train/run_training.py:256`,
  `metadata.json` `calibration_season`
- What and why: NF3. The response says `platt_prior_season`; the shipped calibrator was fitted on
  the partial 2025 season, roughly seven weeks of games, because the fallback threshold is 200.
  The resulting slope 1.0677 scales every bar in the Why panel, and the season it was fitted on is
  the part of the year where Elo has just been regressed and season-to-date net rating has the
  fewest games behind it.
- Fix: raise the threshold at `run_training.py:256` to roughly 800 so a partial final season falls
  back, and replace the hardcoded string with the actual calibration season and n from the
  metadata, so the response cannot say something the bundle contradicts.

### Two lines in the project's own methodology log are now stale

- Where: `docs/REBUILD_NOTES.md:260` and `:270`; `Back-End/nba/features/elo.py:9`
- What and why: `:260` says "31 tests pass" where the suite is now 532 passed and 5 skipped;
  `:270` lists the Elo hyperparameters as "defaults, never tuned" where `config.py:26-33` records
  a 20-configuration sweep. `elo.py:9` still cites `test_elo.py`, which does not exist, although
  the invariant it describes is now covered by `test_no_leakage.py:83`. `test_docs_truth.py` pins
  README and START_HERE against the artifact but does not cover REBUILD_NOTES, which is the file a
  reader goes to for what was actually measured.
- Fix: update the three lines, and extend the docs-truth test to assert that REBUILD_NOTES does
  not describe a swept constant as unswept and does not state a test count.

### The four factors and pace are still computed, stored and discarded

- Where: `Back-End/nba/features/team_form.py:23`, `Back-End/nba/features/assemble.py:73`,
  `TeamState.display` at serve time
- What and why: I1, unchanged. `std_eFG`, `std_TOVpct`, `std_ORBpct`, `std_FTr`, `std_ortg` and
  `std_drtg` are all in `data/interim/team_form.pkl`, point-in-time correct, and none reaches the
  user. The product explains a basketball game with one aggregate while holding offensive and
  defensive rating, pace and all four factors for both sides.
- Fix: join the remaining `std_*` columns through `_side_frame`, carry them on `TeamState.display`
  (no spec change, so no retraining), and add a comparison table to the Why tab labelled "context
  the model does not use".

## New things to add

### A measurement of how much each bar would move if its neighbour were removed

- Where: new, alongside `Back-End/nba/experiments/sweeps.py`; surfaced at `/api/model`
- What and why: the collinearity complaint has been in both of my reports and the honest answer is
  a number, not a sentence. Refit the model on validation with each feature dropped in turn and
  record where its contribution went. "Drop `D_std_net` and 0.09 of its 0.13 log-odds reappears
  inside the Elo bar" is checkable, it is exactly the kind of statement this project already makes
  about continuity and about `LEAGUE_GS36`, and it would let the Why panel say something true
  about overlap instead of something vague.
- Fix: nine leave-one-feature-out refits on the validation block, paired per-season deltas, written
  into `metadata.json` as a `contribution_reallocation` block, and one sentence in
  `KeyFactorsPanel.js` driven off it.

### A signed "pulls the rating up or down" column in the Players tab

- Where: `Back-End/api/app.py:1296`, `Front-End/src/components/PlayerImpactPanel.js:158-160`
- What and why: I3 from round 1, still open, and now cheap to add correctly because the fix to R1
  puts the right quantities in reach. `share * (rating - team_talent)` sums to exactly zero across
  a team, which is a clean checkable property, and it is the number that identifies Peyton Watson
  at 31.4 minutes and 10.41 against a 13.93 team as a drag rather than a contributor. The existing
  column, non-negative for all 410 slots in the league, cannot answer "who is being carried".
- Fix: add it beside the existing column, coloured by sign, and assert the zero-sum property in a
  test.

### A "rating is mostly the prior" flag on short-career slots

- Where: `Back-End/nba/features/player_index.py:86` and `cum_min`, already carried through to the
  serving state; surfaced in the players payload
- What and why: this is the honest disclosure that R3 needs. With K=400 minutes of shrinkage, a
  player with 300 career minutes is more than half prior, and the panel currently prints his 8.0
  beside Jokic's 24.53 as though the two numbers were the same kind of thing. Nine players
  projected for over 20 minutes a night are inside 1.0 of the shrinkage target today.
- Fix: return `career_minutes` and a `prior_weight` of `K / (cum_min + K)` per slot, and mark any
  slot above, say, 0.4 prior weight in the table. It costs nothing, it is a measurement rather than
  prose, and it explains the Spencer Jones and Sidy Cissoko cases to a reader before they lose
  confidence in the whole panel.

### Head-to-head context, clearly labelled as context

- Where: `data/interim/team_games.pkl` through the spine; new block on `/api/predict`
- What and why: N4's unfinished half. "These two have met 14 times since 2021, home team 9-5" is a
  two-line query against data already on disk, it is the first thing a fan reaches for after the
  probability, and labelling it "historical context the model does not use" is both true and
  consistent with how this project already handles the things it does not model.
- Fix: as in round 1. Add the block, label it, and do not let it near the feature vector.

## Notes for the next review

- The one test that would have caught this round's regression is still the one I asked for in
  round 1 and nobody wrote. `sum(minute_share * rating) == rotation.<side>.talent` to 1e-6 for all
  30 teams, with and without mark-outs. `test_roster_math.py` covers `aggregates` thoroughly, and
  nothing at all covers the seam between `aggregates` and the `players` list that `app.py` serves.
  `PlayerImpactPanel.test.js:79` tests the caption only in the direction where the residual is
  positive. That is the shape of gap to look for next time: a property pinned at the layer where it
  was broken, and unpinned at the layer that reads it.
- My reproducible measurements for round 3. Holdout feature correlations (n=4,913, regular season
  2021-2024, via `build_training_frame` plus `matrix_from_frame`): D_elo/D_std_net 0.882,
  D_elo/D_pm 0.849, D_pm/D_std_net 0.749, D_rest/D_b2b -0.700, D_talent/D_pm 0.674,
  D_elo/D_talent 0.634, D_n_rot/D_hhi -0.566, D_talent/D_std_net 0.548. Mean absolute standardised
  contribution in log-odds, including the Platt slope 1.0677: D_elo 0.3630, D_talent 0.2089,
  D_std_net 0.1301, D_pm 0.1103, D_b2b 0.1029, D_avail 0.0721, D_hhi 0.0351, D_rest 0.0163,
  D_n_rot 0.0029. Compared with round 1, D_b2b nearly doubled and D_rest fell by two thirds, which
  is the measurable effect of fixing the back-to-back definition, and the reason R2 got worse.
- Mark-out deltas to re-check. Nuggets home against Celtics, base p_home 0.6504, talent 13.93:
  Jokic -16.40 points and talent 11.42; Cameron Johnson -8.85; Murray -10.70; Watson -5.84;
  Hardaway -5.85; Spencer Jones -3.65 and talent 13.91; Valanciunas -3.72 and talent 13.44. Jazz
  home against Kings, base 0.4237, talent 11.82: Ace Bailey -5.27 and talent 11.53; Markkanen
  -6.07 and talent 11.02. All talent moves are now downward, which is the property to keep.
- The fixed `rest_schedule` penalty on an assumed schedule is -0.0452 log-odds and should become
  exactly 0.000 if R2 is fixed by centring rather than zeroing. That is a one-line check.
- `avail_share` against slot count across the 30 shipped states: Pearson -0.72, Spearman -0.66,
  range 0.8418 to 1.0000, with both 10-slot teams at exactly 1.000. If SF6 is fixed, that
  correlation should collapse toward zero and the Thunder should stop reading as the most depleted
  team in the league.
- Of 180 slots projected for 20 or more minutes, 7 cost their team under 0.05 talent when sat and
  18 cost under 0.20. If the aging and shrinkage work lands, those counts should fall; if they do
  not, the rating has not moved.
- Still genuinely open from `docs/REBUILD_NOTES.md`, ranked as I would do them: (1) the player
  rating's recency and aging weight, which is now the only thing standing between this project and
  a 7, (2) the per-game backtest record, which unlocks four features that are already built,
  (3) an opponent-adjusted form term, (4) playoff training.
- One thing I could not check and nobody can: the snapshot ends 2025-12-07 and today is
  2026-11-19, so every roster, Elo and net rating in the product is about 11.5 months old across a
  draft, a trade deadline and a free agency. The UI now says so on the headline in a caution
  colour, which is the right handling of a problem that cannot be fixed without a data source. I
  am not grading it down for that, and I would not grade it up for a refresh either; what I would
  grade is whether the refresh path keeps the vintage discipline that `state_store.py` now has.

## Independent verification

A second reader tried to break each of the four claims above, read-only, against the shipped
bundle `artifacts/20261118T162425Z_c08071d` through `api.app.app.test_client()`, and against
`git show 4be4a16` for anything described as new. Nothing outside this section was altered.

### Claim 1. The Players tab reports an arithmetic that contradicts the model under every mark-out

**Verdict: Confirmed. Corrected severity: should-fix (down from urgent).**

Every figure reproduces to the digit. With no override, Denver lists 12 of 12 slots, the rows sum
to 13.9260 and `rotation.home.talent` is 13.93. Marking out person 203999 (Jokic) gives talent
11.42 and a row sum of 12.0920, so the caption residual is -0.6720 and
`Front-End/src/components/PlayerImpactPanel.js:176-182` renders "the 12 players listed account
for 12.09 of the 11.42 rating, and -0.67 comes from players outside this list" with an empty
outside set. Cameron Johnson 1.998 to 2.343 and Jamal Murray 2.317 to 2.718 on unchanged
`exp_minutes`, confirmed field by field. The cause is exactly as cited: `Back-End/api/app.py:1288`
shares on `s.weight`, which is 0 for a sat slot, and `:1296` multiplies by `s.gs36` rather than
`effective_gs36`, both of which exist as properties at `Back-End/nba/features/state.py:68-91`,
so the three-line fix really is in the same object.

Severity is the only thing I would move. Three attempts to break the urgency:

- Nothing decision-bearing is wrong. `explanation.reconciles` is true, the group log-odds sum to
  the served logit, the rating chip reads `rotation.<side>.talent`
  (`Front-End/src/lib/predictionFields.js:224-228`) and the probability is the model's.
- The inflation is a single uniform factor 1 over (1 minus the sat player's share), identical for
  every surviving row (a 0.1473 share gives 17.27 percent), so no ordering, ratio or comparison
  inside the table changes. The reader's ranking of who matters is unaffected.
- `contribution` has exactly one consumer in the front end, `PlayerImpactPanel.js:57` and `:159`;
  it does not reach `lib/shareText.js`, the Why bars or the deep link, so the false arithmetic
  stays inside one panel.

Two small overstatements worth correcting in place: at the displayed two decimals, 9 of the 11
surviving Denver rows visibly move (Hunter Tyson and Curtis Jones both print 0.01 before and
after), and Denver leaves eleven teammates, not ten.

### Claim 2. R1, the full measurement

**Verdict: Confirmed, with three numbers corrected. Corrected severity: should-fix.**

The sweep reproduces. 356 single mark-outs across the 30 shipped states, which is 28 teams at 12
listed slots plus Minnesota and Sacramento at 10, so the count itself checks out. Measured:

- 238 raise the panel's row total. Of those, 221 do so while talent strictly falls; in the other
  17 talent is flat, because the sat slot is already at or below `REPLACEMENT_GS36`. The claim's
  "238 raise the panel's listed rating total while the model's talent falls" should read 221.
- 338 of 356 produce a caption residual below -0.005. So "false under any mark-out" at `:204-206`
  is false in 95 percent of mark-outs, not all of them; the 18 survivors are low-minute slots on
  truncated teams.
- 288 drop the sat player's row, exactly as claimed, and 356 minus 288 is 68, which is the two
  10-slot teams plus the four teams at exactly 12 slots, so the "24 of 30 teams truncate" figure
  is consistent with it.
- Worst residual: LA Clippers with Zubac out, rows 14.189 against 13.15, residual -1.039.
  Largest row-total jump: Denver with Spencer Jones out, 13.926 to 14.712. Both exact.
- The sat row, where it survives, carries `minute_share` 0.0 and `gs36` 24.53 with
  `contribution` 0.0, as described.

The word "regression" needs qualifying, which is the one thing I set out to break. The players
loop is unchanged in substance since round 1: `git show 4be4a16:Back-End/api/app.py` lines 234,
235 and 242 are the same `sum(s.weight ...)`, the same sort and the same share times `gs36`. What
changed is on the other two sides. `aggregates` was corrected, so talent now falls, and the chip
was moved from a self-computed row total (`git show 4be4a16` of the panel, line 27, a chip
labelled from a local `total` variable) to the model's talent, so the disagreement became visible
and a negative residual became printable. The round 1 copy was also false, in the other
direction: it said the rows "add up exactly to the team rating", which was wrong for the 24
truncated teams. So this is a genuine new user-visible falsehood produced by fixing two of the
three layers, not a code regression in the panel, and not a defect absent from the round 1
ledger. No test pins the identity: a grep for `minute_share` in `Back-End/tests` finds only three
sort keys, at `test_api_batch.py:251` and `test_api_hardening.py:501` and `:533`, so the reviewer
is right that the assertion he asked for in round 1 was never written.

### Claim 3. The factor the product cannot measure is the one whose fixed penalty grew

**Verdict: Confirmed on the arithmetic, Partly on the framing. Corrected severity: should-fix,
and the growth half on its own is nice-to-fix.**

Reproduced end to end. `metadata.json` gives `D_rest` coefficient 0.02373359184450742, mean
0.23096911750008328, scale 1.0773417872679982, and `D_b2b` -0.14577555435584746,
-0.13435719758803344, 0.5254345514961044; `model.json` `payload.calibration` gives the Platt
slope 1.0676521793805573. The sum of the two standardised contributions is -0.0423573, scaled to
-0.045224, and the served payload prints `logodds: -0.0452` on the `rest_schedule` group with
`assumed: true`, `favors: "away"` and a sentence saying the factor tells you nothing. Three
different matchups give the identical number, and `explanation.reconciles` is true, so it sits
inside the headline. `Front-End/src/hooks/usePrediction.js:85-94` sends only `homeTeam`,
`awayTeam` and `overrides`, so no UI prediction can escape it; supplying
`gameDate: 2025-12-09` by hand flips `schedule.source` to `measured`, as claimed.

The round 1 comparison also holds. `git show 4be4a16:Back-End/artifacts/CURRENT` is
`20260908T202607Z_c08071d`, whose coefficients and Platt slope 1.0835902569238083 give
-0.036093, and the round 1 state store hardcoded the same 2.0 and 0 placeholders at its lines 90
and 91. So the growth is real: 0.036093 to 0.045224. That is 25.3 percent, not 26, and 0.90 to
1.13 probability points at even money.

Where I would soften it. On the 4,913-game regular-season holdout rebuilt today (n matches
exactly), `D_b2b` mean absolute contribution is 0.1029 and ranks fifth, and
`corr(D_rest, D_b2b)` is -0.7004, both exactly as claimed. But the round 1 baseline of 0.054 is
not reproducible: the b2b column was rebuilt in calendar days between the rounds, and the old
coefficients on today's frame give 0.0728 for `D_b2b` and 0.0541 for `D_rest`, so the quoted
"0.054 to 0.1029" either mixes two feature vintages or is the old `D_rest` figure. The underlying
point survives either way. And the regression itself is 0.009 log-odds, about 0.2 probability
points, arriving as a side effect of a measured model improvement, which makes "the fixed penalty
grew" true but thin as a standalone regression. The finding that matters is the one SF3 already
carries: a factor the UI labels meaningless still moves the headline by about a point on 100
percent of predictions.

### Claim 4. The replacement floor meets the un-aged rating, so seven starters cost nothing

**Verdict: Partly. Corrected severity: nice-to-fix.**

The measurement is exact. `REPLACEMENT_GS36 = 7.5` at `Back-End/nba/config.py:118`,
`SHRINK_MINUTES = 400.0` and `LEAGUE_GS36 = 8.0` at `:46` and `:64`, the `min` cap at
`Back-End/nba/features/state.py:41-53`. Computing share times (`gs36` minus `min(7.5, gs36)`)
over all 410 shipped slots: 180 are projected at 20 minutes or more, 7 cost under 0.05 talent
points, 18 cost under 0.20, Jokic 2.5092 and Durant 1.9003. The seven and their costs are Sidy
Cissoko 0.0000 at 22.8 minutes on a 7.46 rating, Kobe Sanders 0.0133, Spencer Jones 0.0178, Sion
James 0.0233, Ben Saraf 0.0304, Kris Murray 0.0443, Micah Peavy 0.0500. Every figure in the
claim is right.

What breaks is the consequence it is built on, which is the half that reaches a user.

- Sitting one of these players does not leave the prediction unchanged. Portland at home against
  Utah reads 0.6506; marking out Cissoko gives 0.6165, a 3.4 point move, because
  `availability_share` falls 0.917 to 0.821 and `D_avail` carries it. Kris Murray moves it 2.5
  points. The talent channel is flat, the served probability is not, and the probability is what
  the reader is looking at. For scale, 0.05 talent points is 0.0084 log-odds, about 0.2
  probability points, so the talent channel was never going to be the visible part of a low-rated
  slot in any case.
- "Starters" is doing work the data does not support. Ranked by projected minutes within their
  own teams, the seven sit 5th, 7th, 6th, 3rd, 4th, 6th and 6th, so one of the seven is inside a
  top three.
- The quoted failure mode does not occur. Marking out each team's three highest-minute slots
  drops talent by 1.466 (Phoenix) to 4.869 (LA Clippers), median 2.481 across the 30 teams. There
  is no team where the top three sit and nothing changes.

So this is a real property of the rating, correctly measured, with a user-facing consequence that
does not survive contact with the served payload. It is the aging finding (U2) restated, which
the claim itself concedes, and at nice-to-fix it is fairly placed. The interim flag proposed
against `cum_min` is still worth doing, because "this rating is mostly the league prior" is true
and checkable.
