import { useCallback, useEffect, useRef, useState } from 'react';

const API_URL = process.env.REACT_APP_API_URL || 'http://localhost:5000';
const DEBOUNCE_MS = 350;

/**
 * Fetches a prediction for a matchup.
 *
 * Three things matter here and none of them are decorative:
 *  - debounce, so flipping through the dropdown does not fire a request per keystroke
 *  - AbortController, so an abandoned request cannot resolve over a newer one
 *  - a monotonic request id, because aborting is best-effort and a stale response
 *    can still arrive; the id is what actually guarantees ordering
 * The previous result is kept visible (dimmed) while refetching rather than
 * blanking the page.
 */
export default function usePrediction(homeCode, awayCode, overrides) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const seq = useRef(0);
  const abortRef = useRef(null);

  const overridesKey = JSON.stringify(overrides || {});

  const run = useCallback(() => {
    if (!homeCode || !awayCode || homeCode === awayCode) {
      setData(null);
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

  return { data, loading, error, refetch: run };
}
