import { useCallback, useEffect, useRef, useState } from 'react';

const API_URL = process.env.REACT_APP_API_URL || 'http://localhost:5000';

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
 * Fetches a prediction for a matchup.
 *
 * What matters here:
 *  - AbortController, so an abandoned request cannot resolve over a newer one
 *  - a monotonic request id, because aborting is best-effort and a stale
 *    response can still arrive; the id is what actually guarantees ordering
 *  - `loading` is the true in-flight state, `showProgress` is the delayed
 *    display of it, so a 1 ms response never flashes a bar
 * The previous result is kept visible (dimmed) while refetching rather than
 * blanking the page.
 */
export default function usePrediction(homeCode, awayCode, overrides) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [showProgress, setShowProgress] = useState(false);
  const [error, setError] = useState(null);
  const seq = useRef(0);
  const abortRef = useRef(null);

  const overridesKey = JSON.stringify(overrides || {});

  const run = useCallback(() => {
    if (!homeCode || !awayCode || homeCode === awayCode) {
      setData(null);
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
          }),
          signal: controller.signal,
        });
        const body = await res.json();
        if (id !== seq.current) return; // a newer request has superseded this one
        if (!res.ok) {
          setError((body && body.error && body.error.message) || `Request failed (${res.status})`);
        } else {
          setData(body);
        }
      } catch (err) {
        if (err.name === 'AbortError') return;
        if (id !== seq.current) return;
        setError('Could not reach the prediction service. Is the backend running on port 5000?');
      } finally {
        if (id === seq.current) setLoading(false);
      }
    }, DEBOUNCE_MS);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [homeCode, awayCode, overridesKey]);

  useEffect(() => run(), [run]);

  // Hold the progress bar back so only a genuinely slow request shows one.
  useEffect(() => {
    if (!loading) {
      setShowProgress(false);
      return undefined;
    }
    const t = setTimeout(() => setShowProgress(true), PROGRESS_DELAY_MS);
    return () => clearTimeout(t);
  }, [loading]);

  return { data, loading, showProgress, error, refetch: run };
}
