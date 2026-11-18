/**
 * Plain-language definitions for every piece of jargon the app puts on screen.
 *
 * Elo, log-odds, Game Score, Brier, ECE and AUC all appeared in the interface
 * with no definition anywhere in it, so a reader who did not already know the
 * vocabulary could see the numbers and learn nothing from them. One shared
 * table means the technical names can stay, which this project values, without
 * the words being a wall.
 *
 * Rules for the copy below, because they are easy to lose:
 *  - no term is explained using another term from this table
 *  - every entry carries a concrete example, since a definition on its own
 *    rarely tells a reader what counts as a big number
 *  - no entry quotes this build's own measurements. Those belong beside the
 *    figure in the panel, where they get updated when the model is refitted;
 *    a number baked in here would quietly go stale.
 */
const GLOSSARY = {
  elo: {
    label: 'Elo',
    title: 'Elo rating',
    what: 'One running number for how strong a team is. Every team sits near 1500 to start, '
      + 'a win adds points and a loss takes them away, and beating a strong team adds more '
      + 'than beating a weak one.',
    example: 'A gap of about 75 Elo points is worth roughly 2.5 points a game on the floor.',
  },
  logodds: {
    label: 'log-odds',
    title: 'Log-odds',
    what: 'The scale the model adds its reasons up on. Zero means an even split. A positive '
      + 'number leans to the home team, a negative one to the away team.',
    example: 'Plus 1 is about a 73 in 100 chance, minus 1 about 27 in 100. The app shows this '
      + 'scale because the reasons only add up exactly in it. Converted to percentages they '
      + 'would no longer sum to the figure at the top of the page.',
  },
  gamescore: {
    label: 'Game Score per 36',
    title: 'Game Score per 36 minutes (GS/36)',
    what: 'One number summing up a player’s box score, points, rebounds, assists, steals '
      + 'and blocks, minus missed shots and turnovers, scaled to a full 36 minutes of play so '
      + 'a starter and a bench player can be compared. Higher is better.',
    example: 'A steady starter is around 12 to 16. A star is 20 and up.',
  },
  accuracy: {
    label: 'accuracy',
    title: 'Accuracy',
    what: 'How often the side the model leaned towards actually won.',
    example: 'It only means something next to a baseline. Always picking the home team already '
      + 'wins about 55 games in 100, so that is the number to beat.',
  },
  logloss: {
    label: 'log loss',
    title: 'Log loss',
    what: 'The penalty for being confident and wrong. Saying 90 percent and losing costs far '
      + 'more than saying 55 percent and losing. Lower is better.',
    example: 'Saying 50 percent for every game scores 0.693, so anything below that is doing '
      + 'better than a coin flip.',
  },
  brier: {
    label: 'Brier score',
    title: 'Brier score',
    what: 'How far the stated chance was from what happened, squared, then averaged over every '
      + 'game. Lower is better, and 0 would be perfect.',
    example: 'Saying 50 percent for every game scores 0.25.',
  },
  ece: {
    label: 'calibration gap',
    title: 'Average calibration gap (ECE)',
    what: 'Take every game the model called about 70 percent and check how often those games '
      + 'actually went that way. Do that for each range of the scale. This number is the '
      + 'average size of the miss, so it answers whether 70 percent really means 70 percent.',
    example: 'A gap of 0.01 means the stated chance was off by about 1 point of probability on '
      + 'average. It is an average, so one particular range can be off by more than that, '
      + 'which is what the curve above shows.',
  },
  auc: {
    label: 'AUC',
    title: 'AUC, or ranking quality',
    what: 'Take one game the home team won and one it lost, at random. AUC is how often the '
      + 'model gave the higher chance to the game that the home team actually won.',
    example: '0.5 is a coin flip and 1.0 is perfect. 0.70 means it puts the right side higher '
      + 'about 7 times in 10. It says nothing about whether the percentages themselves are '
      + 'honest, only about the ordering.',
  },
  backtest: {
    label: 'backtest',
    title: 'Backtest',
    what: 'The model is run over games that had already finished, and that were kept out of its '
      + 'training, then scored against what actually happened.',
    example: 'It is not the same as a live record. Nothing was published before tipoff and '
      + 'nobody waited to find out, so a backtest shows what the model would have said, not '
      + 'what it did say.',
  },
  holdout: {
    label: 'holdout',
    title: 'Holdout seasons',
    what: 'Seasons kept out of every decision about the model, then scored once at the end, '
      + 'one season at a time by a version that had only seen earlier seasons.',
    // The second half matters and used to be missing here as well as in the
    // panel. Scoring on games a model learned from flatters it; so does
    // claiming a shipped model has never seen them when it has.
    example: 'Scoring on games a model has already learned from flatters it, the way marking '
      + 'your own homework does. A holdout is the fix for that. The version that answers you '
      + 'is then refitted on those seasons too, so the figures score the method rather than '
      + 'that final fit.',
  },
};

/** One glossary entry, or null when the term is not one this table knows. */
export function glossaryTerm(key) {
  const k = String(key == null ? '' : key).trim().toLowerCase();
  return GLOSSARY[k] || null;
}

/** Every key, for the tests and for anything that wants to list the glossary. */
export function glossaryKeys() {
  return Object.keys(GLOSSARY);
}

export default GLOSSARY;
