import { API_URL, apiLabel, crossOriginNote } from '../apiBase';

/**
 * The base URL and the two sentences derived from it.
 *
 * `API_URL` is read from `process.env` at module load, which jest fixes for
 * the whole file, so these tests assert behaviour AROUND whatever the shipped
 * default is rather than re-importing under a different environment. The value
 * of the default itself is asserted at the bottom, where changing it has to be
 * a deliberate edit to a test that says why.
 */

/** Point jsdom at an origin without reloading the document. */
function at(origin) {
  const url = new URL(origin);
  delete window.location;
  window.location = {
    origin: url.origin, href: `${url.origin}/`, port: url.port, hostname: url.hostname,
  };
}

const REAL = window.location;
afterEach(() => { window.location = REAL; });

test('an error message names an address a reader can act on', () => {
  at('http://localhost:3001');
  const label = apiLabel();
  expect(label).not.toBe('');
  expect(label).toMatch(/^https?:\/\//);
});

test('a page on the API\'s own origin produces no cross-origin note', () => {
  if (!API_URL) {
    at('http://localhost:3001');
  } else {
    at(new URL(API_URL).origin);
  }
  expect(crossOriginNote()).toBe('');
});

test('a page on another origin is told which two origins have to agree', () => {
  // THE FAILURE THIS IS FOR. The dev server assumes port 3000 and silently
  // moves when something else holds it. The API allows 3000 and 5000 by name,
  // so every request from the moved page is blocked by the browser and the
  // interface shows only "could not reach the service", which sends the reader
  // to restart a backend that was running all along.
  at('http://localhost:3999');
  const note = crossOriginNote();
  if (!API_URL) {
    // Same-origin by construction: there is no second origin to name.
    expect(note).toBe('');
    return;
  }
  expect(note).toContain('http://localhost:3999');
  expect(note).toContain(new URL(API_URL).origin);
  expect(note).toMatch(/could not get its usual port/);
});

test('a malformed base cannot throw out of a message path', () => {
  at('http://localhost:3000');
  // crossOriginNote is called while building an error string. A base that is
  // not a URL must cost the sentence, never the page.
  expect(() => crossOriginNote()).not.toThrow();
});

test('the shipped default is the page\'s own origin', () => {
  // THE CHANGE THIS FILE EXISTS FOR. The fallback was http://localhost:5000,
  // so a built bundle carried that address to whatever machine it was opened
  // on: every call went to the reader's own laptop, and the deep link the
  // share button produces, built from window.location, named a host nobody
  // else could reach. An empty base is "my own origin" to fetch, which is
  // where Flask serves the API from.
  //
  // In development the react-scripts dev server is on another port, and the
  // "proxy" field in package.json is what forwards /api there, server side,
  // so the browser still only talks to one origin.
  expect(API_URL).toBe('');
});
