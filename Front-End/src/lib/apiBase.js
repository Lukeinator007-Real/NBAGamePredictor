/**
 * Where the API is, defined once.
 *
 * The base URL used to be a copied line at the top of two hooks, and a third
 * hook was about to copy it again. One definition is not a tidiness point: the
 * value decides whether a built bundle talks to its own origin or to a machine
 * nobody else can reach, and two copies of that decision are two places for it
 * to be half changed.
 *
 * THE DEFAULT IS THE PAGE'S OWN ORIGIN, which is what an empty string means
 * to `fetch`. It used to be `http://localhost:5000`, so a built bundle carried
 * that address to whatever machine it was opened on: every call went to the
 * reader's own laptop, and the deep link the share button produces, which the
 * summary builds from `window.location`, named a host nobody else could reach.
 * Relative, the same bundle works at any address it is served from, and the
 * API is served from that same address by Flask.
 *
 * In local development the react-scripts dev server is on another port from
 * the API, which a relative URL would send to the dev server. `"proxy"` in
 * `Front-End/package.json` is what closes that: the dev server forwards
 * anything it cannot serve itself to the API, server side, so the browser only
 * ever talks to one origin in development too. That also means a port clash
 * costs nothing any more, because there is no longer a second origin for the
 * browser to block.
 *
 * `REACT_APP_API_URL` is still the override, and it is what a split deployment
 * sets when the front end and the API really are on different hosts.
 */
export const API_URL = process.env.REACT_APP_API_URL || '';

/**
 * The address to name in an error message a reader has to act on.
 *
 * With `API_URL` set this is that value. With it empty, which is the
 * same-origin case, the literal '' would produce "could not reach the service
 * at ." so the page names the origin it is actually served from instead.
 */
export function apiLabel() {
  if (API_URL) return API_URL;
  if (typeof window !== 'undefined' && window.location && window.location.origin) {
    return window.location.origin;
  }
  return 'this address';
}

/**
 * The sentence that names a cross-origin call, when there is one.
 *
 * WHY THIS EXISTS. The dev server assumes port 3000. When another process
 * holds 3000, react-scripts quietly moves to the next free port, and the API's
 * allowlist does not contain that port, so every request fails on CORS and the
 * page shows a bare "could not reach the service". The reader then restarts a
 * backend that was running the whole time. This was hit for real on this
 * laptop, twice, by two different people on the same day.
 *
 * It names the two origins rather than the allowlist, because the allowlist
 * lives in the API and a copy of it here would be a second place for it to
 * drift. Two origins and the word CORS are enough to find the problem; the
 * API's own default is in the comment at `DEFAULT_CORS_ORIGINS`.
 *
 * Returns '' for the same-origin case, which is a deployed build, and for a
 * context with no `window`.
 */
export function crossOriginNote() {
  if (typeof window === 'undefined' || !window.location) return '';
  const here = window.location.origin;
  if (!API_URL || !here) return '';
  let there = API_URL;
  try {
    there = new URL(API_URL, here).origin;
  } catch (e) {
    return '';
  }
  if (there === here) return '';
  return `This page is served from ${here} and the API is at ${there}, so the API has to `
    + `allow ${here} by name. If the dev server could not get its usual port, that is the `
    + 'likely cause.';
}

export default API_URL;
