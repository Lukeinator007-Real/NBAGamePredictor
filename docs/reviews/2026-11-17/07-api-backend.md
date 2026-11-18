# Review 07: API and backend engineering

Reviewer lens: backend engineer. Scope: `Back-End/api/app.py` and `Back-End/nba/api/bundle.py`,
plus the serving-path modules they call. Commit 4be4a16 on `main`. Date 2026-11-17.

All findings below were produced by running the Flask test client against the live bundle
`20260908T202607Z_c08071d`. Nothing was written outside this file.

## Grade: 5.5/10

The architecture of this API is correct and I verified the two claims it makes loudest. There is
genuinely zero file IO on the request path (I patched `builtins.open` around one `/api/predict`,
one `/api/teams`, one `/api/model` and one `/api/health` and recorded zero opens), and all 870
ordered matchups return 200 with well formed JSON at a p50 of 1.9ms and p95 of 2.9ms. The error
envelope in `app.py:53` is a real taxonomy with codes and a request id, the fail-fast feature
contract in `bundle.py:38-45` is the right idea in the right place, and `_confidence`
(`app.py:71-84`) measuring distance from the base rate rather than from 0.5 is a piece of honest
engineering most projects get wrong.

What holds it to 5.5 is everything one step off that happy path, and it is not a small set. A
user action available in the shipped UI (ticking every player checkbox) makes the API return
HTTP 200 whose body contains six bare `NaN` tokens, which is not valid JSON, so the browser's
`res.json()` in `usePrediction.js` throws and the panel breaks; the same response claims Denver
is still a 65.6% favourite with its entire shown rotation marked out, and prints the literal
string "nan%" in its explanation prose. I then found ten distinct request shapes that return an
HTML 500 instead of the JSON taxonomy, including a bad `gameDate` string, `overrides` that is not
a dict, and a non-integer player id. There are zero tests touching `app.py` out of 31, which is
exactly why those ten shapes exist. The documented production server (`waitress`, `app.py:14`) is
neither installed in `.venv` nor declared in `config/requirements.txt`, and the startup fail-fast
block only runs under `__main__` (`app.py:316-322`), so a WSGI serve skips the one assertion the
rebuild was built around. These are all input-validation, error-handling and operability defects,
which is squarely this lens, and they are numerous and reproducible.

It is not lower than 5.5 because the model is served correctly for every real matchup, the
train/serve path is single and pure, and the response contract is rich and well organised. It is
not higher because an API that returns 200 with unparseable JSON on a reachable user action, and
HTML 500s on ten malformed bodies, is not yet a production surface.

### What would raise this by 1 point

- `/api/predict` never emits a bare `NaN`, `Infinity` or `-Infinity` token. Checkable: for every
  one of the 30 teams, POST with `homeUnavailable` set to every `person_id` the API returned for
  that side and assert the raw body parses under `json.loads(..., parse_constant=raise)`.
- A registered `@app.errorhandler(Exception)`, `errorhandler(404)` and `errorhandler(405)` so no
  response from any route has `Content-Type: text/html`. Checkable: `GET /api/predict`,
  `DELETE /api/predict`, `GET /api/nope` and `POST /api/health` all return JSON with an
  `error.code`.
- All ten 500-returning bodies listed under "Malformed request bodies return HTML 500" return 400
  or 422 with a JSON `error.code`.
- `waitress` added to `config/requirements.txt` and installed, or the `waitress-serve` line in
  the `app.py` docstring removed.
- A `tests/test_api.py` exists and covers at minimum: missing body, list body, bad team code,
  hostile `gameDate`, non-dict `overrides`, non-integer player id, all-players-out.

### What would raise this by 3 points

- Everything in the 1-point list, plus:
- An explicit `RosterUnavailable` (or equivalent) 422 when a side's projected rotation has zero
  available weight, instead of imputing league parity. Checkable: the all-out request returns a
  non-200 with a named code, and no probability.
- `BUNDLE` loaded eagerly at module import (or behind a lock), so a WSGI serve fails to boot on a
  bad bundle. Checkable: 8 concurrent `/api/health` calls against a cold app call `load_current()`
  exactly once, and `import api.app` with a broken `artifacts/CURRENT` raises rather than
  returning a module.
- `StateBundle.__init__` raises `BundleError` for every failure mode, not just a missing
  directory. Checkable: pointing `CURRENT` at the incomplete bundle
  `artifacts/20260908T201337Z_53ec040` yields a 503 `ModelNotLoaded`, never a 500.
- The bundle's own `feature_spec.json` is validated against `default_spec().to_json()` at load.
  Checkable: editing a `prior`, `lo`, `hi` or `null_policy` in `nba/features/spec.py` makes the
  app refuse to start.
- `MAX_CONTENT_LENGTH` set, and a declared cap on `homeUnavailable`/`awayUnavailable` length.
  Checkable: a 20MB body returns 413, and a 1,000,000-element overrides array returns 400.
- `CORS` restricted to an explicit origin list. Checkable: a request with
  `Origin: https://evil.example` gets no `Access-Control-Allow-Origin` header.
- Request logging on every request (method, path, status, duration, the `request_id` that is
  already minted in `app.py:55`).

## What I looked at

Opened and read in full: `Back-End/api/app.py`, `Back-End/nba/api/bundle.py`,
`Back-End/nba/api/teams.py`, `Back-End/nba/features/state_store.py`,
`Back-End/nba/features/state.py`, `Back-End/nba/features/assemble.py`,
`Back-End/nba/features/spec.py`, `Back-End/nba/explain/contributions.py`,
`Back-End/nba/paths.py`, `Back-End/nba/config.py`, `Back-End/config/requirements.txt`.

Read in part: `Back-End/nba/explain/narrative.py` (em dash grep only),
`Back-End/scripts/refresh_state.py` (CURRENT pointer handling only),
`Front-End/src/hooks/usePrediction.js:40-60` and
`Front-End/src/components/PlayerImpactPanel.js:41-57`, read solely to establish what a server
response costs the client. `docs/ARCHITECTURE_PLAN.md:283` for the API spec the code was written
against.

Ran: the full suite (`31 passed`), and six purpose-written test-client probe scripts covering
malformed bodies, hostile `gameDate` values, `overrides` abuse, every ordered matchup, CORS
preflight, the lazy-init race under 8 threads, request-path IO instrumentation, bundle failure
modes, and latency.

Deliberately not covered: model quality, calibration, feature engineering, training protocol,
leak checks, front-end code quality, documentation accuracy, and the data pipeline. Other
reviewers hold those. I did not run training, the refresh script, or anything that writes.

## Strengths

### No file IO on the request path, verified rather than assumed

- Where: `Back-End/api/app.py:46-50`, `Back-End/nba/api/bundle.py:17-33`,
  `Back-End/nba/features/assemble.py:24-48`
- What and why: I wrapped `builtins.open` with a recording spy and issued one request to each of
  the four routes. Zero files were opened. The old implementation's 0.61s CSV read per request is
  genuinely gone, and `build_matchup_vector` is pure as its docstring claims: it touches no
  module global and no reader. Measured p50 1.9ms, p95 2.9ms over 50 sequential predicts.
- Fix: none needed. Worth a regression test that asserts the zero-open property, since it is the
  single most valuable structural property of this API.

### Every real matchup works and the JSON is clean

- Where: `Back-End/api/app.py:163-306`
- What and why: all 870 ordered pairs of the 30 codes in `nba/api/teams.py:2-10` return 200, and
  none of those 870 bodies contains a `NaN` token. The serving state has no naturally occurring
  NaN in any of `talent`, `std_net`, `avail_share`, `hhi`, `pm_weighted`, `r10_pd`,
  `continuity_norm` or `elo` across all 30 teams, and no team has an empty roster. The default
  path is sound.
- Fix: none needed.

### The fail-fast feature contract is in the right place

- Where: `Back-End/nba/api/bundle.py:38-45`
- What and why: comparing `lr.n_features_in_` against `len(spec.names)` and then the metadata
  `feature_names` list against the live spec names, at load, is the correct guard and it is placed
  where no caller can skip it. This is the assertion that makes the original defect class
  unstartable.
- Fix: none needed, but see "Fail-fast validates feature names only" for what it still misses.

### A real error envelope with a request id

- Where: `Back-End/api/app.py:53-55`, and its use at `app.py:92, 102, 126, 174, 176, 181, 183, 201`
- What and why: a consistent `{"error": {"code", "message", "request_id"}}` shape with distinct
  codes (`ModelNotLoaded` 503, `BadRequest` 400, `UnknownTeam` 404, `FeatureUnavailable` 422) and
  no raw exception text leaked for the cases it covers. I confirmed the client receives exactly
  this for a missing body, an empty body, a self-matchup, an unknown code, a non-JSON
  content type and a malformed JSON body.
- Fix: none needed for these paths.

### Confidence is measured against the base rate, not against 0.5

- Where: `Back-End/api/app.py:71-84`, consumed at `app.py:272-273`
- What and why: the comment is right and the implementation matches it. With `always_home` at
  0.553 (confirmed in the bundle's `metrics.json`), a 58% home pick is correctly reported as a
  lean rather than a strong call. This is the kind of thing that is normally wrong.
- Fix: none, though the four thresholds are hardcoded magic numbers (see Nice to fix).

### Overrides flow through the same aggregation as training

- Where: `Back-End/nba/features/state_store.py:108-125`, `Back-End/nba/features/state.py:34-55`
- What and why: a user "mark out" sets `is_forced_out`, which zeroes `PlayerSlot.weight`, which
  flows through the identical `RosterState.aggregates` the training features used. There is no
  parallel serving arithmetic to drift. The design is right, which is what makes the zero-weight
  edge case below a bug in one place rather than a bug everywhere.
- Fix: see Urgent.

## Urgent (fix now)

### A reachable user action returns HTTP 200 with invalid JSON

- Where: `Back-End/api/app.py:289-294` (and `app.py:146-158`), fed by
  `Back-End/nba/features/state.py:44-46`
- What and why: when every player with nonzero weight on one side is marked out,
  `RosterState.aggregates` returns `float("nan")` for `talent`, `pm_weighted`, `avail_share`,
  `hhi` and `top5_share` (`state.py:44-46`). `app.py:290-291` then does
  `round(home.talent, 2)` and `round(home.avail_share, 3)` with no NaN guard, and
  `_evidence_for` does the same at `app.py:147-152`. `flask.jsonify` serialises these as the bare
  tokens `NaN`, which RFC 8259 does not permit. I measured six such tokens in one 9,431 byte
  response. Python's lenient `json.loads` accepts them; the browser's `JSON.parse` does not, so
  `const body = await res.json()` at `Front-End/src/hooks/usePrediction.js:53` throws and the
  request lands in the hook's catch block as a generic failure.
  This is reachable with no crafted request at all: `PlayerImpactPanel.js:56-57` renders a
  checkbox per player the response lists, and the response lists at most 12 per side
  (`app.py:235`). For 6 of the 30 teams the whole weighted rotation fits in those 12, so ticking
  every visible box is enough. Confirmed for `atl`, `den`, `hou`, `mem` (12 boxes each) and
  `min`, `sac` (10 boxes each).
  Note that `/api/teams:137` already guards exactly this with `talent if talent == talent else
  None`, so the hazard was known in one endpoint and not carried into the other.
- Fix: add a single JSON-safety coercion helper in `app.py` (for example
  `def _n(v, nd=None): return None if v is None or (isinstance(v, float) and math.isnan(v)) else (round(v, nd) if nd else v)`)
  and route every float that reaches `jsonify` through it: `app.py:146-158`, `app.py:260, 264`,
  `app.py:289-294`, and the `players` block at `app.py:237-244`. Belt and braces, also set
  `app.json.allow_nan = False` so any future NaN raises at serialisation time instead of shipping
  silently; add the all-out assertion from the 1-point list as a test.

### An empty rotation is silently imputed to league parity, so the probability barely moves

- Where: `Back-End/nba/features/spec.py:43-52` (the `IMPUTE_PRIOR, 0.0` policies) as consumed by
  `Back-End/nba/features/assemble.py:39-44`, surfaced at `Back-End/api/app.py:203-208, 268-275`
- What and why: `D_talent`, `D_pm`, `D_avail` and `D_hhi` are all `IMPUTE_PRIOR` with prior `0.0`.
  A differential of `0.0` does not mean "unknown", it means "these two teams are exactly equal".
  So when a side's rotation has zero available weight, the model is told the two rosters are
  identically talented and identically available. Measured: Denver at home against the Lakers
  goes from 0.7038 to 0.6555 with its entire shown rotation marked unavailable, and Boston from
  0.6268 to 0.6236. Only `D_n_rot` moves at all, because `n_rot` is `0` rather than NaN
  (`state.py:45`). The explanation makes it worse: the `player_talent` group still reports
  `"favors": "home"` with `logodds` +0.0014, and the generated sentence reads "a nan-point edge to
  Los Angeles Lakers" and "projects nan% of its usual rotation minutes available". The product's
  own `limitations` array promises availability is modelled; here the model has been handed the
  strongest availability signal possible and ignores it, while telling the user it did not.
  This is distinct from the NaN-serialisation bug above: fixing the serialisation would leave a
  confidently wrong number with "nan" prose attached.
- Fix: treat a zero-weight rotation as a refusal, not an imputation. In `app.py` after
  `state_from_dict` at lines 196-197, check `if not (home.avail_share == home.avail_share)` (or
  better, expose an explicit `has_rotation` flag from `RosterState.aggregates`) and return
  `_err("RosterUnavailable", "<team> has no projected rotation left after the players you marked out", 422)`.
  The 422 already exists in the taxonomy and `usePrediction.js:55-56` already renders
  `error.message`, so the user gets a sentence instead of a broken panel. Separately, consider
  capping the UI at "you cannot mark out your whole rotation", but the server must be the
  enforcement point.

### Ten malformed request bodies return an HTML 500 instead of the JSON taxonomy

- Where: `Back-End/api/app.py:170` (`data.get` on a non-dict), `app.py:185-187` (`ov.get` on a
  non-dict), `app.py:193` (`pd.Timestamp(data["gameDate"])`),
  `Back-End/nba/features/state_store.py:115` (`int(x) for x in forced_out`); no
  `@app.errorhandler` is registered anywhere in the file
- What and why: `app.config["PROPAGATE_EXCEPTIONS"]` is `None` and `app.error_handler_spec` is
  empty, so every uncaught exception becomes Werkzeug's HTML 500 page. The `try` at `app.py:189`
  catches only `FeatureUnavailable`. Confirmed 500s, all with
  `Content-Type: text/html; charset=utf-8`:
  JSON list body (`AttributeError: 'list' object has no attribute 'get'`, app.py:171);
  JSON string body (same, on `str`);
  `gameDate: "not-a-date"`; `gameDate: "13-13-2020"`; `gameDate: {"a": 1}`;
  `gameDate: 99999999999999999999`; `gameDate: "275760-01-01"`; `gameDate: true`;
  `overrides: "nope"`; `overrides: [1, 2]`;
  `overrides.homeUnavailable: ["abc"]`; `overrides.homeUnavailable: "abc"`;
  `overrides.homeUnavailable: [null]`; `overrides.homeUnavailable: [{"x": 1}]`.
  The cost is concrete, not theoretical: `usePrediction.js:53` calls `await res.json()` before
  checking `res.ok`, so an HTML body makes the parse throw and the user never sees the status
  code or any message. The server also prints a full traceback with absolute source paths to
  stderr on each one. No stack trace reaches the client (I verified the 500 body is Werkzeug's
  generic page, so there is no leak over the wire), but `docs/ARCHITECTURE_PLAN.md:283`
  specifically promised "unknown 500 with a request_id and no raw exception string" and that
  handler was never written.
- Fix: three changes in `app.py`. (1) After `app.py:170`, add
  `if not isinstance(data, dict): return _err("BadRequest", "body must be a JSON object", 400)`.
  (2) Replace lines 185-193 with validated parsing: require `overrides` to be a dict or absent,
  require each `*Unavailable` to be a list of at most N ints (reject strings, floats, nulls and
  dicts with a `BadRequest` naming the field), and wrap the `gameDate` parse in
  `try: gd = pd.Timestamp(...) except (ValueError, TypeError, OverflowError): return _err("BadRequest", "gameDate is not a valid date", 400)`
  with an explicit `isinstance(data["gameDate"], str)` precondition.
  (3) Register a catch-all that preserves the envelope and logs the real exception server side:
  `@app.errorhandler(Exception)` which logs `exc_info=True` against a minted `request_id` and
  returns that same id to the client with code `InternalError` and no exception text.

## Should fix

### The startup fail-fast does not run under the documented production entry point

- Where: `Back-End/api/app.py:316-322`, `app.py:43-50`, docstring at `app.py:13-16`
- What and why: the bundle validation in `bundle.py:38-45` is only reached through
  `get_bundle()`, and `get_bundle()` is only called eagerly inside the `if __name__ ==
  "__main__"` block. I confirmed that `import api.app` leaves `api.app.BUNDLE` as `None`. So
  under the documented `waitress-serve api.app:app`, the process starts clean and reports itself
  healthy to a supervisor, and a broken model/spec pairing only surfaces as a 503 on the first
  real user request. "Refusing to start" in the `bundle.py:37` comment is not what happens in
  production. This is the one assertion the rebuild was organised around, and it is bypassed by
  the recommended way to run the thing.
- Fix: move the eager load to module scope. Replace the lazy `get_bundle` with a module-level
  `BUNDLE = load_current()` guarded so the failure is loud (let `BundleError` propagate out of
  import so the WSGI server refuses to serve), or keep `get_bundle()` for tests but add an
  unconditional `get_bundle()` call at import time below the route definitions. Keep the
  `__main__` block's friendly `FATAL:` message as a wrapper around the same call.

### `StateBundle` raises non-`BundleError` exceptions, which bypass every 503 handler

- Where: `Back-End/nba/api/bundle.py:20-30`, caught at `Back-End/api/app.py:91, 100, 125, 167`
- What and why: `__init__` only converts a missing directory into a `BundleError`
  (`bundle.py:21-22`). Every other failure escapes as its native type, and the route handlers
  catch `BundleError` only. Confirmed: pointing at `artifacts/20260908T201337Z_53ec040`, which
  really exists in this repo and really is missing `metadata.json`, `metrics.json` and
  `team_state.pkl`, raises `FileNotFoundError`, which becomes an HTML 500 on every route rather
  than a 503 `ModelNotLoaded`. The same happens for a truncated pickle (`UnpicklingError`), a
  malformed `metadata.json` (`JSONDecodeError`), a model without a `logisticregression` step
  (`KeyError` at `bundle.py:38`), and a `CURRENT` file containing junk such as `../..` (also
  confirmed `FileNotFoundError`). An operator who half-copies an artifact directory gets a 500
  storm with no indication that the model is the problem.
- Fix: wrap the body of `StateBundle.__init__` so every failure is re-raised as
  `BundleError(f"bundle {build_id} is unusable: {type(e).__name__}: {e}") from e`, covering
  `OSError`, `pickle.UnpicklingError`, `EOFError`, `json.JSONDecodeError`, `KeyError` and
  `AttributeError`. In `load_current` (`bundle.py:64-68`), also validate the `CURRENT` text
  against something like `^[A-Za-z0-9_.-]+$` before using it as a path component, so a stray
  pointer file cannot escape `artifacts/`.

### Zero tests exercise the API

- Where: `Back-End/tests/` (`test_assemble.py`, `test_ids.py`, `test_no_leakage.py`,
  `test_train_serve_parity.py`); `Back-End/api/app.py` has no test file
- What and why: 31 tests pass and not one of them constructs a Flask test client. That is the
  direct cause of the fourteen 500-returning request shapes above: nothing ever sent this API a
  body it did not like. For a project whose entire rebuild narrative is "the old API returned
  constant output and nobody noticed", the serving surface being the only untested layer is the
  sharpest gap in the repo from this lens.
- Fix: add `Back-End/tests/test_api.py` with a session-scoped `app.test_client()` fixture. Cover,
  at minimum: the four happy routes; the response contains no `NaN` (assert with
  `json.loads(raw, parse_constant=...)` so the test is strict, not lenient like a plain
  `r.json`); every malformed shape listed in the Urgent finding returns 4xx with
  `Content-Type: application/json`; `GET /api/predict` and an unknown path return JSON;
  `p(A@B) + p(B@A)` is stable across repeated calls; and a single predict runs with zero
  `builtins.open` calls.

### The global `BUNDLE` is lazily initialised with no lock, and the dev server is threaded

- Where: `Back-End/api/app.py:43-50`
- What and why: `if BUNDLE is None: BUNDLE = load_current()` is a textbook check-then-act race. I
  replaced `load_current` with a counting wrapper and fired 8 concurrent `/api/health` requests
  against a cold app: `load_current()` was called 8 times, not 1. Each call unpickles
  `model.pkl`, `calibrator.pkl` and `team_state.pkl` and parses a 30KB `metrics.json`, and each
  one reassigns the module global while other in-flight requests hold a different instance. This
  is live in the only runnable configuration today, because `Flask.app.run` defaults
  `threaded=True` (`app.py:323`), and it would be live under waitress too, which is
  multi-threaded by default. Nothing is corrupted (the loaded objects are effectively immutable
  and `state_from_dict` never mutates `b.teams`), so the cost is a burst of duplicated work and
  memory on cold start plus an unpredictable `build_id` in concurrent responses, not wrong
  answers. But the module docstring at `app.py:9` states "the artifact bundle is loaded ONCE at
  startup", and that is false as written.
- Fix: eager module-level load (see the fail-fast finding), which removes the race entirely. If a
  lazy path must be kept for tests, guard it with a `threading.Lock()` and re-check inside the
  lock.

### `waitress` is documented as the production server but is neither installed nor declared

- Where: `Back-End/api/app.py:13-16`, `Back-End/config/requirements.txt:1-8`,
  `docs/ARCHITECTURE_PLAN.md:72`
- What and why: the module docstring and the architecture plan both tell the operator to run
  `waitress-serve --port=5000 api.app:app`, and the plan says "serve behind waitress, never Flask
  debug". `waitress` does not appear anywhere in `config/requirements.txt`, and
  `importlib.util.find_spec("waitress")` in `Back-End/.venv` returns `None`. Following the
  documented instruction fails with a command-not-found. The only path that actually works today
  is `python api/app.py`, which is the Flask development server (`app.py:323`) with its
  single-process, unsupervised, no-access-log behaviour. Also note `api/` has no `__init__.py`, so
  `api.app:app` resolves only as an implicit namespace package and only when the process is
  started from `Back-End/`.
- Fix: add `waitress>=3.0.0` to `config/requirements.txt`, install it, and add a one-line
  `Back-End/scripts/serve.py` (or a documented exact command including the required working
  directory) so there is a single blessed way to start the service. If waitress is not actually
  wanted, delete the claim from `app.py:13-16` rather than leaving an instruction that fails.

### CORS reflects any origin

- Where: `Back-End/api/app.py:41`
- What and why: bare `CORS(app)` applies `Access-Control-Allow-Origin` to every route. Confirmed:
  an `OPTIONS` preflight with `Origin: https://evil.example` returns 200 with
  `Access-Control-Allow-Origin: https://evil.example`, and a `POST` with that origin returns 200
  with the same reflected header. Since `app.run` binds `127.0.0.1` (`app.py:323`), this is not
  remotely reachable, but any web page the user visits can have their browser POST to
  `http://localhost:5000/api/predict` and read the full response. I am deliberately not calling
  this urgent: there is no authentication, no cookie, no credential and no private data, so what
  leaks is public basketball statistics plus the fact that the user runs this app. The cost is
  real but small; the fix is one line, which is why it belongs here rather than in Nice to fix.
- Fix: `CORS(app, resources={r"/api/*": {"origins": ["http://localhost:3000"]}})`, with the origin
  list read from an environment variable so a future deployment does not have to edit code. Also
  worth setting `allow_credentials=False` explicitly.

### No request size or overrides length limit

- Where: `Back-End/api/app.py:40` (no `MAX_CONTENT_LENGTH` set), `app.py:185-191`
- What and why: `app.config["MAX_CONTENT_LENGTH"]` is `None`. I sent a 20MB JSON body and got a
  200 after 80ms of parsing. Separately, `overrides.homeUnavailable` is iterated by
  `state_store.py:115` with no length check: measured 2.2ms for an empty array, 5.8ms at 10,000
  entries, 59.6ms at 200,000 and 306.5ms at 1,000,000. A single-digit number of concurrent
  requests of that shape saturates the server's threads. On a localhost tool this is not an
  attack surface worth losing sleep over, but it is also 30 seconds of work to close, and an
  oversized body today is a memory spike rather than a clean 413.
- Fix: `app.config["MAX_CONTENT_LENGTH"] = 64 * 1024` in `app.py` near line 40 (the largest
  legitimate body is well under a kilobyte), and reject `*Unavailable` arrays longer than the
  roster cap (say 30) with a `BadRequest` during the validation added in the Urgent fix. Add a
  `413` handler so the limit returns the JSON envelope.

### 404 and 405 responses escape the error taxonomy as HTML

- Where: `Back-End/api/app.py` (no `errorhandler(404)` / `errorhandler(405)`), routes at
  `app.py:87, 97, 121, 163, 309`
- What and why: confirmed `GET /api/predict` and `DELETE /api/predict` return 405 and
  `GET /api/nope` returns 404, all with `Content-Type: text/html; charset=utf-8`. `POST
  /api/health` likewise 405. A client that reasonably assumes a JSON API (and
  `usePrediction.js:53` does assume exactly that) cannot read these. `/` at `app.py:309-313`
  advertises the endpoint list but not the methods, so a client discovering the API from the root
  response has no way to know `/api/predict` is POST-only except by getting an HTML 405.
- Fix: register `errorhandler(404)` and `errorhandler(405)` returning `_err("NotFound", ...)` and
  `_err("MethodNotAllowed", ...)`. Extend the root payload at `app.py:311-313` to list method and
  path per endpoint, which is also the cheapest possible API documentation.

### Fail-fast validates feature names only, not the feature semantics that are also bundled

- Where: `Back-End/nba/api/bundle.py:38-45`; the unused `feature_spec.json` sits in the same
  artifact directory; `spec_hash` is written at `Back-End/nba/train/run_training.py:122`
- What and why: the two load-time checks cover the feature count and the ordered list of names.
  Nothing covers the fields that actually change what the served vector contains. Each
  `Feature` in `nba/features/spec.py:40-59` carries a `null_policy`, a `prior`, a `lo` and a
  `hi`, and `assemble.py:39-46` applies all four. Change `D_talent`'s `prior` from `0.0` to
  `5.0`, or its clip from `(-15, 15)` to `(-30, 30)`, and both assertions still pass while the
  deployed model silently receives different inputs than it was trained on. That is the same
  train/serve skew class the rebuild exists to prevent, just one level down. Two things make this
  an easy fix rather than a design problem: the bundle already contains `feature_spec.json` with
  exactly those fields (I read it: `{"name": "D_talent", "null_policy": "IMPUTE_PRIOR", "prior":
  0.0, "lo": -15, "hi": 15, ...}`) and `bundle.py` never opens it; and `metadata.json` already
  carries a `spec_hash`, which nothing anywhere verifies. The stored hash is also only
  `sha256("|".join(spec.names))` (`run_training.py:122`), so even if it were checked it would add
  nothing over the existing name comparison. Separately, `contributions()` indexes
  `meta["scaler_mean"][n]` and `meta["coefficients"][n]` per feature name
  (`contributions.py:50-58`) outside any `try`, so a scaler/spec key mismatch would be a 500 on
  every predict rather than a refusal to load.
- Fix: in `StateBundle.__init__`, load `feature_spec.json` and compare it field for field against
  `default_spec().to_json()`, raising `BundleError` on any difference. Widen `spec_hash` in
  `run_training.py:122` to hash the full `spec.to_json()` and verify it at load, which makes the
  check one line instead of a deep comparison. While there, assert
  `set(meta["scaler_mean"]) == set(meta["scaler_scale"]) == set(meta["coefficients"]) ==
  set(spec.names)` and that `metadata.json` contains every key the routes dereference
  (`model`, `feature_names`, `coefficients`, `train_window`, `state_as_of`, `notes`, `intercept`),
  so a thin bundle fails at load rather than on a user's request.

## Nice to fix

### `request_id` is minted and then thrown away

- Where: `Back-End/api/app.py:55`
- What and why: every error response carries a fresh `uuid4().hex[:12]`, but it is never logged
  anywhere, never correlated to anything, and never attached to a successful response. A user who
  reports "I got request_id a1b2c3d4e5f6" cannot be helped, because that string exists only in
  their browser. The id is pure decoration today, and `docs/ARCHITECTURE_PLAN.md:283` intended it
  as the handle for diagnosing a 500.
- Fix: mint the id once per request in a `before_request` hook onto `flask.g`, have `_err` read
  it, log it on every response with method, path, status and duration, and include it in the
  `meta` block of the success payload at `app.py:247-256`.

### No request logging at all

- Where: `Back-End/api/app.py` (no `logging` import, no `app.logger` call anywhere)
- What and why: the only server-side output is Werkzeug's default access line in dev and an
  unformatted traceback on a 500. There is no record of which matchups were requested, how long
  they took, or how often an error fired. For a single-user local tool that is survivable, but it
  also means the p50 I measured cannot be confirmed in real use, and the 500s found here would
  have been invisible to the operator.
- Fix: configure `logging.basicConfig` at import with a format that includes the request id, and
  add an `after_request` hook logging one structured line per request. Keep it to stdout so it
  works the same under the dev server and waitress.

### Non-integer and unknown player ids in `overrides` are silently coerced or ignored

- Where: `Back-End/nba/features/state_store.py:115`, called from `Back-End/api/app.py:190-197`
- What and why: `int(x)` turns `1.5` into `1`, so `homeUnavailable: [1.5]` returns a cheerful 200
  having marked out player id 1 (confirmed). An id that matches nobody on the roster, for example
  `999999999`, also returns 200 with nothing marked out and nothing in the response saying so
  (confirmed). The response's `players[].status` field (`app.py:243`) is the only signal, and a
  client that sent a wrong id has to diff the array to discover its request was partly ignored.
- Fix: in the validation added for the Urgent finding, require `isinstance(x, int)` and not
  `bool`, rejecting floats and strings with a `BadRequest`. Then echo the resolution: add
  `"overrides_applied": {"home": [...], "away": [...], "ignored": [...]}` to the response `meta`
  block so a mismatch is visible rather than silent.

### `_confidence` thresholds and the baseline fallback are unexplained literals

- Where: `Back-End/api/app.py:71-84`, and the fallback at `app.py:230`
- What and why: `0.03`, `0.08` and `0.15` are the boundaries between `coin_flip`, `lean`, `clear`
  and `strong`, and that tiering drives user-facing language. They are not in
  `nba/config.py` with the project's other tunables, and nothing records how they were chosen.
  Separately, `hold.get("always_home", 0.55)` hardcodes a fallback that differs from the real
  measured 0.553 in the bundle; if `metrics.json` ever lacked the key, `edge_over_baseline` and
  every confidence tier would shift silently rather than failing.
- Fix: move the three thresholds into `nba/config.py` beside the other constants with a comment
  on their basis. Drop the `0.55` default and let a missing `always_home` be a `BundleError` at
  load, since the bundle validation is the right place to insist the metrics are complete.

### API-served prose contains em dashes, against the project's own rule

- Where: `Back-End/nba/explain/narrative.py:36, 70, 79, 90`
- What and why: the explanation sentences the API returns to the user contain four em dashes, for
  example `production (Game Score per 36) U+2014 a 2.31-point edge to ...`. The repo treats "no em
  dashes" as a project rule for its own documents; the shipped product copy, which is the text a
  user actually reads, does not follow it. I observed these strings in a live `/api/predict`
  response body, so they are user-facing, not comments.
- Fix: replace the four with commas, colons or parentheses. Cheap, and it makes the rule true
  everywhere rather than only in the docs.

## Improvements to existing systems

### `/api/health` reports healthy without proving the model can predict

- Where: `Back-End/api/app.py:87-94`
- What and why: health returns `{"status": "healthy", "model_loaded": true}` as soon as the
  bundle object exists. It never calls `predict_proba`, never checks the Platt calibrator, and
  never reports how stale the state is. A bundle that loads but whose model raises on a real
  vector would pass health and fail every predict. And since the bundle loads lazily
  (`app.py:46-50`), the very first `/api/health` is also what triggers the load, so health is
  doing double duty as a boot step.
- Fix: run one canned matchup through the full path at load time (two fixed team ids, no
  overrides) and assert the result is finite and in `(0, 1)`. Have `/api/health` report
  `build_id`, `state_as_of`, the age of that state in days, and the latency of a probe predict.
  That turns health into something a supervisor can act on.

### Expose the staleness of the serving state as a first-class field, not only as prose

- Where: `Back-End/api/app.py:296-305` and `app.py:249`
- What and why: `state_as_of` is in `meta`, and the fourth `limitations` string restates it as
  "Team state is as of 2025-12-07 ...". A client wanting to warn "this prediction is 345 days
  stale" has to parse a date out of a sentence or diff `state_as_of` against its own clock. The
  API knows the number and does not report it. Given the snapshot is nearly a year behind today,
  this is the single most useful number the response could add.
- Fix: add `"state_age_days"` and a `"staleness"` enum (`fresh` / `stale` / `very_stale`) to the
  `meta` block, computed server side from `state_as_of`. Keep the prose, but let the client act
  on the number.

### Skip the planned LRU cache, and record why

- Where: `docs/ARCHITECTURE_PLAN.md:283` ("Add an LRU capped at 2,000 entries keyed on
  (build_id, home_id, away_id, date, overrides_hash) ... Target p50 under 15ms"),
  `Back-End/api/app.py:163-306`
- What and why: the plan called for a cache and the code does not have one, which could read as
  an unfinished item. It should not. I measured p50 1.9ms and p95 2.9ms with no cache, which beats
  the plan's own 15ms target by almost an order of magnitude, and `overrides_hash` would make the
  key space unbounded in practice while the hit rate on a single-user tool is near zero. Adding
  it would introduce a stale-after-refresh failure mode (see the reload endpoint below) in
  exchange for nothing measurable.
- Fix: no cache. Strike the LRU line from `ARCHITECTURE_PLAN.md` (or mark it "measured
  unnecessary: p50 1.9ms uncached") so a future reader does not implement it out of obligation.
  If `/api/predict` ever grows an expensive step, revisit with a measurement first.

### Keep the fuzzy branch in `resolve` or delete it, but decide deliberately

- Where: `Back-End/nba/api/bundle.py:52-61`
- What and why: `_by_code` is populated with both the bare team name and the "City Name" form
  (`bundle.py:47-50`), and `_resolve` in `app.py:64-68` only ever passes values from
  `CODE_TO_NAME`, all 30 of which hit the exact-match dict. The `for key, tid in
  self._by_code.items(): if key.endswith(" " + s)` loop at lines 58-60 therefore never fires on
  the current call path. I probed it directly and it behaves sensibly (`Blazers` resolves,
  `ers` and `s` and `""` all return `None`), so this is not a bug. But it is an unexercised
  ambiguity engine: it returns the first dict-order match, so if the serving state ever contained
  two franchises sharing a name suffix, the winner would depend on insertion order.
- Fix: either delete the loop and rely on the exact dict (my preference, since the single caller
  cannot reach it), or keep it and make it deterministic: collect all matches, return a hit only
  when exactly one exists, and raise on ambiguity. Add a test either way so the decision is
  recorded.

### Register routes through a factory so tests and WSGI share one construction path

- Where: `Back-End/api/app.py:24` (`sys.path.insert`), `app.py:40-41` (module-level `app`),
  `app.py:316-323`
- What and why: `app` is a module-level singleton with a `sys.path` mutation above the imports,
  and the plan at `docs/ARCHITECTURE_PLAN.md:283` describes loading the bundle "ONCE in
  create_app()", which does not exist. Today a test cannot construct an app with a deliberately
  broken bundle to assert the 503 path without monkeypatching module globals (which is exactly
  what I had to do to measure the init race). The `sys.path.insert` also means the import only
  works from certain working directories, which is why `waitress-serve api.app:app` is
  position-dependent.
- Fix: add `def create_app(bundle=None)` that builds the Flask app, loads or accepts a bundle,
  registers the routes and the error handlers, and returns it; keep `app = create_app()` at
  module scope for WSGI. Replace the `sys.path.insert` with a minimal `Back-End/pyproject.toml`
  or a `Back-End/api/__init__.py` plus running from a known root.

## New things to add

### A bundle reload endpoint, so the refresh seam actually reaches a running server

- Where: `Back-End/scripts/refresh_state.py:78-80` writes a new `CURRENT` pointer;
  `Back-End/api/app.py:43-50` reads `CURRENT` exactly once per process
- What and why: `refresh_state.py` exists as the incremental update seam and atomically repoints
  a `CURRENT` file. A running API will never notice. There is no reload route, no file watcher and
  no TTL, so after a refresh the operator must remember to restart the server, and nothing in the
  response tells a user they are looking at pre-refresh state. The refresh machinery and the
  serving machinery currently do not meet.
- Fix: add `POST /api/admin/reload` that calls `load_current()` into a local variable, validates
  it (the same `StateBundle` checks already run at construction), and only then swaps the global
  under a lock, so a bad new bundle leaves the old one serving. Return the old and new `build_id`.
  Gate it on a shared secret read from the environment, or bind it to loopback only, since it is
  the one state-changing route in the API.

### A contract test that the response shape the front end reads cannot drift

- Where: the boundary between `Back-End/api/app.py:246-306` and
  `Front-End/src/hooks/usePrediction.js`, `Front-End/src/components/*.js`
- What and why: the predict response is a large nested object (`meta`, `matchup`, `probability`,
  `explanation.groups[].{sentence,evidence}`, `players[]`, `rotation`, `limitations`) and five
  front-end components index into it by key. Nothing on either side pins the shape. A renamed key
  in `app.py` is a blank panel in the browser with no test failure anywhere, and the NaN bug in
  the Urgent section is a live example of the server shipping something the client cannot consume
  with both sides passing their own checks.
- Fix: add a JSON Schema (or a small `pydantic` / `dataclass` response model) for the predict
  payload, assert every response against it in `tests/test_api.py`, and check in a golden
  response fixture for one fixed matchup so a shape change shows up as a diff.

### A `/api/predict/batch` route, or an explicit decision not to have one

- Where: `Back-End/api/app.py:163`
- What and why: at 1.9ms per prediction with the bundle resident, the natural next product
  question ("show me today's whole slate", "rank all 870 matchups") currently costs the client N
  round trips with N debounced fetches. The server is already doing the expensive part once.
  This is not a defect, it is the obvious affordance the current design has earned and has not
  exposed.
- Fix: accept a list of up to, say, 32 matchups in one POST, returning an array of per-matchup
  results with per-item errors rather than failing the whole batch, and reusing the same
  validation helpers as the single route. If this is out of scope, say so in the plan so the next
  reader does not re-derive it.

## Notes for the next review

- The six specific teams whose shown rotation can be fully marked out through the UI are `atl`,
  `den`, `hou`, `mem`, `min`, `sac`. If the NaN fix lands, re-run those six plus the all-30 sweep,
  and assert strictly (`json.loads(raw, parse_constant=...)`), not with `r.json`, because
  Python's parser accepts `NaN` and will hide a regression that the browser would not.
- The `players` array is capped at 12 per side (`app.py:235`) with no flag in the response saying
  it was truncated. That cap is the only reason the other 24 teams are not reachable by UI
  toggles. If the cap is ever raised, the NaN path becomes reachable for all 30 teams, so the two
  changes are coupled. Worth a comment in the code to that effect.
- All 500s I found are reachable only by sending a body the current front end does not send. The
  front end is not the threat model here; a future second client, a curl in the README, or a
  renamed field is.
- Latency measured on this machine with the test client, so it excludes HTTP and WSGI overhead:
  p50 1.9ms, p95 2.9ms over 50 predicts, bundle already warm. Treat those as a floor, not a
  served-latency number, and re-measure through waitress once waitress exists.
- One cross-lane observation for whoever holds docs and metrics: the bundle's `metrics.json`
  reports `brier` as 0.2145, while the review brief and `docs/REBUILD_NOTES.md` state 0.2153.
  `/api/model` (`app.py:112-115`) serves the bundle's number, so whichever is right, the API and
  the documentation currently disagree about a published figure. I did not investigate which is
  correct.
- I did not test behaviour under waitress, because waitress is not installed. The `BUNDLE` race
  and the startup fail-fast findings were verified against the Flask test client and by direct
  inspection of the import path, and the thread-count behaviour under waitress is inferred from
  its documented defaults rather than observed.

## Independent verification

Method: the three claims were re-tested against commit 4be4a16 by loading
`Back-End/api/app.py` in process with the real bundle (`artifacts/CURRENT` =
`20260908T202607Z_c08071d`, 30 teams) and driving it through Flask's test client, which runs
with `app.testing` False and so reproduces production exception handling. Byte-level checks on
the response bodies used a regex for bare `NaN` tokens plus a strict `json.loads` with
`parse_constant` raising. `Back-End/tests/` was run as given: 31 passed. No file other than this
report was modified.

### Claim 1: a reachable user action returns HTTP 200 with invalid JSON

Verdict: Confirmed. Corrected severity: should fix (a close call against urgent, reasoning below).

Every technical assertion held up under attempts to break it.

- POST `/api/predict` with `{homeTeam: den, awayTeam: lal, overrides: {homeUnavailable: <the 12
  person_ids the same response lists for the home side>}}` returns status 200,
  `Content-Type: application/json`, body length 9434 bytes (the claim said 9431, an immaterial
  difference), containing exactly 6 bare `NaN` tokens. Strict parsing fails with
  `ValueError: const NaN`.
- The 6 tokens sit where the claim said they would: `explanation.groups[].evidence.home_hhi`,
  `evidence.home` for `player_talent` and for `availability` (`app.py:147-152`), and all three of
  `rotation.home.talent`, `rotation.home.minutes_hhi`, `rotation.home.availability_share`
  (`app.py:289-294`). The cause is `RosterState.aggregates` returning `float('nan')` at
  `Back-End/nba/features/state.py:44-46` once `sw <= 0`, and `round(nan, 2)` returning `nan`
  rather than raising.
- Reachability is exactly as narrowed in the claim, which I checked rather than took on trust.
  Roster sizes from the bundle are min 10, sac 10, atl 12, den 12, hou 12, mem 12, and 13 to 16
  for the other 24 teams. Since `app.py:235` lists at most 12 per side and
  `PlayerImpactPanel.js:56-57` renders one checkbox per listed player, ticking every visible box
  drives `sw` to 0 for precisely those 6 teams of 30. The claim's team list is correct.
- Browser rejection is real: running `JSON.parse('{"a":NaN}')` under node throws
  `SyntaxError: Unexpected token 'N'`. `Response.json()` is specified as `JSON.parse`, so
  `await res.json()` at `usePrediction.js:53` does throw.
- The asymmetry the claim points at is real: `/api/teams` guards the identical hazard at
  `app.py:137` with a `talent == talent` self-comparison that maps NaN to None, and
  `/api/predict` does not.

What I could refute, and what it changes:

- The claim's phrase "the panel breaks" is not what happens. The `SyntaxError` is caught at
  `usePrediction.js:60-63`, where `err.name` is not `AbortError`, so the hook sets the fixed
  string "Could not reach the prediction service. Is the backend running on port 5000?".
  `setData` is never called, so `App.js:71` renders that red alert while the previous successful
  prediction stays on screen underneath. The real failure mode is therefore a misdiagnosed error
  banner plus a stale probability displayed next to checkboxes that say every player is out, not
  a blank or crashed panel. That is arguably worse than described in one respect (the stale
  number looks current) and better in another (the user is visibly warned something failed).
- I tried hard to widen the trigger and could not. All 870 ordered matchups with no overrides
  return 200 with zero `NaN` or `Infinity` tokens. `/api/teams` is clean. Marking out exactly one
  player, tested for every roster player on all 30 teams, never produces a `NaN` token. The
  defect requires zeroing a side's entire weighted rotation, which needs 10 to 12 deliberate
  clicks on one of 6 teams.

Severity call: this is a shipped feature path (`PlayerImpactPanel.js:81` invites the user to tick
Out) that returns a 200 with a JSON content type and a body that is not JSON, so it does qualify
as something broken that looks like it works. Against urgent: no wrong probability is presented
as correct without an accompanying error banner, and the trigger is an extreme that no ordinary
session reaches. I land on should fix, at the top of that list, and I would fix it together with
claim 2 since they share one trigger.

### Claim 2: an empty rotation is silently imputed to league parity

Verdict: Partly. Corrected severity: should fix.

The mechanism is confirmed exactly, one of the two measurements is not, and the user-facing cost
is overstated for today's build.

Confirmed:

- `spec.py:43-52` marks `D_talent`, `D_pm`, `D_avail` and `D_hhi` as `IMPUTE_PRIOR` with prior
  0.0, and `assemble.py:39-44` substitutes that prior for NaN. I dumped the Denver all-out feature
  vector: `D_talent 0.0000`, `D_pm 0.0000`, `D_avail 0.0000`, `D_hhi 0.0000`, `D_n_rot -8.0000`,
  with `D_elo 70.5652` and `D_std_net 7.8069` unchanged. So the only rotation signal that survives
  is depth, because `n_rot` is 0 rather than NaN at `state.py:45`, exactly as claimed.
- Denver at home against the Lakers: 0.7038 to 0.6555, matching the claim to four decimals. Two
  further cases I added: min 0.6816 to 0.6187, sac 0.3873 to 0.3659.
- The explanation output degrades as described. The `player_talent` group still reports
  `favors: home` with logodds +0.0014, and the sentences read "a nan-point edge to Los Angeles
  Lakers" and "projects nan% of its usual rotation minutes available versus 88.2% for Los Angeles
  Lakers". Both reproduce verbatim.

Refuted or narrowed:

- The Boston measurement is misattributed. Boston's bundle roster holds 14 players while the API
  lists 12, so ticking every box the UI shows leaves two players with weight and the prediction
  moves 0.6268 to 0.0813, a 54.5 point drop. The model responds very strongly there. The claimed
  0.6236 only appears when a crafted request names all 14 roster ids, which the front end cannot
  send. So "Boston from 0.6268 to 0.6236" is not an example of "its entire shown rotation marked
  unavailable". Via the UI the imputation is reachable on the same 6 teams as claim 1, and on any
  other team only through a hand-built request.
- "Surfaced at app.py:203-208 and 268-275" is true of the payload but not of the rendered product.
  Every zero-weight response is the same response that carries 6 bare `NaN` tokens, so it never
  parses in a browser. Today the user sees claim 1's error banner, never the misleading 0.6555 or
  the "nan-point" sentence. Claim 2 is latent behind claim 1, and becomes user-visible precisely
  when claim 1 is fixed by coercing NaN to null. The two must be fixed in one change, and the
  claim-1 fix alone would make this worse rather than better.
- "The probability barely moves" is loose. Measured moves are 4.8, 6.3 and 2.1 points. Small
  against the truth for a team with no available players, which is near zero, but not static.

The proposed 422 `RosterUnavailable` refusal is a sound fix and would resolve both claims on this
path at once. I did not independently assess whether 422 or a null-and-caveat response is the
better product choice.

### Claim 3: malformed request bodies return an HTML 500 instead of the JSON taxonomy

Verdict: Partly. Corrected severity: should fix.

The backend behaviour is confirmed and is in fact slightly broader than claimed. The stated cost
to the user is refuted.

Confirmed:

- `app.error_handler_spec` is an empty defaultdict and `app.config['PROPAGATE_EXCEPTIONS']` is
  `None`, both read at runtime. Grepping the project for `errorhandler` returns hits only inside
  `.venv/Lib/site-packages`, never in `Back-End/`. The `try` at `app.py:189` catches only
  `FeatureUnavailable`.
- 14 of 15 malformed bodies I sent returned status 500 with `Content-Type: text/html`: JSON list
  body and JSON string body (AttributeError on `data.get`, `app.py:171`); `gameDate` of
  `not-a-date`, `13-13-2020`, `{"a":1}`, `99999999999999999999`, `275760-01-01` and `true`
  (`app.py:193`); `overrides` of `"nope"` and `[1,2]` (`app.py:185-187`); and `homeUnavailable` of
  `["abc"]`, `"abc"`, `[null]` and `[{"x":1}]` (TypeError at
  `Back-End/nba/features/state_store.py:115`). The one case that behaves correctly is a body that
  is not JSON at all, which `get_json(silent=True)` turns into `{}` and which then returns a
  proper JSON 400.
- `docs/ARCHITECTURE_PLAN.md:283` does promise "unknown 500 with a request_id and no raw exception
  string" as part of the error taxonomy, and no such handler exists. That is a real unmet
  commitment in the build spec.

Refuted:

- No user action can reach any of these branches. `App.js:20-23` builds `overrides` as
  `{homeUnavailable: forcedOut.home, awayUnavailable: forcedOut.away}`, both arrays of integer
  `person_id` values taken from the API's own response, and `usePrediction.js:43-52` posts only
  `{homeTeam, awayTeam, overrides}`. The front end never sends `gameDate` at all, and cannot send
  a non-integer id, a string `overrides`, or a non-object body. So the claim's stated cost, that
  "the user never sees the status or any message", does not occur in the product. The cost is to
  any other API consumer and to debuggability, which is a smaller and different cost.
- There is no information disclosure. Each 500 body is Werkzeug's generic 265 byte page and I
  confirmed programmatically that none contains the string "Traceback". The claim already conceded
  this, and it holds.
- `request.get_json(silent=True)` at `app.py:170` is more defensive than the surrounding code
  suggests, so the unparseable-body case the claim did not list is the one case already handled.

Worth noting for the owner, because it supports all three claims: `Back-End/tests/` contains no
API test module at all (`test_assemble.py`, `test_ids.py`, `test_no_leakage.py`,
`test_train_serve_parity.py`, plus `__init__.py` and `conftest.py`). The 31 passing tests never
issue a request, which is why a 200 carrying invalid JSON and 14 unhandled 500s both survived to
this commit. A single test module that walks all 30 teams with a strict JSON parse, and asserts
that malformed bodies come back as JSON, would have caught every one of these.
