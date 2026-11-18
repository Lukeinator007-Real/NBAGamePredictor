import React, { useState } from 'react';
import { Box, Button, Popover, Typography } from '@mui/material';
import { glossaryTerm } from '../lib/glossary';

/**
 * A word on screen, with its meaning one click or one keypress away.
 *
 * Why this is a button and a popover rather than a tooltip: a `title`
 * attribute or a hover card is unreachable on a touch screen, unreachable from
 * a keyboard, and read inconsistently by screen readers. This renders a real
 * `<button>`, so Tab reaches it, Enter and Space open it, Escape closes it, and
 * focus returns to the word afterwards. The dotted underline and the small
 * question mark are there because a word that does something has to look like
 * it does something.
 *
 * An unrecognised term renders its own text and no control at all, so a typo in
 * a `term` prop can never leave a dead button on the page.
 */
export default function Explain({ term, children }) {
  const [anchor, setAnchor] = useState(null);
  const entry = glossaryTerm(term);
  if (!entry) return children == null ? null : children;

  const open = Boolean(anchor);
  const close = () => setAnchor(null);
  const text = children == null ? entry.label : children;

  return (
    <>
      <Box
        component="button"
        type="button"
        onClick={(e) => setAnchor(e.currentTarget)}
        aria-expanded={open}
        aria-haspopup="dialog"
        aria-label={`What ${entry.title} means`}
        sx={{
          font: 'inherit',
          color: 'inherit',
          background: 'none',
          border: 0,
          p: 0,
          cursor: 'pointer',
          textDecoration: 'underline',
          textDecorationStyle: 'dotted',
          textUnderlineOffset: '2px',
          // The ring colour is a CSS variable so the stylesheet and this file
          // cannot disagree about it across the two themes. See App.css.
          '&:focus-visible': { outline: '2px solid var(--focus-ring)', outlineOffset: '2px' },
        }}
      >
        {text}
        <Box
          component="span"
          aria-hidden="true"
          sx={{
            display: 'inline-block',
            ml: '3px',
            width: '14px',
            height: '14px',
            lineHeight: '14px',
            borderRadius: '50%',
            border: '1px solid currentColor',
            fontSize: '10px',
            fontWeight: 700,
            textAlign: 'center',
            textDecoration: 'none',
            verticalAlign: 'text-top',
          }}
        >
          ?
        </Box>
      </Box>
      <Popover
        open={open}
        anchorEl={anchor}
        onClose={close}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'left' }}
        slotProps={{ paper: { sx: { maxWidth: 360 } } }}
      >
        <Box role="dialog" aria-label={entry.title} sx={{ p: 2 }}>
          <Typography variant="subtitle2" component="p" gutterBottom>{entry.title}</Typography>
          <Typography variant="body2">{entry.what}</Typography>
          {entry.example && (
            <Typography variant="body2" sx={{ mt: 1, color: 'text.secondary' }}>
              {entry.example}
            </Typography>
          )}
          <Button size="small" onClick={close} sx={{ mt: 1 }}>Close</Button>
        </Box>
      </Popover>
    </>
  );
}
