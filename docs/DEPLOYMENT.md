# Deploying this: one process, one origin, one URL

**Nothing in this repository has ever been deployed.** This document is the
steps, not a record. Nobody has run them end to end against a real host, and
the point at which that stops being true is a line in `HANDOFF.md`, not a
sentence here.

It exists because the 2026-11-23 stress test asked what it would take to make
the project reachable, and the honest answer turned out to be short. The code
changes it needed are done. What is left is a host, a decision about the data
licence, and ten minutes.

---

## What the shape is

One Python process serves both halves.

```
            https://your-host/            ->  Front-End/build/index.html
            https://your-host/static/...  ->  the built JavaScript and CSS
            https://your-host/api/...     ->  the Flask API
```

That is one origin, so there is no CORS to configure, no second port to keep
free, and the deep link the share button produces names the host the reader is
already on. `Back-End/api/app.py` serves the build at `/` whenever
`Front-End/build/index.html` exists and falls back to the JSON route list when
it does not, so a bare-API deployment still works and so does a checkout that
has never been built.

The route list that used to live at `/` is at `/api/routes`. The front end
reads it there to discover optional endpoints.

## What does NOT ship

`Back-End/data/raw` and `Back-End/data/processed` are 366 MB and **are not
needed to serve**. The tracked bundle under `Back-End/artifacts/` is checksummed
JSON, and the serving path does not import scikit-learn at all, which the stress
test verified by blocking every `sklearn` import through `sys.meta_path` and
still getting a 200.

So the image is: a slim Python base, the four runtime dependencies in
`Back-End/config/requirements.txt` plus `waitress`, the `Back-End/artifacts`
directory, `Back-End/api` and `Back-End/nba`, and `Front-End/build`.

---

## The steps

### 1. Build the front end

From `Front-End`:

```
npm ci
npm run build
```

Set `PUBLIC_URL` to the real origin first if you want link previews to carry
the card image as an absolute URL:

```
set PUBLIC_URL=https://your-host
npm run build
```

Unset, `og:url` and `og:image` are relative. Most previewers resolve those
against the page they fetched; some will not, and fall back to a text card,
which is what the page had before the card existed. Nothing else in the
application depends on this variable.

`Front-End/build` is gitignored. It is a build product, so it is built on the
host or in the pipeline rather than committed.

### 2. Check the bundle before serving it

From `Back-End`:

```
.venv\Scripts\python.exe -m nba.bundle_format check
```

This verifies the checksummed artifact without starting a web server. The API
also validates at import, so `NBA_API_EAGER_BUNDLE=1` (the default) makes a
broken bundle refuse to start rather than surfacing as a 503 on somebody's
first click.

### 3. Run it

`gunicorn` needs `fcntl` and does not run on Windows, so the documented server
is waitress:

```
waitress-serve --port=5000 api.app:app
```

Behind a TLS terminator in anything public. The password below is HTTP Basic,
which is only as private as the transport.

### 4. Turn the gate on

Both of these are **off unless set**, so local development is unchanged and the
whole test suite sees the ungated behaviour.

```
set NBA_API_PASSWORD=something-long-and-not-reused
set NBA_API_RATE_LIMIT=60
```

| Variable | Effect when set | Default |
|---|---|---|
| `NBA_API_PASSWORD` | Every request needs HTTP Basic credentials. A browser prompts for them. | off |
| `NBA_API_USERNAME` | Requires this username beside the password. | any username accepted |
| `NBA_API_RATE_LIMIT` | Requests per minute per client address. A batch is charged for the matchups it carries. | off (no limit) |
| `NBA_API_TRUSTED_PROXY` | Read the client address from `X-Forwarded-For`. Set this **only** behind a proxy that overwrites the header. | off |
| `NBA_STATIC_DIR` | Serve the built front end from here instead of `Front-End/build`. | `Front-End/build` |
| `NBA_API_CORS_ORIGINS` | Comma-separated allowlist, for a split deployment only. | localhost 3000 and 5000 |
| `NBA_PREDICTION_LEDGER` | `0` turns off the served-prediction ledger in `Back-End/logs/`. | on |
| `NBA_SCHEDULE_SERVING` | **Leave off.** The schedule store exists and its serving path is deliberately not wired up. | off |

Why the rate limit is a prerequisite rather than a nicety: the stress test
measured `POST /api/predict/batch` returning **625 KB for 32 matchups in
116 ms**. Public and unthrottled, that is a cheap way for somebody to make a
hosting bill interesting. The limiter charges a batch for what it serves rather
than counting it as one request, because a limit on request *count* that prices
625 KB the same as 19.8 KB bounds the wrong quantity.

Why the password is the honest default for this particular project: see the
licensing section below.

### 5. Check it answers

```
curl -u any:your-password https://your-host/api/health
```

`build_id` in that response is what proves which bundle is live. A stale
process serving old code silently is the trap that has bitten this project more
than any other, and this is the one thing that detects it.

---

## What the gate is, and is not

`Back-End/nba/api/gate.py` is one process's own front door, not a security
product, and it says so at the top of the file.

- The password is a **single shared secret over HTTP Basic**. Behind TLS it is
  fine for a portfolio link. In front of plain HTTP it is readable by anything
  on the path.
- The rate limit is **per process and in memory**. Two processes behind a load
  balancer each allow the full rate, and a restart forgets everything. For this
  project, which is one small process, that is the right amount of machinery.
- `X-Forwarded-For` is **ignored unless `NBA_API_TRUSTED_PROXY` is set**,
  because the header is caller-supplied and trusting it by default would let
  anyone reset their own counter by inventing an address. Behind a real proxy
  you must set it, or every request counts against the proxy and the limit
  applies to all of your visitors together.

---

## The thing to decide before the URL exists

**The data licence is the real blocker, and it is not a technical one.**

`docs/DATA-PROVENANCE.md` records that NBA.com's Section 9(vii) prohibits a
database of comprehensive, regularly updated statistics without consent, which
is why NBA.com was ruled out as a feed for this project in the first place. A
public deployment serves derived team state, per-player career Game Score per
36 and player names through `/api/teams`, `/api/model` and every prediction.

Whether the upstream licence permits publishing those derivations is an **open
question**. It should be answered before the URL is public, not after.

A password is the legitimate middle path and is why the gate above exists: a
hiring manager can be given a URL and credentials without the content being
published to the world. **Answer the licensing question before taking the
password off.**

Two smaller things that also change with reach, both recorded in the stress
test rather than solved here:

- The state snapshot ends 2025-12-07. Locally that is a declared limitation
  with a good disclosure. On a public URL a reader who does not read carefully
  sees an NBA site showing last season and judges harder. The landing page now
  opens on a worked example, so the staleness sentence is on the first screen
  rather than behind two dropdowns, which is most of what can be done about it
  without a data refresh.
- Gambling-adjacent exposure grows with reach. The disclaimers and the NCPG
  helpline are unconditional and above the fold, and
  `Front-End/src/App.test.js` asserts they are **visible** and not merely
  present, specifically so that a later tidy-up cannot quietly collapse them.

---

## Checked and not checked

| | |
|---|---|
| The static handler, the route-list move, the password and the limiter | covered by `Back-End/tests/test_api_static.py` and `test_api_gate.py` |
| The built bundle served by Flask, loaded in a browser | done once, by hand, on this laptop at `127.0.0.1:5000` |
| Any real host, any TLS terminator, any container | **never done** |
| The licensing question | **not answered** |
