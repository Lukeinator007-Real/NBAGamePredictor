import React, { useId } from 'react';
import { Box, Button, TextField, Typography } from '@mui/material';

/**
 * The tipoff date, which decides two of the model's nine features.
 *
 * Why a native date input and not a library picker. The app has no date-picker
 * dependency and this control does not need one: `<input type="date">` gets the
 * platform's own calendar, keyboard handling and screen-reader support for free
 * on every browser in the project's support list, and adding a package to draw
 * a second calendar would be weight the reader pays for.
 *
 * Why it starts empty rather than on today. The API answers a request with no
 * date by withholding the rest factor and saying so, which is the honest
 * default and is exactly what the product did before this control existed.
 * Defaulting to today would make every prediction in the product carry the
 * caveats that come with a tipoff far from the shipped team state, which is a
 * product decision about how fresh the state is, not one a date control should
 * make on its own. Choosing a date is one click; the label says what it buys.
 *
 * Why `min` is set. Below the day of the last played game in the state there is
 * nothing to answer from, so the API clamps and says it clamped. Offering those
 * days anyway would be offering a question the product cannot answer.
 */
export default function TipoffDatePicker({ value, min, onChange, disabled }) {
  const id = useId();
  const chosen = typeof value === 'string' ? value : '';

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 1 }}>
      <TextField
        id={id}
        type="date"
        size="small"
        label="Tipoff date"
        value={chosen}
        disabled={Boolean(disabled)}
        onChange={(e) => onChange(e.target.value)}
        slotProps={{
          inputLabel: { shrink: true },
          htmlInput: min ? { min } : undefined,
        }}
        sx={{ width: { xs: '100%', sm: 200 } }}
        helperText={chosen
          ? 'Days of rest and back-to-backs are read from this date.'
          : 'Optional. Without it, rest and back-to-backs are assumed neutral.'}
      />
      {/* Only when there is a date to clear, and bordered so it reads as a
          control while it is there. Disabled, in small caps, with no border,
          it composited at 2.71:1 against the card and was taken for a caption
          on first look: a label saying "clear date" sitting under a date
          field, which is worse than no control at all. Disabled controls are
          exempt from WCAG 1.4.3 so this was not a failure, but it was still
          read wrongly by the first person to look at it. The tab order is
          unchanged either way: a disabled button is out of it too. */}
      {chosen !== '' && (
        <Button
          size="small"
          variant="outlined"
          onClick={() => onChange('')}
          disabled={Boolean(disabled)}
        >
          Clear date
        </Button>
      )}
      {/* A control whose effect is invisible until you read a panel three taps
          away is a control nobody uses. One line, next to it. */}
      <Typography variant="caption" sx={{ color: 'text.secondary', maxWidth: 240,
                                          textAlign: 'center' }}>
        Two of the model&apos;s nine inputs, rest and back-to-back, are zero for both
        teams until a date is chosen.
      </Typography>
    </Box>
  );
}
