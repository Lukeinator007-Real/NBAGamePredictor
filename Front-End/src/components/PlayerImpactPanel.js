import React from 'react';
import {
  Alert, Box, Button, Checkbox, Chip, Table, TableBody, TableCell,
  TableHead, TableRow, Typography,
} from '@mui/material';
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
 * Must match api/app.py UNLISTED_STATUS.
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
 * payload, plus a reset for the whole side.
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
 */
function Side({
  players, side, color, teamName, onToggleOut, onResetSide, forcedOut, outNames,
  talent, otherTalent, otherTeamName, windowText,
}) {
  const rows = players.filter((p) => p.side === side);
  const named = rows.filter((p) => p.status !== UNLISTED_STATUS);
  if (rows.length === 0 && forcedOut.length === 0) {
    return (
      <Box sx={{ flex: '1 1 340px', minWidth: 0 }}>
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

  return (
    <Box sx={{ flex: '1 1 340px', minWidth: 0 }}>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 1, flexWrap: 'wrap' }}>
        <Box sx={{ width: 12, height: 12, borderRadius: '2px', bgcolor: color }} />
        <Typography variant="subtitle1" component="h3">{teamName}</Typography>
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
            Marked out by you ({forcedOut.length} of {MAX_OUT_PER_SIDE}):
          </Typography>
          {forcedOut.map((id) => (
            <Chip
              key={id}
              size="small"
              label={nameOf(id)}
              onClick={() => onToggleOut(side, id, nameOf(id))}
              onDelete={() => onToggleOut(side, id, nameOf(id))}
              aria-label={`put ${nameOf(id)} back in the ${teamName} rotation`}
            />
          ))}
          <Button size="small" onClick={() => onResetSide(side)}>
            Reset {teamName} availability
          </Button>
        </Box>
      )}

      {full && (
        <Alert severity="info" id={capId} sx={{ mb: 1.5 }}>{CAP_MESSAGE}</Alert>
      )}

      <Box sx={{ overflowX: 'auto' }} tabIndex={0} role="group"
           aria-label={`${teamName} rotation table, scrollable`}>
        <Table size="small" aria-label={`${teamName} rotation and rating contributions`}>
          <TableHead>
            <TableRow>
              <TableCell>Player</TableCell>
              <TableCell align="right">Proj min</TableCell>
              {/* The share is what the rating is actually built from, and
                  without it on screen no reader can check a row: Rating points
                  is this column times the next one, and until now only one of
                  the three numbers was shown. The API has sent it all along. */}
              <TableCell align="right">Min share</TableCell>
              <TableCell align="right">
                <Explain term="gamescore">GS/36</Explain>
              </TableCell>
              <TableCell align="right">Rating points</TableCell>
              <TableCell align="center">Out</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {rows.map((p) => {
              const unlisted = p.status === UNLISTED_STATUS;
              const out = !unlisted
                && (forcedOut.includes(p.person_id) || p.status === 'user_marked_out');
              // A ticked box always stays usable, or the override would be a
              // one-way door. Only the untickable rest go disabled.
              const blocked = full && !out;
              return (
                <TableRow key={unlisted ? `${side}-unlisted` : p.person_id}
                          sx={{ bgcolor: out ? 'action.hover' : 'transparent' }}>
                  <TableCell component="th" scope="row"
                             sx={{
                               textDecoration: out ? 'line-through' : 'none',
                               color: unlisted ? 'text.secondary' : 'inherit',
                               fontStyle: unlisted ? 'italic' : 'normal',
                             }}>
                    {p.name}
                    {/* A share, not a games count. The chip used to read
                        "played 3/5", where the 5 was the server's rolling
                        window hardcoded here and the 3 was a rounded
                        reconstruction from a rate: a rate of 0.5 printed as 3
                        of 5 when the truth was 2 or 3 and the UI could not
                        tell which. The share is what the payload actually
                        carries. */}
                    {Number.isFinite(p.participation_rate) && p.participation_rate < 0.8 && (
                      <Chip
                        size="small"
                        variant="outlined"
                        sx={{ ml: 0.75, height: 18 }}
                        label={`played ${Math.round(p.participation_rate * 100)}% of ${windowText}`}
                      />
                    )}
                  </TableCell>
                  <TableCell align="right" sx={{ fontVariantNumeric: 'tabular-nums' }}>
                    {formatNumber(p.exp_minutes, 1, '')}
                  </TableCell>
                  <TableCell align="right" sx={{ fontVariantNumeric: 'tabular-nums' }}>
                    {formatShare(p.minute_share)}
                  </TableCell>
                  {/* A sat player's minutes are played by somebody, so the
                      rating the model prices this slot at is the replacement
                      figure, not his own. Showing both is what lets the reader
                      see where the team rating went. */}
                  <TableCell align="right" sx={{ fontVariantNumeric: 'tabular-nums' }}>
                    {out && p.effective_gs36 != null && p.effective_gs36 !== p.gs36 ? (
                      <>
                        <Box component="span" sx={{ textDecoration: 'line-through',
                                                    color: 'text.secondary', mr: 0.5 }}>
                          {formatNumber(p.gs36, 1, '')}
                        </Box>
                        {formatNumber(p.effective_gs36, 1, '')}
                      </>
                    ) : formatNumber(p.gs36, 1, '')}
                  </TableCell>
                  <TableCell align="right" sx={{ fontVariantNumeric: 'tabular-nums' }}>
                    {formatNumber(p.contribution, 2, '')}
                  </TableCell>
                  <TableCell align="center" padding="none">
                    {!unlisted && (
                      <Checkbox size="small" checked={out} disabled={blocked}
                                onChange={() => onToggleOut(side, p.person_id, p.name)}
                                inputProps={{
                                  'aria-label': `mark ${p.name}, ${teamName}, out`,
                                  'aria-describedby': blocked ? capId : undefined,
                                }} />
                    )}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </Box>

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
  prediction, colors, forcedOut, outNames, onToggleOut, onResetSide,
}) {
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
      <Box sx={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
        <Side players={players} side="home" color={colors.home}
              teamName={matchup.home.full_name} onToggleOut={onToggleOut}
              onResetSide={onResetSide} forcedOut={forcedOut.home} outNames={outNames}
              talent={homeTalent} otherTalent={awayTalent}
              otherTeamName={matchup.away.full_name} windowText={windowText} />
        <Side players={players} side="away" color={colors.away}
              teamName={matchup.away.full_name} onToggleOut={onToggleOut}
              onResetSide={onResetSide} forcedOut={forcedOut.away} outNames={outNames}
              talent={awayTalent} otherTalent={homeTalent}
              otherTeamName={matchup.home.full_name} windowText={windowText} />
      </Box>
    </Box>
  );
}
