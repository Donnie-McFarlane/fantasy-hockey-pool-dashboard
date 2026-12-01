# DonniesPool · Fantasy Hockey Pool Dashboard

**Who scored last night? Who’s in the money? Which draft pick is paying off?**

DonniesPool is a fun new way to get the most out of your hockey pool. Catch up on yesterday's action, then dig into the scoring runs, standings swings, and player performances behind the numbers. DonniesPool is built for both desktop and mobile display, with personalized email reports for the active pool three mornings a week.

**[Try the interactive demo](https://donnie-mcfarlane.github.io/fantasy-hockey-pool-dashboard/)**

The public demo shows a real pool snapshot (with aliases applied, for ego protection). Private versions, like the [dashboard for Bat’s Pool 2027](https://batspool2027-private.pages.dev/), are secured with Cloudflare, requiring authorized participants to enter an emailed passcode when authentication is needed. Please reach out if you want me to set up a private or custom pool for you! :) [Get in touch on GitHub](https://github.com/Donnie-McFarlane).

[![DonniesPool desktop demo showing cumulative season points for eleven contestants](docs/screenshots/season-points-desktop.webp)](https://donnie-mcfarlane.github.io/fantasy-hockey-pool-dashboard/)

## Catch up in a few taps

- **Daily recap and tonight’s outlook.** See who led the pool in scoring last night, who climbed or fell in the standings, and how much of the season has elapsed. Open a contestant’s nightly scoresheet to see which NHL players supplied the points and who’s scheduled to play tonight.
- **Standings and prize race.** Check who holds the top three spots and see exactly how many points separate each contestant from the leader and from third place.
- **Daily puck board.** Coloured pucks show each contestant’s scoring by day. Up and down arrows mark the nights when the standings shifted.
- **Made for phones and desktops.** Use the jump menu to get straight to a section, tap contestant names to focus the charts, and pinch or slide to explore dates on mobile.

## Dig into the numbers

- **Interactive scoring trends.** Switch between cumulative points and points per day. Compare contestants against a 4.5-points-per-day benchmark, zoom in on a streak, or use the calendar to compare any stretch of the season.
- **Points and position changes over the same dates.** See who scored the most in your chosen window and who actually gained ground in the standings.
- **Player leaderboard and draft comparisons.** Sort by season points, last night, the last seven days, or how far a player is above their draft-round average. Filter by contestant, position, draft round, or availability. Expand a player for the scoring breakdown.
- **Daily refresh for the active pool.** The workflow is scheduled to import completed NHL scoring and publish the updated dashboard each morning.

## Your hockey pool, straight to your inbox

Can't check the dashboard every day? The active pool also has a personalized newsletter, delivered three mornings a week. Each subscriber gets their own report, with their own roster highlighted throughout.

| Report | Catch up on | Look ahead to |
| --- | --- | --- |
| **The SMT Report** · Wednesday | Sunday–Tuesday | Wednesday–Thursday |
| **The Friday Check-Up** · Friday | Wednesday–Thursday | Friday–Saturday |
| **The Sunday Review** · Sunday | Friday–Saturday, plus the week in review | Sunday–Tuesday |

- **The pool in review.** See the top contestants and draft picks, standout scoring performances, changes in standings, and scoring efficiency (including points per player-game and points adjusted for differences in games played).
- **Your players.** See your roster's goals, assists, points and injury count. Compare recent scoring pace against the earlier season over progressively longer windows as sufficient data becomes available.
- **Around the NHL.** Catch up on game results, standout player performances, big wins, upsets and streaks. Your own players' goals and assists appear alongside the relevant completed games.
- **Looking ahead.** Compare how many players each contestant has scheduled to play, with injury indicators. See upcoming matchups, team standings points, divisional ranks and last-five records, plus season goal and assist totals for your players on those teams.
- **Made for your inbox.** Compact tables, NHL team logos and a link straight back to the private dashboard. Reports are individually addressed, rather than sent to a shared mailing list.

The reports are prepared after the morning dashboard refresh, with delivery targeted for **7:30 a.m. Toronto time**. The newsletter is available to subscribed participants in the private pool; the public demo does not expose subscriber details.

## Desktop and mobile screenshots

Expand a feature to compare views. Select an image to see it at full size.

<details>
<summary>Daily recap and nightly scoresheet</summary>

| Desktop | Mobile |
| --- | --- |
| [![Daily highlights and side-by-side contestant scoresheets](docs/screenshots/daily-recap-desktop.webp)](docs/screenshots/daily-recap-desktop.webp) | [![Daily highlights and the top contestant’s nightly scoresheet](docs/screenshots/daily-recap-mobile.webp)](docs/screenshots/daily-recap-mobile.webp) |

</details>

<details>
<summary>Standings and prize race</summary>

| Desktop | Mobile |
| --- | --- |
| [![Standings with gaps to the leader and third place](docs/screenshots/prize-race-desktop.webp)](docs/screenshots/prize-race-desktop.webp) | [![Standings with the top three highlighted](docs/screenshots/prize-race-mobile.webp)](docs/screenshots/prize-race-mobile.webp) |

</details>

<details>
<summary>Daily puck board</summary>

| Desktop | Mobile |
| --- | --- |
| [![Daily points and rank changes across ten dates](docs/screenshots/puck-board-desktop.webp)](docs/screenshots/puck-board-desktop.webp) | [![Swipeable puck board with daily scores and rank arrows](docs/screenshots/puck-board-mobile.webp)](docs/screenshots/puck-board-mobile.webp) |

</details>

<details>
<summary>Season scoring pace</summary>

| Desktop | Mobile |
| --- | --- |
| [![Season-long points-per-day trends with a 4.5-point daily benchmark](docs/screenshots/scoring-pace-desktop.webp)](docs/screenshots/scoring-pace-desktop.webp) | [![Points-per-day chart with date shortcuts and calendar inputs](docs/screenshots/scoring-pace-mobile.webp)](docs/screenshots/scoring-pace-mobile.webp) |

</details>

<details>
<summary>Position changes</summary>

| Desktop | Mobile |
| --- | --- |
| [![Selected contestants and net changes in standings position](docs/screenshots/position-changes-desktop.webp)](docs/screenshots/position-changes-desktop.webp) | [![Contestant toggles and cards showing movement up or down](docs/screenshots/position-changes-mobile.webp)](docs/screenshots/position-changes-mobile.webp) |

</details>

<details>
<summary>Scoring in a selected date range</summary>

| Desktop | Mobile |
| --- | --- |
| [![Horizontal bars comparing points per day in a selected October window](docs/screenshots/date-window-desktop.webp)](docs/screenshots/date-window-desktop.webp) | [![Horizontal bars comparing points per day in a three-day window](docs/screenshots/date-window-mobile.webp)](docs/screenshots/date-window-mobile.webp) |

</details>

<details>
<summary>Player leaderboard</summary>

| Desktop | Mobile |
| --- | --- |
| [![Sortable leaderboard with player scores, draft rounds and availability](docs/screenshots/player-leaderboard-desktop.webp)](docs/screenshots/player-leaderboard-desktop.webp) | [![Player rankings with filters for contestants, positions and draft rounds](docs/screenshots/player-leaderboard-mobile.webp)](docs/screenshots/player-leaderboard-mobile.webp) |

</details>

<details>
<summary>Mobile jump menu</summary>

<a href="docs/screenshots/jump-menu-mobile.webp"><img src="docs/screenshots/jump-menu-mobile.webp" width="280" alt="Mobile jump menu listing dashboard sections and a Close menu button"></a>

</details>

## Licence and permissions

DonniesPool was created by Donnie McFarlane. The original dashboard software is **free for personal and other noncommercial use** under the [PolyForm Strict License 1.0.0](LICENSE). Commercial use, adaptations, and redistribution outside the permissions provided by GitHub or applicable law require separate permission.

I’m happy to discuss commercial use, adaptations, or setting up a custom fantasy sports pool for you. [Get in touch on GitHub](https://github.com/Donnie-McFarlane).

The bundled Apache ECharts library is distributed under the [Apache License 2.0](licenses/LICENSE-ECharts), with its [upstream notice](licenses/NOTICE-ECharts) and [d3 component licence](licenses/LICENSE-d3).

## Build the demo locally

Run `python3 render_chart.py --output _site` and open `_site/index.html`.

<details>
<summary>Live deployment setup</summary>

Both builds use the same template and renderer. The live workflow refreshes NHL scoring and deploys to the existing Cloudflare Pages project behind Access. Real contestant names are applied during the live render.

Create a GitHub Actions environment named `live`, restricted to the default branch, and add these environment secrets.

- `CONTESTANT_NAMES` maps `pool-01` through `pool-11` to display names in the fixed order of contestants in `data/demo.json`.
- `CLOUDFLARE_API_TOKEN` needs Cloudflare Pages Edit and Access Applications and Policies Read permissions for the account that owns the Pages project.
- `CLOUDFLARE_ACCOUNT_ID` identifies that Cloudflare account.
- `LIVE_STATE_KEY` is a randomly generated encryption passphrase for the scoring checkpoint in the `live-state` branch. Keep a private backup.

Run **Refresh private DonniesPool dashboard** manually to verify the first deployment. Set the repository Actions variable `LIVE_ENABLED` to `true` to enable the daily scheduled refresh. The current workflow has four UTC triggers (08:07, 08:37, 09:17 and 10:17 UTC), corresponding to 3:07–5:17 a.m. EST or 4:07–6:17 a.m. EDT. GitHub's scheduled runs may be delayed.

</details>

<details>
<summary>Personalized newsletter setup</summary>

The newsletter uses the same live scoring checkpoint as the dashboard. After a successful refresh on Wednesday, Friday or Sunday, [the report workflow](.github/workflows/weekly.yml) validates the scoring and injury dates, runs the regression tests, and prepares an individual HTML email for each active subscriber.

Add these additional secrets to the same `live` environment:

- `WEEKLY_SENDER` is the sending Gmail address.
- `GMAIL_APP_PASSWORD` authenticates the Python report generator with Gmail.
- `REPORT_RECIPIENT_MAP` is a JSON object mapping email addresses to their exact contestant display names.
- `WEEKLY_RECIPIENTS` is the comma-separated list of active subscriber addresses. Each subscriber must have a unique, valid contestant mapping. The address book can include participants who haven't subscribed yet; update only the subscriber list to add or remove existing mapped participants.

Use fictitious addresses and names when documenting or testing configuration publicly. Keep real names, addresses and credentials in secrets.

The workflow saves production reports as Gmail drafts using IMAP. For the active pool, scheduled ChatGPT tasks send the validated drafts at 7:30 a.m. Toronto time and check delivery at 7:35 a.m. These tasks are configured separately from this repository and require an authorized Gmail connection; a repository clone alone does not configure them. Recipient-specific message identifiers help prevent duplicate drafts and sends. The delivery check flags problems and any inability to independently verify the complete subscriber list.

Run **Send Batspool report** manually in `format-test` or `personalized-preview` mode to send a sender-only preview. The latter uses the sender's contestant mapping. Direct Python SMTP delivery is also supported; ordinary direct production sends without an explicit report date are restricted to 7:30–8:30 a.m. Toronto time. That restriction does not govern delivery through the separately scheduled Gmail tasks.

Run the report tests locally with:

```sh
python3 -m unittest discover -s tests -p test_weekly_report.py -v
```

The dashboard and newsletter run in the cloud; no personal computer or phone needs to remain online.

</details>
