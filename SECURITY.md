# Security posture

This document says what this project is, what it trusts, and what is actually
exposed. It is deliberately not a list of reassurances. Where something is weak,
it is named here, with the file it lives in, so that the next change to it is a
decision rather than an accident.

Everything below was checked against the tree at the commit that added this
file. Nothing in it is aspirational.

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
  See the pickle section below, because this is the one trust assumption that is
  doing real work.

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

Three things are true today and are worth stating plainly. None of them is
remotely exploitable while the app stays on loopback. All of them become serious
the moment anything is shared or exposed.

### 1. The serving bundle is pickles, and the pickles are committed

`Back-End/nba/api/bundle.py` loads three pickle files at startup:
`model.pkl`, `calibrator.pkl` and `team_state.pkl`. Unpickling executes code by
design, so loading a bundle is equivalent to running whatever that bundle
contains. Those three files are now tracked in git through a negation in
`.gitignore`, which is what makes a fresh clone able to serve at all, and this
repository is hosted on GitHub. Whether it is public is not something the
checkout can prove; the review round that commissioned this document recorded it
as public. If it is private, the first consequence below is bounded by whoever
has access, and nothing else here changes.

Two consequences follow:

- Anyone who can change those files in the repository, or who can persuade the
  owner to pull a branch containing their version, achieves code execution the
  next time the API starts. That is a code review question, not a network
  question, and it is now the project's largest real attack surface.
- The CI workflow (`.github/workflows/ci.yml`) runs on `push` and on
  `pull_request` and deliberately exercises the bundle gated tests, which means
  it unpickles those files. A pull request that modifies a pickle therefore runs
  its code on the GitHub runner. The workflow holds no secrets and requests
  `contents: read` only, which bounds the damage to the runner, but the
  execution itself is real.

Nothing verifies the files before loading them. `metadata.json` carries the
coefficients, the feature spec hash and the training window, but no checksum of
any bundle file, so a modified pickle is indistinguishable from the intended one
at load time.

The fix is already specified elsewhere in the project and is not hard: write
the bundle as JSON. `metadata.json` already contains the coefficients, the
intercept and the scaler parameters, the Platt calibrator is used only for two
scalars, and the serving state is plain ints, floats, strings, lists and dicts.
A JSON bundle makes a tampered artifact a data problem instead of a code
execution problem. Until that lands, recording a SHA-256 per bundle file in
`metadata.json` and verifying before load is the cheap mitigation.

### 2. A fresh install does not reproduce a tested set of dependencies

`Back-End/config/requirements.txt` is a list of open `>=` floors with no
ceilings, no lockfile and no hashes, so two installs a month apart resolve to
different trees, and the set that was actually tested is recorded nowhere. One
floor has already had to be raised past a known advisory
(`flask-cors>=4.0.2`), which is exactly the failure mode this creates: the
constraint permitted a vulnerable version and nothing noticed until someone
looked.

Worse, `scripts/install_dependencies.bat` falls back to
`pip install flask flask-cors pandas numpy scikit-learn pytest` with no
constraints at all when the requirements install fails, so a single failure
silently converts a constrained install into a completely unpinned one.

The front end is in better shape: `Front-End/package-lock.json` is tracked, CI
installs with `npm ci`, and `scripts/fix_npm_errors.bat` no longer deletes the
lockfile. One leftover: `axios` is declared in `Front-End/package.json` and
imported by nothing under `Front-End/src`, so it is install surface for no
benefit.

The fix is to pin the Python side with `==` to the versions that were actually
tested, with hashes, and to split a serving requirements file that does not pull
`xgboost`, `matplotlib` or `seaborn` into the runtime environment. That change
has to land together with a verified reinstall and a green test suite, which is
why it has not been folded into a documentation commit.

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

1. **Make the bundle pickle free**, or verify a recorded SHA-256 for every
   bundle file before loading it. Anything that loads another party's artifact
   must not be a pickle.
2. **Pin the dependencies** with exact versions and hashes, and remove the
   unconstrained fallback in `scripts/install_dependencies.bat`. Add a
   dependency audit step to CI (`pip-audit` and `npm audit`) so a new advisory
   is a failing build rather than a discovery.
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
   records what is and is not known about where the input CSVs came from, and
   the fact that the front end ships thirty NBA team logos and the league
   wordmark. Public distribution of the application is a different question from
   publishing the code, and that document is where the open questions live.

## Reporting something

There is no security team, no monitoring and no response time commitment here.
This is one person's project.

If you find a problem, open an issue on the repository, or use GitHub's private
vulnerability reporting if the owner has enabled it for this repository. Please
do not include anything sensitive of your own in a public issue.

There is no user data in this application, so there is no breach notification
obligation to anyone and nothing to delete on request. If that ever stops being
true, this document is wrong and must be rewritten before the change ships.
