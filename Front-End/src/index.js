import React from 'react';
import ReactDOM from 'react-dom/client';
import './index.css';
import App from './App';
import reportWebVitals from './reportWebVitals';

const root = ReactDOM.createRoot(document.getElementById('root'));
root.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);

// Web vitals, with somewhere for them to go.
//
// This line was `reportWebVitals()`, called with no argument, which is Create
// React App's template default. `reportWebVitals` returns immediately unless
// it is handed a function, so the body never ran: the import of `web-vitals`
// never happened, no metric was ever collected, and the dependency was carried
// for nothing. Round 2 listed it among twenty things built and not wired.
//
// It is opt-in rather than always-on because there is nowhere to send a metric
// to: this app is two terminals on 127.0.0.1 with no request log and no
// analytics endpoint, so collecting on every load would cost every user a
// dynamic chunk to produce numbers nobody reads. Set REACT_APP_WEB_VITALS=1
// and the five Core Web Vitals land in the console, which is the one consumer
// that exists today. When a request log lands, this handler is where it goes.
if (process.env.REACT_APP_WEB_VITALS === '1') {
  reportWebVitals((metric) => {
    // eslint-disable-next-line no-console
    console.log(`[web-vitals] ${metric.name} ${Math.round(metric.value)}`);
  });
}
