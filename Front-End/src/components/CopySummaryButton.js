import React, { useEffect, useRef, useState } from 'react';
import { Box, Button, Typography } from '@mui/material';
import { shareSummary } from '../lib/shareText';

/**
 * Copy the prediction, qualifiers and all, as text you can paste into a chat.
 *
 * Text rather than an image on purpose: it survives compression, it reads in a
 * notification, and it carries the dates and the caveats that a screenshot
 * crops off.
 *
 * Two mechanics worth not breaking.
 *
 * `navigator.clipboard.writeText` is called straight from the click handler
 * with nothing awaited first, because the browser only grants the clipboard
 * inside a user gesture and an intervening await loses it.
 *
 * The write can still be refused: the API is undefined on an insecure origin,
 * and a permissions policy can deny it with no warning. So a refusal is a
 * supported path, not an error. The summary appears in a text box, already
 * selected and focused, with the keystroke that copies it, which leaves the
 * reader one step from the same outcome.
 */
export default function CopySummaryButton({ prediction, forcedOut }) {
  const [status, setStatus] = useState('idle');
  const [text, setText] = useState('');
  const areaRef = useRef(null);

  useEffect(() => {
    if (status !== 'manual' || !areaRef.current) return;
    areaRef.current.focus();
    areaRef.current.select();
  }, [status]);

  // Any new payload invalidates what was copied, so the confirmation goes away
  // rather than sitting under a different prediction.
  useEffect(() => {
    setStatus('idle');
    setText('');
  }, [prediction]);

  if (!prediction) return null;

  const onClick = () => {
    const url = typeof window !== 'undefined' && window.location
      ? window.location.href : null;
    const summary = shareSummary(prediction, { url, forcedOut });
    setText(summary);
    const clip = typeof navigator !== 'undefined' ? navigator.clipboard : null;
    if (clip && typeof clip.writeText === 'function') {
      try {
        clip.writeText(summary).then(
          () => setStatus('copied'),
          () => setStatus('manual'),
        );
        return;
      } catch (e) {
        setStatus('manual');
        return;
      }
    }
    setStatus('manual');
  };

  return (
    <Box sx={{ mt: 2 }}>
      <Button size="small" variant="outlined" onClick={onClick}>
        Copy summary as text
      </Button>
      <Box className="visually-hidden" role="status" aria-live="polite">
        {status === 'copied' ? 'Summary copied to the clipboard.' : ''}
      </Box>
      {status === 'copied' && (
        <Typography variant="body2" sx={{ mt: 1, color: 'text.secondary' }}>
          Copied. It includes the date the team data stops on and the warnings on this page, so
          the figures do not travel on their own.
        </Typography>
      )}
      {status === 'manual' && (
        <Box sx={{ mt: 1 }}>
          <Typography variant="body2" id="copy-manual-help">
            This browser would not let the page write to the clipboard. The summary is below and
            already selected: press Ctrl+C, or Cmd+C on a Mac, to copy it.
          </Typography>
          <Box
            component="textarea"
            ref={areaRef}
            readOnly
            value={text}
            rows={10}
            aria-label="Prediction summary, ready to copy"
            aria-describedby="copy-manual-help"
            sx={{
              mt: 1, width: '100%', font: 'inherit', fontSize: '0.8125rem', p: 1,
              borderRadius: '4px', borderColor: 'divider', borderStyle: 'solid',
              borderWidth: '1px', bgcolor: 'background.paper', color: 'text.primary',
            }}
          />
        </Box>
      )}
    </Box>
  );
}
