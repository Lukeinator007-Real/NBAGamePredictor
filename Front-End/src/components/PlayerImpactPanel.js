import React, { useEffect, useRef } from 'react';
import {
  Alert, Box, Button, Checkbox, Chip, FormControlLabel, Table, TableBody, TableCell,
  TableHead, TableRow, Typography, useMediaQuery,
} from '@mui/material';
import { useTheme } from '@mui/material/styles';
import Explain from './Explain';
import {
  rotationTalent, formatDay, formatNumber, participationWindow,
} from '../lib/predictionFields';
import { atCap, CAP_MESSAGE, MAX_OUT_PER_SIDE } from '../lib/overrides';

/**
 * `status` on the synthetic row the API appends when a side has more projected
 * slots than the table lists. It carries the minutes and the rating points the
 * named rows do not, so the Rating points column adds up to the figure the
 * model used instead of landing a few percent short of it with no explanation.
 * Must match api/routes/roster.py UNLISTED_STATUS.
 */
export const UNLISTED_STATUS = 'minutes_not_listed';

/** A minute share as whole percentage points, or an empty cell. */
function formatShare(value) {
  return Number.isFinite(value) ? `${(value * 100).toFixed(1)}%` : '';
}

/**
 * Who actually drives each team's rating.
 *
 * Three things this panel must not do, all of which it used to do.
 *
 * It must not print a rating it computed itself. The API shares each player's
 * minutes against the WHOLE roster and then sends only the top 12, so summing
 * the visible rows gives a number a few percent below the one the model used.
 * The rating chip now shows `rotation.<side>.talent`, which is the model's own
 * value, and the row sum is labelled as the part that is listed.
 *
 * It must not let an override become unreachable. A player marked out has his
 * weight zeroed, sorts last, and falls outside the top 12, so his row (and his
 * checkbox) disappears on the 24 of 30 teams with more than 12 projected
 * players. Every marked-out player therefore also appears as a removable chip
 * above the table, driven by the local override list rather than by the
 * payload, plus a reset for the whole side. Since the control the reader just
 * used is the thing that vanishes, focus is moved to that chip, see
 * `useFocusRescue` below.
 *
 * It must not let the user build a line-up the model cannot speak about. Mark
 * out eleven of twelve and the availability and minute-concentration inputs
 * land tens of standard deviations outside anything in training, where the
 * calibration step has no support, and the app answers 99 percent in the same
 * bold type as a normal prediction. Four per side is the limit, the remaining
 * boxes are disabled once it is reached, and the reason is on screen rather
 * than implied by a control that quietly stops working.
 *
 * The checkbox is a user override, not a data feed. There is no injury source in
 * this dataset, so the only way to model "he sits tonight" is for a human to say so.
 *
 * WHY THE TWO SIDES STACK SO LATE
 *
 * The Out column was clipped off both tables between roughly 824 and 1091 CSS
 * px, which is an ordinary non-maximised laptop window: measured in a browser
 * at 1024, each side box was 440px against a table that wants 474, so the
 * header rendered as one clipped glyph and 34 of the checkbox's 38px were off
 * screen, while the copy below tells the reader to use it. Two tables of this
 * width need about 1100px of container before they fit side by side, so they
 * stack below `lg` rather than below `md`: stacking at `md` would have left
 * the whole 900 to 1091 band clipped, which is most of the band the defect was
 * measured in. Below `sm` the table itself is the wrong shape for the width,
 * so each player becomes a card with a labelled Out control.
 */

/**
 * Keep the keyboard somewhere real when the control the reader used unmounts.
 *
 * Marking a player out zeroes his weight, so the API drops his row from the
 * top twelve, so the checkbox that was just activated is removed from the
 * document and focus falls to the body. A keyboard reader is then at the top
 * of the page with no idea what happened, every single time they use the only
 * interactive control in the product.
 *
 * The rescue is deliberately narrow. `pending` is set only by a real
 * activation, the effect does nothing unless focus has actually been lost, and
 * it moves focus to that player's own chip, which is the control that replaces
 * the checkbox and undoes the same action.
 */
function useFocusRescue(forcedOut, rows) {
  const pending = useRef(null);
  const chips = useRef({});
  // The same problem one control along. "Reset <team> availability" is inside
  // the block that only exists while something is marked out, so a successful
  // reset removes the button that did it, focus falls to the body, and a
  // keyboard reader is returned to the top of the page by the control whose
  // whole job was to put things back. Armed only by a real reset, and it moves
  // focus to the first Out box on that side, which is the control that
  // replaces the one that vanished and starts the same action again.
  const resetting = useRef(false);
  const region = useRef(null);

  useEffect(() => {
    if (!resetting.current) return;
    // The reset has not landed yet, so the button is still on screen.
    if (forcedOut.length > 0) return;
    resetting.current = false;
    const active = document.activeElement;
    const lost = !active || active === document.body
      || !document.body.contains(active);
    if (!lost) return;
    const root = region.current;
    if (!root || typeof root.querySelector !== 'function') return;
    const box = root.querySelector('input[type="checkbox"]:not([disabled])');
    const target = box || root.querySelector('[data-focus-fallback]');
    if (target && typeof target.focus === 'function') target.focus();
  });

  useEffect(() => {
    const id = pending.current;
    if (id == null) return;
    // Put back rather than taken out: the row stays, so does the focus.
    if (!forcedOut.includes(id)) { pending.current = null; return; }
    // The row is still listed, so the checkbox the reader used is still there.
    if (rows.some((p) => p.person_id === id)) return;
    const active = document.activeElement;
    const lost = !active || active === document.body
      || !document.body.contains(active);
    if (!lost) { pending.current = null; return; }
    const node = chips.current[id];
    if (node && typeof node.focus === 'function') node.focus();
    pending.current = null;
  });

  return {
    chips,
    region,
    arm: (personId) => { pending.current = personId; },
    armReset: () => { resetting.current = true; },
  };
}

function Side({
  players, side, color, teamName, onToggleOut, onResetSide, forcedOut, outNames,
  talent, otherTalent, otherTeamName, windowText, compact, fromLink,
}) {
  const rows = players.filter((p) => p.side === side);
  // The synthetic row is not a player: it carries the minutes the table does
  // not list, so it is counted in the column total and not in "N players".
  const named = rows.filter((p) => p.status !== UNLISTED_STATUS);
  const { chips, region, arm, armReset } = useFocusRescue(forcedOut, named);
  if (rows.length === 0 && forcedOut.length === 0) {
    return (
      <Box sx={{ flexBasis: { xs: '100%', lg: 'calc(50% - 16px)' }, flexGrow: 1, minWidth: 0 }}>
        <Typography variant="subtitle1" component="h3" gutterBottom>{teamName}</Typography>
        <Alert severity="info">
          No projected rotation came back for this team, so there is nothing to list. That
          happens when the state snapshot has no recent minutes for the roster.
        </Alert>
      </Box>
    );
  }
  const rowSum = rows.reduce((s, p) => s + (Number.isFinite(p.contribution) ? p.contribution : 0), 0);
  const rating = talent != null ? talent : rowSum;
  const missing = rating - rowSum;
  const nameOf = (id) => outNames[id] || `player ${id}`;
  const full = atCap(forcedOut);
  const capId = `out-cap-${side}`;

  /** The out state, the disabled state and the callbacks for one player. */
  const controlFor = (p) => {
    const unlisted = p.status === UNLISTED_STATUS;
    const out = !unlisted
      && (forcedOut.includes(p.person_id) || p.status === 'user_marked_out');
    return {
      unlisted,
      out,
      // A ticked box always stays usable, or the override would be a one-way
      // door. Only the untickable rest go disabled.
      blocked: full && !out,
      toggle: () => { arm(p.person_id); onToggleOut(side, p.person_id, p.name); },
      inputProps: {
        'aria-label': `mark ${p.name}, ${teamName}, out`,
        'aria-describedby': full && !out ? capId : undefined,
      },
    };
  };

  /* A share, not a games count. The chip used to read "played 3/5", where the
     5 was the server's rolling window hardcoded here and the 3 was a rounded
     reconstruction from a rate: a rate of 0.5 printed as 3 of 5 when the truth
     was 2 or 3 and the UI could not tell which. The share is what the payload
     actually carries. */
  const participationChip = (p) => (Number.isFinite(p.participation_rate)
    && p.participation_rate < 0.8 ? (
    <Chip
      size="small"
      variant="outlined"
      sx={{ ml: 0.75, height: 18 }}
      label={`played ${Math.round(p.participation_rate * 100)}% of ${windowText}`}
    />
  ) : null);

  /* What the model prices this slot's minutes at. Equal to the player's own
     GS/36 for everyone who plays; the replacement figure for a slot the user
     sat, because somebody off the bench plays those minutes and the model
     knows it. Both are shown, because seeing the one the model used is what
     lets a reader follow the team rating down. */
  const ratingCell = (p, c) => (
    c.out && p.effective_gs36 != null && p.effective_gs36 !== p.gs36 ? (
      <>
        <Box component="span" sx={{ textDecoration: 'line-through',
                                    color: 'text.secondary', mr: 0.5 }}>
          {formatNumber(p.gs36, 1, '')}
        </Box>
        {formatNumber(p.effective_gs36, 1, '')}
      </>
    ) : formatNumber(p.gs36, 1, '')
  );

  return (
    <Box ref={region}
         sx={{ flexBasis: { xs: '100%', lg: 'calc(50% - 16px)' }, flexGrow: 1, minWidth: 0 }}>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1, flexWrap: 'wrap' }}>
        <Box sx={{ width: 12, height: 12, borderRadius: '2px', bgcolor: color,
                   border: '1px solid', borderColor: 'divider' }} />
        {/* tabIndex -1 and the marker are the landing place of last resort for
            the reset rescue above: not in the tab order, focusable only when
            something moves focus there deliberately, and it announces the team
            whose rotation just changed. */}
        <Typography variant="subtitle1" component="h3" tabIndex={-1}
                    data-focus-fallback="">{teamName}</Typography>
        {/* A bare "rating 12.34" has no units and no scale, so the opponent's
            figure is shown beside it: the comparison is the only thing that
            makes the number mean anything to a reader. */}
        <Chip
          size="small"
          variant="outlined"
          label={otherTalent != null
            ? `rating ${rating.toFixed(2)} against ${otherTalent.toFixed(2)}`
            : `rating ${rating.toFixed(2)}`}
          aria-label={otherTalent != null
            ? `${teamName} rotation rating ${rating.toFixed(2)}, `
              + `${otherTeamName} ${otherTalent.toFixed(2)}`
            : `${teamName} rotation rating ${rating.toFixed(2)}`}
        />
      </Box>

      {forcedOut.length > 0 && (
        <Box sx={{ mb: 1.5, display: 'flex', gap: 0.75, alignItems: 'center', flexWrap: 'wrap' }}>
          <Typography variant="body2" sx={{ color: 'text.secondary' }}>
            {/* A shared link carries the out-list in the query string, so the
                recipient was being told that THEY marked these players out,
                about a scenario someone else built. */}
            {fromLink ? 'Marked out in this link' : 'Marked out by you'}
            {' '}({forcedOut.length} of {MAX_OUT_PER_SIDE}):
          </Typography>
          {forcedOut.map((id) => (
            <Chip
              key={id}
              size="small"
              // Outlined, because this chip plus the reset button are the only
              // way back from an override whose row has vanished, and a filled
              // MUI chip composites at 1.19:1 on the light card and 1.64:1 on
              // the dark one, which looks like plain text at rest.
              variant="outlined"
              ref={(node) => { chips.current[id] = node; }}
              label={nameOf(id)}
              onClick={() => onToggleOut(side, id, nameOf(id))}
              onDelete={() => onToggleOut(side, id, nameOf(id))}
              aria-label={`put ${nameOf(id)} back in the ${teamName} rotation`}
            />
          ))}
          <Button size="small" variant="outlined"
                  onClick={() => { armReset(); onResetSide(side); }}>
            Reset {teamName} availability
          </Button>
        </Box>
      )}

      {full && (
        <Alert severity="info" id={capId} sx={{ mb: 1.5 }}>{CAP_MESSAGE}</Alert>
      )}

      {compact ? (
        <>
          <Typography variant="caption" component="p" sx={{ color: 'text.secondary', mb: 0.5 }}>
            <Explain term="gamescore" />
          </Typography>
          <Box component="ul" aria-label={`${teamName} rotation and rating contributions`}
               sx={{ listStyle: 'none', m: 0, p: 0 }}>
            {rows.map((p) => {
              const c = controlFor(p);
              return (
                <Box
                  component="li"
                  key={c.unlisted ? `${side}-unlisted` : p.person_id}
                  sx={{ border: '1px solid', borderColor: 'divider', borderRadius: 1,
                        p: 1.5, mb: 1, bgcolor: c.out ? 'action.hover' : 'transparent' }}
                >
                  <Box sx={{ display: 'flex', justifyContent: 'space-between',
                             alignItems: 'flex-start', gap: 1 }}>
                    {/* A div, not a p: the participation chip beside the name
                        is a div itself, and a div inside a p is invalid HTML
                        that the browser silently reparents. */}
                    <Typography variant="subtitle2" component="div"
                                sx={{ textDecoration: c.out ? 'line-through' : 'none',
                                      color: c.unlisted ? 'text.secondary' : 'inherit',
                                      fontStyle: c.unlisted ? 'italic' : 'normal' }}>
                      {p.name}
                      {participationChip(p)}
                    </Typography>
                    {!c.unlisted && (
                      <FormControlLabel
                        sx={{ mr: 0 }}
                        label="Out"
                        control={(
                          <Checkbox size="small" checked={c.out} disabled={c.blocked}
                                    onChange={c.toggle} inputProps={c.inputProps} />
                        )}
                      />
                    )}
                  </Box>
                  <Typography variant="body2" sx={{ color: 'text.secondary',
                                                    fontVariantNumeric: 'tabular-nums' }}>
                    {`Proj min ${formatNumber(p.exp_minutes, 1, 'not reported')}, `}
                    {`min share ${formatShare(p.minute_share) || 'not reported'}, `}
                    {`GS/36 ${formatNumber(
                      c.out && p.effective_gs36 != null ? p.effective_gs36 : p.gs36,
                      1, 'not reported',
                    )}, `}
                    {`rating points ${formatNumber(p.contribution, 2, 'not reported')}`}
                  </Typography>
                </Box>
              );
            })}
          </Box>
        </>
      ) : (
        <Box sx={{ overflowX: 'auto' }} tabIndex={0} role="group"
             aria-label={`${teamName} rotation table, scrollable`}>
          <Table size="small" aria-label={`${teamName} rotation and rating contributions`}>
            <TableHead>
              <TableRow>
                <TableCell>Player</TableCell>
                <TableCell align="right">Proj min</TableCell>
                {/* The share is what the rating is actually built from, and
                    without it on screen no reader can check a row: Rating
                    points is this column times the next one, and until now
                    only one of the three numbers was shown. The API has sent
                    it all along. */}
                <TableCell align="right">Min share</TableCell>
                {/* The header's own text, with the glossary control named by
                    it rather than replacing it. While the button carried an
                    aria-label, the column header's accessible name became
                    "What Game Score per 36 minutes (GS/36) means" and every
                    cell under it was announced with that sentence first. */}
                <TableCell align="right">
                  <Explain term="gamescore">GS/36</Explain>
                </TableCell>
                <TableCell align="right">Rating points</TableCell>
                <TableCell align="center">Out</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {rows.map((p) => {
                const c = controlFor(p);
                return (
                  <TableRow key={c.unlisted ? `${side}-unlisted` : p.person_id}
                            sx={{ bgcolor: c.out ? 'action.hover' : 'transparent' }}>
                    <TableCell component="th" scope="row"
                               sx={{ textDecoration: c.out ? 'line-through' : 'none',
                                     color: c.unlisted ? 'text.secondary' : 'inherit',
                                     fontStyle: c.unlisted ? 'italic' : 'normal' }}>
                      {p.name}
                      {participationChip(p)}
                    </TableCell>
                    <TableCell align="right" sx={{ fontVariantNumeric: 'tabular-nums' }}>
                      {formatNumber(p.exp_minutes, 1, '')}
                    </TableCell>
                    <TableCell align="right" sx={{ fontVariantNumeric: 'tabular-nums' }}>
                      {formatShare(p.minute_share)}
                    </TableCell>
                    <TableCell align="right" sx={{ fontVariantNumeric: 'tabular-nums' }}>
                      {ratingCell(p, c)}
                    </TableCell>
                    <TableCell align="right" sx={{ fontVariantNumeric: 'tabular-nums' }}>
                      {formatNumber(p.contribution, 2, '')}
                    </TableCell>
                    <TableCell align="center" padding="none">
                      {!c.unlisted && (
                        <Checkbox size="small" checked={c.out} disabled={c.blocked}
                                  onChange={c.toggle} inputProps={c.inputProps} />
                      )}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </Box>
      )}

      {/* The column now reconciles by construction: the API shares every slot
          on its projected minutes, which a mark-out does not change, and
          prices each share at the rating of whoever plays those minutes. So
          this caption states a check the reader can repeat, and the residual
          branch is kept for the case where the payload and the model really do
          disagree rather than being the normal state of the table. */}
      <Typography variant="caption" component="p" sx={{ mt: 0.75, color: 'text.secondary' }}>
        {Math.abs(missing) < 0.005
          ? `These ${named.length} rows add up to the ${rating.toFixed(2)} rating the model used.`
          : `The ${named.length} players listed account for ${rowSum.toFixed(2)} of the `
            + `${rating.toFixed(2)} rating, and ${missing.toFixed(2)} is unaccounted for.`}
      </Typography>
    </Box>
  );
}

export default function PlayerImpactPanel({
  prediction, colors, forcedOut, outNames, onToggleOut, onResetSide, fromLink,
}) {
  const theme = useTheme();
  // Below sm the table is the wrong shape for the width, so each player
  // becomes a card. The markup differs rather than the CSS, because a table
  // that reflows into cards has to stop being a table.
  const compact = useMediaQuery(theme.breakpoints.down('sm'));
  if (!prediction) return null;
  const { players, matchup, meta } = prediction;
  const stateDay = formatDay(meta && meta.state_as_of);
  const n = participationWindow(prediction);
  const windowText = n != null ? `last ${n} games` : 'recent games';
  const homeTalent = rotationTalent(prediction, 'home');
  const awayTalent = rotationTalent(prediction, 'away');

  return (
    <Box>
      <Typography variant="h6" component="h2" gutterBottom>Players</Typography>
      <Typography variant="body2" sx={{ color: 'text.secondary', mb: 2 }}>
        Projected minutes come from each player&apos;s share of his team&apos;s {windowText}
        {stateDay ? ` as of ${stateDay}` : ''}. &ldquo;Rating points&rdquo; is minute share
        multiplied by the production per 36 minutes of whoever plays those minutes, which is how
        the model builds the team rating, so the column adds up to it. Only the top 12 players
        get a row of their own; anyone below them is carried as one line. Marking a player out
        does not delete his minutes, it hands them to a replacement-level bench body, so his
        minute share is unchanged and the rating attached to it falls. The rating beside each
        team name is the one the model used, and it is shown against the other team&apos;s so
        the figure has something to be read against.
        Tick <em>Out</em> to see the prediction without a player, then untick the box or
        remove the chip to put him back. Up to {MAX_OUT_PER_SIDE} players per team: beyond that
        the line-up is too far from anything the model was trained on for the answer to mean
        much.
      </Typography>
      <Box sx={{ display: 'flex', gap: 4, flexWrap: 'wrap', alignItems: 'flex-start' }}>
        <Side players={players} side="home" color={colors.home}
              teamName={matchup.home.full_name} onToggleOut={onToggleOut}
              onResetSide={onResetSide} forcedOut={forcedOut.home} outNames={outNames}
              talent={homeTalent} otherTalent={awayTalent}
              otherTeamName={matchup.away.full_name} windowText={windowText}
              compact={compact} fromLink={fromLink} />
        <Side players={players} side="away" color={colors.away}
              teamName={matchup.away.full_name} onToggleOut={onToggleOut}
              onResetSide={onResetSide} forcedOut={forcedOut.away} outNames={outNames}
              talent={awayTalent} otherTalent={homeTalent}
              otherTeamName={matchup.home.full_name} windowText={windowText}
              compact={compact} fromLink={fromLink} />
      </Box>
    </Box>
  );
}
