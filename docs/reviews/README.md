# NBA Game Predictor review panel

This folder holds the results of the **NBA Game Predictor review panel**: a fixed group of 21 expert reviewers (run as Claude agents) who each look at the whole project through one lens, grade it out of 10, and list what to fix urgently, what to fix next, what would be nice, improvements to existing systems, and new things to add. Every urgent claim is then checked by an independent skeptic, briefed to refute rather than confirm, before it reaches the summary.

The point is to re-run the same panel after each batch of fixes, so the grades show whether the project is moving in the right direction, and whether a fix in one area made another lens worse.

## What is in here

```
docs/reviews/
  README.md          This file: what the panel is and how to run it
  SCORECARD.md       Running grade table, one column per round
  2026-11-17/        One folder per round, named by date
    01-...md to 21-...md   Each reviewer's full report, with verification appended
    SUMMARY.md             The chair's merged summary for that round
```

Start with the newest round's `SUMMARY.md`, then `SCORECARD.md` for the trend.

## The roster

Keep this exact roster and these keys every round so grades line up. Add new lenses only with a new number at the end; never rename or reuse a key.

| Key | Role | Focus |
|---|---|---|
| 01-model-validation | ML validation scientist | Walk-forward protocol, holdout discipline, calibration fitting, metric correctness, honesty of reported numbers |
| 02-feature-engineering | Feature pipeline engineer: point-in-time correctness and train/serve skew | Point-in-time correctness, shift and expanding discipline, train/serve skew, imputation policy |
| 03-sports-analytics | Basketball analytics expert | Basketball validity: are these the right features, Elo configuration, what signal is missing |
| 04-statistics-uncertainty | Statistician | Calibration measures, significance claims, sample sizes, how uncertainty reaches the user |
| 05-data-pipeline-integrity | Data integrity engineer | Joins, era boundaries, schema drift, reproducibility, the read-only guard on source data |
| 06-architecture-code-org | Senior software architect | Module structure, the single-builder discipline, layering, docs accuracy, testability |
| 07-api-backend | Backend engineer | Flask contracts, error taxonomy, input validation, concurrency, latency, fail-loud behaviour |
| 08-frontend-code | React engineer (front end code audit) | React and MUI code quality, hooks, request races, state handling, dependency risk |
| 09-ux-onboarding | UX and interaction designer | First run, comprehension, information architecture, error and empty states |
| 10-visual-design | Visual and GUI designer | Hierarchy, type, spacing, charts, the team colour system, finish |
| 11-accessibility | Accessibility auditor, WCAG 2.2 AA | WCAG 2.2 AA: keyboard, screen reader, contrast, SVG alternatives, targets, reduced motion |
| 12-qa-testing | QA and reliability engineer | Test coverage, failure modes, edge cases, bugs found by running the code |
| 13-performance | Performance engineer | Pipeline cost, startup, per-request latency, memory, bundle size |
| 14-devops-release | DevOps, build and release engineer | Build and run, dependency pinning, artifact promotion and rollback, reproducibility, CI |
| 15-security-privacy | Security and privacy reviewer | Pickle deserialisation, Flask config, CORS, dependency supply chain, data handling, secrets |
| 16-casual-fan | Persona: new casual NBA fan | Persona: new casual NBA fan who has never heard of Elo or log odds |
| 17-stats-savvy-fan | Persona: analytics-literate fan | Persona: analytics-literate fan who will interrogate the model |
| 18-group-chat-user | Weekly user who checks the slate and shares picks with friends (repeat-use, shareability and track-record lens) | Persona: weekly user who shares picks with friends and wants a track record |
| 19-responsible-use | Responsible use and gambling-harm auditor | Honest communication and gambling-harm avoidance in a probability product |
| 20-product-strategy | Product manager and strategist | Who this is for, core loop, first-session value, what to build next |
| 21-monetization-readiness | Monetization and store readiness reviewer | Hosting cost, multi-user readiness, data licensing, regulatory exposure, minimum sellable version |

Reviewers 01 to 15 are craft and technical lenses, 16 to 19 are user personas, and 20 to 21 are business and product.

## Erratum, round 1

The brief given to all 21 reviewers quoted the holdout Brier score as **0.2153**. The live
artifact bundle says **0.2145**. The wrong figure came from `docs/REBUILD_NOTES.md`, which had
been stale since the September rebuild, and it reached the reviewers through the shared context
block. Nothing in any finding depends on the difference, and no grade or verdict changes.

The reports in `2026-11-17/` are left exactly as written, because they are the record of what was
actually said. The number is corrected in `REBUILD_NOTES.md`, in `README.md`, and in
`Back-End/tests/test_docs_truth.py`, which now fails if the documented metrics and the shipped
bundle ever disagree again.

## Grading scale

| Grade | Meaning |
|---|---|
| 10 | Best in class |
| 8 to 9 | Strong with minor issues |
| 6 to 7 | Solid with clear gaps |
| 4 to 5 | Significant problems |
| 2 to 3 | Seriously broken |
| 1 | Unusable |

Half points are allowed. Every grade must come with a reason and with what would raise it by 1 point and by 3 points, so the next round can check whether those things happened.

## Report format (each reviewer)

Each report covers, in order: grade and why (with what would raise it by 1 and by 3), what I looked at, strengths, urgent (fix now), should fix, nice to fix, improvements to existing systems, new things to add, and notes for the next review. Each finding gives what, where (file and line), why it matters, and the fix. No em dashes (project rule).

After the reviewers finish, an independent skeptic checks each urgent finding against the code and appends an `## Independent verification` section with a verdict of Confirmed, Partly or Refuted, the evidence, and a corrected severity that may be lower than urgent.

## Reviewer conduct rules

- Read-only. A reviewer may read any file, grep, run `git log`, and run the pytest suite. A reviewer may not edit, move, rename or delete any file except its own report, may not run training or `scripts/refresh_state.py` (both write to `data/` and `artifacts/`), may not commit or push, and may not print any secret.
- Evidence over vibes. Every claim cites `file:line`. A claim that cannot be located in the code does not go in the report.

## How to run the next round

1. Ask Claude: **"re-run the NBA Game Predictor review panel"**. Point it at this README so it uses the same roster, keys, scale and report format.
2. Reviewers write to a new folder, `docs/reviews/<YYYY-MM-DD>/`, using the same file names (`01-model-validation.md` and so on). Note the commit hash being reviewed.
3. In a round after the first, each reviewer also re-checks every one of its own previous findings and marks it Fixed, Partly, Open or Regressed, with evidence.
4. Update `SCORECARD.md` with a new column and recompute the change column.
