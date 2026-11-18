# Review: 16-casual-fan (new casual NBA fan)

## Grade: 5/10

I came here to find out who wins tonight. The app cannot answer that question, and it does not tell me so anywhere I would look. There is no list of tonight's games: I get two dropdowns and have to already know who is playing (`Front-End/src/components/TeamPicker.js:29`, `Front-End/src/App.js:64-66`). Worse, the numbers it gives me are built from team and roster state frozen at 2025-12-07 (`Back-End/artifacts/20260908T202607Z_c08071d/metadata.json`, `state_as_of`), which is eleven months before today, and the only place that date appears is a small grey chip and the fourth bullet of a list on the third tab (`Front-End/src/components/ModelHonestyPanel.js:64` and `:49-56`). So the page looks like a live prediction and is not one. On top of that the headline label actively fights the headline number: a 58 percent home pick is tagged "Coin flip" with a warning saying "essentially a toss-up" (`Back-End/api/app.py:77-80`, `Front-End/src/components/ProbabilitySplitBar.js:62-72`), which to me reads as a bug, not as honesty. And the one tab that promises to explain the pick speaks a language I do not have: "log-odds" appears three times in the first screen of the Why tab (`Front-End/src/components/KeyFactorsPanel.js:22`, `:40`, and the raw `+0.412`-style number at `:42`), and "Elo" is used as a factor name (`Back-End/nba/explain/contributions.py:26`) without ever being defined in the UI.

It is not lower than 5 because what the app does say in plain English is unusually good. The sentence "If these two played 10 times under these conditions, the model expects X to win about 7" (`Back-End/nba/explain/narrative.py:184-189`, rendered at `ProbabilitySplitBar.js:65`) is the single clearest probability statement I have seen in a product like this. The per-factor sentences are real sentences about real things (`narrative.py:118-160`). "The case against" (`KeyFactorsPanel.js:66-69`) tells me why the pick might be wrong, which no betting site bothers to do. And the Model tab actually answers "is 66 percent good?" out loud: always picking the home team gets 55.3 percent, pro markets land in the high 60s (`ModelHonestyPanel.js:40-45`). That paragraph is the most trust-building thing in the product and it is buried behind a tab called "Model" that I would never tap.

It is not higher than 5 because the product fails the job it is named for. I cannot find a game, the answer I get is from last season, the record of each team (which is the first thing any fan looks at, and which the API already sends, `Back-End/api/app.py:260` and `:264`) is never shown on screen at all, and the explanation layer is written for someone who already knows what a log-odd is.

### What would raise this by 1 point
- Put the data date on the main verdict card, in words, not in a chip on tab three: for example "Based on team and roster data through 7 Dec 2025" directly under the percentages in `ProbabilitySplitBar.js`.
- Show each team's win-loss record next to its name in the verdict and in the picker. The payload already carries it (`api/app.py:260`, `:264`); nothing in `Front-End/src` reads it (grep for "record" in `Front-End/src` returns zero hits).
- Stop labelling a visible 58 to 42 split "Coin flip". Either name the comparison in the chip ("about the same as just picking the home team") or tier on distance from 50 percent.
- Move the "always picking home gets 55.3 percent, markets are high 60s" sentence (`ModelHonestyPanel.js:40-45`) onto the verdict card as one line.
- Set a real page title. My browser tab currently says "React App" (`Front-End/public/index.html:27`, `Front-End/public/manifest.json` `short_name` and `name`).

### What would raise this by 3 points
- A "Tonight's games" list as the landing screen, so I never touch a dropdown, with the matchups prefilled and tappable.
- Current data, or an honest banner when it is not: if the snapshot is older than a few days, say so above the fold and in red, not in a bullet list.
- Replace log-odds as the user-facing unit in the Why tab. Keep the exact log-odds under a "show the maths" toggle, and show me something like "Team strength: big push toward Boston" with a five-step scale.
- A glossary or tap-to-explain for Elo, GS/36, calibration, and accuracy, reachable from the words themselves rather than from a separate tab.
- A visible track record: "of the last 100 games this model called, it got 66 right". That is the only thing that would make me open the tab again tomorrow.

## What I looked at
I read the whole front end as written: `Front-End/src/App.js`, `Front-End/src/hooks/usePrediction.js`, `Front-End/src/lib/teamColors.js`, `Front-End/src/App.css`, `Front-End/src/index.js`, and all five components in `Front-End/src/components/`. To know what words actually reach the screen I read the response builder (`Back-End/api/app.py`), the sentence templates (`Back-End/nba/explain/narrative.py`), the group labels (`Back-End/nba/explain/contributions.py`), the shipped bundle metadata and metrics (`Back-End/artifacts/20260908T202607Z_c08071d/metadata.json` and `metrics.json`), `Front-End/src/data/team_info.json`, `Front-End/public/index.html`, `Front-End/public/manifest.json`, and the top of `README.md`. I grepped `Front-End/src` for every interesting field the API returns (`record`, `elo`, `game_date`, `rotation`) to see which ones the UI ignores.

I did not run the app or the test suite, I did not look at the Python pipeline, the model maths, the training code, or the Elo and feature modules beyond the words they produce, and I did not judge code quality, security, or performance. Other reviewers have those lenses. Everything below is about what a person who has never heard of Brier score sees and feels.

## Strengths

### The headline refuses to crown a winner, and that is the right call
- Where: `Front-End/src/components/ProbabilitySplitBar.js:31-42`
- What and why: Both teams get the same size number and the same visual weight. There is no green tick, no "WINNER" badge, no fake certainty. For a casual reader this is the difference between a tool and a tipster, and it quietly teaches me that 58 percent is not a lock.
- Fix: None needed. Keep this when adding the plain-language verdict line I ask for below.

### "If these two played 10 times, X wins about 7" is the best line in the product
- Where: `Back-End/nba/explain/narrative.py:184-189`, rendered at `Front-End/src/components/ProbabilitySplitBar.js:64-66`
- What and why: This is the only sentence on the page that turns a percentage into something I can picture. It also correctly names the favoured side, so I never have to work out which number belongs to whom.
- Fix: Promote it. It is currently body2 grey text beside a chip, smaller than the percentages it explains.

### Every factor comes with a real sentence about a real number
- Where: `Back-End/nba/explain/narrative.py:110-160`, rendered at `Front-End/src/components/KeyFactorsPanel.js:58-60`
- What and why: "Neither team is on a back-to-back. Days of rest: Boston Celtics 2, Miami Heat 1." I understand that completely and it matches how fans actually talk. The rest and availability sentences are the two I would quote to a friend.
- Fix: None. This is the model of what the rest of the panel should sound like.

### The case against the pick
- Where: `Front-End/src/components/KeyFactorsPanel.js:66-69`, text from `Back-End/nba/explain/narrative.py:164-181`
- What and why: It names which factors point the other way and then says plainly that a late scratch can outweigh everything above. That makes me trust the tool more, not less, which is the opposite of what I expected.
- Fix: None, except that the no-counter-case branch (`narrative.py:167-171`) is a four-line hedge I would skim past. Shorten it.

### The model page answers "is 66 percent any good?" instead of dodging
- Where: `Front-End/src/components/ModelHonestyPanel.js:40-45`
- What and why: It gives me the two reference points I need (always-home 55.3 percent, pro markets high 60s) and even tells me to distrust anything claiming much more. I can act on that paragraph.
- Fix: It is in the wrong place. See the "Should fix" item on the Model tab.

### Marking a player out actually changes the number
- Where: `Front-End/src/components/PlayerImpactPanel.js:56-58`, `Front-End/src/App.js:28-38`, `Front-End/src/hooks/usePrediction.js:46-50`
- What and why: Ticking "Out" refetches and the headline moves. That is the one interaction that made me want to keep playing with the thing: "what if their best guy sits?" is exactly the question a fan asks.
- Fix: None to the mechanism. See the override-reset bug below.

## Urgent (fix now)

### The answer is eleven months old and the main screen never says so
- Where: `Back-End/artifacts/20260908T202607Z_c08071d/metadata.json` (`state_as_of` is `2025-12-07 15:00:00`), surfaced only at `Front-End/src/components/ModelHonestyPanel.js:64` and in the fourth bullet built at `Back-End/api/app.py:304`
- What and why: The header says "Game Predictor" and "Calibrated win probability with the reasoning shown" (`Front-End/src/App.js:52-57`), and the empty state invites me to "see a prediction" (`Front-End/src/App.js:76`). Today is 2026-11-17. The Elo, the records, the rotations and the player list I am shown are all from last December. If a player has been traded since, he is still listed on his old team in the Players tab and still counted in that team's rating. Nothing in the verdict area, the Why tab, or the Players tab carries a date: I grepped `Front-End/src` for `game_date` and found zero hits, even though the API returns `matchup.game_date` (`Back-End/api/app.py:266`). This is a confident, well-explained, wrong-for-today answer presented as a current one, which is the worst failure mode available to this product.
- Fix: Compute staleness in the front end from `meta.state_as_of` and render it on the verdict card, not on a tab. Under a few days: "Data through <date>". Over a week: a persistent `Alert severity="warning"` above `ProbabilitySplitBar` reading "These numbers use team and roster data from <date>, <n> days ago. Trades, injuries and current form since then are not included." Also put the date into the Players tab header so the roster list is dated where it is read.

### The chip calls a 58 to 42 split a coin flip, and a 52 to 48 split a lean
- Where: `Back-End/api/app.py:71-84` and `Front-End/src/components/ProbabilitySplitBar.js:62-72`
- What and why: The tier is distance from the 55.3 percent home base rate, not from 50 percent. So with the home team at 58 percent, the distance is 0.027, the chip says "Coin flip", and a yellow line appears saying "This is essentially a toss-up. The model is barely separating these two." I am staring at 58.0 percent versus 42.0 percent while the app tells me it is a toss-up. Meanwhile if the away team is favoured 52 to 48, the distance is 0.073, so the chip upgrades to "Slight lean". Picking the underdog by two points is presented as more of an opinion than picking the home side by sixteen. To me that is not subtlety, it is the app contradicting itself, and the first thing I assume is that it is broken. The chip also never names which team has the "Clear edge" or "Strong edge" (`ProbabilitySplitBar.js:62`), so for away-favoured games the label is ambiguous on its own.
- Fix: Separate the two ideas. Label the pick by distance from 50 percent and name the team ("Clear edge: Boston"). Then, as a second line, give the honest comparison in words: "Only 3 points better than just picking the home team every night." Delete the "essentially a toss-up" sentence for any split wider than about 54 to 46, or rewrite it as "the home side here is close to what you would pick with no information at all".

### The README describes a different app from the one that ships
- Where: `README.md:3`, `README.md:11`, `README.md:107`, `README.md:115`
- What and why: The front door says "XGBoost classification" and "XGBoost classifier with 62%+ accuracy" and "Accuracy: ~62% on test set". The shipped model is `logistic_l2_C0.05+platt` (`Back-End/artifacts/20260908T202607Z_c08071d/metadata.json`) at 66.09 percent accuracy (`metrics.json`), and a case-insensitive grep for "xgboost" across `Back-End/nba`, `Back-End/api` and the requirements files returns nothing. The directory tree in `README.md:14-32` lists `models/`, `data_pipeline/`, `config/` and `saved_models/`, none of which exist. As the newcomer this document is written for, I am being told facts about the product that the product does not support, and the understated real accuracy makes the whole document look unmaintained.
- Fix: Rewrite the first 35 lines of `README.md` from the actual bundle metadata: model name, feature count (9), train window (2000 to 2024), and the measured holdout numbers. Point the structure section at the real `nba/` package layout.

## Should fix

### "Log-odds" is the only vocabulary the Why tab offers me
- Where: `Front-End/src/components/KeyFactorsPanel.js:22-24`, `:40-44`, `:42`
- What and why: The tab is called "Why", which is exactly what I want, and then the first thing it says is "Each bar is that factor's exact contribution in log-odds. They sum, with the baseline, to the final number above." I do not know what log-odds are, I do not know what a baseline is, and the number beside each bar is something like `+0.412` in monospace with a tooltip that repeats the same word. The only tooltip in the entire application explains log-odds (grep for `Tooltip` in `Front-End/src` returns only `KeyFactorsPanel.js:40`), so the single piece of help text is spent on the concept I am least able to use. I skipped straight to the sentences underneath, which means the bars and numbers are decoration at best and intimidation at worst.
- Fix: Keep the exact log-odds, but demote them. Default the number beside each bar to a plain strength word driven by the bar's share of `max` (already computed at `KeyFactorsPanel.js:16`): "small push", "moderate push", "big push", plus the team name. Put the signed log-odds figure behind a "show exact numbers" switch for the one reader in fifty who wants it, and keep the reconciliation guarantee in that mode. Also label the two ends of the axis with the team names rather than relying on the prose at `:23-24`, since the only guide on the chart itself is an unlabelled centre line (`:48`).

### "Elo" and "GS/36" are used as if I know them
- Where: `Back-End/nba/explain/contributions.py:25-32` (group labels, including "Team strength (Elo)" and "Minutes-weighted player quality"), `Front-End/src/components/PlayerImpactPanel.js:35`, `Back-End/nba/explain/narrative.py:118-126`
- What and why: The first factor bar is titled "Team strength (Elo)" and its sentence says a team "carries a 74-point Elo edge". I have no idea whether 74 Elo points is a lot. The Players tab has a column literally headed "GS/36" and the blurb at `PlayerImpactPanel.js:78-81` explains it as "career production per 36 minutes" without ever saying what Game Score measures. The project's own `limitations` list gets plain English right (`Back-End/api/app.py:296-305`), so the capability exists, it is just not applied to the labels.
- Fix: Rename the user-facing group labels to fan language ("Team strength", "Player quality", "Recent form", "Rest", "Who is available", "Rotation depth") and keep the technical name in a tap-to-explain. For Elo, add one clause of calibration to the sentence, for example "(roughly 75 Elo points is about 2.5 points a game)". For GS/36, add one line in the blurb saying Game Score is a single number summarising a player's box score, that higher is better, and what a typical starter scores.

### The front end throws away the two numbers a fan reads first
- Where: `Back-End/api/app.py:260` and `:264` return `record` and `elo` per team; `Front-End/src` renders neither (grep for "record" in `Front-End/src` returns zero hits, and the only "elo" hit is the word "below" in a CSS comment at `Front-End/src/App.css:2`)
- What and why: When I see "Boston Celtics 58.4% vs Miami Heat 41.6%" my next question is "well, what are their records?" The server already sent them and I am not shown them, so I have to decide whether to trust the model with no context at all. `/api/teams` even computes an Elo rank (`Back-End/api/app.py:138-140`) that the app never calls (the only fetch in the front end is `/api/predict`, `Front-End/src/hooks/usePrediction.js:43`).
- Fix: Render `matchup.home.record` and `matchup.away.record` under each team name in `ProbabilitySplitBar.js:34` and `:39`, and in the `TeamPicker` menu items once a lightweight team list is fetched. Add rest days from `matchup.*.rest_days` and the `is_back_to_back` flag as a small badge, since both are already in the payload (`Back-End/api/app.py:261`, `:265`) and a back-to-back is something every fan understands immediately.

### The trust content is hidden behind the tab I would never tap
- Where: `Front-End/src/App.js:92-94` (tab labels "Why", "Players", "Model") and `Front-End/src/components/ModelHonestyPanel.js:25-45`
- What and why: The tab is called "Model", which sounds like settings or internals, so I would not open it. Behind it is the only place that tells me how often this thing is right and what "66 percent" compares to. The first thing inside it after the heading is a row of five statistics labelled "Accuracy", "Log loss", "Brier", "Calibration err" and "AUC" (`:32-37`), four of which are meaningless to me, with notes that say "lower is better" and "ranking quality" and do not help. The one number I can use, accuracy, is given equal billing with four I cannot.
- Fix: Rename the tab "How good is this?" or "Track record". Lead the panel with the plain paragraph currently at `:40-45`, then show accuracy as one large number with the always-home comparison beside it, then put log loss, Brier, ECE and AUC in a collapsed "technical detail" section. If the four stay visible, give each a one-line plain description instead of "lower is better" (for ECE, for example: "when it says 70 percent, it happens about 70 percent of the time").

### Switching one team silently deletes my work on the other
- Where: `Front-End/src/App.js:40-42`
- What and why: `pickHome` and `pickAway` both reset `forcedOut` to `{ home: [], away: [] }`. The comment says changing a team invalidates the other team's roster overrides, but that is backwards: if I carefully tick three players out for the away team and then change my mind about the home team, my three away ticks vanish with no message. In a tool whose best feature is "what if he sits", losing those ticks is the most annoying thing it can do, and I will not notice until I look back at the Players tab.
- Fix: Clear only the side that changed: `pickHome` resets `home` and keeps `away`, and the reverse. If both must clear for correctness, show a one-line snackbar saying the out list was reset, so the change is visible.

### The away team gets no label inside the bar it owns
- Where: `Front-End/src/components/ProbabilitySplitBar.js:47-57`
- What and why: The home portion carries the three-letter code in bold (`:55-57`). The away portion, which is the whole background rect, carries nothing. `Front-End/src/lib/teamColors.js:48-56` states as a design rule that "every chart also carries a label", and this chart only half does. It matters because the colour is often not the team's colour at all: eleven teams carry white or black as a brand colour and get replaced with a generic blue or orange (`teamColors.js:38-41`, `:57-71`), so for a Brooklyn Nets game (`Front-End/src/data/team_info.json`, primary `#000000`, secondary `#FFFFFF`) the bar is a blue or orange I cannot connect to either team. The team logos exist and are already used at 100px in the picker (`Front-End/src/components/TeamPicker.js:22`), and then disappear from the verdict entirely.
- Fix: Draw the away code right-anchored inside the away region with `textOn(colors.away)`, mirroring `:55-57`. Add the two team logos at about 28px either side of the bar so the verdict is identifiable at a glance even when the colours are fallbacks.

## Nice to fix

### The browser tab says "React App"
- Where: `Front-End/public/index.html:27`, `Front-End/public/index.html:8-11`, `Front-End/public/manifest.json` (`short_name` "React App", `name` "Create React App Sample")
- What and why: With a few tabs open I cannot find this one, and if I bookmark or install it I get "Create React App Sample". The page description is still "Web site created using create-react-app". It is a small thing that makes the whole product feel like a prototype before I have read a word of it.
- Fix: Set the title to "NBA Game Predictor", write a real one-line description, and update both manifest names and the icons.

### The baseline label on the bar is 9px grey and explains nothing
- Where: `Front-End/src/components/ProbabilitySplitBar.js:50-54`
- What and why: The dashed tick is a good idea, but its caption is `fontSize="9"` in `#6B7280` and reads "home-court baseline 55.3%". At that size I will not read it, and if I do, "baseline" is not a word that tells me anything. There is also a practical problem: in any game near the base rate the dashed line lands on the colour boundary between the two teams, so the one thing it exists to show becomes hard to see. I am inferring that collision from the geometry at `:48` and `:50` rather than from a screenshot.
- Fix: Raise it to at least 11px with darker text, and change the wording to something self-explanatory such as "picking home every night: 55%". Offset the tick label vertically so it never collides with the fill boundary.

### "rating 12.34" with no units and no scale
- Where: `Front-End/src/components/PlayerImpactPanel.js:27`
- What and why: Each team gets a chip reading "rating 12.34". I have no idea whether 12.34 is good, what the range is, or what it would be for a title contender. Without a comparison the number is noise, and it sits right next to the team name where it looks important.
- Fix: Show it as a comparison, for example "rating 12.3 vs 10.8" across the two sides, or add a league percentile or a "league average about X" caption.

### "played 3/5" is reconstructed from a rate and can be off by one
- Where: `Front-End/src/components/PlayerImpactPanel.js:47-50`
- What and why: The chip is `Math.round(p.participation_rate * 5)`, so a participation rate of 0.5 is rendered as "played 3/5" when the truthful answer is 2 or 3 and the UI cannot tell which. It reads as a precise fact about a specific player's last five games and it is a rounded derivation. Small, but this panel's whole claim is that the arithmetic shown is the arithmetic used (`:9-12`).
- Fix: Either send the actual games-played count from the server alongside `participation_rate`, or change the chip to the honest form "played about 50% of the last 5".

### The failure message talks to a developer
- Where: `Front-End/src/hooks/usePrediction.js:63`
- What and why: When the API is down I see a red bar reading "Could not reach the prediction service. Is the backend running on port 5000?" As a fan I do not know what a backend or a port is, and there is nothing I can do with that sentence. That is a close-the-tab moment.
- Fix: Show "Predictions are unavailable right now. Try again in a moment." with a retry button wired to the hook's existing `refetch` (returned at `usePrediction.js:77` and never used by `App.js:25`). Keep the port hint in the console only.

### The first screen is a dead grey box
- Where: `Front-End/src/App.js:73-79`
- What and why: Before I pick anything I get one line of grey text in an outlined box and two empty dropdowns. Nothing moves, nothing demonstrates what the app does, and I have to supply all the input before I see any value. Ten seconds of that and I leave.
- Fix: Preload a real matchup on first visit so the whole page is populated immediately, and label it clearly as an example. A row of three or four tappable suggested matchups would do the same job.

### The bar ends double-round on lopsided games
- Where: `Front-End/src/components/ProbabilitySplitBar.js:47-48`
- What and why: Both rects use `rx="4"` and the home rect is drawn over the away rect from the same origin, so at a high home probability the home fill's rounded right edge sits on top of the away fill's rounded right edge and can leave a small notch of away colour at the far right. Inferred from the geometry, not observed in a screenshot. Cosmetic, but the verdict bar is the most looked-at pixel in the product.
- Fix: Draw the away portion as its own rect starting at `pHome * 100%`, or clip both to a single rounded container.

## Improvements to existing systems

### Lead the verdict with a sentence, not two percentages
- Where: `Front-End/src/components/ProbabilitySplitBar.js:31-66`
- What and why: The card currently reads top to bottom as Home, team name, 58.4%, then the same for away, then a chip, then the sentence I actually understand. My eye has to travel to the bottom of the card to find the plain-English line. For a casual reader the order is upside down.
- Fix: Put the frequency sentence (`probability.frequency_phrase`) at the top in h6, with the two percentages and the bar beneath it as supporting detail. Add the data date and the two records on the same line as the team names.

### Say out loud how often the model is right, next to the pick
- Where: `Back-End/api/app.py:251-253` already sends `meta.holdout.accuracy` and `always_home` with every prediction; only `ModelHonestyPanel.js:32-33` uses them
- What and why: I will not go hunting for credibility. One line beside the pick ("This model has called 66% of games right, against 55% for always picking the home team") converts the entire honesty tab into something I actually read, and it is already in the payload.
- Fix: Render that one line under the verdict bar. Keep the full panel for anyone who taps through.

### Make the tier chip say who, and compared to what
- Where: `Front-End/src/components/ProbabilitySplitBar.js:5-10` and `:62-63`
- What and why: "Clear edge" on its own does not tell me whose edge, and the four tier words do not tell me what they are measured against. Both pieces of information already exist in the response (`probability.edge_over_baseline`, `Back-End/api/app.py:272`).
- Fix: Render "Clear edge: Boston" in the chip and put "3.1 points better than picking home every night" in the adjacent caption, replacing the current bare tier word.

### Rework the Players tab for someone who just wants the names
- Where: `Front-End/src/components/PlayerImpactPanel.js:30-64`
- What and why: I get two side-by-side tables, twelve rows each, four numeric columns, with headers "Proj min", "GS/36" and "Share of rating". That is a spreadsheet. What I want is "these are the three guys who matter most on each side, and here is what happens if one sits".
- Fix: Default to the top five players per side as a horizontal share bar with the player name and a single strength figure, and keep the full twelve-row numeric table behind a "show all" toggle. Keep the "Out" checkbox on the default view, since that is the reason to come to this tab.

### Make the "what if he sits" result visible without scrolling back up
- Where: `Front-End/src/App.js:85-110`
- What and why: The verdict card is above the tab strip, so when I tick a player out on the Players tab the number that changes is off screen. The dimming at `App.js:84` tells me something is happening but not what changed.
- Fix: When an override is active, show a small inline delta beside the "Out" checkbox or at the top of the Players tab, for example "Boston 58.4% to 54.1% with this player out", and add a visible "clear all" reset for the override state.

### Add a one-tap swap for home and away
- Where: `Front-End/src/App.js:64-66`, `Front-End/src/components/TeamPicker.js:37`
- What and why: Home court is one of the biggest factors here and I will want to see it both ways. Today that needs two dropdown interactions, and the picker disables the duplicate option so I have to do them in the right order or get stuck.
- Fix: Put a swap button in the "vs" slot at `App.js:65` that exchanges `homeCode` and `awayCode`, and carry the per-side override lists across with the swap.

## New things to add

### Tonight's games on the landing screen
- Where: new component, entry point at `Front-End/src/App.js:61-68`
- What and why: This is the whole reason I opened the app, and it is the single biggest gap. Right now I must already know the schedule, which means the app is only usable by someone who has another tab open with the fixtures in it. The docs record that no live refresh is implemented, so this needs a schedule source as well as UI.
- Fix: Add a schedule endpoint (even a static seeded one to start) and render the day's matchups as tappable cards with each team's record and the model's pick. Make that the default view, with the two-dropdown picker kept as a "pick any matchup" fallback.

### Tap-to-explain on every piece of jargon
- Where: the labels produced at `Back-End/nba/explain/contributions.py:25-32` and the stat labels at `Front-End/src/components/ModelHonestyPanel.js:32-37`
- What and why: Elo, log-odds, Game Score, Brier, ECE and AUC all appear on screen with no definition anywhere in the UI. One shared glossary component would clear all of them at once and would let the technical vocabulary stay, which is clearly something this project values.
- Fix: Build a small `<Explain term="elo">` wrapper rendering a dotted underline and a popover with two sentences and one worked example, then wrap every jargon term in the UI with it.

### A visible, honest track record
- Where: new panel; the data is not currently stored anywhere I could find
- What and why: Holdout metrics are history to me. What would bring me back daily is "last night this model went 7 for 11, and it is 66 percent over the last 200 games". It is also the most honest form of marketing the project could run, given how carefully the rest of it avoids overclaiming.
- Fix: Log every served prediction with its matchup and date, join against finished game results on refresh, and show a rolling record plus a simple "when it said 70 percent, it won 69 percent of the time" table built from the reliability data already exposed at `Back-End/api/app.py:116`.

### A shareable verdict card
- Where: new control on the verdict card, `Front-End/src/components/ProbabilitySplitBar.js`
- What and why: The thing I would actually do with a good pick and a good one-line reason is send it to a friend. There is currently no way to get anything out of this app except a screenshot.
- Fix: Add a copy button that puts the frequency sentence, the two percentages, the top factor sentence, and the data date onto the clipboard as text.

### A "closest game tonight" and "biggest mismatch tonight" shortcut
- Where: depends on the schedule feature above
- What and why: Once there is a schedule, the most fun entry point is not a specific team, it is "which game tonight is a coin flip". That is an interesting question the model is genuinely equipped to answer, and it would make the calibration work visible as entertainment rather than as statistics.
- Fix: Rank the day's matchups by distance from 50 percent and surface the two extremes as cards at the top of the landing screen.

## Notes for the next review
- I never ran the app. Every reaction above is read off the components and the response builder, so anything I marked as inferred (the dashed baseline colliding with the fill boundary at `ProbabilitySplitBar.js:50`, the double-rounded bar end at `:47-48`) should be confirmed with a screenshot at both a wide and a 375px viewport before anyone spends time on it.
- The three things to test next round, in order: does the main verdict surface carry a data date, does the front end render each team's win-loss record, and does a 58 to 42 split still get labelled a coin flip. All three are checkable in seconds from `ProbabilitySplitBar.js` and `Back-End/api/app.py:71-84`.
- `Front-End/src/App.test.js:4-8` is still the Create React App default test asserting the page contains "learn react", which no component renders. It is outside my lens, but it means there is no front-end test at all guarding any of the copy I complained about, so a reviewer with a testing lens should pick it up.
- The quality gap in this product is not between good and bad engineering, it is between the plain-English layer (`Back-End/nba/explain/narrative.py`, `ModelHonestyPanel.js:40-45`) and the numeric layer. The narrative layer is better than most commercial products. If the next round applies that same voice to the labels, the chips, the column headers and the stat names, this jumps two points without one line of model work.

## Independent verification

An independent skeptic re-opened every cited file and tried to break each urgent claim. Where a claim could be tested by running code, it was. Verdicts below.

### 1. "The answer is eleven months old and the main screen never says so": Partly

Verdict: Partly. Real, but "never says so" is wrong, and the severity is should-fix rather than urgent.

Evidence:
- The staleness is real and the arithmetic checks out. `Back-End/artifacts/CURRENT` points at `20260908T202607Z_c08071d`, and that bundle's `metadata.json` has `"state_as_of": "2025-12-07 15:00:00"`. Against today, 2026-11-17, that is 345 days (11.3 months), computed with `datetime.date(2026,11,17) - datetime.date(2025,12,7)`.
- The front-end grep reproduces exactly as described. `grep -rni "game_date|gameDate|state_as_of|as_of" Front-End/src/` returns exactly one hit, `Front-End/src/components/ModelHonestyPanel.js:64`. `Front-End/src/hooks/usePrediction.js:45-50` confirms the request body carries only `homeTeam`, `awayTeam` and `overrides`, so `matchup.game_date` from `Back-End/api/app.py:266` is returned and never read.
- The verdict card is genuinely dateless. `ProbabilitySplitBar.js` contains no date reference, and the Players tab header at `PlayerImpactPanel.js:77-82` says only "last 5 games" with no anchor date.
- What breaks the claim as worded: the app does say so, twice, in-app. The date reaches the user as a chip at `ModelHonestyPanel.js:64` and as the limitation bullet built at `Back-End/api/app.py:304` ("Team state is as of 2025-12-07 15:00:00"), rendered in the list at `ModelHonestyPanel.js:52-58` under the heading "What the model does not know" (`ModelHonestyPanel.js:49`). A third disclosure sits on the DEFAULT tab: `counter_case` in `Back-End/nba/explain/narrative.py:88-90` ends every Why tab with "The model sees no injury news, no lineup changes and nothing from today", rendered at `KeyFactorsPanel.js:68`. `Back-End/api/app.py:302-303` adds "The model sees nothing from today: no trades, no rest decisions, no late scratches."
- So the defect is placement and prominence (the age is one click away on a tab labelled "Model", and the number of days is never computed), not absence of disclosure. "A confident, well-explained, wrong-for-today answer presented as a current one" overstates it: nothing presents it as current, and a prediction conditioned on December 2025 state is not a wrong answer, it is an undated one.
- The traded-player consequence is an inference, not an observation. No specific traded player was located in the bundle, and it could not be checked without reading data outside git.

Corrected severity: should-fix. The proposed fix (derive days from `meta.state_as_of` and show a persistent warning above `ProbabilitySplitBar`) is still the right change and is cheap, but it closes a prominence gap rather than a missing-disclosure hole.

### 2. "The chip calls a 58 to 42 split a coin flip, and a 52 to 48 split a lean": Partly

Verdict: Partly. The tier mechanism is confirmed and is in fact broader than claimed, one sub-claim is wrong, and the severity is should-fix rather than urgent.

Evidence:
- The mechanism reproduces exactly. `Back-End/api/app.py:71-84` tiers on `d = abs(p - base)` with cutoffs 0.03, 0.08 and 0.15, and `app.py:229-230` sets `base = hold.get("always_home", 0.55)`, which the bundle's `metrics.json` gives as 0.553. `ProbabilitySplitBar.js:62-64` renders `TIER_TEXT[tier]`, and `:72-76` prints "This is essentially a toss-up. The model is barely separating these two" whenever the tier is `coin_flip`.
- Tested, not inferred. A read-only script loaded the live bundle and scored all 870 ordered team pairs through `build_matchup_vector` plus the Platt calibrator, the same path as `app.py:199-208`. Tiers came out strong 488, clear 184, lean 136, coin_flip 62, with `p_home` spanning 0.047 to 0.973. 46 of 870 matchups (5.3 percent) are labelled "Coin flip" and get the toss-up warning while the displayed split is wider than 54-46, the worst being DAL at home vs IND at 58.3-41.7.
- The claim is understated in one direction. 40 of 870 matchups sit inside 50 plus or minus 3 points yet are labelled "Slight lean" and escape the warning entirely, including NYK at home vs DEN at `p_home = 0.500`, a literal dead heat labelled "Slight lean". That is a cleaner demonstration of the inversion than the 52-48 example given.
- The sub-claim is wrong. "The chip also never names which team has the edge (ProbabilitySplitBar.js:62), so away-favoured labels are ambiguous" does not survive. The sibling element on the same flex row, `ProbabilitySplitBar.js:65-70`, renders `probability.frequency_phrase`, built by `uncertainty_phrase` at `Back-End/nba/explain/narrative.py:98-104`, which names the favoured side explicitly ("the model expects <team> to win about n"). The two team names and their percentages are also already shown at `ProbabilitySplitBar.js:33-43` under "Home" and "Away" labels. Nothing about the favourite is ambiguous.
- Why not urgent: the probabilities themselves are correct, calibrated, and rendered in `variant="h4"` bold directly above the chip, so the mislabel sits next to the right number rather than replacing it. The baseline-relative tiering is also a deliberate, documented choice (`app.py:72-76`, and the component comment at `ProbabilitySplitBar.js:13-21`) and is statistically defensible. What is not defensible is the prose: "barely separating these two" describes the two teams, not the baseline, and is false at 58-42. The fix should target that sentence and the missing 50-percent reference point.

Corrected severity: should-fix.

### 3. "The README describes a different app from the one that ships": Partly

Verdict: Partly. The drift is real at every cited line, but two of the three supporting evidence points are factually wrong, and it is not urgent.

Evidence:
- The cited lines are all exactly as quoted. `grep -n "XGBoost|xgboost|62%" README.md` returns `README.md:3` ("using XGBoost classification"), `README.md:11` ("XGBoost classifier with 62%+ accuracy"), `README.md:107` ("Train the XGBoost model:") and `README.md:115` ("Accuracy: ~62% on test set"). The shipped bundle is `logistic_l2_C0.05+platt` per `metadata.json`, and `metrics.json` gives holdout accuracy 0.6609 on n=4913. `Back-End/nba/api/bundle.py:38-45` even asserts `model.named_steps["logisticregression"]`, so nothing but a logistic pipeline can load. The drift is real.
- But the claim's grep evidence is false. "A case-insensitive grep for xgboost across Back-End/nba, Back-End/api and the requirements files returns nothing" is wrong: the repo's only requirements file, `Back-End/config/requirements.txt:6`, pins `xgboost>=2.0.0`, and `Back-End/models/ComprehensiveGameWinnerModel.py:6,146,172` imports `xgboost as xgb` and fits an `xgb.XGBClassifier`. The grep was scoped to two directories that exclude the one file the README is actually describing, and the empty result was then reported as proof the claim has no basis.
- The structure sub-claim is also false. "The tree at README.md:14-32 lists models/, data_pipeline/, config/ and saved_models/, none of which exist" is wrong on all four. `ls Back-End/` shows all four directories present, and `git ls-files` tracks `Back-End/models/ComprehensiveGameWinnerModel.py`, four scripts under `Back-End/data_pipeline/`, and three files under `Back-End/config/`. `Back-End/saved_models/` is untracked but present on disk with `model.pkl`, `scaler.pkl` and `feature_columns.pkl`.
- So the correct framing is narrower. README.md is an accurate description of the superseded pipeline, which is still in the tree and still installable, and it was never updated to describe what the API now serves. `START_HERE.md:1-7` already leads with the correct model and the correct numbers (66.1 percent accuracy, 0.6176 log loss, 55.3 percent baseline), so the newcomer is not uniformly misinformed, they are given two front doors that disagree.
- Not urgent by the stated bar: no wrong answer reaches an app user, no data is at risk, and the running product makes no XGBoost claim anywhere (no hit for it in `Back-End/nba`, `Back-End/api` or `Front-End/src`). It is documentation drift plus a dead-end instruction path.
- Worth noting beyond the claim: `README.md:100-103` and `:106-110` instruct a newcomer to run `comprehensive_feature_engineering.py` and the legacy trainer, which would write into `Back-End/data/`. That is a sharper reason to fix the file than the model name is.

Corrected severity: should-fix.

### Also checked

- Ran the suite as permitted: `cd Back-End; .venv\Scripts\python.exe -m pytest tests/ -q` gives 31 passed in 5.07s. Nothing in the three claims corresponds to a failing test.
- No urgent claim in this report survived verification at urgent severity. All three describe real defects worth fixing, and all three are presentation or documentation problems rather than wrong numbers, data loss or a security hole.
