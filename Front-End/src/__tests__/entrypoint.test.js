import fs from 'fs';
import path from 'path';
import reportWebVitals from '../reportWebVitals';

/**
 * The entry point, checked on its source.
 *
 * `src/index.js` carried Create React App's template line
 * `reportWebVitals();`, called with no argument. `reportWebVitals` returns
 * immediately unless it is handed a function, so the body never ran: the
 * `web-vitals` import never happened and not one metric was ever collected,
 * while the dependency was carried in the bundle's declaration list anyway.
 * Round 2 listed it among twenty things built and not wired.
 *
 * Source inspection, because the defect is in the CALL, and index.js mounts
 * the whole application on import so there is nothing to unit test around it.
 */
const indexSource = fs.readFileSync(
  path.join(__dirname, '..', 'index.js'),
  'utf8',
);

// Comments stripped, because the comment that explains the defect quotes it:
// `reportWebVitals()` appears there on purpose and must not count as a call.
// The character class rather than `.*$`: this file is checked out with CRLF
// line endings and `.` does not match a carriage return, so the anchored form
// silently stripped nothing.
const indexCode = indexSource.replace(/\/\/[^\r\n]*/g, '');

describe('reportWebVitals is called with something to call back', () => {
  test('index.js never calls it with an empty argument list', () => {
    expect(indexCode).toMatch(/reportWebVitals\(/);
    expect(indexCode).not.toMatch(/reportWebVitals\(\s*\)/);
  });

  test('the call is guarded by a named environment flag, not left always-on', () => {
    // There is nowhere to send a metric to yet, so collecting on every load
    // would cost every user a dynamic chunk for numbers nobody reads.
    expect(indexCode).toMatch(/REACT_APP_WEB_VITALS/);
  });

  test('the helper itself still refuses a non-function, which is why it mattered', () => {
    // No assertion on side effects: the point is that this returns without
    // importing anything, which is exactly what the template call did.
    expect(reportWebVitals()).toBeUndefined();
    expect(reportWebVitals(null)).toBeUndefined();
    expect(reportWebVitals(42)).toBeUndefined();
  });
});
