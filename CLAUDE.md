# CLAUDE.md

**Read the "Start here" section of `HANDOFF.md` first, before anything else in this repo.**
It carries the current state, how to run and test, the standing rules and the traps. Update
it before you finish any chunk of work: refresh "Start here" if anything changed, and add a
log entry of 3 to 5 lines.

## The rules that are easy to break

- **No em dashes, and no double hyphen used as punctuation.** Code, comments, docs, UI strings.
- **Never write to `Back-End/data/raw` or `Back-End/data/processed`.** They are the owner's
  input data, gitignored, 366 MB, and not reproducible from this repo. Read them freely.
  `Back-End/nba/paths.py` enforces this and you should not work around it.
- **Never move, rename or delete files without Luke's explicit sign-off.** Propose first:
  from, to, why. Deletes go to the Recycle Bin, never permanent.
- **Opening the holdout requires a pre-registered entry in `docs/HOLDOUT-LEDGER.md`,**
  written before the code exists: the change, falsifiable hypotheses, and a decision rule.
  Measure on the validation block first. Never widen a target to fit a result.
- **Say what was measured.** If a number is in a document, something should be able to check
  it. `Back-End/tests/test_docs_truth.py` does this for most of the docs and it works; do not
  weaken it to make a change land.

## How to run and verify

```
scripts\start_backend.bat      # 127.0.0.1:5000, run this one first
scripts\start_frontend.bat     # localhost:3000
```

Backend tests from `Back-End`: `.venv\Scripts\python.exe -m pytest -q`. Front end from
`Front-End`: `npx react-scripts test --watchAll=false`. Use the venv interpreter by absolute
path; the global one has no pytest. PowerShell 5.1 has no `&&`, so use `;`.

## Spending credits well

Save by default, spend where it matters.

- One topic per chat. When the topic changes, say so and suggest a fresh chat.
- Routine work: do it directly with targeted tool calls. Read only the lines you need, prefer
  page text over screenshots, batch small edits.
- Reading across many files: hand it to ONE read-only subagent on Sonnet, or Haiku for a
  simple search, with a tight brief and a short report. You make the decisions and the edits.
- Live bugs, real data, launches, security: spend what it takes, including a second opinion.
  If it will cost more than a couple of dollars, say the rough cost in one line first.
- No review panels or fan-out research unless Luke asks or it is clearly worth it.

## Where the detail lives

- `HANDOFF.md` current state, next steps, traps, and the log.
- `docs/HOLDOUT-LEDGER.md` every holdout opening, its hypotheses and its result.
- `docs/DATA-PROVENANCE.md` where the data came from and what is still unknown about its terms.
- `docs/PROJECT_STRUCTURE.md` the file-by-file map.
- `docs/reviews/SCORECARD.md` the review rounds, with the detail in the dated folders.
- `README.md` and `START_HERE.md` the public-facing description and the measured figures.
