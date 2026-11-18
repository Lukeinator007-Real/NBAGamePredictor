// jest-dom adds custom jest matchers for asserting on DOM nodes.
// allows you to do things like:
// expect(element).toHaveTextContent(/react/i)
// learn more: https://github.com/testing-library/jest-dom
import '@testing-library/jest-dom';

// App.test.js drives the whole app through several user-event sequences, and
// three of its cases measured 1.7 to 4.6 seconds on their own. Jest's default
// five-second budget is per test, so once enough suites run in parallel on one
// machine those three start timing out intermittently: a scheduling result, not
// a defect in the app or in the test. The budget is raised here rather than in
// package.json because create-react-app refuses a `testTimeout` key there and
// prints a list of the options it does accept.
jest.setTimeout(20000);
