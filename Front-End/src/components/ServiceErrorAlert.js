import React from 'react';
import { Alert, Button } from '@mui/material';

/**
 * One way of saying "the service did not answer", with one way of retrying.
 *
 * This markup was inline in App.js and served the prediction path only. The
 * landing page could not reach the API at all and said nothing, because the
 * only failure the page knew how to show was a failed prediction, and on the
 * landing screen no prediction had been asked for.
 *
 * Extracted rather than copied. A second banner, with a second retry control
 * and its own wording, would be two patterns a reader has to learn for one
 * problem, and the second one would be the one that drifts.
 */
export default function ServiceErrorAlert({ message, onRetry }) {
  if (!message) return null;
  return (
    <Alert
      severity="error"
      sx={{ mb: 2 }}
      action={onRetry ? (
        <Button color="inherit" size="small" onClick={onRetry}>
          Try again
        </Button>
      ) : undefined}
    >
      {message}
    </Alert>
  );
}
