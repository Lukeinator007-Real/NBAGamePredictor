import React, { useId } from 'react';
import { Box, FormControl, InputLabel, MenuItem, Select } from '@mui/material';
import { allTeams, getTeam } from '../lib/teamColors';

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
  const team = getTeam(value);

  return (
    <Box sx={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 1 }}>
      <Box sx={{ height: 110, display: 'flex', alignItems: 'center' }}>
        {team ? (
          <img src={team.logo} alt="" width={100} height={100} style={{ objectFit: 'contain' }} />
        ) : (
          <Box sx={{ width: 100, height: 100, borderRadius: '50%', bgcolor: 'action.hover' }} />
        )}
      </Box>
      <FormControl sx={{ width: 240 }} size="small">
        <InputLabel id={labelId}>{label}</InputLabel>
        <Select
          labelId={labelId}
          value={value || ''}
          label={label}
          onChange={(e) => onChange(e.target.value)}
          MenuProps={{ PaperProps: { style: { maxHeight: 320 } } }}
        >
          {allTeams().map((t) => (
            <MenuItem key={t.team} value={t.team} disabled={t.team === exclude}>
              {t.full_name}
            </MenuItem>
          ))}
        </Select>
      </FormControl>
    </Box>
  );
}
