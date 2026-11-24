import { useEffect, useState } from 'react';
import { readTrackRecord } from '../lib/trackRecord';
import { readCoverage } from '../lib/coverage';
import { API_URL } from '../lib/apiBase';

/** Routes already known to serve something else. Never probed for a record. */
const KNOWN = ['/', '/api/routes', '/api/health', '/api/model', '/api/teams',
  '/api/predict'];

/**
 * Where the service lists what it serves.
 *
 * This was '/'. Once Flask serves the built front end, '/' is the application
 * itself and answers with HTML, so discovery needs a name under /api where a
 * static file cannot take it. The API serves the identical body at both while
 * no build is present, so this works against a bare-API deployment too.
 */
const ROUTES_PATH = '/api/routes';

/**
 * Where the bucket-coverage artifact lives. One name, not a search: unlike the
 * track record, this route shipped with a settled name, and a miss costs a 404
 * that the caller treats as "this bundle predates the artifact".
 */
const COVERAGE_PATH = '/api/coverage';

/** A route name that plausibly serves a realized or replayed record. */
const RECORD_HINT = /back.?test|track.?record|realis|realiz|history|results?$/i;

/**
 * Paths tried when the service does not advertise a record route. Kept short
 * deliberately: a miss costs one 404 and these two are the names the backend
 * work is most likely to land on.
 */
const FALLBACK_PATHS = ['/api/backtest', '/api/track_record'];

/** How many candidate routes may be probed in one pass. */
const MAX_PROBES = 3;

/** GET a path and return the parsed body, or null for any failure at all. */
async function getJson(path, signal) {
  try {
    const res = await fetch(`${API_URL}${path}`, { signal });
    if (!res.ok) return null;
    return await res.json();
  } catch (e) {
    if (e && e.name === 'AbortError') throw e;
    return null;
  }
}

/** Record-shaped routes the service advertises at `/`, best guesses first. */
function advertisedPaths(root) {
  const routes = (root && Array.isArray(root.routes) ? root.routes : [])
    .map((r) => (r && typeof r.path === 'string' ? r.path : null))
    .filter(Boolean);
  const plain = (root && Array.isArray(root.endpoints) ? root.endpoints : [])
    .filter((p) => typeof p === 'string');
  const all = routes.concat(plain);
  return all.filter((p) => KNOWN.indexOf(p) === -1 && RECORD_HINT.test(p));
}

/**
 * The model's own metadata, and the backtest record if the service serves one.
 *
 * Two things in the interface need data the prediction response does not carry.
 * The calibration table is returned by GET /api/model and by nothing else, and
 * the backtest record is being added to the backend while this is written, so
 * its route does not have a settled name yet.
 *
 * Rather than hardcode a guess, this asks the service what it serves: `/`
 * already answers with a list of routes and their methods, which is the
 * cheapest API documentation there is. Any advertised route whose name looks
 * like a record is tried, then two likely names as a fallback, and the first
 * body that actually parses as a record wins. Probing stops at three attempts,
 * and a 404 is an ordinary answer here rather than an error: it means the
 * backend half does not exist yet, and the panels that need it simply do not
 * render.
 *
 * Returns the payloads collected, for the defensive readers to pick over. The
 * caller decides what is in them; this hook only decides when to stop asking.
 */
export default function useModelInfo() {
  const [state, setState] = useState({
    payloads: [], coverage: null, loading: true, reachable: null,
  });

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;
    let coverage = null;

    const finish = (payloads, reachable) => {
      if (!cancelled) setState({ payloads, coverage, loading: false, reachable });
    };

    (async () => {
      try {
        const model = await getJson('/api/model', controller.signal);
        const found = model ? [model] : [];
        // The coverage artifact is kept apart from `payloads` rather than
        // appended to it: those are searched by the record and curve readers,
        // and a payload full of bucket rows is exactly the sort of thing a
        // permissive reader mistakes for the table it is looking for.
        if (model && readCoverage(model)) coverage = model;
        if (!coverage) {
          const c = await getJson(COVERAGE_PATH, controller.signal);
          if (c && readCoverage(c)) coverage = c;
        }
        if (model && readTrackRecord(model)) {
          finish(found, true);
          return;
        }
        const root = await getJson(ROUTES_PATH, controller.signal);
        const candidates = advertisedPaths(root)
          .concat(FALLBACK_PATHS)
          .filter((p, i, all) => all.indexOf(p) === i)
          .slice(0, MAX_PROBES);
        for (let i = 0; i < candidates.length; i += 1) {
          // Sequential on purpose: the first hit ends the search, so the usual
          // case is one request and the worst case is three.
          // eslint-disable-next-line no-await-in-loop
          const body = await getJson(candidates[i], controller.signal);
          if (body && readTrackRecord(body)) {
            found.push(body);
            break;
          }
        }
        finish(found, Boolean(model || root));
      } catch (e) {
        if (e && e.name === 'AbortError') return;
        finish([], false);
      }
    })();

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, []);

  return state;
}
