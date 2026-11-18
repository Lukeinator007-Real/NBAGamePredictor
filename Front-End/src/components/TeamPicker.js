import React, { useId } from 'react';
import { Box, FormControl, InputLabel, MenuItem, Select } from '@mui/material';
import { useTheme } from '@mui/material/styles';
import { chartInk } from '../theme';
import { allTeams, getTeam, onFillLabel, teamFill } from '../lib/teamColors';

/**
 * Team selector.
 *
 * Keyed on the 3-letter code with '' as the null sentinel. The previous version
 * used the whole team OBJECT as the Select value, which meant MUI compared
 * options by reference and warned about an out-of-range value; it also made
 * `props.opTeam !== getTeam(...)` an identity comparison that filtered nothing
 * reliably. Comparing codes fixes both.
 */
export default function TeamPicker({ label, value, exclude, onChange, fill }) {
  const labelId = useId();
  const theme = useTheme();
  const surface = theme.palette.background.paper;
  const team = getTeam(value);
  // ONE COLOUR PER TEAM.
  //
  // This used to read `team.primary_color` directly while every chart resolved
  // the same team through `matchupColors`, which rejects a near-ink fill and
  // substitutes the secondary. For 9 of the 30 teams the disc here was
  // therefore a different colour from that team's own bar two inches below it,
  // and for Utah against Milwaukee the two teams' colours swapped places. The
  // `fill` prop is the colour the charts are actually drawing with, passed
  // down from the payload the charts were derived from; `teamFill` is the same
  // resolution for the moment before a payload exists.
  const resolved = fill || teamFill(value, '#6B7280');
  // Guarantees the code clears 4.5:1 on whatever fill the team's colour gives.
  // The surface matters: when a brand colour cannot carry legible text either
  // way, the plate is darkened on the light theme and lightened on the dark one,
  // so it never disappears into the page it is drawn on.
  const plate = onFillLabel(resolved, surface);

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
              // The disc is the only thing on the landing screen that maps a
              // team to its colour, and twelve of the thirty plates are under
              // 3:1 against the dark card, so the border cannot be `divider`
              // (1.68:1 there). `chart.outline` is proved to clear 3:1 against
              // the card in both themes.
              border: '2px solid', borderColor: chartInk(theme.palette.mode).outline,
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
