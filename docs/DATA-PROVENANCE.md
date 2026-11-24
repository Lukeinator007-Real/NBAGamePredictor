# Data provenance and licence record

What is known about where this project's input data came from, what is not
known, and how to find out. The short version: the files are identified
precisely by hash, their redistributor is now identified on strong
circumstantial evidence, and the terms on the data underneath that
redistribution are still not established. This document separates those three
things on purpose, because collapsing them is how a project ends up believing it
has a licence it does not have.

Written 2026-11-18 and extended the same day with the source identification in
section 1 and the search results in section 4. The measurements in it were taken
with `Back-End/scripts/data_manifest.py`, run read only against the working copy
on the owner's machine.

Nothing here is legal advice. Where a question needs a lawyer, it says so.

---

## 1. The files the model actually reads

Three files, all under `Back-End/data/raw`, all read by exactly one module
(`Back-End/nba/ingest/readers.py`) under explicit column allowlists. Nothing in
the modelling or serving path reads `data/processed` at all.

| File | Size | Rows | Columns | Date range in the data |
|---|---|---|---|---|
| `Games.csv` | 9.6 MB | 72,304 | 17 | 1946-11-26 to 2025-12-07 |
| `TeamStatistics.csv` | 32.6 MB | 144,608 | 48 | 1946-11-26 to 2025-12-07 |
| `PlayerStatistics.csv` | 303.8 MB | 1,639,236 | 35 | 1946-11-26 to 2025-12-07 |

SHA-256, as measured on 2026-11-18:

```
Games.csv            45941d4c87303e9f7e672a0719eb87eca9b0f7077ffaed75dc5b24ae8e866f99
TeamStatistics.csv   ab888298c417c517ca09e99eeb9d8eba8cffb604d35ab6d2700049abab2588a7
PlayerStatistics.csv a531c6b3a26df173cd592d7116bc0187814a6786af20c88d91bfb26f11ec73c2
```

These three hashes are the identity of the snapshot every published metric in
this project was measured on. They are recorded here because
`Back-End/reports/` is gitignored, so a manifest written there is not part of
the repository, and because a hash is the one thing that lets a candidate source
be confirmed or refuted later: re-download, re-hash, compare.

Game class counts in `Games.csv`, from digit 0 of `gameId`: 65,957 regular
season, 4,441 playoff, 1,873 preseason, 31 play in, 2 cup final.

### Shape of the data, which is a clue and not a source

Verified by reading the headers:

- These three use NBA style camelCase field names (`gameId`,
  `gameDateTimeEst`, `personId`, `hometeamCity`, `plusMinusPoints`) and
  integer NBA entity ids (`teamId` values such as 1610612738, `arenaId`,
  `personId`).
- That naming matches the NBA's own published field names rather than
  Basketball-Reference's. It does not establish which service, intermediary or
  redistribution the files came through, and it does not establish terms.

### The source of the trio, identified 2026-11-18

Identified, not proven, and the difference is the point of this subsection.

The candidate is the Kaggle dataset "NBA Dataset: Box Scores and Stats
(1947 - Today)" by Eoin A Moore, at
<https://www.kaggle.com/datasets/eoinamoore/historical-nba-data-and-player-box-scores>.
That page was retrieved and read on 2026-11-18 during this fix batch. As the
page states: the licence is "CC0: Public Domain", the expected update frequency
is Daily, and it carries the line "Thanks to NBA.com for the underlying data."

The evidence, so a reader can weigh it instead of taking the conclusion. The
first and last items are what the page says; the middle two were verified
locally on 2026-11-18 by reading the headers of the files in `Back-End/data/raw`:

- The dataset ships `PlayerStatistics.csv`, `TeamStatistics.csv` and `Games.csv`,
  which is exactly the trio in the table above, alongside `Players.csv`,
  `TeamHistories.csv` and others.
- The page lists the first ten columns of `Games.csv` as gameId,
  gameDateTimeEst, hometeamCity, hometeamName, hometeamId, awayteamCity,
  awayteamName, awayteamId, homeScore, awayScore. The header of this project's
  `Games.csv` is those ten, in exactly that order, followed by winner, gameType,
  attendance, arenaId, gameLabel, gameSubLabel, seriesGameNumber. Seventeen
  columns, as the table above records.
- The spelling idiom is the fingerprint. The lowercase t in `hometeamCity` and
  `awayteamCity` is unusual, and the same idiom appears in this project's
  `PlayerStatistics.csv` header as `playerteamCity` and `opponentteamCity`.
- Coverage matches. The dataset is described as 1947 to today; this snapshot runs
  1946-11-26 to 2025-12-07. This project's `Games.csv` carries 17 columns against
  23 on the page today, which is consistent with the page's note that recent
  entries carry expanded data and with this being an older snapshot.

**This is not confirmed by hash, and it cannot be.** The dataset updates daily,
so a download today will not match the three SHA-256 values above, which were
measured on a snapshot whose content ends 2025-12-07. The hash route that step 3
of section 4 calls decisive is closed for this candidate rather than skipped. The
identification rests on the file name set and the exact column sequence: strong
circumstantial evidence, not proof. The hashes stay recorded above because they
are still the identity of the snapshot every published metric was measured on.

**What the licence settles, and what it does not.** CC0 on that page is the
uploader's declaration over their own compilation. The page itself credits
NBA.com for the underlying data, and an uploader cannot place a third party's
data into the public domain. So: the redistribution these files were taken from
is offered as CC0, the underlying data is NBA.com's, and whether NBA.com's terms
reach a model trained on box scores is the question that is still open. Nothing
here says the data is CC0 and therefore free for commercial use. That split is
carried into U2 and U6 below, and it is the part that would need a lawyer before
money is involved.

### The underlying layer's terms, read 2026-11-23

The subsection above left one thing unread: NBA.com's own terms, which govern
the data underneath the redistribution. They were retrieved and read in full on
2026-11-23, at <https://www.nba.com/termsofuse>, a page carrying
"LAST UPDATED: July 13, 2026". Three clauses bear on this project, quoted as
they appear there.

- Section 1, OWNERSHIP AND USE RESTRICTIONS, limits the permission it grants to
  "your personal, noncommercial use", and to "any single computer". The same
  section lists "statistics, updated scores" inside Basketball Content, which it
  says may not be "reproduced, republished, uploaded, posted, modified, reused,
  transmitted" without written permission.
- Section 9, NBA STATISTICS, grants a narrow permission only: the statistics
  "may only be used, displayed, or published for legitimate news reporting or
  private, non-commercial purposes", and require "prominent attribution to
  NBA.com".
- Section 9(vii) prohibits anything that "features a database (in any medium or
  format) of comprehensive, regularly updated statistics" without "the
  Operator's express prior consent".

The document carries no clause naming automated access, scraping or bulk
extraction, and names no developer, API or data-licensing page anywhere in it,
so there is no published route by which the consent Section 9(vii) requires
could be asked for.

**What this settles.** The layer underneath the redistribution is not
permissive. That was the open possibility behind Q8 option 1 in
`docs/reviews/2026-11-19/SUMMARY.md`, and it is now closed on evidence rather
than left to caution: no further reading of a dataset page can make it come out
free. The review's Q8 option 2, that the project stays free and unlisted, is
the answer the evidence supports.

**What this does not settle.** Three things, and none should be compressed away.

- Whether those terms reach a model fitted on box scores, as opposed to the rows
  themselves, is a legal question and still needs a lawyer. Coefficients are not
  the data. See U5.
- The twelve Basketball-Reference style files in section 2 are untouched by
  this. Their licence remains entirely unknown.
- The redistributor problem is unchanged. A reader of the Kaggle page still
  cannot tell what rights the uploader held, and that is U2's split rather than
  something this reading repairs.

**What it means for the project as it stands today.** Nothing that needs
changing. The project is private, unlisted and non-commercial, it redistributes
no rows, and that is the use Section 9 permits, with its attribution condition
met by this document and by the dataset credit recorded above. The clause that
would bite, Section 9(vii), bites on building a database of comprehensive,
regularly updated statistics, which is why a schedule or results feed taken
directly from NBA.com is not an option this project may take. Any move toward a
paid product, a public deployment, or a refreshing feed from that source changes
this paragraph, and has to be decided before the code rather than after.

---

## 2. The Basketball-Reference style files alongside them

Twelve more files sit in `Back-End/data/raw`. The model does not read any of
them. They are referenced only by `Back-End/config/data_schema.json`,
`Back-End/config/schema_config.json` and the two legacy scripts under
`Back-End/data_pipeline/`, which produced the old leaking feature set and are
kept for provenance rather than to be run.

| File | Rows | Columns | Season range |
|---|---|---|---|
| `Advanced.csv` | 33,096 | 30 | 1947 to 2026 |
| `Per 100 Poss.csv` | 27,449 | 34 | 1974 to 2026 |
| `Player Play By Play.csv` | 18,011 | 26 | 1997 to 2026 |
| `Player Season Info.csv` | 33,096 | 8 | 1947 to 2026 |
| `Player Shooting.csv` | 18,011 | 32 | 1997 to 2026 |
| `Player Totals.csv` | 33,096 | 33 | 1947 to 2026 |
| `Team Abbrev.csv` | 1,818 | 5 | 1947 to 2026 |
| `Team Totals.csv` | 1,907 | 28 | 1947 to 2026 |
| `Team Stats Per Game.csv` | 1,907 | 28 | 1947 to 2026 |
| `Team Stats Per 100 Poss.csv` | 1,462 | 28 | 1974 to 2026 |
| `Opponent Stats Per Game.csv` | 1,907 | 28 | 1947 to 2026 |
| `Opponent Stats Per 100 Poss.csv` | 1,462 | 28 | 1974 to 2026 |

Per file SHA-256 values for all nineteen files in the tree are in the manifest
produced by `python scripts/data_manifest.py`.

### Shape of these, which is also a clue and also not a source

Verified by reading the headers:

- snake_case field names with Basketball-Reference's own derived statistics
  (`ws_48`, `bpm`, `vorp`, `ts_percent`, `x3p_ar`, `per`), a `player_id` that is
  a Basketball-Reference player slug rather than an NBA integer, and an `lg`
  column whose values include `BAA` and `ABA` as well as `NBA`.
- Title Case file names containing spaces (`Team Stats Per 100 Poss.csv`) are
  characteristic of a redistributed export rather than of a single API call.

Both observations say the numbers in these twelve files are
Basketball-Reference's. Neither says who exported them, when, or under what
terms, and neither is a licence.

One recorded and relevant observation: `docs/ARCHITECTURE_PLAN.md` notes that
Basketball-Reference's `robots.txt` sets a crawl delay of 3 seconds and
disallows the per game pages (`*/gamelog/`, `*/splits/`, `*/on-off/`,
`*/lineups/`, `*/shooting/`). That was recorded as a reason not to build a
scraper into this project, and it remains one. It is not evidence about where
these files came from.

---

## 3. What is UNVERIFIED

Every item below is an open question. None of it can be settled from the
repository, because the repository contains no acquisition record of any kind:
no download script, no URL, no API client, no credential, no dataset metadata
file, and no `README`, `LICENSE` or `NOTICE` beside the data. The back end
contains no network code at all, so nothing in this tree ever fetched these
files.

**U1. Who published the data, and through what route.** ANSWERED for the NBA
style trio, on the circumstantial evidence set out in section 1: the Kaggle
redistribution "NBA Dataset: Box Scores and Stats (1947 - Today)" by Eoin A
Moore, which itself credits NBA.com for the underlying data. Not proven by hash,
and cannot be, for the reason given there. STILL UNKNOWN for the twelve
Basketball-Reference style files in section 2: they are an export of somebody's
making and no file in the tree names them.

**U2. The licence or terms of use, for either group.** SPLIT, and the split is
the answer rather than a hedge.

- The compilation: the Kaggle page states CC0: Public Domain. That is the
  uploader's declaration over their own compilation of the data.
- The underlying data: NBA.com's, as that same page says. An uploader cannot
  place a third party's data in the public domain, so CC0 on the page does not
  reach it. NBA.com's own terms WERE read on 2026-11-23, which is new since this
  entry was first written, and they are restrictive: personal and noncommercial
  use, with a specific prohibition on databases of comprehensive, regularly
  updated statistics. They are quoted in the subsection at the end of section 1.
  What stays open is whether they reach a model fitted on the rows, not whether
  the layer is permissive. It is not.
- The Basketball-Reference style twelve: still unknown, and the absence of a
  licence file beside them is still not permission.

So there is now a named route and a stated licence for the redistribution, and
no answer at all for the layer underneath it. Do not compress that into "the
data is CC0".

**U3. When the data was obtained.** INFERRED, and recorded as an inference. The
dataset updates daily and this snapshot's content ends 2025-12-07, so the
download almost certainly happened on or about 2025-12-07 or 2025-12-08. That is
reasoning from the content, not a record: no download log, URL or archive was
found, see section 4. Every file in `data/raw` carries the same filesystem
modification time, 2026-09-08T16:05:58Z, which is a copy time and says nothing
about when the data was published or downloaded.

**U4. Whether redistribution is permitted.** PARTLY ANSWERED, and the part that
is answered is not the part that matters. Redistributing the compilation is what
CC0 on the Kaggle page offers, as far as the uploader's own rights go. Whether
NBA.com's terms permit onward redistribution of the underlying rows is unknown,
and that is the question a redistributor would actually be exposed on. Today the
data is gitignored, and `.gitignore` gives size as the reason, not terms, so the
project is not currently redistributing it either way. Do not publish these
files, or a derivative dataset, on the strength of the uploader's declaration
alone.

**U5. Whether publishing the model's parameters is permitted.** Unknown, and it
depends on U2. The project deliberately publishes the coefficients, the
calibration parameters and the measured metrics as its honesty asset, and
`LICENSE` covers them as the owner's own work. If the underlying data turns out
to carry a share alike or non commercial condition, that position may need
revisiting. It is a much weaker exposure than redistributing the rows, because
coefficients are not the data, but it is not automatically clear either.

**U6. Whether any term restricts commercial use.** ANSWERED for the underlying
layer, still SPLIT overall, and the answer is the unwelcome one. CC0 imposes no
restriction on commercial use of the uploader's compilation. NBA.com's terms
over the underlying data were read on 2026-11-23 and they do restrict it:
Section 1 limits use to "personal, noncommercial use" and Section 9 to
"legitimate news reporting or private, non-commercial purposes" with
attribution. So the Kaggle licence line still must not be used as though it
settled this, and the answer it was hoped to supply is not the answer that came
back. What is left for a lawyer is narrower than before: no longer what
NBA.com's terms say, which is now on the record above, but whether they reach a
model's coefficients and a project that redistributes no rows. It remains the
item that has to be answered before money is involved, not after.

**U7. The origin of the thirty team logo SVGs and the league wordmark.** CLOSED
BY REMOVAL on 2026-11-18, not by an answer. Nobody ever established where the
artwork came from, and that is precisely why it was deleted. See section 5.1.

**U8. Whether `data/raw` and `data/processed` still match the copy they were
taken from.** CANNOT BE COMPARED, as of 2026-11-18, because the copy is not
there any more. A recursive search of the whole of the owner's OneDrive on that
date for `Games.csv`, `TeamStatistics.csv` and `PlayerStatistics.csv`, and a
separate search for anything matching `*nba*` in the first four directory
levels, both returned nothing. Name matching works on OneDrive placeholder files
whether or not they have been downloaded locally, so a cloud-only copy would
still have matched. `docs/REBUILD_NOTES.md` used to assert byte identity with a
OneDrive source; nothing ever verified that and nothing can now, so the claim
has been removed from that file rather than restated.

What has been verified is narrower and is the real identity of this snapshot: the
three SHA-256 values in section 1, and the fact that all fifteen files in
`data/raw` still carry exactly the row count and column count that
`Back-End/config/data_schema.json` recorded when it was generated, with no
mismatch on any file. That is consistent with the tree being untouched since
then. It is not the same statement as byte identity with another machine's copy,
and the hashes, not the lost copy, are what a future comparison should be made
against.

---

## 4. How to settle it

In order of likely payoff. Each step either produces a named source with terms,
or rules one out.

1. ~~**Look for the original download.**~~ DONE 2026-11-18, came back empty.
   Searched the Downloads folder and the saved web links on this machine: no NBA
   archive and no saved dataset link. So there is no archive to read a bundled
   licence file out of, which is why section 1's identification rests on column
   sequences instead.
2. ~~**Check the OneDrive folder the data was copied from.**~~ DONE 2026-11-18,
   came back empty, and the route is closed. A recursive search of the whole of
   `C:\Users\luke\OneDrive` for `Games.csv`, `TeamStatistics.csv` and
   `PlayerStatistics.csv`, plus a search for `*nba*` across the first four
   directory levels, returned nothing. Name matching works on OneDrive
   placeholder files whether or not they are downloaded, so a cloud-only copy
   would still have matched. There is no copy there now, so there is no `README`,
   `LICENSE` or `.url` shortcut beside it to find and no version history to date.
   See U8.
3. **Check the download history on any dataset site used.** PARTLY DONE: the
   Kaggle dataset page named in section 1 was read on 2026-11-18 and its licence
   line recorded. What was not done is signing in to look at an account's own
   download history, which is the only thing that would give a dated acquisition
   record for U3 rather than the inference now recorded there. Note that the
   final confirmation step this list calls decisive, SHA-256 against a fresh
   download, is unavailable for that candidate: the dataset updates daily, so
   re-downloading cannot reproduce a 2025-12-07 snapshot.
4. **If the trio came from an API rather than a redistribution**, find the code
   or notebook that called it, outside this repository, and then read that
   operator's terms of use directly. Terms for a statistics endpoint are
   frequently more restrictive than people assume, particularly about
   redistribution and commercial use, so read them rather than inferring them.
5. **Record the answer here.** Replace the relevant U item with the source, the
   licence name, the retrieval date and a link, and keep the hashes next to it
   so the claim stays checkable. If a step comes back empty, write that down too:
   "searched the OneDrive folder on <date>, no licence file present" is a useful
   fact, and it stops the same search being repeated.
6. **If U2 cannot be settled at all**, treat the data as all rights reserved by
   whoever produced it. That is the conservative reading, it costs nothing today
   because the files are already not in git, and it means the only thing that
   needs a decision later is U5.

**Progress on this list, 2026-11-23.** Step 4's instruction, read the operator's
terms directly rather than inferring them, was carried out against NBA.com, the
layer section 1 identifies beneath the redistribution. The result is recorded at
the end of section 1 with the clauses quoted. It was the step most likely to
change the answer and it did, in the direction the list warned about: terms for a
statistics service are frequently more restrictive than people assume, and these
are. It rules out taking a schedule or a results feed directly from NBA.com, and
it moves step 6 from the conservative fallback to the position the evidence
actually supports. Step 3's remaining half, signing in to look at an account's
own download history, is still the only route to a dated acquisition record for
U3. A search of the Downloads folder on 2026-11-23 for archive-shaped files,
which the 2026-11-18 search would have missed because it looked for the CSV names
and for `*nba*` rather than for a downloaded archive, found no NBA or Kaggle
archive either.

---

## 5. Trademarks, which is a separate matter

Stated as a consideration, because it is a real one, and not as legal advice.

### 5.1 The decision taken, 2026-11-18

**The artwork was removed. Team names stay, as nominative use.** Recorded here
with its date and its reasoning, as the end of this section instructs.

Commit `0754e3d`, 2026-11-18, deleted the thirty team logo SVGs that had been
at `Front-End/public/assets/team_logos/` and the league wordmark that had been
at `Front-End/public/assets/logo-nba.svg`. The reasoning, from that commit and
from the state of this document at the time: all thirty logos were Adobe
Illustrator exports carrying no copyright notice, licence, attribution or
metadata element of any kind, no attribution file existed anywhere in the tree,
and the MIT licence added twelve minutes earlier in `983c432` grants nothing
over somebody else's trademarks or artwork. There was therefore no basis on
file for shipping any of it, and no basis was obtainable cheaply.

Team names stayed, on the reasoning that naming a team in order to say who a
prediction is about is nominative use, which is a different kind of use from
shipping that team's logo artwork. What replaced the logos: `TeamPicker` draws
the team's three letter code on the team's own brand colour, routed through
`onFillLabel` so the label provably clears 4.5:1 on all thirty fills, and the
header, favicon and PWA icon use `Front-End/public/assets/app-mark.svg`, which
is the split probability bar with a dashed baseline tick. That mark is this
project's own and carries no league or club iconography.

The deleted files went to the Recycle Bin rather than being destroyed, and they
remain in git history before that commit.

### 5.2 What the repository ships today

Verified by listing the files on 2026-11-18, and asserted by
`Back-End/tests/test_docs_truth.py` so the list cannot quietly go stale again:

- `Front-End/public/assets/` holds exactly one file, `app-mark.svg`, which is
  this project's own artwork.
- All thirty team names and three letter codes, in `Back-End/nba/api/teams.py`
  and throughout the interface.
- All thirty team brand colours, in `Front-End/src/data/team_info.json`, now
  rendered as the fill behind each team's code rather than as artwork.

### 5.3 The question that remains open

It is the names and the colours, not the artwork. A public release of this
interface would still be making trademark use of thirty marks, and trade dress
use of thirty teams' colour pairs, with no licence on file. That is narrower
than the question this section used to describe, and it is narrow enough to ask
cheaply: thirty team names, three letter codes and brand colours, no logos and
no wordmark, in a free application that makes game predictions. It is still a
thing to resolve before distribution rather than after it is noticed.

The considerations behind it, in plain terms:

- Team names, team logos and the league wordmark are trademarks, and the logo
  artwork is also somebody's copyrighted design. Neither the trademarks nor the
  artwork belong to this project, and the MIT licence in `LICENSE` cannot and
  does not grant anything over them. That is said explicitly in `LICENSE`.
- Using a team's name to say which team a prediction is about is a different
  kind of use from shipping that team's logo artwork, and a personal project
  running on one laptop is a different situation again from a published
  application, and both are different again from anything that takes money.
  Those distinctions matter, and they are exactly the distinctions a
  professional would want to apply to the specific plan. Today this is a private
  single user application, which is the mildest end of that range.
- The practical point: a public release of this interface would be making
  trademark use of thirty marks, with no licence on file. U7, which asked where
  the logo artwork came from, is closed by removal rather than by an answer: the
  artwork is gone and nobody ever established its origin.

Options still worth knowing about, in increasing order of effort:

- ~~Ship without the marks.~~ TAKEN for the artwork, 2026-11-18, see 5.1. The
  logo files are gone and the interface uses the three letter codes and team
  colours it already had. It cost some polish, as predicted.
- Ship without the colours too, using a neutral palette, if the brand colours
  are judged to be trade dress worth avoiding. The interface would still name
  the teams.
- Get advice specific to the actual plan, if the plan is public distribution or
  revenue. That is the only route that ends in an authoritative answer, and the
  remaining question is narrow enough to ask cheaply, as stated in 5.3.

Whatever is chosen next, record it in 5.1 with the date and the reasoning, so
the next person to look does not have to start from nothing. That instruction
was already here when the artwork was removed and was not followed for a day,
which is why `Back-End/tests/test_docs_truth.py` now checks the parts of this
section that a file listing can settle.

---

## 6. Publishing this repository, decided 2026-11-24

**The decision was taken to make this repository public as a portfolio piece.**
It was private until this date. Recorded here with its date and its reasoning,
in the same way 5.1 records the artwork decision, because a decision nobody
wrote down is the one thing this document exists to prevent.

### 6.1 What publication puts in the open

The tracked artifacts, which this project deliberately keeps in git so that a
clone can serve a prediction and so that `test_docs_truth.py` can assert every
published figure against them. Concretely:

- Eight tracked `team_state.json` snapshots, each carrying 30 teams and 410
  named player rows, 3,280 rows across the eight. Each row is a player's name,
  their person id, and four DERIVED figures: career Game Score per 36,
  plus-minus per 36, expected minutes, and a participation rate. No box score,
  no play-by-play and no raw source row appears anywhere in the repository.
- `track_record.json`, holding all 4,913 holdout predictions with their game
  id, date, team codes, served probability and realised outcome.
- Nine build directories of coefficients, metrics and feature specifications.

What publication does NOT put in the open: `Back-End/data/raw` at 366 MB,
`Back-End/data/processed` at 252 MB and `Back-End/data/interim` at 161 MB are
gitignored and stay on the owner's machine, as does the served-prediction
ledger under `Back-End/logs/`.

### 6.2 The reasoning relied on

Section 1 records that the underlying layer is NBA.com's and that its terms
were read on 2026-11-23. Those terms permit use for "legitimate news reporting
or private, non-commercial purposes", and 9(vii) prohibits anything that
"features a database (in any medium or format) of comprehensive, regularly
updated statistics".

The position taken, stated plainly so that it can be argued with:

- **It is not regularly updated.** What is published is a frozen snapshot. The
  data ends 2025-12-07, the owner has decided not to refresh it, and no feed,
  job or schedule updates it. 9(vii) names a regularly updated database, and
  this is the opposite of one by construction.
- **It is not commercial.** It is a portfolio artifact. Nothing is sold, no
  advertising runs against it and no payment is taken.
- **It is derived rather than reproduced.** What ships is per-player ratings
  computed from the source, not the source rows.

### 6.3 What this does NOT settle

Nothing in section 3 changes. U2 and U6 stay open on the point that matters
most here: whether terms written about statistics reach figures DERIVED from
them, and whether a redistributor can grant what it does not hold. That is a
legal question, and this decision does not answer it. It records which way the
owner went while it is open, and why.

### 6.4 What would change this position

Each of these makes the argument above no longer the argument that was made,
and each should be decided before the code rather than after:

- Charging for it, advertising on it, or otherwise making it commercial.
- Adding a feed, job or manual process that refreshes the data, which is
  precisely the shape 9(vii) describes.
- Serving it at a public URL without the password gate in `docs/DEPLOYMENT.md`.

### 6.5 Publication is not fully reversible

A public repository is cloned, indexed and archived by parties outside the
owner's control. Making it private again removes the original, not the copies.
That was understood when the decision was taken.

---

## 7. Keeping this honest

The data is outside git, so this document is the only record in the repository
of what the inputs were. Two habits keep it true:

- Before and after any data refresh, run
  `python scripts/data_manifest.py --save-baseline` once to record the reference
  state, then `python scripts/data_manifest.py --compare reports/data_manifest_baseline.json`
  afterwards. It is read only over `data/raw` and `data/processed`, writes to
  `Back-End/reports/`, and exits 3 when anything changed. The hashes in section 1
  should be updated here whenever a refresh changes them, together with the date.
- When any U item is answered, answer it in this file, not in a commit message.
