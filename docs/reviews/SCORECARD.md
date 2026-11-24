# NBA Game Predictor review scorecard

Running grade tracker for the NBA Game Predictor review panel. One column per review round. Reviewer keys never change, so rows line up across rounds. Grades are out of 10 (see the scale in [README.md](README.md)).

| Key | Role | 2026-11-17 (`4be4a16`) | 2026-11-19 (`e7412c2`) | Change vs last round |
|---|---|---|---|---|
| 01-model-validation | ML validation scientist | 6.0 | 6.5 | +0.5 |
| 02-feature-engineering | Feature pipeline engineer: point-in-time correctness and train/serve skew | 5.5 | 7.0 | +1.5 |
| 03-sports-analytics | Basketball analytics expert | 6.5 | 7.0 | +0.5 |
| 04-statistics-uncertainty | Statistician | 6.0 | 6.5 | +0.5 |
| 05-data-pipeline-integrity | Data integrity engineer | 5.5 | 6.5 | +1.0 |
| 06-architecture-code-org | Senior software architect | 6.5 | 7.0 | +0.5 |
| 07-api-backend | Backend engineer | 5.5 | 7.5 | **+2.0** |
| 08-frontend-code | React engineer (front end code audit) | 6.0 | 7.5 | +1.5 |
| 09-ux-onboarding | UX and interaction designer | 5.5 | 6.5 | +1.0 |
| 10-visual-design | Visual and GUI designer | 5.5 | 6.5 | +1.0 |
| 11-accessibility | Accessibility auditor, WCAG 2.2 AA | 5.5 | 7.0 | +1.5 |
| 12-qa-testing | QA and reliability engineer | 5.5 | 7.5 | **+2.0** |
| 13-performance | Performance engineer | 7.5 | 7.0 | **-0.5** |
| 14-devops-release | DevOps, build and release engineer | 4.5 | 6.5 | **+2.0** |
| 15-security-privacy | Security and privacy reviewer | 6.5 | 8.0 | +1.5 |
| 16-casual-fan | Persona: new casual NBA fan | 5.0 | 6.5 | +1.5 |
| 17-stats-savvy-fan | Persona: analytics-literate fan | 6.0 | 6.5 | +0.5 |
| 18-group-chat-user | Weekly user who checks the slate and shares picks with friends (repeat-use, shareability and track-record lens) | 4.0 | 5.5 | +1.5 |
| 19-responsible-use | Responsible use and gambling-harm auditor | 6.0 | 8.0 | **+2.0** |
| 20-product-strategy | Product manager and strategist | 4.5 | 5.0 | +0.5 |
| 21-monetization-readiness | Monetization and store readiness reviewer | 3.5 | 5.0 | +1.5 |
| **Overall (mean)** | | **5.57** | **6.71** | **+1.14** |
| **Median** | | **5.5** | **6.5** | **+1.0** |
| **Change vs last round** | | n/a (first round) | +1.14 mean | |

## How to read this

- Each cell is that reviewer's grade for that round. Higher is better. 6 to 7 means solid with clear gaps, 4 to 5 means significant problems.
- "Overall (mean)" is the simple average of all 21 grades. The median is shown too because one outlier lens can move the mean.
- When adding a round, add the new date column and recompute the change column against the round just before it. Also scan each row: a single lens going down while the mean goes up usually means a fix in one area broke something in another.
- Grades are only comparable when the roster is the same. If a reviewer is added, give it a new key and leave its earlier cells as "-". Never rename or reuse a key.
- The detail behind each grade, and what would move it up 1 or 3 points, is in that round's folder, for example [2026-11-19/SUMMARY.md](2026-11-19/SUMMARY.md).

## Log

- **2026-11-17** (commit `4be4a16`, round 1): 21 reviewers, mean 5.57, median 5.5, range 3.5 to 7.5. Lowest: 21-monetization-readiness. Highest: 13-performance. 71 urgent claims were filed and every one went to an independent skeptic: 19 Confirmed, 50 Partly, 2 Refuted, and after re-ranking 13 remained at urgent severity, which the chair merged into 7 distinct fix-now items. Summary: [2026-11-17/SUMMARY.md](2026-11-17/SUMMARY.md).

- **2026-11-19** (commit `e7412c2`, round 2): the same 21 reviewers, mean 6.71, median 6.5, range 5.0 to 8.0. Lowest: 20-product-strategy and 21-monetization-readiness. Highest: 15-security-privacy and 19-responsible-use. Each reviewer re-checked its own round 1 findings against the code rather than the commit log: **226 Fixed, 149 Partly, 157 Open, 12 Regressed** out of 544. All seven round 1 fix-now items are closed in mechanism.

  21 urgent claims were filed by 13 reviewers and every one went to an independent skeptic: **exactly one survived at urgent severity** (round 1: 71 claims, 13 survivors), with 18 narrowed to should-fix and 2 to nice-to-fix. The chair promoted 6 more to fix-now on stated grounds, giving 7 items again.

  The one lens that went **down** is 13-performance, 7.5 to 7.0, on a number it measured itself: `/api/predict` p50 regressed 2.1x, 0.95 ms to 2.01 ms, while `docs/REBUILD_NOTES.md:259` still publishes "p50 0.9 ms". Nothing caught it because the latency assertion asked for in round 1 was never built.

  The defining new failure mode is **built and not wired**: 20 verified instances where a mechanism exists and nothing consumes it. The chair's one-line read: the engineering genuinely improved and the product did not. Summary: [2026-11-19/SUMMARY.md](2026-11-19/SUMMARY.md).

- **2026-11-23** (commit `b500afc`, **not a panel round**): a single adversarial stress test and playtest of the running application, so no reviewer graded anything and no column is added above. 168 malformed API requests produced no HTML error page, no 5xx and no untyped refusal, and 12 concurrent threads wrote 336 ledger rows with none interleaved or truncated. Four findings are ranked broken, nine confusing and seven polish, and one of the four, a zoned `gameDate` that returned the wrong code and leaked a pandas message, was fixed on instruction with three tests. The two that matter most: with the backend down the landing page looks entirely normal and the team picker opens empty, and the project's distinguishing work, above all the measured decision not to ship a probability interval, reaches a visitor nowhere at all. Report: [2026-11-23/STRESS-TEST.md](2026-11-23/STRESS-TEST.md).
