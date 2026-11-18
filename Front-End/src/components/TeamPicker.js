import React, { useId } from 'react';
import { Box, FormControl, InputLabel, MenuItem, Select } from '@mui/material';
import { useTheme } from '@mui/material/styles';
import { allTeams, getTeam, onFillLabel } from '../lib/teamColors';

/**
 * Team selector.
 *
 * Keyed on the 3-letter code with '' as the null sentinel. The previous version
 * used the whole team OBJECT as the Select value, which meant MUI compared
 * options by reference and warned about an out-of-range value; it also made
 * `props.opTeam !== getTeam(...)` an identity comparison that filtered nothing
 * reliably. Comparing codes fixes both.
 */
export default function TeamPicker({ label, value, exclude, onChange }) {
  const labelId = useId();
  const surface = useTheme().palette.background.paper;
  const team = getTeam(value);
  // Guarantees the code clears 4.5:1 on whatever fill the team's colour gives.
  // The surface matters: when a brand colour cannot carry legible text either
  // way, the plate is darkened on the light theme and lightened on the dark one,
  // so it never disappears into the page it is drawn on.
  const plate = onFillLabel((team && team.primary_color) || '#6B7280', surface);

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 1 }}>
      {/*
        The team's own colour and three-letter code, not its logo. The logos and
        the league wordmark were removed deliberately: they are trademarks and
        copyrighted artwork that this repository has no licence to redistribute,
        and the MIT licence on the code grants nothing over them. The code plus
        the brand colour identifies the team just as well, and teamColors already
        guarantees the text clears 4.5:1 on whatever fill it picks.
      */}
      <Box sx={{ height: 110, display: 'flex', alignItems: 'center' }}>
        {team ? (
          <Box
            aria-hidden="true"
            sx={{
              width: 100, height: 100, borderRadius: '50%',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
              bgcolor: plate.bg, color: plate.fg,
              fontWeight: 700, fontSize: 28, letterSpacing: '0.04em',
              border: '2px solid', borderColor: 'divider',
            }}
          >
            {team.team.toUpperCase()}
          </Box>
        ) : (
          <Box sx={{ width: 100, height: 100, borderRadius: '50%', bgcolor: 'action.hover' }} />
        )}
      </Box>
      {/* Full width on a phone, where two 240px pickers plus the swap control
          do not fit on one row and a fixed width forced the page sideways. */}
      <FormControl sx={{ width: { xs: '100%', sm: 240 } }} size="small">
        <InputLabel id={labelId}>{label}</InputLabel>
        <Select
          labelId={labelId}
          value={value || ''}
          label={label}
          onChange={(e) => onChange(e.target.value)}
          MenuProps={{ PaperProps: { style: { maxHeight: 320 } } }}
        >
          {/* A disabled option announced as "unavailable" with no reason left
              the reader to work it out. Saying why costs four words. */}
          {allTeams().map((t) => (
            <MenuItem key={t.team} value={t.team} disabled={t.team === exclude}>
              {t.team === exclude ? `${t.full_name} (picked on the other side)` : t.full_name}
            </MenuItem>
          ))}
        </Select>
      </FormControl>
    </Box>
  );
}
