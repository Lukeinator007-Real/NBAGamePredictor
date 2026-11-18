# NBA Game Predictor review scorecard

Running grade tracker for the NBA Game Predictor review panel. One column per review round. Reviewer keys never change, so rows line up across rounds. Grades are out of 10 (see the scale in [README.md](README.md)).

| Key | Role | 2026-11-17 (`4be4a16`) | Change vs last round |
|---|---|---|---|
| 01-model-validation | ML validation scientist | 6.0 | n/a (first round) |
| 02-feature-engineering | Feature pipeline engineer: point-in-time correctness and train/serve skew | 5.5 | n/a (first round) |
| 03-sports-analytics | Basketball analytics expert | 6.5 | n/a (first round) |
| 04-statistics-uncertainty | Statistician | 6.0 | n/a (first round) |
| 05-data-pipeline-integrity | Data integrity engineer | 5.5 | n/a (first round) |
| 06-architecture-code-org | Senior software architect | 6.5 | n/a (first round) |
| 07-api-backend | Backend engineer | 5.5 | n/a (first round) |
| 08-frontend-code | React engineer (front end code audit) | 6.0 | n/a (first round) |
| 09-ux-onboarding | UX and interaction designer | 5.5 | n/a (first round) |
| 10-visual-design | Visual and GUI designer | 5.5 | n/a (first round) |
| 11-accessibility | Accessibility auditor, WCAG 2.2 AA | 5.5 | n/a (first round) |
| 12-qa-testing | QA and reliability engineer | 5.5 | n/a (first round) |
| 13-performance | Performance engineer | 7.5 | n/a (first round) |
| 14-devops-release | DevOps, build and release engineer | 4.5 | n/a (first round) |
| 15-security-privacy | Security and privacy reviewer | 6.5 | n/a (first round) |
| 16-casual-fan | Persona: new casual NBA fan | 5.0 | n/a (first round) |
| 17-stats-savvy-fan | Persona: analytics-literate fan | 6.0 | n/a (first round) |
| 18-group-chat-user | Weekly user who checks the slate and shares picks with friends (repeat-use, shareability and track-record lens) | 4.0 | n/a (first round) |
| 19-responsible-use | Responsible use and gambling-harm auditor | 6.0 | n/a (first round) |
| 20-product-strategy | Product manager and strategist | 4.5 | n/a (first round) |
| 21-monetization-readiness | Monetization and store readiness reviewer | 3.5 | n/a (first round) |
| **Overall (mean)** | | **5.57** | n/a (first round) |
| **Median** | | **5.5** | n/a (first round) |
| **Change vs last round** | | n/a (first round) | |

## How to read this

- Each cell is that reviewer's grade for that round. Higher is better. 6 to 7 means solid with clear gaps, 4 to 5 means significant problems.
- "Overall (mean)" is the simple average of all 21 grades. The median is shown too because one outlier lens can move the mean.
- When adding a round, add the new date column and recompute the change column against the round just before it. Also scan each row: a single lens going down while the mean goes up usually means a fix in one area broke something in another.
- Grades are only comparable when the roster is the same. If a reviewer is added, give it a new key and leave its earlier cells as "-". Never rename or reuse a key.
- The detail behind each grade, and what would move it up 1 or 3 points, is in that round's folder, for example [2026-11-17/SUMMARY.md](2026-11-17/SUMMARY.md).

## Log

- **2026-11-17** (commit `4be4a16`, round 1): 21 reviewers, mean 5.57, median 5.5, range 3.5 to 7.5. Lowest: 21-monetization-readiness. Highest: 13-performance. 71 urgent claims were filed and every one went to an independent skeptic: 19 Confirmed, 50 Partly, 2 Refuted, and after re-ranking 13 remained at urgent severity, which the chair merged into 7 distinct fix-now items. Summary: [2026-11-17/SUMMARY.md](2026-11-17/SUMMARY.md).
