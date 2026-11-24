import { useCallback, useEffect, useState } from 'react';
import { API_URL, apiLabel, crossOriginNote } from '../lib/apiBase';

/**
 * The 30 teams as the SERVING BUILD sees them: record, Elo and Elo rank.
 *
 * Two things made this hook necessary at once.
 *
 * The picker was 30 names in alphabetical order and nothing else, so a reader
 * who does not follow the NBA had no basis for a first pick. `/api/teams`
 * has served `record`, `elo`, `elo_rank` and `talent` for all 30 since the
 * route existed and nothing in the interface ever asked for it.
 *
 * And the landing page had no way to notice that the API was down. The team
 * list on screen comes from `src/data/team_info.json`, a static import, so the
 * pickers fill themselves with or without a backend: 30 names, no error, and a
 * page that looks perfectly healthy against a service that is not running.
 * Asking the service for the same 30 teams is what gives the page something to
 * be wrong about. The names and the colours still come from the static table,
 * so a failed fetch costs the record and the rank and nothing else, and the
 * error is reported rather than swallowed.
 *
 * `error` is a sentence for a reader, not a status code, and it is the same
 * sentence the prediction path writes for the same failure, because they are
 * the same failure.
 */

/** A finite number, or null. */
function num(v) {
  return typeof v === 'number' && Number.isFinite(v) ? v : null;
}

/** A record object, `{w, l}`, as the string a reader reads, or null. */
function recordText(raw) {
  if (typeof raw === 'string' && raw.trim() !== '') return raw.trim();
  if (!raw || typeof raw !== 'object') return null;
  const w = num(raw.w != null ? raw.w : raw.wins);
  const l = num(raw.l != null ? raw.l : raw.losses);
  if (w == null || l == null) return null;
  return `${w}-${l}`;
}

/** One row of `/api/teams`, reduced to what a picker shows, or null. */
function readTeam(raw) {
  if (!raw || typeof raw !== 'object') return null;
  const code = typeof raw.code === 'string' ? raw.code.trim().toLowerCase() : '';
  if (!/^[a-z]{3}$/.test(code)) return null;
  return {
    code,
    record: recordText(raw.record),
    eloRank: num(raw.elo_rank),
    elo: num(raw.elo),
  };
}

/**
 * What the serving build knows about each team, keyed by three-letter code.
 *
 * Returns `{ byCode, count, error, refetch }`. `byCode` is `{}` until the
 * answer lands and after a failure, so every reader of it has to cope with a
 * missing team, which is the same thing it has to do for a build whose route
 * answers without those fields.
 */
export default function useTeams() {
  const [state, setState] = useState({ byCode: {}, count: 0, error: null });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;

    (async () => {
      try {
        const res = await fetch(`${API_URL}/api/teams`, { signal: controller.signal });
        let body = null;
        try {
          body = await res.json();
        } catch (parseErr) {
          if (parseErr && parseErr.name === 'AbortError') throw parseErr;
          body = null;
        }
        if (cancelled) return;
        if (!res.ok) {
          setState({
            byCode: {},
            count: 0,
            error: (body && body.error && body.error.message)
              || `The service refused the team list (status ${res.status}). `
                + 'The names below are this build\'s own list; records and ranks are not shown.',
          });
          return;
        }
        const rows = (body && Array.isArray(body.teams) ? body.teams : [])
          .map(readTeam).filter(Boolean);
        if (rows.length === 0) {
          setState({
            byCode: {},
            count: 0,
            error: 'The service answered the team list with no teams in it. That usually '
              + 'means something other than this API is serving this address.',
          });
          return;
        }
        const byCode = {};
        rows.forEach((t) => { byCode[t.code] = t; });
        setState({ byCode, count: rows.length, error: null });
      } catch (err) {
        if (err && err.name === 'AbortError') return;
        if (cancelled) return;
        setState({
          byCode: {},
          count: 0,
          // The same wording usePrediction uses for an unreachable service, on
          // purpose: one failure must not read as two different problems.
          error: [`Could not reach the prediction service at ${apiLabel()}.`,
            'Check that the backend is running and that it allows requests from this page.',
            crossOriginNote()].filter(Boolean).join(' '),
        });
      }
    })();

    return () => {
      cancelled = true;
      controller.abort();
    };
    // `attempt` re-identifies this effect so Try again runs it again. Nothing
    // in the body reads it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attempt]);

  const refetch = useCallback(() => setAttempt((n) => n + 1), []);

  return { ...state, refetch };
}
