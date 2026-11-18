# Review round summary, 2026-11-19: NBA Game Predictor at commit e7412c2

Round 2 of the fixed 21-reviewer panel. Round 1 graded commit `4be4a16` on 2026-11-17 at a mean
of 5.57 and a median of 5.5. Between the rounds, four batches of fixes ran as 19 agents, all
merged and pushed.

---

## 1. Headline

**The engineering genuinely improved. The product did not. And the dominant new failure mode is
that nineteen agents built good instruments and did not point them at the thing a user sees.**

The improvement is real and it is measured, not asserted. Five reviewers re-ran their own round 1
probes rather than reading commit messages, and the behaviour changed under them: the backend
engineer could not produce an HTML error body from any route, status or method across 27 malformed
shapes; the QA engineer swept 870 ordered matchups and 400 random override combinations and found
zero bare `NaN`; the feature engineer re-ran an 8,494-comparison parity sweep and reproduced round
1 to the digit, now as a shipped test with a planted-divergence companion; the basketball analyst
checked the corrected possession formula against the real league and it lands (2023 mean pace
99.91, ortg 114.35, against roughly 98.5 and 115.3 actual); the security reviewer tampered with a
coefficient in a scratch copy of the bundle and watched the loader refuse by checksum. All seven
round 1 fix-now items are closed in mechanism.

Three things deserve to be called out as better than what was asked for. A probability interval was
built, measured at a leave-one-season-out coverage of 0.8571 against a 0.95 nominal, and
**refused**, with the refusal and its reasoning written into the artifact rather than a commit
message (`Back-End/artifacts/20261118T162425Z_c08071d/probability_intervals.json`, `verdict`). A
45-configuration hyperparameter sweep concluded that nothing should change, and that conclusion was
written into the constants it judged (`Back-End/nba/config.py:26-33`, `:41-45`). The repository is
now pickle-free and a clean clone boots and serves. Seven of twenty-one lenses named the interval
refusal as the best single piece of work in the batch. Shipping a measured negative result is the
hardest thing on this list and the project did it twice.

Against that, the honest state of the product today:

- **The one sentence the honesty panel exists to say is still false, and the project now knows it.**
  `Front-End/src/components/ModelHonestyPanel.js:74-75` tells the reader the figures were measured
  on games "from seasons the model never saw during training or tuning, scored once". Ninety lines
  later, `:163` renders a chip reading `trained 2000-2024` from the same payload. The holdout is
  `HOLDOUT_SEASONS = (2021, 2022, 2023, 2024)` (`Back-End/nba/config.py:100`) and
  `metadata.json` `train_window` is `{from_season: 2000, to_season: 2024}`, so every one of those
  4,913 games is in-sample for the served weights. `README.md:42-45` and `START_HERE.md:11-13` now
  state the correct thing in full. So the only surface still carrying the defect is the one the
  review flagged, and the only audience still being misled is the user, who does not read README.
  This is the **single urgent finding that survived independent verification this round**.

- **Nothing a user does is new.** There is still no schedule and no slate. The data snapshot still
  ends 2025-12-07, 347 days stale, and the only thing that changed is that the app now says so
  (`Front-End/src/components/ProbabilitySplitBar.js:160-171`, which is good interim behaviour and
  is not a fix). The front end still never sends a `gameDate`, so two of nine features are
  identically zero on every prediction any real user sees. The app is still two terminals on
  `127.0.0.1`, so the deep links and the copy-as-text summary that landed this round point at a
  URL nobody else can open.

- **Twenty things are built and not wired.** This is the defining pattern of the round and it is
  what separates a 6.71 from an 8. `gameDate` is honoured by the API and sent by nobody.
  `/api/teams` has been served, tested and unfetched for two rounds. The `vintage` provenance block
  is computed per team, serialised into the bundle, rehydrated, and dropped at the API boundary.
  `leakcheck.as_of_violations` (`Back-End/nba/train/leakcheck.py:38`) and `train.summarize`
  (`Back-End/nba/train/train.py:100-108`) are both called from nowhere for a second round.
  `verify_bundled_feature_spec` is used by the offline replay harness and not by the process that
  answers users. `Back-End/nba/api/routes/__init__.py` is zero bytes, tracked, and imported by
  nothing. `data_fingerprint` has a 64-line writer, a 90-line reader and 362 lines of test, and the
  key is absent from all four `metadata.json` files in the tree, including the one `CURRENT` names.
  `tiers.py` computes the tier table and the shipped artifact reports `by_tier.available: false`.
  `POST /api/predict/batch` is finished and has no client.

- **A whole class of defects now ships invisibly past 224 green front-end tests**, because
  `Front-End/src/lib/samplePrediction.js` has drifted from the server in at least six fields. The
  clearest symptom: `ProbabilitySplitBar.js:108-111` accepts a team record only when
  `typeof r === 'string'`, while `Back-End/nba/features/state_store.py:499` builds
  `{"w": wins, "l": losses}` and `Back-End/api/app.py:1100` passes the dict through untouched. Six
  independent reviewers found this. It was asked for in round 1, built, reviewed, merged, and
  renders for nobody. The fixture says `record: '15-6'`, so the suite is green.

**Is the rise reviewers rewarding effort?** Mostly no, and I checked. Thirteen of the twenty-one
movement notes cite a re-run measurement, and the performance engineer marked itself **down** half
a point on a number it measured. Two rises I would scrutinise. **11-accessibility** rose 1.5 to 7
while finding four new AA defects, and says in its own words that its findings are "implementation
reading, not a screenshot" and that nothing in the project has ever been checked with a screen
reader; that is a grade for source quality, not for the experience. **14-devops-release** rose 2.0
to 6.5 while stating that promotion is ungated, rollback is unbuilt, no build records a git commit,
and the shipped model fails its own log loss gate and promoted anyway; those are the core of that
lens. Both rises are defensible on what was closed, but both sit on top of untouched centres.

So: the engineering improved and the product is still thin. That sentence is the round.

---

## 2. Movement

Mean **6.71** (round 1: 5.57, movement **+1.14**). Median **6.5** (round 1: 5.5). n = 21, range 5
to 8. Grades are out of 10 on the scale in [README.md](../README.md).

Ordered by change, largest rise first.

| Key | Role | R1 | R2 | Change |
|---|---|---|---|---|
| 07-api-backend | Backend engineer | 5.5 | 7.5 | **+2.0** |
| 12-qa-testing | QA and reliability engineer | 5.5 | 7.5 | **+2.0** |
| 14-devops-release | DevOps, build and release engineer | 4.5 | 6.5 | **+2.0** |
| 19-responsible-use | Responsible use and gambling-harm auditor | 6.0 | 8.0 | **+2.0** |
| 02-feature-engineering | Feature pipeline engineer | 5.5 | 7.0 | +1.5 |
| 08-frontend-code | React engineer | 6.0 | 7.5 | +1.5 |
| 11-accessibility | Accessibility auditor, WCAG 2.2 AA | 5.5 | 7.0 | +1.5 |
| 15-security-privacy | Security and privacy reviewer | 6.5 | 8.0 | +1.5 |
| 16-casual-fan | Persona: new casual NBA fan | 5.0 | 6.5 | +1.5 |
| 18-group-chat-user | Persona: weekly user who shares picks | 4.0 | 5.5 | +1.5 |
| 21-monetization-readiness | Monetization and store readiness | 3.5 | 5.0 | +1.5 |
| 05-data-pipeline-integrity | Data integrity engineer | 5.5 | 6.5 | +1.0 |
| 09-ux-onboarding | UX and interaction designer | 5.5 | 6.5 | +1.0 |
| 10-visual-design | Visual and GUI designer | 5.5 | 6.5 | +1.0 |
| 01-model-validation | ML validation scientist | 6.0 | 6.5 | +0.5 |
| 03-sports-analytics | Basketball analytics expert | 6.5 | 7.0 | +0.5 |
| 04-statistics-uncertainty | Statistician | 6.0 | 6.5 | +0.5 |
| 06-architecture-code-org | Senior software architect | 6.5 | 7.0 | +0.5 |
| 17-stats-savvy-fan | Persona: analytics-literate fan | 6.0 | 6.5 | +0.5 |
| 20-product-strategy | Product manager and strategist | 4.5 | 5.0 | +0.5 |
| **13-performance** | **Performance engineer** | **7.5** | **7.0** | **-0.5** |
| **Overall (mean)** | | **5.57** | **6.71** | **+1.14** |
| **Median** | | **5.5** | **6.5** | **+1.0** |

### The one lens that went down

**13-performance, 7.5 to 7.0.** The only published speed number in the project regressed by 2.1x
and nothing caught it. `/api/predict` measured p50 2.01 ms (p95 2.59, n=300 after warmup, body
13.4 KB) against 0.95 ms and 9.4 KB at `4be4a16`, while `docs/REBUILD_NOTES.md:259` still
advertises "p50 0.9 ms" and a comment added during these batches at `Back-End/api/app.py:175`
reasons about "the measured 1.9ms per prediction". One repository, two figures for the same
quantity, and the published one is false. The cause is the exact gap this reviewer asked to close
in round 1: 537 tests and not one timing assertion. Response shaping is now 40 percent of the
route, `_coerce_json` (`app.py:380`) alone 31 percent of it, entered 483 times per request and
building an f-string path at every node for a field-name list that is empty on every healthy
request, at a measured 221 microseconds per request.

The reviewer is explicit that the footprint win in the same window was larger than the regression
(sklearn and scipy absent from the serving process, RSS at rest 168.6 to 88.9 MB, cold startup 5.1
to 1.83 s, `load_current` 166.8 to 10 ms), and it refused to credit that as a performance decision,
because it was a security rewrite whose speed benefit was a side effect while the axis anyone
watches moved the wrong way undetected. I agree with the mark-down. It is the most useful half
point on this table.

### Three rises worth reading twice

- **19-responsible-use, 6.0 to 8.0**, is the best-evidenced large rise. Four of five round 1 urgent
  items are fixed at the mechanism and pinned by tests, and the reviewer's own urgent finding was
  then **refuted** by its skeptic in the project's favour (see section 6).
- **07-api-backend, 5.5 to 7.5** and **12-qa-testing, 5.5 to 7.5** both rose on re-executed
  adversarial probes rather than on reading. These are the two rises I would defend hardest.
- **21-monetization-readiness, 3.5 to 5.0** rose because the one blocker no engineering could clear
  was cleared: the thirty team logos and the league wordmark are gone (`Front-End/public/assets/`
  now holds exactly `app-mark.svg`). It stayed in the "significant problems" band because the two
  things that decide whether money can change hands, a fresh data source and any form of auth,
  metering or request logging, did not move at all.

---

## 3. Round 1 findings, re-checked

Every round 1 finding was re-checked by the reviewer who filed it, against the code rather than
against the commit log.

| Status | Count | Share |
|---|---|---|
| Fixed | 226 | 41.5% |
| Partly | 149 | 27.4% |
| Open | 157 | 28.9% |
| Regressed | 12 | 2.2% |
| **Total** | **544** | |

41.5 percent closed outright in two days is a real result, and the Partly column is mostly honest
partials rather than cosmetic ones: a mechanism landed and a consumer did not.

### What the 157 Open findings have in common

Four patterns, and the first is by far the largest and the most actionable.

**1. Built and not wired: the mechanism exists, the consumer does not.** This is the signature of
nineteen agents working in parallel worktrees with narrow briefs. Twenty verified instances:

| What was built | Where | What never consumes it |
|---|---|---|
| `gameDate` rest derivation | `state_store.py:129-177`, `app.py:1163-1165` | `usePrediction.js:86-92` sends only `homeTeam`, `awayTeam`, `overrides` |
| `/api/teams` with record, Elo and rank | `app.py:1046-1067` | nothing in `Front-End/src`; `useModelInfo.js:8` names it only as a route never to probe |
| `vintage` provenance block | `state_store.py:514-531`, rehydrated at `:780` | a grep for `vintage` in `Back-End/api/app.py` returns nothing |
| `as_of_violations` leak check | `leakcheck.py:38` | called from nowhere, second round running |
| `summarize` per-season dispersion | `train.py:100-108` | called from nowhere, second round running |
| `verify_bundled_feature_spec` | `state_store.py:678` | used by `replay/harness.py:208`, not by `api/bundle.py` |
| `reset_bundle_cache` | `app.py:230` | no route calls it; a running server never sees a `CURRENT` flip |
| `explanation.groups[].evidence` | `app.py:1069-1076` | no reader in `Front-End/src` |
| `prob_delta_note` | `app.py:1392` | appears in `Front-End/src` only inside the test fixture |
| `base_value_logodds`, `total_logodds`, `reconciliation_residual` | `app.py:1374` | fixture only, while `KeyFactorsPanel.js:77` invites the reader to check the sum |
| `minute_share` | `app.py:1293` | not rendered, which is why the Players table cannot be reconciled |
| `holdout_per_season`, the per-season ECE spread | `metrics.json` | nothing reads it; pooled 0.0120 against a season mean of 0.0316 |
| `tiers.py` tier table with Wilson intervals | `evaluate/tiers.py:54-135` | the shipped artifact reports `by_tier.available: false` |
| `POST /api/predict/batch`, 32 matchups, per-item errors | `app.py:1608` | no front-end consumer |
| `nba/api/routes/` package | zero bytes, tracked | imported by nothing |
| `data_fingerprint` writer, reader and 362 test lines | `run_training.py:83-146`, `bundle.py:213` | key absent from all four `metadata.json` files, `CURRENT` included |
| `data_warnings`, `format_warnings` | `bundle.py:355-381` | printed to stdout at load, exposed by no endpoint |
| `reportWebVitals()` | `Front-End/src/index.js:17` | called with no argument, so the body never runs |
| The continuity ablation harness | `experiments/paired.py`, `spec.py:169-170` | the claim is hardcoded at `run_training.py:334` and shown to users at `app.py:1303-1305` |
| The 45-configuration sweep report | `sweeps.write_report` | `Back-End/reports/` is gitignored (`.gitignore:30`); `git ls-files` returns zero files |

**2. The second half of a measurement is missing.** The project can now measure beautifully and
publishes almost none of it with uncertainty attached. `Back-End/nba/train/evaluate.py` is
byte-identical to round 1 and `metrics.json` still has exactly six keys, so not one headline metric
carries a standard error, while `ModelHonestyPanel.js:91-98` prints four decimals against per-game
standard errors near 0.005. The imputation rate is 1.4455 percent for four features and 4.0894
percent for a fifth, measured by a reviewer and by nothing in the repository. The observed training
range is never persisted, so `feature_spec.json` publishes a four-sigma band that is wider than the
data on three features and narrower on six.

**3. A missing external input, honestly disclosed.** The schedule, the odds, arena geography and a
live data feed. These are correctly Open and no amount of engineering closes them. The project's
response has been to label the gap rather than hide it, which is the right interim move.

**4. An owner decision, not a code change.** The acceptance gate, the data licence, public or
private, product or portfolio, whether the per-game holdout record is worth a fifth opening. Nine
of these are collected in section 7.

---

## 4. Regressions

**First, honesty about the method.** Only the urgent claims went to independent skeptics this
round, as in round 1. The regressions below were each filed with file:line by the reviewer who
found it, and I re-verified the ones marked (chair-verified) myself against the tree at `e7412c2`.
The rest rest on one reviewer's evidence, and I say so rather than implying a verification that did
not happen. None was refuted.

**Twelve round 1 findings were re-checked as Regressed**, and that is the tally number. Two of
those twelve are a reviewer refuting its own round 1 praise, which is unusually good conduct and
should not be read as the code getting worse: 03-sports-analytics withdrew its praise of the
possession formula, which was defective and is now correct, and withdrew its own rest curve, having
re-measured on the 19,014 games where neither team is on a back-to-back and found the home win rate
by rest differential flat and non-monotone, so round 1 had measured the back-to-back effect and
called it rest.

**Thirty-three distinct new regressions** survived verification, grouped by what introduced them.

### A. Introduced by the batch 1 honesty fixes themselves

The pattern here is the sharpest finding in the round: the fix correctly taught the assumed branch
to withhold a number it did not have, then opened a second branch that asserts a measurement it
also does not have.

1. **The API reports a clipped model input in a field named `rest_days`, and the narrative prints
   it as fact.** (chair-verified) `state_store.py:170-177` returns both the raw calendar gap and
   the clipped model input, and `:777` stores the raw gap in `TeamState.display`.
   `Back-End/api/app.py:1104` throws the raw value away and populates the response field named
   `rest_days` from `st.rest_c`, clipped to `[0.0, 6.0]` by `config.REST_CLIP_LO` and
   `REST_CLIP_HI` (`config.py:81-82`). Because `schedule_assumed` is false whenever a date is
   supplied, `narrative.py:148` prints it as a factual statement about two named teams. A 347-day
   gap reports as "Days of rest: 6" with `schedule.source: "measured"`. Found independently by 02,
   03, 07, 12, 18 and 19.
2. **A past `gameDate` is silently clamped and manufactures a both-sides back-to-back.**
   `app.py:687-697` returns `floor_ts` when the date precedes the state. The clamp lands on the
   same calendar day as `last_game_date`, so the gap is zero: `gameDate 2025-11-01` returns 200
   with `matchup.game_date 2025-12-07 14:30:00`, `rest_days 0.0` and `is_back_to_back true` on both
   sides, and no `warnings` key anywhere in the body. 07, 12, 18.
3. **`derive_rest` can produce a `rest_c` of 0, a value no training row contains.** The training
   column takes exactly six values, 1.0 through 6.0, across 92,696 team-games, because no team in
   this dataset plays twice on one calendar day. 02.

### B. Introduced by ordering between batches

4. **The promoted bundle ships the degraded backtest.** (chair-verified) Both segments of
   `Back-End/artifacts/20261118T162425Z_c08071d/track_record.json` report
   `source: "reliability_tables"` with `by_tier.available false`, `biggest_misses.available false`,
   `games.included false` against `n 4913`, `spiegelhalter_z null` and `trailing_windows []`.
   `metrics.json` is dated 11:24 and the backtest artifacts 12:12, so the build was trained in
   batch 2 before `nba.evaluate` existed and the artifacts were reconstructed from aggregates
   afterwards. Found by 01, 04, 05, 09, 17, 19 and 20, which is seven lenses on one artifact.
5. **Three documents advertise what the shipped bundle cannot serve.** (chair-verified)
   `README.md:12` promises "a backtest record by strength label", `README.md:96` documents
   `/api/track-record` as serving "accuracy by strength label, and the biggest misses", and
   `START_HERE.md:83` promises the record "including its biggest misses".
   `Back-End/tests/test_docs_truth.py` checks only the numeric table, so CI is green on a build
   that cannot support three documented claims.
6. **`data_fingerprint` covers no shipped artifact and is silent about it.** (chair-verified) The
   key is absent from all four `metadata.json` files in `Back-End/artifacts/`. `bundle.py:220-224`
   returns an empty list for a payload-free bundle by deliberate back-compatibility, so a bundle
   with no provenance and a bundle whose provenance verifies produce byte-identical silence. 05, 14.
7. **`python -m nba.evaluate` can silently downgrade a richer artifact.**
   `Back-End/nba/evaluate/__main__.py:53-58` writes unconditionally, so running the documented
   rebuild on a build that already carries a per-game record replaces it with the aggregate
   reconstruction. Its docstring's reassurance that "It writes exactly two new files" is what makes
   this easy to run by mistake. 01.

### C. Documentation drifted behind the code

8. **`docs/REBUILD_NOTES.md` now contradicts the bundle it claims to quote and sends a reader to
   redo finished work.** (chair-verified) `:203` reads "Source: build `20260908T202607Z_c08071d`,
   the bundle named by `Back-End/artifacts/CURRENT`" while `CURRENT` contains
   `20261118T162425Z_c08071d`. `:210` carries the pre-refit row (0.6176, 0.2145, 0.7081, 0.0148)
   against the promoted 0.6173, 0.2144, 0.7086, 0.0120. `:220-224` says the miss is 0.0026 where
   `README.md:49` correctly says 0.0023. `:260` says "31 tests pass" against 537 collected. Worst,
   `:268-272` lists as "Still open" the three pieces of work batch 4 completed, and `:274-275` says
   "No 80% probability interval yet ... it must be built and validated before the UI draws one",
   which is exactly what `intervals.py` built, measured at 0.8571 coverage and refused. A reader
   following this file would reopen the holdout to redo a sweep that said change nothing. 01, 03,
   04, 18, 19.
9. **`docs/ARCHITECTURE_PLAN.md:7-10` and `docs/COMPREHENSIVE_MODEL_APPROACH.md:21-23`** carry the
   same superseded build and figures. `test_docs_truth.py:25` reads `README.md` and `START_HERE.md`
   only, both correct, so the guard worked exactly as designed and the drift moved to the three
   files it does not cover. 04.
10. **`LICENSE`, `SECURITY.md` and `docs/DATA-PROVENANCE.md` all still assert that thirty NBA team
    logos and the league wordmark ship.** (chair-verified) Listing `Front-End/public/assets/`
    returns one file, `app-mark.svg`. Commit `0754e3d` removed the artwork on 2026-11-18 at the
    owner's instruction, precisely because there was no licence or attribution for it, twelve
    minutes after `983c432` added `LICENSE`. `LICENSE:42-45` names them as third party trademarks
    and `:47-49` tells a redistributor to "expect to replace those assets".
    `docs/DATA-PROVENANCE.md:208` introduces its list with "verified by listing the files" and then
    names `Front-End/public/assets/team_logos/` and `logo-nba.svg`. `SECURITY.md:216-218` repeats it
    inside the pre-release gate list. This is the only error in the round that argues against the
    project's own interest: it makes the batch 3 logo removal invisible to the exact reader it was
    done for, and it leaves the trademark question that genuinely does remain, thirty team names at
    `Back-End/nba/api/teams.py` and thirty brand colours now rendered as fills, stated nowhere as
    the current position. 15, 21.
11. **`SECURITY.md`'s dependency risk section describes a tree that no longer exists.** Three of
    its four claims are now false: the requirements are six exact pins, the cited open floor
    `flask-cors>=4.0.2` is pinned at 6.0.5, and `scripts/install_dependencies.bat:5-10` is a
    comment stating there is deliberately no unconstrained fallback. `SECURITY.md:218` carries it
    forward as a pre-release gate, so a reader using that section as the checklist redoes finished
    work. 15, 21.
12. **`scripts/start_backend.bat:29` tells an operator whose app will not start that "The artifact
    .pkl files are gitignored, so a fresh clone has none", and to copy a directory across or
    retrain.** Every clause is false and `README.md:133` in the same repository says the opposite.
    This is the one place in the project where wording is read under pressure. 14.
13. **`Back-End/README.md:57-61` still says the requirements file "is still the pre-rebuild list"
    and that replacing it "is an open item".** Both false; the work landed in `27584fc`. 07, 14.
14. **The code map describes under half the code.** `docs/PROJECT_STRUCTURE.md:25-72` and
    `START_HERE.md:129-152` mention none of `nba/evaluate/` (1,942 lines), `nba/replay/` (2,149) or
    `nba/experiments/` (1,629), together 5,720 of the package's 10,886, and list 6 of 23 test
    modules. `README.md:84` sends the reader to that file for the file-by-file version. The three
    most valuable additions of the four batches are invisible in every structural document. 06.

### D. The front end built against its own fixture

15. **The fixture no longer matches the server, and the team record is dead on screen.**
    (chair-verified) `Front-End/src/lib/samplePrediction.js` is wrong in at least six ways against a
    live payload: `record: '15-6'` where the server sends `{"w": 15, "l": 9}`; `rest_days: 2.0` and
    `is_back_to_back: false` where the server sends null, null and `rest_assumed: true`; pre-refit
    holdout figures; `feature_count: 14` against 9; `train_window: 2015-2023` against 2000-2024;
    and `confidence_tier: 'coin_flip'`, a string the backend can no longer emit. Its own header
    says keeping the field names identical to the server's "is the whole point". The consequence is
    that the suite renders the app in its fallback configuration on every test while production
    takes the untested primary branches. Found by 08, 09, 16, 18, 20 and 21.
16. **The verdict chip names a favourite on a toss-up.** (chair-verified) `Back-End/api/app.py:541`
    deliberately composes `text = label if tier == "toss_up" else label + ": " + team`, and nothing
    in `Front-End/src` reads `text`; `ProbabilitySplitBar.js:210-213` reassembles the word and the
    team name unconditionally. 80 of 870 ordered matchups print a named pick and then say beneath
    it that the model is barely separating the two teams, and the string travels into the
    clipboard. 08, 16, 19.
17. **The strength bands cut the unrounded probability while the reader sees whole percentages.**
    0.5995 and 0.6004 both print "60%" and read "Slight lean" and "Clear". 19.
18. **A team is one colour in the picker and another in every chart for 9 of 30 teams.**
    `TeamPicker.js:23` uses the raw `primary_color`; every chart goes through `matchupColors`, which
    rejects a near-ink fill (`teamColors.js:219-224`) and substitutes the secondary. Worst case,
    Utah at home to Milwaukee: Milwaukee's picker green is Utah's chart fill. Now that the logos are
    gone, colour plus the three-letter code is the entire identity system, and it contradicts
    itself. 08, 10.
19. **The Out checkbox column is clipped off both rotation tables between roughly 824 and 1091 CSS
    px.** Measured in a browser at 1024: each wrapper is `clientWidth 440` against
    `scrollWidth 474`, so 34 of the checkbox's 38 px are clipped and the header renders as one
    glyph. The skeptic established the cause and that it is genuinely new: substituting the round 1
    chip label "played 3/5" into the live DOM drops `scrollWidth` from 474 to 440, so the current
    label at `PlayerImpactPanel.js:148`, "played 60% of recent games", is what causes it. 09, 10.
20. **The Players tab arithmetic contradicts the model on every mark-out.** (chair-verified)
    `app.py:1288` shares on `s.weight`, which is zero for a sat slot, and `:1296` uses `s.gs36`
    rather than `effective_gs36`, so it kept the exact arithmetic that batch 1 removed from
    `state.py:105-122`. Denver has exactly 12 slots so nothing is truncated: sit Jokic and the
    model's talent falls 13.93 to 11.42 while the rows sum to 12.09, the caption reads that the 12
    listed players account for 12.09 of the 11.42 rating with -0.67 "from players outside this
    list" when that list is empty, and all eleven remaining players' displayed figures rise 17.3
    percent on unchanged minutes. The fix is already written three files away. 17.
21. **A caught error follows the reader to a healthy tab under the wrong label.** The per-panel
    `ErrorBoundary` at `App.js:310` has no `key`, so it is the same element across tab changes and
    keeps `state.error`, while its label interpolates the current tab. 08.
22. **Keyboard focus is dropped on every use of the only interactive control.** A marked-out player
    falls outside the server's top 12, so the checkbox the user just activated is unmounted and
    nothing moves focus. 08, 11.
23. **Accessibility defects that arrived with the dark theme.** Eight of nine Button elements have
    no focus indicator, because `App.css:50-55` lists Checkbox, Chip and Tab only while
    `ButtonBase` sets `outline: 0`; twelve team plates sit under 3:1 on the dark card (worst, MIL
    and UTA at 1.56:1); the off-scale caret at `KeyFactorsPanel.js:239` is the one mark in that SVG
    drawn in an unvalidated brand colour; `aria-expanded` on two buttons contradicts their own
    flipping labels; and the GS/36 column header's accessible name is replaced by its glossary
    button's `aria-label`, so every cell in the column is announced with a sentence in front of it.
    11.
24. **The verdict card became a wall of hedges, and the baseline figure is stated three times in
    it.** About 95 words above the picker and about 130 beneath the percentages in five blocks, with
    the no-injury-news claim made four times across the product. Every sentence is true; stacked,
    they read as a product apologising for itself, and the effect is that a reader starts skimming,
    including the staleness line. 10, 16, 20.
25. **The pasted summary and the shared link are each less careful than the page.** The share text
    drops the bolded no-news line while keeping the accuracy figure, the link preview says
    "Calibrated NBA win probabilities" with no caveat, and a shared what-if link tells the recipient
    that **they** marked the players out. 16, 19.

### E. What grew while nobody was watching

26. **Latency, and a published figure that is now false.** See section 2. 13.
27. **The inner test loop went from 8 seconds to between 231 and 382 seconds**, with
    `test_train_serve_parity.py:186` accounting for 76 to 81 percent of it and a docstring at `:189`
    claiming it runs in "seconds". 97.5 percent of the sweep's time is inside
    `state_store.py:355 _latest_roster`, which calls `set_index` twice per player and sorts every
    player's rows to read the last one. The test is gated on interim pickles so CI skips it: the
    cost falls entirely on the one machine with the data, which is the machine where the work
    happens. 06, 12, 13.
28. **CI's minimum-executed floor is no longer a floor.** `NBA_MIN_EXECUTED: "415"`
    (`.github/workflows/ci.yml:72`) was set when 444 tests were collected and its own comment calls
    it a ratchet whose gap is "eleven below measured" and "smaller than every module in the suite
    that is gated on the bundle". 537 are collected today (chair-verified) and a runner-shaped
    export executes 512, so the real slack is about 97 tests: `test_api_batch.py` (50) and
    `test_bundle_format.py` (47) could both vanish entirely and the job would still pass. This is
    the one mechanism that exists to stop the evidence quietly shrinking. 06, 12, 14.
29. **`Back-End/api/app.py` went from 323 to 1,976 lines with no decomposition** (chair-verified),
    and `Back-End/nba/api/routes/__init__.py` is zero bytes, tracked and imported by nothing. Two
    upward dependencies appeared: `run_training.py:18` imports the serving loader, and `:64-75`
    reaches outside the package through `sys.path` to import a loose script. `sys.path` patches went
    from 3 to 7. And `app.py:301-306` decides the strictness of production startup by testing
    whether pytest is in `sys.modules`, so the branch production takes is the one the suite never
    exercises. 06.
30. **The front-end bundle grew 13.8 percent gzipped with no ceiling anywhere**, to 162,753 bytes,
    and the source map grew to 2,558,724 bytes and is still written beside it. `axios` is still
    declared and imported by nothing. 08, 13.
31. **The round 1 memory anti-pattern was copied verbatim into new code.**
    `experiments/inputs.py:187` reproduces the `dict(list(pg.groupby(...)))` line from
    `rotation.py:133`, which duplicates a 282 MB frame, and the comment above it explains why the
    loop was duplicated without noticing the line it copied. 13.

### Latent regressions, not live today

32. **The season-rollover fix serves last season's player layer where training codes zero.**
    `state_store.py:427-451` now builds a team's whole state from its latest season of play, while
    `rotation.py:135` was not changed, so at a season boundary the two paths disagree. Measured on
    real data, truncating to before the first 2025 tipoff gives all 30 teams a finite served talent
    where the row training actually wrote carries NaN, and across the 435 opening-night pairings the
    served absolute `D_talent` averages 2.074 and reaches 6.276, which is 0.33 log-odds on average
    and 0.99 at worst on a feature class training coded as exactly 0.0. The extrapolation guard
    cannot catch it because these values sit near the distribution mean.
    `tests/test_state_vintage.py:329`, the test named THE PROPERTY, covers only the within-season
    case, and the rollover test at `:435` asserts the opposite behaviour, so the file's headline
    property is contradicted by its own test. Reachable the first time a refresh crosses a season
    boundary, which is the project's stated next step. 02.
33. **Fourteen pickles entered git history between the rounds and remain reachable.** `881b498`
    committed them and `84cb35c` removed them with `git rm`, which clears the tree and the index and
    not the object store, so `git show 881b498:...model.pkl` still returns a live
    `sklearn.pipeline` opcode stream from any clone. `SECURITY.md:110-113` says they "were removed",
    which a reader will take as gone, and `bundle.py:364-374` still holds the code that loads one.
    A `.gitignore` rule governs adding untracked files only, so nothing stops another. 15.

---

## 5. Fix now

**The verification result is the headline of this section and I want it stated plainly: of 21
urgent claims filed by 13 reviewers, exactly one survived independent skepticism at urgent
severity.** Eighteen were narrowed to should-fix and two to nice-to-fix. Compare round 1, where 71
urgent claims produced 13 survivors and 7 merged items. The skeptics did their job unusually well
this round: in several cases they reproduced the reviewer's arithmetic to the digit and then broke
the severity claim wrapped around it, which is exactly the right outcome.

So **F1 below is the only skeptic-confirmed urgent item.** F2 through F7 are items I am promoting
to fix-now as chair, on grounds I state for each: either many independent lenses hit the same
defect, or the defect is cheap and the harm is a false statement reaching a user. I am not hiding
the promotion behind a severity label somebody else assigned.

### F1. The honesty panel still makes the one claim it exists to make, and it is still false

**Skeptic verdict: Confirmed, urgent.** `Front-End/src/components/ModelHonestyPanel.js:74-75`
against `:163`; `Back-End/nba/config.py:100`;
`Back-End/artifacts/20261118T162425Z_c08071d/metadata.json` `train_window`.

The panel says the figures are "Measured on 4,913 games from seasons the model never saw during
training or tuning, scored once", and ninety lines later renders `trained 2000-2024` from the same
payload (`meta.holdout` read at `:84`, `meta.train_window` at `:85`). The holdout is 2021 to 2024,
so all 4,913 games are in-sample for the served weights. Both halves cannot be true.

Three refutation attempts failed. The chip is not from a different source. The API limitations list
at `app.py:1301-1315` never mentions the refit, so nothing repairs the panel in context. And a grep
for "scored once" across `Front-End/src` returns only that one line, so no test pins it.

What makes this the fix-now item is that the project now knows the right sentence and has written
it down twice. `README.md:42-45` reads "Holdout games are therefore in-sample for the final
weights: the holdout numbers estimate the recipe, measured walk-forward, not that particular fit",
and `START_HERE.md:11-13` agrees. The only surface still carrying the defect is the one the review
flagged, and the only audience still being misled is the user. Nothing is computationally wrong:
the numbers in `metrics.json` are honestly produced. The sentence wrapped around them is the
product claim, and it is not supported.

One sub-clause the skeptic trimmed, correctly: "scored once" read as "these numbers came from one
scoring pass" is defensible, so the four bundles carrying a holdout block do not make it wrong "on
any reading". The first clause alone is enough.

**Fix:** rewrite the panel sentence to match `README.md:42-45`, and pin it with a test.

### F2. A clipped number is printed as a measured day count, and a past date is answered as a different game

Promoted: **six independent lenses** (02, 03, 07, 12, 18, 19) found regression 1, three found
regression 2, and this is the exact defect class the first batch existed to remove. Chair-verified.

`app.py:1104` populates the response field `rest_days` from `st.rest_c`, the value clipped to
`[0.0, 6.0]`, while the raw gap sits unused in `TeamState.display` at `state_store.py:777`. With
`schedule_assumed` false, `narrative.py:148` prints it as a factual statement about two named teams
and `schedule.source` reads "measured". A 347-day gap reports as six days of rest. Separately,
`app.py:687-697` clamps a date earlier than the state, which lands on the same calendar day as
`last_game_date` and so returns `rest_days 0.0` with `is_back_to_back true` on both sides and the
sentence "Both teams are on the second night of a back-to-back", with no `warnings` key in the body.

Round 1's F1 was a hardcoded placeholder printed as fact. This is a clipped feature value printed as
fact under a label asserting it was measured. The fix taught one branch to be honest and opened
another that is not.

**Fix:** emit the raw gap under `rest_days`, soften `schedule.source` to
`derived_from_last_played_game`, and either refuse a date whose raw gap exceeds `REST_CLIP_HI` or
force `schedule_known` false with a `warnings` array. See Q5. This has to land **before** a date
picker ships, which is the next thing anyone will build.

### F3. The front-end fixture has drifted from the API, and a feature built for round 1 renders for nobody

Promoted: **six independent lenses** (08, 09, 16, 18, 20, 21), and it is the mechanism by which
other defects ship invisibly. Chair-verified.

`ProbabilitySplitBar.js:108-111` returns a record only when `typeof r === 'string'`;
`state_store.py:499` builds `{"w": wins, "l": losses}` and `app.py:1100` passes the dict through.
Confirmed on a live payload for every one of 870 ordered pairs. The fixture
(`samplePrediction.js:24`) says `'15-6'`, so 224 front-end tests pass and none asserts the line
appears.

The skeptics are right that nothing false reaches the screen and that this is not a regression
against round 1 code, which had no record block at all. I am promoting it anyway, because the
defect is not the missing line: it is that a user-visible feature was asked for, built, reviewed,
merged and marked done while rendering for nobody, and the suite's size is now actively misleading
about what it protects. The same fixture drift is why the Out column clipping, the toss-up chip and
the schedule-assumed branch all got past the suite.

**Fix:** capture one real `POST /api/predict` body into `tests/fixtures/`, regenerate
`samplePrediction.js` from it, add a backend test asserting the live response still matches that
shape, and add a front-end test per field the UI reads. This is the highest-leverage small change
in the report and it closes a class rather than an instance.

### F4. The promoted bundle cannot serve what three front-door documents promise

Promoted: **seven independent lenses** (01, 04, 05, 09, 17, 19, 20). Chair-verified.

`track_record.json` reports `by_tier.available false`, `biggest_misses.available false`,
`games.included false` against `n 4913`, and `spiegelhalter_z null`, for both segments, with an
honest reason string. `README.md:12`, `README.md:96` and `START_HERE.md:83` all promise the tier
record and the biggest misses. `TrackRecordPanel.js:44` says in its own docstring that the tier
table is "the part people came for" and `:134` gates it on a non-empty array, so the section renders
as nothing with no trace of the reason. `test_track_record.py:454` accepts
`source in ("per_game", "reliability_tables")` and asserts nothing about `by_tier`, so CI is green.

"When it says Strong, how often is it right" is the single question that converts a sceptic, and
that label is on every prediction. Two skeptics correctly narrowed this: the `/api/track-record`
flattened summary **does** carry the reason strings, and the artifact's degraded shape is the
documented output of a deliberate reconstruction path. Neither makes the documents true.

**Fix:** today, render the artifact's own `reason` where the tables would be, which is a one-line
change in `Front-End/src/lib/trackRecord.js:210` plus a render site, and soften `README.md:12`,
`README.md:96` and `START_HERE.md:83`. Then decide Q3.

### F5. The only interactive control in the product is clipped off screen at ordinary laptop widths

Promoted: measured in a running browser by two lenses (09, 10) and confirmed with its cause by a
skeptic, which is a higher standard of evidence than most items here.

At a 1024 px window both `overflowX` wrappers at `PlayerImpactPanel.js:110` measure
`clientWidth 440` against `scrollWidth 474`. The Out header renders as a single clipped glyph and 34
of the checkbox's 38 px are off screen, while the copy at `:208` tells the reader to use it. The
clipped band runs from roughly 824 to 1091 px, which is a non-maximised laptop window or a browser
beside an editor. The skeptic established that it is new: substituting the round 1 chip label
"played 3/5" into the live DOM drops `scrollWidth` to 440, so the longer label at `:148` is the
cause.

The skeptic also correctly refuted "unreachable": the wrapper is scrollable, carries `tabIndex=0`
and an `aria-label`, the scrollbar reserves 16 px and is drawn, and scrolling brings the checkbox
fully into view. So it is findable, not lost. It is still the case that at a very ordinary window
width the product's one lever is a sliver behind a scrollbar.

**Fix:** stack the two sides below the `md` breakpoint and drop to a card per player below `sm`,
per 09's recommendation. Then add the rendered-layout check in Q9, which would have caught three of
this round's five visual regressions in one run.

### F6. The repository's legal record describes an encumbrance the project no longer has

Promoted: it is the one error in the round that argues against the owner's own interest, it is read
by exactly the people who decide whether a build can be distributed, and it is a text edit.
Chair-verified.

`LICENSE:42-45`, `SECURITY.md:216-218` and `docs/DATA-PROVENANCE.md:209-213` all state that thirty
NBA team logos and the league wordmark ship under `Front-End/public/assets`. They do not; listing
that directory returns `app-mark.svg` alone. `docs/DATA-PROVENANCE.md:208` introduces its list with
"verified by listing the files" and `SECURITY.md:7-9` says "Nothing in it is aspirational", so both
claims are now false, which costs those documents the credibility that was their point.
`SECURITY.md:230` still lists re-reading the trademark position as a pre-release gate on that basis.

The skeptic narrowed the severity correctly: `LICENSE:25-26` says the scope note is not part of the
licence, and an over-disclaimer cannot create exposure for the owner. But
`docs/DATA-PROVENANCE.md:250` instructs "record it here with the date and the reasoning", the
decision was made on 2026-11-18, and it was not recorded. The question that genuinely remains,
thirty team names and thirty brand colours, is now buried under a closed one.

**Fix:** correct all three documents, record the nominative-use position from `0754e3d` in
`docs/DATA-PROVENANCE.md` section 5 with its date, and fix the stale dependency section of
`SECURITY.md` in the same pass. Then Q7's documentation test.

### F7. The Players tab contradicts the model on every mark-out

Promoted: a false arithmetic statement reaching a user in the product's only interactive feature,
with the correct code already written three files away. Reproduced to the digit by its skeptic.

`app.py:1288` shares on `s.weight`, zero for a sat slot, and `:1296` uses `s.gs36` rather than the
`effective_gs36` property that `state.py:42-53` exists to provide. Denver lists all 12 of its slots,
so nothing is truncated: sit Jokic and the model's talent falls 13.93 to 11.42 while the rows sum to
12.09, the caption prints that the 12 listed players account for 12.09 of the 11.42 rating with
-0.67 coming from players outside an empty list, and all eleven remaining players' Rating points
rise 17.3 percent on unchanged minutes. A fan who sits the reigning MVP is told his teammates each
got 17 percent better.

The skeptic established the limits fairly: `explanation.reconciles` stays true, the chip reads the
model's own `talent`, and the inflation is a single uniform factor so every ordering and ratio in
the table is preserved. No decision-bearing number is wrong. The sentence at `:204-206` is.

**Fix:** share on `nominal_weight` and use `effective_gs36`, then add a visible replacement-minutes
row so the column sums exactly to the rating the model used. See Q4.

---

## 6. Checked and refuted

The skeptics refuted or materially narrowed nineteen of twenty-one urgent claims. These are the
corrections worth acting on, because each one is a place where a reviewer's lens was sharper than
its arithmetic.

### Fully refuted, do not act

- **The gambling helpline is correct and current.** 19-responsible-use filed its only urgent item
  on the grounds that `1-800-MY-RESET (1-800-697-3738)` at `WhatThisIs.js:44-45` was vouched for by
  nothing but a code comment, and that it could not corroborate the digits against either NCPG
  number it knew. The skeptic fetched the exact URL the component links to and found the National
  Problem Gambling Helpline published as "Call. 1-800-MY-RESET" with 1-800-697-3738 in digits, and
  found 1-800-522-4700 now surviving only inside the SMS terms at a URL still named after it. The
  code comment is accurate, including its note that NCPG changed the number during 2025. **A person
  in crisis dialling this reaches the service the component names.** This was the only finding in
  the round with a direct path to real-world harm and it is a false alarm. What survives is process
  hygiene: the digits appear once in the tree, no document records the check, and
  `App.test.js:320-321` pins the href and not the number.
- **The toss-up chip is not the round 1 defect reborn, and the client never undid a server fix.**
  Two reviewers framed it that way. The round 1 `_confidence` measured distance from the 0.553 base
  rate, so at `p_home 0.5004` round 1 printed "Slight lean" over 50.0 against 50.0 **and suppressed
  the toss-up warning entirely**. Today the word agrees with the number, the chip renders in the
  default colour, and `ProbabilitySplitBar.js:271` prints "This is close to an even split" directly
  beneath. And `pick_strength` postdates round 1 (`690dfc0`, `14088f2`), so no client version ever
  read `text`. Real defect, wrong lineage, and the severity drops accordingly.
- **The dead team record is not a regression.** The round 1 `ProbabilitySplitBar.js` contains no
  reference to `record` at all, so the card printed nothing then and prints nothing now. Nothing a
  user could see got worse. It is an unlanded improvement, which is why it is F3 for the seam
  rather than for the line.
- **The Out column is not unreachable and the scrollbar is not an overlay.** Setting `scrollLeft`
  to max at 375 px brings the checkbox fully into view at its natural 38 px; `offsetHeight` minus
  `clientHeight` is 16, so the scrollbar is drawn and reserves space; and the wrapper carries
  `tabIndex 0` with an `aria-label` naming it a scrollable rotation table. Also refuted: "the only
  control that does anything other than pick a team", since swap sides, the chips, the reset
  buttons and the show-as-table toggles are all controls.
- **"The panel shows the pm36 column" is false.** 03-sports-analytics rested part of its urgent
  framing on the user seeing the career plus-minus that produces the mark-out inversion.
  `PlayerImpactPanel.js:113-123` declares five columns and a grep for `pm36` across `Front-End/src`
  returns only a test and the fixture. The inversion is real and invisible.
- **"A reader rejects it on sight" is overstated.** Against IND the three mark-outs return 0.8642,
  0.8613 and 0.8600, all rendering as 86 percent. The inversion shows as one whole point only in
  closer matchups and in the one-decimal baseline-gap chip.

### Materially narrowed

- **"Scored once is wrong by a count of three on any reading"** does not hold; read as "these
  numbers came from one scoring pass" it is defensible. The first clause of F1 carries the finding
  on its own.
- **"Nothing says so" about the degraded backtest** is wrong: `/api/track-record` serves the
  artifact unchanged and its flattened summary carries `by_confidence_tier` and `biggest_misses`
  with the full 187-character reason strings. The `available`, `state` and `problems` fields
  describe whether the file parsed, which is what `_artifact_response` documents at
  `app.py:1846-1863`. The real residue is `README.md:96`.
- **"Re-run training to fix the track record" is not available as stated.**
  `run_training.py:356-358` includes the holdout tuple only under `open_holdout`, so a rerun either
  loses the holdout segment or opens the holdout the project opened once. That tension is Q3 and it
  is the most important thing any skeptic surfaced this round.
- **`open_holdout` is a protocol hazard with no measured contamination.** `guard.py:1-25` enforces
  the closure three ways with tests asserting all three, so the 45-configuration sweep could not
  read a holdout season; the shipped 2026-09-08 candidate had the **worse** of the two ECEs; and
  the only `SystemExit` in the holdout block fires on failing to beat raw Elo, so nothing in the
  trainer consumes a holdout number to choose anything. Should-fix, not urgent.
- **The Players row order is wrong by two places, not four.** By contribution the Lakers order is
  Reaves 2.60, Ayton 2.31, Hachimura 1.81, Doncic 1.39, James 1.22, so Doncic is the fourth largest
  listed contributor shown seventh and James the fifth shown eighth, not "the second and third".
  The complaint stands because Vincent at 0.90 is shown fourth, above both.
- **Geometry corrections**, all in the code's favour: the picker disc and the bar are about 310 px
  apart, not 150; each side box at 1024 px is 440 px, not 336; Reaves reads 2.60, not 2.61; eleven
  teammates remain after a mark-out, not ten; SGA's `pm36` is below six teammates, not five.
- **The past-date defect is not reachable from the app.** `gameDate` appears nowhere in
  `Front-End/src`, so it takes a hand-written API request. It is still a trap laid for the date
  control the product needs.
- **"Wins about 10 out of 10" is reachable on 2 of 870 non-extrapolated paths**, is hedged with
  "about", and the 84 percent bucket sentence renders immediately beneath it on the same card.
  Should-fix.

### Could not be verified, treat as unproven

- **04-statistics-uncertainty's ECE null distribution.** The claim that the reported pooled ECE of
  0.0120 sits 0.62 standard deviations **below** the null mean of 0.0145 rests on the reviewer's
  own 20,000-replication simulation over the shipped bin occupancies. Nothing in the repository
  computes it and no skeptic reproduced it. If it holds it is one of the most consequential
  findings in the round, because it means there is no calibration improvement to report and the
  ECE gate at 0.020 has almost no power. The reviewer's own suggested fix is the right one and is
  cheap: the Spiegelhalter z has a closed-form asymptotic null, is already implemented at
  `evaluate/track_record.py:97-109`, and is simply not in the metric path.
- **The latency and memory figures** are single-machine measurements with no second observer. The
  direction and the absence of any timing assertion are not in doubt.
- **The browser geometry** was measured on one browser at a handful of viewports.

### A refutation the project should be most pleased about

01-model-validation turned the project's own paired test on the project's own headline. Feeding the
four paired per-season rows to `Back-End/nba/experiments/paired.py:56-123`, the refit's log loss
delta is -0.00033 (SE 0.00027, t -1.22) and the ECE delta -0.00290 (SE 0.00208, t -1.39), both
"inside the noise" by the verdict rule the module itself defines, against a commit message
concluding "Calibration is the real gain, ECE down 19 percent". Accuracy moved exactly 0.00000.
Only Brier clears two standard errors. The honest summary is the one the commit message itself
gives first, "the headline barely moves". **This matters because the refit did not need a
performance claim.** Its real justification is that it corrected two features that were measuring
the wrong thing, which is a correctness argument. Attaching an unsupported performance claim spends
the credibility the correctness argument earns.

---

## 7. Questions for Luke

Nine genuine judgement calls, merged across reviewers. Each is a decision only you can make, with
options and my recommendation.

### Q1. Is this a product for other people, a portfolio demonstration, or a single-user laptop app?

Raised by 20, 21, 16 and 18, and `SECURITY.md:13` has already answered it one way by declaring this
"A single user application that runs on one laptop" without that answer propagating anywhere else.

1. **Product.** A schedule source, a nightly fetch, one reachable URL, auth, a rate limit, request
   logging, a terms page and a privacy statement, in that order.
2. **Portfolio.** Leave the data stale with the disclosure as it stands, and spend the effort on
   making the measured refusals visible and writing the case study.
3. **Single-user laptop app.** Close the auth, metering, deploy-descriptor and terms findings as
   Not Applicable, in writing, so no future round reopens them.
4. **Hold both and keep the cheap options open.**

**My recommendation: decide between 1 and 2 explicitly, write it into `START_HERE.md`, and do the
two cheap items either way.** The two cheap items are the build-time `REACT_APP_API_URL` (CI builds
the only front-end artifact this project produces with `localhost:5000` compiled into it, and
nothing fails when it is missing) and a request log. Holding both without saying so is what
produced this round's exact pattern: excellent disclosure work around an unchanged core, plus
features shipped dead because nobody owned the user-facing seam. This question re-weights every
other item in this report, so it goes first.

### Q2. The acceptance gate: binding, renamed, or widened?

Raised by 01, 04, 06 and 14. `config.py:104` reads "Acceptance gates (the model must clear these to
ship)". `run_training.py:238-240` prints PASS or FAIL for `ok_ll` and `ok_acc` and never reads them
again; `:241-243` raises only on `beats_elo`; `:366-370` flips `CURRENT` unconditionally. The
shipped build has log loss 0.6173 against `MAX_HOLDOUT_LOGLOSS = 0.615`, so it failed and promoted,
for the second round running, and `metadata.json` records no decision to accept that.

1. **Make it binding:** raise `SystemExit` unless both gates pass, with an explicit promote-anyway
   flag that writes `gate_overridden` and the failing gate into `metadata.json`.
2. **Rename to `TARGET_HOLDOUT_LOGLOSS` and `TARGET_HOLDOUT_ACCURACY`,** correct the docstring, and
   keep the disclosure at `README.md:49-50`.
3. **Keep the name, make it binding, and widen the constant** to something the model clears.

**My recommendation: option 2, plus the season-level standard error on the printed line.** The
0.0023 miss is 0.47 of the per-game standard error and 0.22 of the season-level standard error of
the mean, so a gate at that precision is not decidable and making it binding would block a ship on
noise. `README.md:49-50` already handles the honesty requirement correctly. **Avoid option 3
entirely:** widening a threshold after seeing the number it judges is the defect this whole
programme exists to remove. Whichever you pick, `config.py:104` is currently the most expensive
stale comment in the repository, because `config.py` is the file the next contributor will trust.

### Q3. Does producing the per-game holdout record mean a fifth holdout opening?

The most consequential question any skeptic surfaced. Raised by 01, 04, 05, 17 and 19. The tier
table and the biggest misses can only come from `run_training.py:356-359` under `open_holdout`, so
F4's real fix either reopens the holdout or loses the holdout segment.

1. **Soften the three documents** and leave the holdout track record as the aggregate
   reconstruction it is.
2. **Open the holdout once more,** with the default at `run_training.py:201` flipped and a ledger
   line in place first, and have the trainer persist `yh`, `ph` and the game index so this never
   needs repeating.
3. **Build the tier table from the validation block only** (8 seasons, 9,519 games, larger than the
   holdout) and label it as such on the panel.

**My recommendation: do the ledger and the default flip first, then option 2 in the same commit.**
Persisting the per-game predictions is the durable fix: it makes every future backtest artifact
rebuildable without rescoring, which permanently removes the pressure to reopen, and the arrays are
already in memory at `run_training.py:224`. It also populates `by_tier`, `biggest_misses` and
`spiegelhalter_z`, lets the bucket construction use equal-count bins as designed, and makes the
7-sigma claim checkable by a third party. Option 3 is a reasonable interim and is statistically the
stronger sample; it just has to be labelled. Do option 1's document softening today regardless,
because it costs nothing and removes a false promise now.

### Q4. The player layer: fix it, disclose it, or remove the mark-out control?

Raised by 03 and 17, and it is the only place two lenses converge on a model change.
`player_index.py:87` is still raw career plus-minus over shrunk minutes, correlated 0.8442 with
pre-game Elo on the training window, inside a bar labelled "Minutes-weighted player quality".
Marking out each of OKC's 12 slots in turn ranks Chet Holmgren and Jalen Williams above Shai
Gilgeous-Alexander, because `D_pm` prices his career plus-minus at 3.40, below six teammates,
his OKC career having begun on a tanking roster, and `D_avail` prices the absence by projected
minutes alone. For 9 of 12 slots availability is the largest single channel, so the product's
answer to "what if he sits" is driven more by how many minutes he plays than by how good he is.
The talent channel alone ranks SGA first by a clear margin, so the arithmetic is not broken; the
composition is.

1. **Fix it:** team-relative plus-minus plus a quality-weighted availability penalty, with the
   ordering as an acceptance test. One line of `player_index.py` plus a retrain.
2. **Disclose it:** say in the panel that per-player impact is driven mostly by projected minutes
   and by a career plus-minus that is largely team context.
3. **Remove the mark-out control** until the rating supports it.

**My recommendation: option 1, and do option 2's disclosure in the same week regardless.** This is
the highest-value model change available and it is the prerequisite for everything else in the
player layer. Disclosure alone leaves a visibly wrong ordering on screen next to a sentence
admitting it. Note that option 1 is a retrain, which couples to Q3: do them together and open the
holdout once, with the ledger.

### Q5. Does the front end get a tipoff date, and must a date it cannot measure be refused?

Raised by 03, 07, 09 and 18. The server side is done and works: supplying a date makes the rest
group live and matchup-specific (-0.365 log-odds for OKC against WAS, -0.0688 for MIA against SAS).
The client sends nothing, so `D_rest` and `D_b2b` are identically zero for every real user and a
constant -0.0452 log-odds tilt is applied against the home team on every request, up 26 percent
since round 1 because the refit grew the magnitude of `D_b2b`.

1. **Add a date picker** defaulting to today and send `gameDate` on every request.
2. **Default `gameDate` server-side to today** and say so in the response.
3. **Leave it assumed-neutral** and keep the honest disclosure.

Independently, a date the state cannot cover should be **refused with a typed 400**, **clamped with
`game_date_clamped` and `game_date_requested` in the body**, or **answered with `schedule_known`
forced false, nulled rest, and a `warnings` array the contract test requires**.

**My recommendation: option 1 for the picker, and the third refusal option for the date.** But
**sequence matters and getting it wrong is how F2 happened**: fix the `rest_days` labelling first,
then ship the picker. Shipping a date control today would narrate a clipped 347-day gap as six days
of rest to every user who picks a date. The third refusal option keeps the batch route usable and
reuses the assumed-schedule disclosure that already works end to end.

### Q6. At a season boundary, does the player layer carry forward in training as well as in serving?

Raised by 02 alone, and it is latent today, since all 30 teams have `carried_forward false`, but it
becomes live the first time a refresh crosses a season boundary, which is the project's stated next
step.

1. **Carry forward in `rotation.py` and `team_form.py` too,** refit, and record the new
   opening-night behaviour.
2. **Revert the serving carry-forward** to match training's imputed zero and accept Elo-only
   opening nights.
3. **Keep the serving carry-forward and declare it:** surface `vintage.carried_forward` in the
   response, add a limitation sentence, and degrade the confidence tier while it is true.

**My recommendation: option 3 now, option 1 at the next refit.** Option 3 is cheap, honest, touches
no model, closes regression 33 on the way, and is the only one that can land before the next
rollover without reopening the holdout. The principle is the one the rest fix already established:
a state that knows it is an assumption must not be presented as a measurement.

### Q7. Does documentation drift become a test failure?

Raised by 04, 06, 15 and 21, and it is the single pattern behind eight of this round's regressions.
`test_docs_truth.py` is proof the approach works: it pins every figure in `README.md` to the
shipped bundle, and it held perfectly. The drift simply went to the files it does not read.

1. **Extend `test_docs_truth.py` to all of `docs/`,** plus `LICENSE`, `SECURITY.md` and the batch
   scripts, asserting that every backticked repository-relative path exists and that a short list
   of retired strings (`team_logos`, `logo-nba`, a quoted open-floor requirements line, "31 tests
   pass") does not appear.
2. **Relabel the historical documents** as a record of a specific superseded build, remove their
   `CURRENT` claims, and assert that only `README.md` and `START_HERE.md` quote live figures.
3. **A documentation sweep as the last step of every batch,** by convention.
4. **A one-page commercial and legal status sheet** with a machine-checkable assertion per line.

**My recommendation: option 1 and option 2 together, and not option 3.** Convention is exactly what
failed here, and `SECURITY.md:7-9` already says "Nothing in it is aspirational", which did not stop
it going stale. Relabel `REBUILD_NOTES.md` and `COMPREHENSIVE_MODEL_APPROACH.md` as historical,
since they are historical by nature; refresh `ARCHITECTURE_PLAN.md:7-10`, which explicitly presents
itself as pointing at the authoritative current figures. Also commit the sweep and replay reports
somewhere tracked, because `Back-End/reports/` is gitignored and so a 45-configuration sweep
concluding "change nothing" and a train/serve agreement measured at 1.43e-8 exist in the repository
only as prose in `config.py` comments.

### Q8. The data licence: settle it, or cap the project at free and unlisted?

Raised by 21 and 15. `docs/DATA-PROVENANCE.md:124` (U2, licence unknown) and `:149` (U6, whether
any term restricts commercial use, unknown) are both open, and this is the one item on any list
here that no code change closes.

1. **Spend an hour on the four steps the document already lays out at `:175-195`:** search for the
   original archive or saved link, read the dataset page, quote the licence verbatim with a
   retrieval date, and record it beside the three SHA-256 hashes already stored at `:31-35`.
2. **Decide the project stays free and unlisted,** and record that decision so nobody prices work
   against a revenue plan that cannot happen.
3. **Replace the three files with a feed whose terms you have read,** which is the only route that
   ends in a clean answer and is much more work.

**My recommendation: option 1 first, because it is an hour and it either unblocks everything or
tells you to pick 2 or 3 on evidence.** The surface is three files, the hashes to confirm or refute
a candidate source are already recorded, and guessing is the one thing not available here.

### Q9. Does the repository get a rendered-layout check in CI?

Raised by 10, 08 and 12. Five visual regressions this round share one cause: 224 passing tests,
none of which can see a layout.

1. **A small Playwright job** with three geometric invariants and screenshot artifacts: no
   `overflowX` wrapper where `scrollWidth` exceeds `clientWidth`, no SVG text whose `getBBox`
   bottom exceeds its SVG height, and no horizontal page scroll at 375 px.
2. **A required manual browser pass** at 375, 1024 and 1440 before any front-end batch merges,
   recorded in the batch notes.
3. **Neither,** and accept that layout defects are found by reviewers.

**My recommendation: option 1.** It is a small script, and by 10's own count it would have caught
three of this round's five visual regressions the day they landed. Add `jest-axe` in the same job:
by 11's honest estimate it would have caught the `aria-expanded` conflict and probably the
dark-mode plates, and would not have caught the caret, the clipping or the focus rings, which is
the real limit of automation and the reason 11 also wants one recorded screen-reader pass.

---

## 8. Should fix next, grouped by theme

Everything below is verified and not in section 5. Themes are ordered by how much of the project's
credibility rests on them.

### A. Say only what was measured

The project's entire position is that it does not overstate itself, so every item here costs more
than its size.

- **No headline metric carries an interval, and all four are printed to four decimals.**
  `Back-End/nba/train/evaluate.py:64-81` returns the same nine fields as round 1 and `metrics.json`
  still has exactly six keys. Log loss 0.6173 carries a per-game SE near 0.0050, accuracy 0.6609 a
  binomial SE of 0.0068 (and `track_record.json` already stores the Wilson bounds 0.6475 to
  0.6740), AUC 0.7086 about 0.0075. `ModelHonestyPanel.js:91-98` prints four decimals of each, so
  three of the four digits are noise. For a product whose purpose is honesty, displayed precision
  is part of the claim. (01, 04)
- **The per-season calibration spread, the largest unreported statistical fact in the artifact.**
  Holdout per-season ECEs are 0.0241, 0.0494, 0.0327 and 0.0201, a mean of 0.0316 against a pooled
  0.0120, a ratio of 2.63 which is **wider** than round 1's 2.3. The block is already in
  `metrics.json` and nothing reads it. Render the range rather than the point, and treat the season
  mean as the gate quantity, since that is the error a user of one season's predictions faces.
  (04, 17)
- **The refit's headline improvement is inside the noise by the project's own paired test.** See
  section 6. Correct the claim in `README.md:34` and `START_HERE.md:6`, and lean on the correctness
  argument instead. (01, 04)
- **Nothing measures the calibrator the product actually serves.** Every evaluated fold calibrates
  on a complete prior season of roughly 1,230 games (`train.py:77`). The shipped artifact
  calibrates on season 2025 with `state_as_of 2025-12-07`, about seven weeks of play, behind a bare
  `if cal.sum() < 200` at `run_training.py:256`. `metadata.json` records `calibration_season 2025`
  and still no `calibration_n`, so a reader cannot tell whether that was 210 games or 400, and
  `:262` prints it to a console nobody keeps. So the ECE of 0.0120 the panel prints as this model's
  calibration gap was measured with full-season calibrators and is not an estimate of the
  calibrator in the bundle. Three served strings still describe it as `platt_prior_season`
  (`app.py:1276`, `:1280`, `:1353`), up from one wrong field in round 1. (01, 04, 17)
- **The 0.857 coverage verdict was measured on a reconstruction, on buckets the shipping
  construction would not use**, and its quantile is a normal z applied to a dispersion estimate
  with two degrees of freedom (`intervals.py:140-149`, `:291-305`). Recomputing from the artifact's
  own `season_rates` reproduces 0.8571 at z = 1.960; at t(3) = 3.182 coverage is 0.9286 and at
  t(2) = 4.303 it is 1.0000, both above the 0.90 floor. So the project's proudest negative result
  flips on a quantile the module never argues for. Refusing is the safe direction and nothing
  user-facing is wrong, but **the honest restatement is "not resolved at 28 pairs with a
  two-degree-of-freedom dispersion estimate", not "measured below nominal"**, and that is what
  should be recorded. (01, 04)
- **The continuity claim is hardcoded, shown to users, and the harness to compute it now exists.**
  Every `metadata.json` carries "rotation continuity was measured and DROPPED: paired delta
  -0.00013 logloss (SE 0.00013)" and `app.py:1303-1305` tells every user so. Nothing in the
  repository computes it. In round 1 that was a gap; in round 2 it is a choice, because
  `paired.py`, `harness.py`, `inputs.py` and four sweeps exist, 45 configurations ran, and
  `default_spec(with_continuity=True)` is right there at `spec.py:169-170`. (01, 03)
- **D_rest carries no measurable basketball content once D_b2b is present, and the UI narrates it
  first.** On the 19,014 games where neither team is on a back-to-back the home win rate by rest
  differential is flat and non-monotone and runs backwards at -1, while the back-to-back split is
  clean (0.5192 home-only, 0.6333 away-only, 0.5915 both, 0.5777 neither). `D_n_rot` prices at
  -0.00262 log-odds per rotation player and `D_hhi`'s sign is backwards as basketball. Hold all
  three to the standard `is_playoff` and rotation continuity were held to. (03, 04, 17)

### B. Wire what is already built

The twenty instances are tabulated in section 3. The six with the most leverage:

- **Send `gameDate`** (after F2). Two of nine features stop being structurally dead. (02, 03, 07,
  09, 16, 18, 19, 20)
- **Call `verify_bundled_feature_spec` from the serving loader.** `bundle.py:395-418` checks the
  feature count, the ordered names, the metadata keys and the scaler and coefficient key sets, and
  not `null_policy`, `prior`, `lo` or `hi`, all four of which `assemble.py` applies. Change
  `D_talent`'s prior from 0.0 to 5.0 and every assertion still passes while the deployed model
  receives different inputs than it was trained with. The comparison function is written,
  documented and tested, and the offline replay harness uses it; the one process that answers users
  does not. (07)
- **Render the `vintage` block, the reconciliation total, `minute_share`, `prob_delta_note` and
  `groups[].evidence`.** Five payload fields that answer the five questions the panels invite.
  (02, 03, 09, 17)
- **Expose `data_warnings`, `format_warnings` and `state_age_days` on `/api/health` and in the
  predict `meta` block.** `/api/health` already reports `state_age_days` at `app.py:997`; the
  prediction payload, which is where it is needed, carries only `state_as_of`. The loader's own
  warning that a bundle is being loaded from pickles with no checksum is a security-relevant
  statement about the running process and reaches no route. (05, 07, 20)
- **A front-end consumer for `POST /api/predict/batch`.** The backend half is finished, with a
  32-item cap, per-item typed errors and a summary lifting exactly the row fields a list needs. Add
  the caveat fields to that summary first: it is the one response shape in the product designed for
  ranking and the one with nothing qualifying the numbers. (16, 18, 19, 20)
- **Call `as_of_violations` once over the full training frame and assert zero**, so a helper
  written for the check `docs/ARCHITECTURE_PLAN.md:247` specified stops being dead code for a third
  round. (01, 02, 06)

### C. The measurement instruments the pipeline still lacks

- **No imputation mask, rate measurement or build gate.** Six of nine shipped features are
  `IMPUTE_PRIOR`, so a NaN becomes the prior silently, and a bare `except` over three exception
  types at `assemble.py:45-46` makes a partially broken accessor indistinguishable from missing
  data. Measured today the real pre-impute rates are 1.4455 percent for `D_talent`, `D_pm`,
  `D_avail` and `D_hhi` and 4.0894 percent for `D_std_net`. The post-build NaN share is exactly 0.0
  for all nine, which is why the NaN-share assertion at `test_no_leakage.py:80` can never fire: the
  imputation happens before the matrix exists. A refresh that degraded the player join would take
  those rates to 60 percent and nothing would notice. `docs/ARCHITECTURE_PLAN.md:247` asked for
  exactly this gate. (02, 05)
- **The observed training range is not persisted, and the four-sigma stand-in misses in both
  directions.** On 30,371 rows the band is wider than the data for `D_elo` (+25.684), `D_pm`
  (+0.478) and `D_b2b` (+0.967), and the API publishes that as `in_support_range`, so a live
  matchup reports `D_pm` support reaching 10.089 when no training row exceeded 9.611; `D_b2b`'s
  band is -2.236 to 1.967 on a feature whose only values are -1, 0 and +1, so the guard is
  structurally blind to it. The band is narrower than the data on six features and labels real
  training rows out of support. (02)
- **Nothing counts the rows the design matrix drops.** `assemble.py:141-151` returns only the
  matrix and the keep mask, with no counter and no reason breakdown, and both callers discard the
  difference. Latent today (measured 0 dropped), which is why it is cheap, and it is the silent
  half of the open delta finding. Season 2024 still holds 1,223 games against 1,230 for the other
  three, so the same seven games remain unexplained. (01, 05)
- **No coverage measurement exists for a 537-test suite.** `pytest-cov`, `coverage` and
  `hypothesis` all fail to import in the venv and `requirements-dev.txt` is one line. "532 passed"
  says nothing about which code is defended, and the round 1 zero-percent modules cannot be
  re-measured. The largest blind spot in the QA lens and the cheapest to close. (12)
- **The leakage controls never run in CI.** All five tests in `test_no_leakage.py` are gated on
  `data/interim/team_games.pkl`, which is gitignored, so the detector validation against the old
  leaking artifact, the two-pass constancy check, the Elo pre-game recomputation and the
  permutation control execute only on the machine with the OneDrive data. These are the four checks
  that stand between this project and the defect class it was rebuilt to eliminate. Every other
  load-bearing guarantee got CI this round; this one did not. (01, 02, 12)
- **The permutation control does not test what its docstring invites readers to think.**
  `test_no_leakage.py:108-112` permutes labels on the already-built frame, so Elo, `std_net`,
  `pm_weighted` and the talent layer still carry true-outcome information. It bounds only the
  failure mode where a feature contains its own row's label, and cannot detect same-game or
  future-window contamination, which is the defect the old pipeline actually had. (01, 04)
- **`std_net` is the one serving field that can go all-NaN and still serve.** (chair-verified)
  `ROSTER_NUMERIC_FIELDS` at `app.py:186` is talent, pm_weighted, avail_share, n_rot and hhi; a
  form layer that came back empty would impute `D_std_net = 0.0`, assert the two teams equal on
  season-to-date efficiency, pass the extrapolation check at 0.012 standard deviations from the
  fitted mean, pass the health probe, and serve, on the feature with the third largest coefficient.
  (01)

### D. The serving contract between the front end and the API

- **No `create_app`, so the import path is position-dependent and undocumented.** `import api.app`
  succeeds from `Back-End/` and raises `ModuleNotFoundError` from the repository root, and
  `Back-End/README.md:66-69` documents only the dev-server command, with the waitress command
  living solely in a docstring. A supervisor unit or container command written from that docstring
  fails in a way that looks like a missing dependency. (06, 07)
- **No request logging at all, under an entry point that is now real.** No logging import, no
  `app.logger` call and no `after_request` hook anywhere in `app.py`. Five requests against a real
  waitress process produced one line of output. A `request_id` is minted fresh per error and logged
  nowhere, so a user reporting one cannot be helped, and the 4xx rate, the 503 rate and the
  `ModelIntegrity` failures the code is careful to detect are all invisible. In round 1 this was
  nice-to-fix because the only runnable configuration printed an access line per request. That is
  no longer true. (07, 05, 12, 21)
- **Unknown override ids are silently ignored with no field a caller can check.** A roster-absent
  person id returns 200 with a probability byte-identical to baseline and nothing marked out, and
  there is no `overrides_applied` block. The client then renders a what-if banner, chips and a
  reset for an override the number does not contain, which a hand-edited or shared URL reproduces.
  (07, 09, 12)
- **A partial `metrics.json` serves a fabricated baseline the UI presents as measured.**
  (chair-verified) `app.py:1257` is `hold.get("always_home", 0.55)` and `bundle.py:376` does no
  completeness check. With `metrics.json` emptied the API answers 200 healthy, nulls every holdout
  figure, and invents a 0.55 baseline that the new `baseline_distance` block labels
  "always-pick-home holdout rate", which the front end prints as "Always picking the home team wins
  55.0% of the time". `metrics.json` carries no integrity envelope unlike `model.json` and
  `team_state.json`, so a half-written one is a realistic deploy state. Round 1 this literal fed
  one field; it now carries a provenance claim. (12, 06)
- **Five of seven bundle files carry no integrity record, and two of them are the honesty surface.**
  Setting the holdout accuracy in `metrics.json` to 0.95 made `/api/model` report 0.95 at HTTP 200
  with no warning; setting every accuracy in `track_record.json` to 0.90 served the fabricated
  record verbatim under the disclosure text. `feature_spec.json` can be replaced with garbage and
  the API serves normally, because `bundle.py:386` sets the spec from code and never reads the
  file, so a tracked artifact a reader would take as authoritative is decorative. (15)
- **One registry for feature groups, and no silent drops.** Knowledge is spread over five sites and
  a fifth was added this round. A group present in the spec and absent from `GROUP_LABELS` still
  contributes to `total_logodds` and never renders a bar; `sentence_for` returns an empty string
  the UI renders; `_evidence_for` returns an empty dict. Nothing references `GROUP_LABELS` outside
  `contributions.py`, so no test covers the agreement. (06)
- **The absolute path and the OS username travel in every 503 body**, at seven duplicated
  `except BundleError` sites, and `usePrediction.js:109-110` displays the error message directly.
  Note the contrast with `app.py:481-492`, which gets this exactly right: a fixed string out, the
  detail to stderr under the request id. (15, 07)

### E. Front-end correctness, layout and accessibility

Everything in regression group D not already in section 5: the sticky mislabelled error boundary,
the dropped focus, the eight Buttons with no focus ring, the twelve dark-card plates under 3:1, the
unvalidated caret colour, the `aria-expanded` conflicts, the renamed GS/36 header, the
picker-versus-chart colour disagreement, the clipped SVG caption, the occluded zero line, and the
factor chart's fixed domain being roughly ten times too wide for its data (median absolute
contribution 0.076 against a domain of 1.0, so the median bar is 3.6 percent of the half-width and
roughly 90 percent of the chart's ink area is permanently empty). Also: no prop contracts across
twelve components, no test for either hook, and `axios` declared and imported by nothing.
(08, 09, 10, 11)

### F. Release, promotion and rollback

- **Nothing verifies a bundle before the pointer flips.** The sequence is still write, write,
  write, flip. The project owns the exact two checks that matter, the `StateBundle` constructor and
  the health probe, and runs both at the next process start, so a bad bundle becomes `CURRENT` and
  is discovered by whoever starts the server. The bundle is a few hundred kilobytes of JSON and the
  probe is milliseconds. (14, 06)
- **No command lists, verifies or restores a build.** Of five builds on disk, three load and two
  raise `BundleError`, and nothing tells an operator which is which, nothing prunes the dead ones,
  and the count grew from four to five. `python -m nba.bundle_format check` is most of the
  per-build verify and is wired into no rollback path. (14)
- **A build records no code identity.** `metadata.json` (chair-verified key list) has no
  `git_commit`, no dirty flag, no `config_sha256` and no library versions. `_bundle_id` hashes the
  spec names plus the row count and still reads exactly like a git short sha, which is why two
  2026-09-08 bundles share the suffix `c08071d`, and `git cat-file -t c08071d` is not a valid
  object name. That is the first question in any incident and the repository cannot answer it.
  (01, 14)
- **The feature rebuild is the one step with no atomicity.** All six stages write their pickle
  straight to the final path over a run long enough to interrupt, with no manifest and no vintage
  stamp, and `build_training_frame` joins mixed vintages without complaint.
  `data/interim/elo_state.json` is the single interim file tracked in git and `elo.py:130` rewrites
  it, so any rebuild dirties the working tree with a derived artifact. (05, 14)
- **CI's floor, the suite runtime, the latency budget and the bundle size ceiling.** Four numeric
  guards: one is stale by about 97 tests, and the other three do not exist. (06, 12, 13, 14)
- **Make the package installable and delete the seven `sys.path` patches.** The manifests landing
  this round removed the hardest part of the objection: the packages and versions are already
  pinned, so a `pyproject.toml` is mostly transcription, and it is also the only place to register
  a pytest marker for the 187-second test. (06)

### G. The data pipeline's unchanged ingress

`git diff 4be4a16..e7412c2` reports zero change to `readers.py`, `refresh_state.py`,
`player_index.py`, `ids.py` and `test_ids.py`, so every round 1 delta finding is open in its
original form and none of the 537 tests exercises the delta path. The delta read still NaN-fills a
missing column, the overlay does not compose, `stage_delta` still runs an unconditional
`shutil.rmtree` on a path derived from `src.name`, the vacuous `teamId` null check is still
unreachable, `check_plusminus_validity` is still uncalled, `MMSS_FIRST_SEASON` is still 2021
against a measured boundary of 2024, and there is still no `validate_delta`.

The severity is unchanged: latent, with no blast radius while `data/updates/delta/` is empty and no
fetcher exists. **What changed is the surrounding cost.** In round 1 a bad delta would have
corrupted a spine and a model. It would now also silently alter the track record, the reliability
curve, the backtest tier table, the replay harness baseline and the sweep's input frames, because
all five are built from the same unvalidated ingress.

**Do the two cheap items now**, per 05's recommendation: an explicit `usecols` on the delta read,
which is a one-word change that removes the NaN-fill path, and the keep-mask assertion in the
training path, which costs nothing because the measured drop is 0. Together they convert every
remaining delta defect from silent to loud. Leave the composing overlay and `validate_delta` for
whoever writes the fetcher, and write `tests/test_readers.py` at the same time, so the tests
describe the design that will actually ship. (05, 14)

### H. Performance

Two cheap localised fixes and one budget: make the path strings in `_coerce_json` lazy, gate
`_sigma_rows` on the threshold rather than building nine twelve-field rows per request to publish
614 bytes, and add the latency and size budget test. Together the first two take p50 to roughly
1.2 ms. The budget is non-negotiable in either case. Separately, the build side is entirely
unmeasured and unfixed: a 1,559 MB read peak to parse a 318 MB file, `compute_form` 7.4x slower
than an equivalent cumsum formulation, a 282 MB redundant group copy, and `matrix_from_frame` built
three times per training run. If there is one engineer-day, 13 would spend it on the build side,
where the read peak is a hard failure mode on a small machine. (13)

---

## 9. New things to add, ranked by independent suggestion count

Count is the number of reviewers who proposed it without seeing each other's reports.

| # | Addition | Reviewers | Count |
|---|---|---|---|
| 1 | **A contract test and a golden captured payload between the UI and the API.** Enumerate the paths the UI reads, which are already enumerable because they all live in `Front-End/src/lib/`, assert each resolves in a freshly captured response, run the capture in the backend CI job which already loads the bundle, and commit the result. Drift then fails a build instead of quietly moving the whole suite onto its fallback branches. | 07, 08, 09, 12, 16, 18, 20, 21 | **8** |
| 2 | **Per-game holdout predictions persisted in the bundle.** Game id, season, outcome, raw and calibrated probability for 4,913 games is a few hundred kilobytes and the arrays are already in memory at `run_training.py:224`. Makes every paired comparison recomputable by a third party, populates `by_tier`, `biggest_misses` and `spiegelhalter_z`, lets the bucket construction use equal-count bins as designed, and removes the pressure to reopen the holdout ever again. | 01, 03, 04, 05, 17, 19 | **6** |
| 3 | **A schedule source, then a slate screen over the finished batch route.** The largest single thing that would move the grade, and the one item that unlocks real rest, a record that grows, a reason to open the app tomorrow, and any notification. | 03, 09, 16, 18, 20, 21 | **6** |
| 4 | **Request logging, then a ledger of served predictions.** Every served prediction with its game id, build id, inputs and `state_as_of`, joined against outcomes when a refresh lands. The project can say how it did on 4,913 games from 2021 to 2024 and cannot say how it did on the eight games someone looked at last Tuesday. Rows not recorded are gone forever, so start writing them before there is a UI for them. | 04, 05, 07, 12, 18, 21 | **6** |
| 5 | **One reachable URL: a deploy descriptor, a relative API default, a documented `REACT_APP_API_URL`, and preview meta tags.** The deep links, the share text and the copy button all landed this round and all point at a machine nobody else can reach. | 14, 18, 20, 21 | **4** |
| 6 | **A per-build feature report, and a build gate on it.** Each feature's observed range, imputation rate, null rate and distribution, with a soft gate on movement against the previous build and a hard gate at an obviously-broken level. Closes the imputation finding and the extrapolation-range finding at once, and gives the next build something to be compared against. | 01, 02, 05, 13 | **4** |
| 7 | **A league table from `/api/teams`, and context in the picker.** Thirty rows with rank, record, Elo and talent, served and tested and unfetched for two rounds. "Is Denver better than Boston" is the argument the chat actually has, and answering it currently requires inventing a matchup, which mixes in home court. | 09, 16, 18, 20 | **4** |
| 8 | **A rendered-layout gate: Playwright invariants plus `jest-axe`.** See Q9. | 08, 09, 10, 12 | **4** |
| 9 | **Plain-language translation: probability points beside the log-odds, glossary entries for the four new undefined phrases, and the raw count behind the accuracy figure.** `prob_delta_note` is already in the payload and makes showing both safe; `track_record.json` already carries the correct-game count beside the sample size and prints only the percentage. | 09, 16, 17 | **3** |
| 10 | **A latency and size budget, and a self-raising executed-test ratchet.** | 06, 12, 13 | **3** |
| 11 | **A protocol test file for the trainer, and a second permutation control that rebuilds the derived chain.** One of these assertions would have caught F1 before it reached the UI in round 1. | 01, 04, 12 | **3** |
| 12 | **A page recording what the project refused to ship.** The interval refusal, the sweep that changed nothing, the dropped continuity feature, the four rejected signals, the removed logos: five measured decisions to be less impressive on purpose, each in a different artifact and none visible to a reader of the app. This is the differentiator, and today it is filed as maintenance. | 01, 03, 20 | **3** |
| 13 | **A degradation matrix as an executable table.** The sixteen deploy states that actually happen: a half-copied directory, a truncated file, a stale checksum, a repaired checksum on a tampered model, an empty `metrics.json`, each asserting status and error code on both `/api/health` and `/api/predict`. The empty `metrics.json` row fails today, which is the point. | 12, 15 | **2** |
| 14 | **A recency and age aware player rating, and a crude defensive channel.** A 20-game rolling GS/36 beat the shipped career expanding mean on correlation, MAE, RMSE and bias, with a 50/50 blend beating both. Game Score is 8.2 percent defence by term magnitude, so a rim protector is invisible. | 03, 17 | **2** |
| 15 | **A prequential estimate for the recipe that is actually served.** The hard parts are built: `replay/reconstruct.py` rebuilds the serving state as of a cutoff and `replay/leakguard.py` proves the cut empirically. A rolling-origin loop would produce the one number that is honest to put in the honesty panel. | 01, 04 | **2** |
| 16 | **An architecture decision record for the serving boundary.** It matters more than in round 1 because there are now three implementations of parts of that path to keep aligned: `app.py:_predict_payload`, `replay/reconstruct.py:serve_matchup` and `tests/fixtures/serving_parity_golden.json`. | 06 | **1** |

---

## 10. What reviewers agree is good now

Named independently by multiple lenses, with the count.

- **The measured refusal to ship a probability interval (7 lenses: 01, 04, 09, 10, 17, 19, 20).**
  `intervals.py` builds bucket statements rather than bands on the estimate, centres each on the
  realized rate so bucket bias sits inside the number shown, widens by between-season dispersion in
  quadrature, measures leave-one-season-out coverage of three constructions, and refuses below a
  pre-set floor at `:446-526`. The verdict records `decision: "neither"`,
  `render_interval_in_ui: false`, measured coverage 0.8571, and the reason in full. `_scale_scan`
  marks its own in-sample multiplier `shippable: false`. The statistician called it the best single
  piece of statistical work in the batch and the visual designer accepted it as a refusal of its
  own round 1 request. **This is the thing to be proudest of.**
- **The pickle-free checksummed bundle, and a clone that boots and serves (6: 05, 06, 07, 13, 14,
  15).** Verified three ways by three lenses: a clone to scratch served four routes with
  `model_can_predict true`; the same clone served a 200 prediction with an import hook raising on
  every sklearn import, with sklearn never entering `sys.modules`; and a tampered coefficient with
  a stale checksum gives a typed `BundleError`, while **repairing** the checksum so the tamper is
  cryptographically invisible still gives 503 `ModelIntegrity`, because the probability and the
  contributions come from two independent copies of the model. That is defence in depth that
  actually works.
- **The error taxonomy and the hardened request path (4: 07, 12, 15, 06).** 27 malformed shapes
  return typed JSON with no reachable HTML body from any route, status or method; the degenerate
  roster is a typed 422 for all 30 teams; eight concurrent cold requests load the bundle exactly
  once against eight in round 1; the body cap returns 413 even while the bundle is cold; the CORS
  allowlist holds under real waitress; and `/api/health` runs a real prediction probe with five
  named checks. The API went from 0 tests to 89.
- **The exhaustive train/serve parity sweep and the replay harness (4: 02, 05, 06, 12).** 8,494
  comparisons reproducing round 1 to the digit, now shipped with a planted-divergence companion
  that proves the sweep can fail, plus a leak guard that scrambled and separately deleted 10,878
  spine rows and 141,950 player rows and required byte-identical output. The harness reports a log
  loss gap of 3.49e-10 with 0 calls flipped, and demonstrates its own sensitivity on a planted
  defect. Four mechanisms in this project are now validated against known-bad inputs before being
  trusted.
- **The staleness disclosure on the headline (6: 09, 16, 17, 18, 19, 20).** Close to word for word
  what two personas asked for, in the caution colour, past a declared threshold, with the day
  count. Every persona lens named it.
- **The two basketball corrections (2: 03, 05).** The possession formula was defective, is now
  correct Oliver, and lands on the real league, with a net rating antisymmetry identity that needs
  no external reference and bands sourced from NBA history rather than from the dataset.
  Back-to-back is now a calendar-day concept: on 92,696 team-games the coded rate equals the true
  rate exactly, with zero missed and zero false positives, against 29.4 percent missed before.
- **The colour and contrast system, proved by a test in both themes (3: 08, 10, 11).**
  `onFillLabel` guarantees 4.5:1 for all 30 teams on both surfaces and handles the Atlanta and
  Portland dead band by walking the fill to a plate that provably passes, in the correct direction
  per surface. The accessibility auditor called it the best accessibility artifact in the
  repository, including its honest negative result about that dead band.
- **The disclaimer and the gambling-harm resource above the fold (3: 16, 19, 09).** Rendered
  unconditionally before the pickers, on the landing screen, during the first request and through
  every error path, with the unsourced betting-market claim replaced by close to verbatim the
  honest copy round 1 asked for, including "treat any similar project claiming much more as broken
  rather than brilliant". And the helpline number is correct, which a skeptic established against
  the live source.
- **CI existing at all, with a loud skip report (4: 06, 08, 12, 14).** On push and pull request,
  both halves, with a fresh-checkout inventory step, a job that fails when jest discovers zero test
  files, a warnings-as-errors production build, and a grouped end-of-run skip report that is better
  than the flag the QA lens asked for. All three jobs were run locally by two reviewers and all
  three pass.
- **The 45-configuration sweep that recommended changing nothing (3: 01, 03, 04).** Behind a
  holdout guard enforced three ways with tests, with a selection discount and Bonferroni, and the
  conclusion written into the constants it judged, including the refutation of a reviewer's own
  round 1 recommendation. One reviewer had its `LEAGUE_GS36` proposal swept, shown worse, and the
  refutation recorded in the constant, and accepted it.
- **Minutes conservation on a mark-out (3: 03, 12, 17).** 0 of 356 single mark-outs raise a team's
  talent, against 250 of 410 in round 1, with the override ladder monotone non-decreasing across 0
  to 11 players and a typed 422 at the limit, against a 0.9931 to 0.5388 inversion before.
- **`test_docs_truth.py` (6: 01, 03, 05, 16, 17, 21).** It parses the README table and asserts the
  build id, the as-of date, every holdout figure, the game count, the Brier skill, the validation
  block, the model name and the feature count against the shipped bundle, and asserts the deleted
  product is not re-advertised. It worked perfectly. Every documentation regression this round is
  in a file it does not read, which is an argument for extending it, not against it.
- **Two honest self-refutations.** 03-sports-analytics withdrew its own round 1 praise of the
  possession formula and its own round 1 rest curve, both on re-measurement. That is the panel
  working as intended.

---

## 11. Suggested order of work, the next 10 steps

Ordered so that each step either removes a false statement reaching a user, or stops the next
defect shipping invisibly. The first four are a day's work in total and close four of the seven
fix-now items.

1. **Answer Q1 in writing, in `START_HERE.md`.** One paragraph. Product, portfolio, or single-user
   laptop app. Everything below is re-weighted by the answer, and three lenses are currently
   grading against three different assumptions about what this is.
2. **Rewrite the honesty panel sentence to match `README.md:42-45`, and pin it with a test** (F1).
   The only skeptic-confirmed urgent item in the round, and the project has already written the
   correct sentence twice.
3. **Fix the `rest_days` field and the schedule label** (F2): emit the raw gap, soften
   `schedule.source` to `derived_from_last_played_game`, and force `schedule_known` false with a
   `warnings` array when the gap exceeds `REST_CLIP_HI`. **Do this before any date picker exists.**
4. **Capture a real payload and make it the contract** (F3): regenerate `samplePrediction.js` from
   it, assert in the backend CI job that the live response still matches that shape, and add a test
   per field the UI reads. This is the step that stops the next five defects shipping green, and it
   is why it comes before the defects it would have caught.
5. **Do the documentation pass in one commit** (F6, Q7): correct `LICENSE`, `SECURITY.md` and
   `docs/DATA-PROVENANCE.md` on the logos and record the nominative-use decision with its date; fix
   the dependency section of `SECURITY.md`; relabel `REBUILD_NOTES.md` and
   `COMPREHENSIVE_MODEL_APPROACH.md` as historical and refresh `ARCHITECTURE_PLAN.md:7-10`; fix
   `start_backend.bat:29` and `Back-End/README.md:57-61`; add the three packages and the missing
   test modules to `PROJECT_STRUCTURE.md`; soften `README.md:12`, `README.md:96` and
   `START_HERE.md:83`; and render the track record artifact's own reason string where the empty
   tables are. Then extend `test_docs_truth.py` across `docs/`, `LICENSE` and `SECURITY.md` so this
   is the last time.
6. **Raise the CI floor and make it self-raising, mark the 187-second test slow, and add the
   latency and bundle-size budgets.** Four numeric guards in one pass, in the pytest configuration
   file that has to exist anyway. The floor is the mechanism that stops the evidence shrinking and
   it is currently about 97 tests slack; the budget is what would have caught the latency
   regression; the marker is what restores a feedback loop fast enough that people run the suite.
7. **Fix the Players tab arithmetic and its caption** (F7), and fix the Out column layout and the
   picker colour resolution (F5): share on `nominal_weight`, use `effective_gs36`, add the visible
   replacement-minutes row, stack the two sides below the `md` breakpoint, and resolve the picker
   through `matchupColors` so one team is one colour. Then add the Playwright invariants and
   `jest-axe` (Q9) so the next layout regression is a build failure.
8. **Flip `open_holdout` to default false, add the ledger line, then open the holdout once** with
   the player-layer fix from Q4 in the same run, and have the trainer persist the per-game
   predictions and the game index (Q3, Q4). One opening, recorded, that buys the tier table, the
   biggest misses, the Spiegelhalter z, equal-count buckets, a third-party-checkable paired test, a
   fingerprinted bundle, and a player rating whose ordering is not visibly wrong. Resolve Q2 in the
   same commit by renaming the gates to targets and printing the season-level standard error beside
   them.
9. **Wire the ten highest-value built-and-unwired items** (section 8B), and do the two cheap data
   pipeline items (section 8G): the explicit `usecols` on the delta read and the keep-mask
   assertion. Then the per-build feature report with a soft gate, which closes the imputation and
   extrapolation-range findings together and gives the next build a reference to be compared
   against.
10. **Then, and only then, build something a user wants.** On the Q1 answer: if product, the
    schedule source and the slate over the finished batch route, plus one reachable URL and a
    request log; if portfolio, the page recording what the project refused to ship, the league
    table, and the probability-points translation. Either way, start writing the prediction ledger
    rows on the same day, with no UI, because rows not recorded are gone forever and that ledger is
    the only regression alarm a future data refresh will have.

---

*Chair's note on the method. Twenty-one reviewers filed 21 urgent claims and independent skeptics
confirmed exactly one at urgent severity. That is the most useful number in this document. It says
the panel's lenses are finding real defects and its severity calibration is running hot, which is
the right failure direction for a review and the wrong one for a roadmap. It also says the skeptics
earned their place: several reproduced a reviewer's arithmetic to the digit and then dismantled the
severity claim wrapped around it, and one settled a potential real-world harm by going and reading
the external source. Where I have promoted an item to fix-now over a skeptic's severity, I have
said so and said why.*

*Round 1 reports are in [2026-11-17/](../2026-11-17/) and this round's full reports are beside this
file. The running grade table is [SCORECARD.md](../SCORECARD.md), which still needs its 2026-11-19
column added.*
