# Security posture

This document says what this project is, what it trusts, and what is actually
exposed. It is deliberately not a list of reassurances. Where something is weak,
it is named here, with the file it lives in, so that the next change to it is a
decision rather than an accident.

Everything below was checked against the tree, most recently on 2026-11-18.
Nothing in it is aspirational. That promise went stale once: this file carried
an encumbrance the project had already removed, and a dependency risk the
project had already fixed, for as long as nothing re-read it. So the promise is
now partly enforced rather than only stated. `Back-End/tests/test_docs_truth.py`
asserts that every repository path named here exists, and that a short list of
retired strings does not come back.

## What this is

A single user application that runs on one laptop.

- The API is Flask, bound to `127.0.0.1` with `debug=False`
  (`Back-End/api/app.py`, the `app.run` call at the end of the file). It is
  never exposed to a network.
- There are no accounts, no login, no sessions, no cookies and no roles. There
  is nothing to authenticate, because there is one user and the only client is a
  development server on the same machine.
- There is no payment handling of any kind, and no third party payment,
  analytics, logging or error reporting service.
- There is no personal data. The application stores nothing about who is using
  it. There is no profile, no history, no identifier and no telemetry, so there
  is nothing for anyone to request, export or have deleted.
- There are no secrets. No API key, token, password or connection string exists
  in the tree or in its git history, because nothing the application talks to
  requires one.
- There is no outbound network traffic from the back end. A grep over the
  tracked Python outside the test suite finds no `requests`, `urllib`, `httpx`,
  `socket` or `subprocess` use, and no `eval` or `exec`. The front end calls
  exactly one host, the local API (`Front-End/src/hooks/usePrediction.js`), and
  `reportWebVitals()` is called with no callback (`Front-End/src/index.js`), so
  it measures and sends nothing.

## What it trusts, and what it does not

Trusted:

- The local filesystem, and the user's own files under `Back-End/data`.
- The artifact bundle under `Back-End/artifacts`, which is loaded at startup.
  It is now checksummed text rather than pickles, so the trust assumption is
  that the numbers in it are the intended numbers, not that running its code is
  safe. See risk 1 below for what that change was and what is left of it.

Not trusted:

- Request bodies. Team codes are validated against a thirty entry allowlist
  (`Back-End/nba/api/teams.py`), the request body is capped at 64 KB
  (`MAX_CONTENT_LENGTH` plus an explicit content length check in
  `Back-End/api/app.py`), and error handlers for 404, 405, 413, every
  `HTTPException` and every uncaught `Exception` return a JSON envelope rather
  than a Werkzeug HTML page.
- Browser origins. CORS is an allowlist of four loopback origins with an
  `NBA_API_CORS_ORIGINS` environment override (`Back-End/api/app.py`), not the
  reflect anything default.
- Input CSV columns. The single read point uses explicit column allowlists and
  raises on upstream drift (`Back-End/nba/ingest/readers.py`).

Protected from this codebase itself:

- `Back-End/data/raw` and `Back-End/data/processed` are the user's originals and
  are read only forever. `Back-End/nba/paths.py::assert_writable` raises on any
  write inside them, it is called from every feature stage and from the refresh
  seam, and it uses resolved parent containment rather than a string prefix, so
  it is correct on Windows and does not mistake `data/raw_backup` for
  `data/raw`. Tests enforce it, including for the data manifest script.

## The real risks, named

Three things were named when this document was written. The first is fixed, the
second is mostly fixed, and the third stands. Each entry says what was done,
because a closed risk is worth more as a record than as a deletion, and each
says what is left, because that is the part a reader using this as a checklist
should act on. None of them is remotely exploitable while the app stays on
loopback. All of them become serious the moment anything is shared or exposed.

### 1. The serving bundle was pickles, and the pickles were committed. FIXED

This was the project's largest real attack surface and it is closed. The
original finding, and what was actually done about it, both belong here,
because the residue is the part that still needs reading.

**What it was.** `Back-End/nba/api/bundle.py` loaded three pickle files at
startup: `model.pkl`, `calibrator.pkl` and `team_state.pkl`. Unpickling
executes code by design, so loading a bundle was equivalent to running whatever
that bundle contained, and all three were tracked in git through a negation in
`.gitignore`, which is what made a fresh clone able to serve at all. Anyone who
could change those files, or persuade the owner to pull a branch containing
their version, got code execution at the next start. Worse, the CI workflow
runs on `pull_request` and deliberately exercises the bundle gated tests, so a
pull request that swapped a pickle had its code run on the GitHub runner.
Nothing verified any of it before loading.

**What was done, in two steps.** First, `Back-End/nba/bundle_format.py` added a
checksummed, pickle free text bundle: `model.json` carries the coefficients,
the intercept, the scaler parameters and the Platt pair, `team_state.json`
carries the serving state, both under a format marker, a version and a payload
checksum, and both fail closed on a mismatch. `bundle.py` prefers them. Parity
against the pickled path was measured on every one of the 435 real team pairs
in the committed bundle, with vectors built by the production builder: worst
case 1.665e-16 on the served probability, which is one ulp at 0.5.

Then, with the JSON path proven, the pickles went:

- `nba/train/run_training.py` no longer writes them. The build emits
  `model.json`, `team_state.json`, `feature_spec.json`, `metadata.json` and
  `metrics.json`, and nothing pickled.
- The `.gitignore` negations are gone and the fourteen tracked `.pkl` files
  were removed from the working tree and the index in commit `84cb35c` on
  2026-11-18. A clean clone now holds a complete bundle as text, and the full
  suite ran against it at the time: 426 of 444 tests executing with no raw data
  present. The suite has grown since; `docs/REBUILD_NOTES.md` carries the
  current count.
- `Back-End/tests/test_suite_honesty.py` asserts, on the source, that the
  trainer cannot write a pickled bundle again and that no required bundle file
  is a pickle. A required pickle is a pickle every clone has to hold, which is
  how these came to be committed in the first place.

**Gone from the tree, not from history, and that is a decision.** Said plainly,
because "were removed" reads as "are gone" and they are not. Verified on
2026-11-18, against a build since superseded by holdout opening 6:
`git show 881b498:Back-End/artifacts/20261118T162425Z_c08071d/model.pkl`
still returns a live `sklearn.pipeline` opcode stream; the fourteen removed
paths are 11 distinct blobs totalling 123,023 bytes; and both `881b498` and
`84cb35c` are ancestors of `origin/main`, so every clone has them. Rewriting
history was considered and rejected. A `filter-repo` would change every commit
SHA after the first pickle commit, and `docs/reviews/` cites roughly twenty of
those SHAs, so the rewrite would silently invalidate this project's own evidence
trail in order to purge 120 KiB of its own model weights, which ship as JSON
anyway. The exposure that matters is a pickle some loader will read on the next
start, not a blob nothing in the tree points at. Anyone who does decide they
need the history clean should know that the cost is the review record, and
choose it deliberately rather than discover it.

**What remains, deliberately.** `bundle.py` still READS the three pickles when
a build directory has no `model.json`, so that a build made before the text
format, or one trained locally and never converted, still loads and a rollback
by pointer flip keeps working. That path is an unverified format and it says so:
taking it prints three warning lines naming the files, stating that a pickle
carries no checksum and that unpickling executes whatever the file contains, and
giving the `python -m nba.bundle_format convert` command. No bundle in the
repository takes that path. The residual exposure is therefore a local file a
person put there themselves, not a file that arrives over a pull request, and
the next change to make is to delete the fallback once no retained build needs
it.

Current position, as of 2026-11-18: that read path is still present in
`Back-End/nba/api/bundle.py`. Once it is deleted, no code path in this
repository can load a pickle at all, and the blobs still in history become
inert data rather than a format the application knows how to execute. This
paragraph is the thing to re-read after that change lands, because it is the
only place that states the fallback exists.

One measured cost of the removal, stated because it is a real loss: the five
tests that scored the text bundle against the pickled one are gated on a
pickled bundle being present, so they now skip everywhere. The parity number
above was measured before the pickles were removed and cannot be re-measured in
CI. The end of run report names those skips rather than hiding them.

**Bundle provenance, partly closed.** `metadata.json` still carries no checksum
of its sibling files, but the two JSON documents each carry their own payload
checksum and the reader verifies it. What `metadata.json` now also carries is a
fingerprint of the INPUT data: per input file the size, the modification time,
the row count and the SHA-256, recorded at build time
(`nba/train/run_training.py::build_data_fingerprint`, which uses
`Back-End/scripts/data_manifest.py`). At load, `bundle.py` compares the size and
the modification time, which is one `stat()` per file and reads no content,
and warns naming any file that no longer matches. It never refuses, and a build
made before the fingerprint existed loads in silence. The hash is recorded
rather than rechecked on purpose: the fingerprinted inputs are about 346 MB, so
re-hashing them at every process start would add seconds to each one to
re-derive a number that only moves when the size or the modification time does.
A content edit that preserves both is the case the recorded hash exists to
settle, on demand.

### 2. A fresh install did not reproduce a tested set of dependencies. MOSTLY FIXED

**What it was.** `Back-End/config/requirements.txt` was a list of open `>=`
floors with no ceilings, no lockfile and no hashes, so two installs a month
apart resolved to different trees and the set that was actually tested was
recorded nowhere. One floor had already had to be raised past a known advisory,
`flask-cors>=4.0.2`, which is exactly the failure mode that shape creates: the
constraint permitted a vulnerable version and nothing noticed until someone
looked. Worse, `scripts/install_dependencies.bat` fell back to
`pip install flask flask-cors pandas numpy scikit-learn pytest` with no
constraints at all when the requirements install failed, so a single failure
silently converted a constrained install into a completely unpinned one.

**What was done**, in commit `27584fc` on 2026-11-18.

- `Back-End/config/requirements.txt` is now six exact pins and nothing else:
  `Flask==3.1.3`, `flask-cors==6.0.5`, `pandas==3.0.5`, `numpy==2.5.3`,
  `scikit-learn==1.9.0`, `waitress==3.0.2`. There is no open floor left in it,
  and the advisory case is pinned at `flask-cors==6.0.5` rather than floored at
  4.0.2.
- That file is serving only. `Back-End/config/requirements-train.txt` includes
  it and adds `xgboost==3.4.1`, `matplotlib==3.11.1` and `seaborn==0.13.2`, so
  a deployment installs the serving file alone and skips them.
- `scripts/install_dependencies.bat` has no unconstrained fallback. Lines 5 to
  10 are a comment that says so and says why, and a missing requirements file
  now stops the script with an error naming the file to restore.

**What is left, and it is the part a reader should act on.**

- `Back-End/config/requirements-dev.txt` still carries one open floor,
  `pytest>=8.0`, and its header still describes the open floor style as this
  project's default, which the serving file is no longer an example of.
- There are no hashes and no lockfile on the Python side, so a pinned version
  is still trusted by name rather than by digest.
- There is no dependency audit in CI. `.github/workflows/ci.yml` installs the
  two requirements files and runs `npm ci`, and nothing in it runs `pip-audit`
  or `npm audit`, so a new advisory against a pinned version is a discovery
  rather than a failing build.

The front end is in better shape: `Front-End/package-lock.json` is tracked, CI
installs with `npm ci`, and `scripts/fix_npm_errors.bat` no longer deletes the
lockfile. One leftover: `axios` is declared in `Front-End/package.json` and
imported by nothing under `Front-End/src`, so it is install surface for no
benefit.

### 3. It is not hardened for anything but loopback, and should not be exposed

The absence of authentication is not a bug at `127.0.0.1` with one user. It
becomes one the instant the bind address changes. Binding to `0.0.0.0` so that a
phone on the same network can use the app, or putting it behind a tunnel, hands
every device on that network an unauthenticated API. Do not do it as a
convenience.

There is also no rate limiting. The serving path is fast and does no file I/O
per request, so this is not a practical concern on loopback, but it is one of
the things that would have to exist first.

## Before putting this in front of anyone else

Treat this as the gate, in roughly this order.

1. ~~**Make the bundle pickle free**~~. DONE, 2026-11-18. The bundle is
   checksummed JSON, nothing writes a pickle, and no `.pkl` file is tracked.
   What is left is to delete the pickle READ fallback in
   `Back-End/nba/api/bundle.py` once no retained build needs it, and to record
   a SHA-256 per bundle file in `metadata.json` so the bundle's own files are
   verifiable as a set and not only one document at a time.
2. ~~**Pin the dependencies** with exact versions, and remove the unconstrained
   fallback in `scripts/install_dependencies.bat`~~. DONE, 2026-11-18, in
   `27584fc`. What is left is hashes or a lockfile on the Python side, the one
   remaining open floor in `Back-End/config/requirements-dev.txt`, and a
   dependency audit step in CI (`pip-audit` and `npm audit`) so a new advisory
   is a failing build rather than a discovery. See risk 2 above.
3. **Decide what a second user means.** If the answer is more than one person on
   one machine, then authentication, a CORS allowlist for the real origin, a
   request rate limit and a body size limit per route are all prerequisites, not
   improvements. The body size limit already exists.
4. **Do not change the bind address** without doing item 3 first. If the
   intention is only to reach it from another device on a private network, a
   tunnel or an authenticated reverse proxy in front of an unchanged loopback
   bind is the safer shape.
5. **Serve the front end as a build**, not through the React development server,
   and the API through `waitress` rather than the Flask development server. Both
   are already declared and documented.
6. **Re-read the data and trademark position.** `docs/DATA-PROVENANCE.md`
   records what is and is not known about where the input CSVs came from. The
   artwork half of this gate is closed: the thirty team logo SVGs and the league
   wordmark were removed on 2026-11-18 in commit `0754e3d`, and
   `Front-End/public/assets/` now holds `app-mark.svg` and nothing else. What
   remains open is the thirty team names in `Back-End/nba/api/teams.py` and the
   thirty brand colours the interface renders as fills. Public distribution of
   the application is a different question from publishing the code, and that
   document, section 5, is where the open questions live.

## The gambling helpline the app prints, and when it was last checked

The app shows a problem gambling helpline on every screen, so the number has to
be right, and until now nothing outside a code comment said anyone had looked.

- **Checked on 2026-11-18**, by loading `https://ncpgambling.org/help-treatment/`
  in a browser. That is the exact URL
  `Front-End/src/components/WhatThisIs.js:46` links to. The page loaded and
  published the National Problem Gambling Helpline as **1-800-MY-RESET** for
  call, text and chat. The keypad mapping of `MY-RESET` is 697-3738, which is
  the number printed at `WhatThisIs.js:45`.
- **The number changed during 2025.** `1-800-GAMBLER` was reclaimed by New
  Jersey and is not the NCPG national line any more. It must not come back into
  this interface.
- **What is and is not pinned.** `Front-End/src/App.test.js` asserts the link's
  `href`. A test cannot check a live page without reaching the network, which
  nothing in this repository does, so the number itself is held by a dated
  manual check, which is this entry. Anyone can repeat it in thirty seconds by
  opening the URL above. Re-check it, and update the date here, whenever this
  text is touched.

## Reporting something

There is no security team, no monitoring and no response time commitment here.
This is one person's project.

If you find a problem, open an issue on the repository, or use GitHub's private
vulnerability reporting if the owner has enabled it for this repository. Please
do not include anything sensitive of your own in a public issue.

There is no user data in this application, so there is no breach notification
obligation to anyone and nothing to delete on request. If that ever stops being
true, this document is wrong and must be rewritten before the change ships.
