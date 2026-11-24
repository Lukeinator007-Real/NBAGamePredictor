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
 *
 * WHY THE RECORD AND THE RANK ARE HERE
 *
 * This was 30 names in alphabetical order, so a reader who does not follow the
 * NBA had nothing to choose on and no way to answer "is Denver better than
 * Boston" except by inventing a matchup and reading the answer. `/api/teams`
 * has served `record` and `elo_rank` for all 30 teams since the route existed
 * and nothing asked for it.
 *
 * It says "rated" and not "ranked", and the rank is the Elo order the API
 * sends, not a standings position. The two are different and a reader who
 * takes one for the other will think the page is wrong. The sentence that says
 * the win-loss record is not one of the model's inputs is NOT repeated here:
 * it belongs beside the probability it explains, which is where the
 * contradiction a reader notices actually appears.
 */

/** One team's orientation line, "15-9 · rated 3rd", or '' when nothing is known. */
export function teamContextLine(info) {
  if (!info) return '';
  const parts = [];
  if (info.record) parts.push(info.record);
  if (info.eloRank != null) parts.push(`rated ${ordinal(info.eloRank)}`);
  return parts.join(' · ');
}

/** 1 to "1st", 2 to "2nd", and so on, for the 30 ranks this ever sees. */
function ordinal(n) {
  const v = Math.round(n);
  const tens = v % 100;
  if (tens >= 11 && tens <= 13) return `${v}th`;
  const last = v % 10;
  if (last === 1) return `${v}st`;
  if (last === 2) return `${v}nd`;
  if (last === 3) return `${v}rd`;
  return `${v}th`;
}

export default function TeamPicker({ label, value, exclude, onChange, fill, info }) {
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
      {/* 264 and not 240: at 240 a longer orientation line, "17-6 rated 2nd"
          beside "Denver Nuggets", overflowed the control and the last glyph
          rendered under the dropdown arrow on the closed field. */}
      <FormControl sx={{ width: { xs: '100%', sm: 264 } }} size="small">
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
          {allTeams().map((t) => {
            const context = teamContextLine((info || {})[t.team]);
            return (
              <MenuItem key={t.team} value={t.team} disabled={t.team === exclude}>
                <Box sx={{ display: 'flex', alignItems: 'baseline', gap: 1,
                           justifyContent: 'space-between', width: '100%' }}>
                  <Box component="span">
                    {t.team === exclude
                      ? `${t.full_name} (picked on the other side)`
                      : t.full_name}
                  </Box>
                  {/* Not aria-hidden. The record and the rank are the reason
                      this is here at all, and hiding them from the accessible
                      name would put the whole point of the change out of reach
                      of the reader who has the least other way to get it. */}
                  {context && (
                    <Box component="span" sx={{ color: 'text.secondary', fontSize: '0.8125rem',
                                                whiteSpace: 'nowrap' }}>
                      {context}
                    </Box>
                  )}
                </Box>
              </MenuItem>
            );
          })}
        </Select>
      </FormControl>
      {/* No repeat of the record under the control. MUI renders the SELECTED
          option's own children as the field's value, so the chosen team's line
          is already on screen with the menu closed, and a second copy two
          lines below it read as two different facts about the same team. */}
    </Box>
  );
}
