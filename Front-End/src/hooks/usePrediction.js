import { useCallback, useEffect, useRef, useState } from 'react';
import { API_URL, apiLabel, crossOriginNote } from '../lib/apiBase';

/**
 * No debounce. The pickers are MUI Selects, so a choice is one discrete event,
 * never a stream of keystrokes, and the server answers in about a millisecond.
 * The old 350 ms wait was the entire perceived latency of the product. The
 * timer is kept at 0 only so the cleanup path below stays one shape.
 */
const DEBOUNCE_MS = 0;

/**
 * How long a request may run before a progress bar appears. Below this, the
 * answer arrives before a spinner would mean anything, and flashing one makes
 * a fast app feel slow.
 */
export const PROGRESS_DELAY_MS = 400;

/**
 * Which matchup a payload belongs to. Overrides are deliberately not in it.
 *
 * The tipoff date IS in it. A date is part of which question was asked, not a
 * refinement of the answer to one: holding the previous payload on screen while
 * a new date is in flight would show one night's rest figures under another
 * night's date.
 */
function matchupKey(homeCode, awayCode, gameDate) {
  return `${homeCode || ''}|${awayCode || ''}|${gameDate || ''}`;
}

/**
 * Fetches a prediction for a matchup.
 *
 * What matters here:
 *  - AbortController, so an abandoned request cannot resolve over a newer one
 *  - a monotonic request id, because aborting is best-effort and a stale
 *    response can still arrive; the id is what actually guarantees ordering
 *  - `loading` is the true in-flight state, `showProgress` is the delayed
 *    display of it, so a 1 ms response never flashes a bar
 *  - a failed request for a DIFFERENT matchup drops the old payload, see below
 *
 * The previous result is kept visible (dimmed) while refetching rather than
 * blanking the page, which is right for an override refetch: the same two teams
 * are still on screen and the old number is merely one tick out of date. It is
 * wrong when the matchup itself changed, because then the stale payload sits
 * under a different pair of teams and the page shows one game's probability
 * labelled as another's. So `data` is tagged with the matchup that produced it,
 * and a failure for a different matchup clears it instead of leaving it to be
 * misread.
 */
export default function usePrediction(homeCode, awayCode, overrides, gameDate) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [showProgress, setShowProgress] = useState(false);
  const [error, setError] = useState(null);
  const [attempt, setAttempt] = useState(0);
  const seq = useRef(0);
  const abortRef = useRef(null);
  // The matchup the currently held `data` describes, or null when there is none.
  const dataKey = useRef(null);

  const overridesKey = JSON.stringify(overrides || {});

  // '' means no date, which the body omits entirely rather than sending empty:
  // the API treats an absent gameDate as "do not derive rest" and an empty
  // string the same way, and omitting it keeps the two states one state.
  const tipoff = typeof gameDate === 'string' ? gameDate.trim() : '';

  const run = useCallback(() => {
    const key = matchupKey(homeCode, awayCode, tipoff);

    const dropStale = () => {
      if (dataKey.current !== null && dataKey.current !== key) {
        setData(null);
        dataKey.current = null;
      }
    };

    if (!homeCode || !awayCode || homeCode === awayCode) {
      setData(null);
      dataKey.current = null;
      setLoading(false); // the guard must release the indicator it skipped
      setError(homeCode && homeCode === awayCode ? 'Pick two different teams.' : null);
      return undefined;
    }

    const id = ++seq.current;
    const controller = new AbortController();
    if (abortRef.current) abortRef.current.abort();
    abortRef.current = controller;

    setLoading(true);
    setError(null);

    const timer = setTimeout(async () => {
      try {
        const res = await fetch(`${API_URL}/api/predict`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            homeTeam: homeCode,
            awayTeam: awayCode,
            overrides: JSON.parse(overridesKey),
            ...(tipoff ? { gameDate: tipoff } : {}),
          }),
          signal: controller.signal,
        });
        // A reply that is not JSON is a different failure from no reply at all,
        // and the copy has to say which, or the first thing the reader does is
        // restart a server that is already running.
        let body = null;
        let unreadable = false;
        try {
          body = await res.json();
        } catch (parseErr) {
          if (parseErr && parseErr.name === 'AbortError') throw parseErr;
          unreadable = true;
        }
        if (id !== seq.current) return; // a newer request has superseded this one
        if (!res.ok && unreadable) {
          // A FAILURE THAT DID NOT COME FROM THIS API AT ALL.
          //
          // Every refusal this API makes carries a typed JSON body; the
          // stress test fired 168 malformed requests across every route and
          // not one came back as anything else. So a non-JSON failure was
          // produced by something in between: a dev server proxying to a
          // backend that is not running, a reverse proxy with nothing behind
          // it, or an address that is not this service. Calling that "the
          // prediction service refused the request" sends the reader to debug
          // a request that was never refused, and in the commonest case, the
          // backend simply not started, it names the wrong fault entirely.
          setError(`Nothing answered for the prediction service (status ${res.status}), `
            + 'and the reply was not this API\'s own JSON, so it did not come from the '
            + 'API at all. The usual cause is that the backend is not running.');
          dropStale();
        } else if (!res.ok) {
          setError((body && body.error && body.error.message)
            || `The prediction service refused the request (status ${res.status}).`);
          dropStale();
        } else if (unreadable) {
          setError('The prediction service answered, but the answer was not readable JSON. '
            + 'That usually means something other than the API is serving this address.');
          dropStale();
        } else {
          setData(body);
          dataKey.current = key;
        }
      } catch (err) {
        if (err.name === 'AbortError') return;
        if (id !== seq.current) return;
        setError([`Could not reach the prediction service at ${apiLabel()}.`,
          'Check that the backend is running and that it allows requests from this page.',
          crossOriginNote()].filter(Boolean).join(' '));
        dropStale();
      } finally {
        if (id === seq.current) setLoading(false);
      }
    }, DEBOUNCE_MS);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
    // `attempt` is in the dependency list and deliberately not in the body: a
    // retry is the same request, and bumping the counter is what re-identifies
    // this callback so the effect below runs it again. The rule cannot see that
    // use, so it is turned off for this one array rather than worked around
    // with a fake read of the value.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [homeCode, awayCode, overridesKey, tipoff, attempt]);

  useEffect(() => run(), [run]);

  const refetch = useCallback(() => setAttempt((n) => n + 1), []);

  // Hold the progress bar back so only a genuinely slow request shows one.
  useEffect(() => {
    if (!loading) {
      setShowProgress(false);
      return undefined;
    }
    const t = setTimeout(() => setShowProgress(true), PROGRESS_DELAY_MS);
    return () => clearTimeout(t);
  }, [loading]);

  return { data, loading, showProgress, error, refetch };
}
