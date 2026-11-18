import React from 'react';
import { Alert, AlertTitle, Box, Button, Typography } from '@mui/material';

/**
 * Stops one bad field white-screening the whole app.
 *
 * Several render paths dereference payload numbers directly, and the numeric
 * guards that do exist are ad hoc, so a null or a string where a number was
 * expected throws during render and React unmounts the entire tree. A blank
 * page is indistinguishable from the site being down, which is the worst
 * possible failure for an app whose whole argument is that it tells you what it
 * does and does not know.
 *
 * Two levels use this. One wraps the whole page so nothing can ever blank it,
 * and one wraps each tab panel so a malformed `explanation` cannot take the
 * probability bar down with it.
 *
 * Reset is deliberate rather than automatic: `onRetry` clears the caught error
 * so the subtree remounts, and if the payload is still bad it simply catches
 * again instead of looping, because remounting only happens on a click.
 */
export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
    this.handleRetry = this.handleRetry.bind(this);
  }

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidCatch(error, info) {
    // The console is the only sink this project has. Keep the component stack:
    // without it the message alone rarely says which panel threw.
    // eslint-disable-next-line no-console
    console.error('Render failed inside', this.props.label || 'the app', error, info);
  }

  handleRetry() {
    this.setState({ error: null });
  }

  render() {
    const { error } = this.state;
    const { children, label, hint } = this.props;
    if (!error) return children;

    return (
      <Box sx={{ my: 2 }}>
        <Alert severity="error" role="alert">
          <AlertTitle>{label ? `${label} could not be displayed` : 'Something went wrong'}</AlertTitle>
          <Typography variant="body2" sx={{ mb: 1 }}>
            {hint || 'The prediction came back in a shape this page did not expect, so this '
              + 'section was stopped rather than shown half built. Nothing you did caused it, '
              + 'and no number on screen has been changed.'}
          </Typography>
          <Typography variant="body2" sx={{ mb: 1.5 }}>
            Try again, or pick a different matchup. If it keeps happening the prediction service
            is probably sending a field this page cannot read.
          </Typography>
          <Button size="small" variant="outlined" color="inherit" onClick={this.handleRetry}>
            Try again
          </Button>
        </Alert>
      </Box>
    );
  }
}
