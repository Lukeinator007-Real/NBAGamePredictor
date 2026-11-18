# Data provenance and licence record

What is known about where this project's input data came from, what is not
known, and how to find out. The short version: the files are identified
precisely and their origin is not established. This document separates those two
things on purpose.

Written 2026-11-18. The measurements in it were taken with
`Back-End/scripts/data_manifest.py`, run read only against the working copy on
the owner's machine.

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

**U1. Who published the data, and through what route.** Unknown. The NBA style
trio could have come from a public dataset redistribution, from an export
someone else made, or from an API pull done outside this repository. The
Basketball-Reference style twelve are an export of somebody's making. No file in
the tree names any of them.

**U2. The licence or terms of use, for either group.** Unknown, and this is the
item that matters. There is no basis in this repository for asserting that the
data is public domain, Creative Commons, open database licensed, or redistributable
at all. The absence of a licence file is not permission.

**U3. When the data was obtained.** Unknown. Every file in `data/raw` carries
the same filesystem modification time, 2026-09-08T16:05:58Z, which is a copy
time and says nothing about when the data was published or downloaded. The
content ends 2025-12-07, which is the last game in the snapshot, not the
acquisition date.

**U4. Whether redistribution is permitted.** Unknown. Today the data is
gitignored, and `.gitignore` gives size as the reason, not terms. That means the
project is not currently redistributing it, which is a convenient accident
rather than a decision. Do not publish these files, or a derivative dataset, on
the assumption that it is fine.

**U5. Whether publishing the model's parameters is permitted.** Unknown, and it
depends on U2. The project deliberately publishes the coefficients, the
calibration parameters and the measured metrics as its honesty asset, and
`LICENSE` covers them as the owner's own work. If the underlying data turns out
to carry a share alike or non commercial condition, that position may need
revisiting. It is a much weaker exposure than redistributing the rows, because
coefficients are not the data, but it is not automatically clear either.

**U6. Whether any term restricts commercial use.** Unknown. This is the one that
would bear directly on the monetisation question, so it has to be settled before
money is involved, not after.

**U7. The origin of the thirty team logo SVGs and the league wordmark.**
Unknown. See section 5.

**U8. Whether `data/raw` and `data/processed` still match the copy they were
taken from.** `docs/REBUILD_NOTES.md` asserts they are byte identical to a
OneDrive source. Nothing in the repository has ever verified that, and the
OneDrive copy was not compared here. What has been verified, today, is that all
fifteen files in `data/raw` still have exactly the row count and column count
that `Back-End/config/data_schema.json` recorded when it was generated, with no
mismatch on any file. That is consistent with the tree being untouched since
then, and is not the same statement as byte identity with another machine's
copy.

---

## 4. How to settle it

In order of likely payoff. Each step either produces a named source with terms,
or rules one out.

1. **Look for the original download.** Check the Downloads folder and the
   browser download history around the acquisition period for an archive whose
   contents match these file names. A redistributed dataset almost always ships
   its own metadata or licence file inside the archive, and that file is the
   answer to U2 in one step.
2. **Check the OneDrive folder the data was copied from.** `REBUILD_NOTES.md`
   says that copy exists. Look in it, and one level above it, for a `README`, a
   `LICENSE`, a saved `.url` shortcut, or an unextracted archive. OneDrive also
   keeps a version history, which gives a real date for U3.
3. **Check the download history on any dataset site used.** If a public dataset
   aggregator account was involved, its download history lists every dataset
   with a date, and each dataset's page states its licence verbatim. Match
   candidates by the file name set first, then confirm by row count (the table
   above) and finally by SHA-256, which is decisive.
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

---

## 5. Trademarks, which is a separate matter

Stated as a consideration, because it is a real one, and not as legal advice.

What the repository ships today, verified by listing the files:

- Thirty NBA team logos as SVG, at `Front-End/public/assets/team_logos/`
  (`atl.svg` through `was.svg`). All thirty are Adobe Illustrator exports. None
  of the thirty carries any copyright notice, licence, attribution or metadata
  element, and there is no attribution file anywhere in the tree.
- The NBA league wordmark, at `Front-End/public/assets/logo-nba.svg`.
- All thirty team names, in `Back-End/nba/api/teams.py` and throughout the
  interface.

The considerations, in plain terms:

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
  trademark use of thirty marks and the league's own wordmark, with no licence
  on file and nothing in the repository recording where the artwork came from
  (U7). That is a thing to resolve before distribution, not after it is noticed.

Options worth knowing about before that point, in increasing order of effort:

- Ship without the marks. Use the existing three letter codes and team colours,
  which the interface already has, and drop the logo files. This removes the
  question entirely and costs some polish.
- Keep the marks for private use only, and gate the logo assets out of any
  public build.
- Get advice specific to the actual plan, if the plan is public distribution or
  revenue. That is the only route that ends in an authoritative answer, and the
  question is narrow enough to ask cheaply: thirty team logos and one league
  wordmark, in a free application that makes game predictions.

Whatever is chosen, record it here with the date and the reasoning, so the next
person to look does not have to start from nothing.

---

## 6. Keeping this honest

The data is outside git, so this document is the only record in the repository
of what the inputs were. Two habits keep it true:

- Before and after any data refresh, run
  `python scripts/data_manifest.py --save-baseline` once to record the reference
  state, then `python scripts/data_manifest.py --compare reports/data_manifest_baseline.json`
  afterwards. It is read only over `data/raw` and `data/processed`, writes to
  `Back-End/reports/`, and exits 3 when anything changed. The hashes in section 1
  should be updated here whenever a refresh changes them, together with the date.
- When any U item is answered, answer it in this file, not in a commit message.
