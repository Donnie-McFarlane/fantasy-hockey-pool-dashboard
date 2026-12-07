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
<summary>First-time setup checklist (private pool and optional newsletter)</summary>

The local demo needs no external accounts or credentials. To reproduce the automated private deployment, complete the following in order:

- [ ] **Pool data:** obtain the season, opening date, scoring rules, rosters, NHL player IDs and draft rounds from the official pool or draft records. Adapt the seed dataset (`data/demo.json`), scoring configuration, benchmarks and season-specific settings. Use aliases in public data; keep the real-name mapping private.
- [ ] **GitHub:** create or fork a repository, enable Actions and create the `live` environment. Configure the secrets listed below. Allow the refresh workflow to maintain its encrypted `live-state` checkpoint. Keep a secure backup of the encryption key.
- [ ] **Cloudflare:** create a Pages project and Zero Trust organization. Enable email one-time PIN authentication, restrict the Access policy to authorized addresses, and protect production and preview deployments. Create a scoped API token with the permissions below; record the account ID. Update the deployment project and host references in the workflow, Access verification script and report generator for your own project. Verify protection before deploying real names.
- [ ] **Gmail (newsletter only):** designate an administrator-controlled Gmail account, enable two-step verification, create a Google App Password if supported by the account, and configure the sender and app-password secrets below. Use this mailbox for draft generation, delivery and replies. Check that IMAP and SMTP authentication work. A dedicated pool mailbox is recommended but not required.
- [ ] **Subscriptions (newsletter only):** configure the private recipient map and active subscriber list with consenting recipients. Keep secure copies outside GitHub; stored secret values cannot be retrieved. See the administration appendix below.
- [ ] **Tally (newsletter only):** create a free account with an administrator-controlled email address. Publish an unsubscribe form with a required receiving email address, optional multi-select reasons including a custom Other response, and a confirmation advising that removal may take up to 72 hours. Enable owner email notifications and verify they reach the administrator. Replace the unsubscribe URL in `weekly_report.py` with the new form URL. Removal remains manual; a paid plan is not needed for default notifications.
- [ ] **ChatGPT (scheduled delivery and monitoring):** connect GitHub and the same sending Gmail account to an eligible ChatGPT account, authorize the needed repository and mailbox actions, and configure the separate scheduled tasks: daily refresh watchdog at 6:00 a.m.; newsletter delivery at 7:30 a.m. and delivery verification at 7:35 a.m. on Wednesday, Friday and Sunday (all Toronto time). The watchdog should verify the latest refresh and checkpoint, report success or failure, and attempt safe recovery when authorized. The delivery task should send only validated, current, individually addressed report drafts, avoid duplicates and report failures; the verification task should check sent messages and flag incomplete or unverifiable delivery. Configure notifications and test access to both connected services. These tasks are not installed automatically by cloning the repository.
- [ ] **Validate and activate:** run the dashboard refresh and verify scoring, the encrypted checkpoint and authorized/unauthorized access. Test a sender-only newsletter preview and a test unsubscribe submission before enabling normal delivery. Ensure the sender is mapped to a contestant if using personalized previews. Set `LIVE_ENABLED` to `true` after verification.

The NHL API is used for daily scoring and does not currently require a separately configured API key in this project. This is a season-specific implementation, not a one-click installer: review hard-coded season, pool branding, links, deployment targets and roster assumptions before adapting it to another pool.

**Privacy:** never include participant names, personal email addresses, private mappings, authentication tokens, credentials or decrypted pool data in public documentation, commits, screenshots, logs or artifacts. Use placeholders and aliases, and keep only relevant project-maintainer contact information public. Review staged changes before committing.

</details>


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


## Runtime environment and compatibility

Configured versions (December 2026):

| Component | Version or interface |
| --- | --- |
| GitHub Actions | `ubuntu-latest`; Checkout v4; Setup Node v4 |
| Public demo deployment | Configure Pages v5; Upload Pages Artifact v3; Deploy Pages v4 |
| Node.js / Cloudflare Wrangler | 22.x / 4.x |
| Python / GnuPG | Runner-provided Python 3 and GnuPG |
| Apache ECharts | 6.0.0 (bundled) |
| Optional logo processing | Pillow and CairoSVG (unpinned) |
| NHL data | NHL Web API v1 |
| Email | Gmail IMAP and SMTP over TLS; App Password |

See the [dashboard](.github/workflows/live.yml), [demo](.github/workflows/demo.yml) and [newsletter](.github/workflows/weekly.yml) workflows for current configuration. Runtime versions are recorded in Actions logs; runner images, patch versions and unpinned packages can change. Cloudflare Access, Gmail, ChatGPT and Tally are hosted services whose interfaces may change independently. Configured versions are not a guarantee of compatibility.

## System architecture

The dashboard and optional newsletter share a validated scoring checkpoint. The diagram shows how the external services fit together, without exposing private configuration.

```mermaid
flowchart TD
    A[Official pool and draft records] --> B[Aliased seed data]
    B --> D[GitHub Actions refresh]
    C[NHL API] --> D
    D --> E[Encrypted scoring checkpoint]
    D --> F[Private dashboard build]
    F --> G[Cloudflare Pages]
    H[Zero Trust access policy] --> G
    G --> P[Authorized pool participants]
    D -->|Successful refresh| I[GitHub Actions report workflow]
    E --> I
    C --> I
    I --> J[Gmail personalized drafts]
    J --> K[Scheduled ChatGPT delivery]
    K --> L[Newsletter subscribers]
    M[ChatGPT monitoring and recovery] -.-> D
    M -.-> J
    M -.-> K
    L -->|Optional unsubscribe| N[Tally form]
    N --> O[Administrator notification]
    O --> Q[Manual subscriber-list update]
    Q --> I
```

- **Dashboard:** GitHub Actions refreshes NHL statistics, validates scoring, saves the encrypted checkpoint and publishes the private dashboard behind Cloudflare Access.
- **Newsletter:** the report workflow uses the checkpoint and NHL data to generate individually addressed Gmail drafts; separately configured ChatGPT tasks handle delivery and verification.
- **Administration:** dashboard access and newsletter subscriptions are independent. Tally collects unsubscribe requests and notifies the administrator, who manually updates the subscriber list.

Real participant identities, email addresses and credentials remain in private configuration, not in public repository documentation.

## Appendix · Managing dashboard access and newsletter subscriptions

<details>
<summary>Dashboard access (Cloudflare)</summary>

Dashboard access is independent of newsletter subscriptions. Granting access does not subscribe anyone to the newsletter.

1. Sign in to [Cloudflare Zero Trust](https://one.dash.cloudflare.com/) and select the account hosting the private Pages project.
2. Open **Access → Applications** (sometimes listed under **Access controls**) and select the application protecting the private pool dashboard.
3. Open **Policies** and edit the existing Allow policy containing the authorized email addresses.
4. Under the email-based Include rule, add the desired address to grant access, or remove the address to revoke it. Preserve the other authorized addresses and existing policy settings.
5. Save the policy and verify the address list. Do not remove the administrator's own access. Check for other Allow policies that might still authorize a removed address; revoke active sessions if immediate revocation is needed.

Adding an address does not itself send an invitation or passcode. An authorized participant can open the private dashboard and request a one-time PIN when prompted. No Pages redeployment is required.

</details>

<details>
<summary>Newsletter subscriptions (GitHub)</summary>

Open [repository Settings → Environments](https://github.com/Donnie-McFarlane/fantasy-hockey-pool-dashboard/settings/environments), select **live**, and locate its environment secrets. If a secret is instead configured at repository level, see [Settings → Secrets and variables → Actions](https://github.com/Donnie-McFarlane/fantasy-hockey-pool-dashboard/settings/secrets/actions). An environment secret takes precedence over a repository secret of the same name.

Two secrets control personalization and delivery:

- `REPORT_RECIPIENT_MAP`: the private address book, a JSON object mapping email addresses to exact contestant display names. It can include people who are not subscribed.
- `WEEKLY_RECIPIENTS`: the active subscriber list, containing comma-separated email addresses.

GitHub does not reveal existing secret values. Keep a secure private copy of both complete values, and update that copy whenever making a change. Do not store real addresses in repository files, commits, issues, or workflow logs.

**Add a subscriber**

1. Confirm the participant wants to receive the reports and obtain their email address.
2. Check the private address book. If the address is not already mapped, edit `REPORT_RECIPIENT_MAP` using the entire JSON object, preserving all existing entries. Example (fictitious):

   ```json
   {"first@example.com":"Contestant One","second@example.com":"Contestant Two","third@example.com":"Contestant Three"}
   ```

3. Edit `WEEKLY_RECIPIENTS`. Enter the complete list of existing subscribers plus the new subscriber, separated by commas. Example (fictitious):

   ```text
   first@example.com,second@example.com,third@example.com
   ```

4. Select **Update secret**. Each update replaces the entire value; it does not append to it.
5. Make changes before the morning report workflow prepares its drafts. The new subscriber should receive their personalized report on the next Wednesday, Friday or Sunday at the normal delivery time. No manual send or dashboard redeployment is required. If drafts have already been prepared, the change may not take effect until the following report cycle.

**Remove a subscriber or process an unsubscribe request**

1. The recipient can use the Unsubscribe link in the newsletter. The configured unsubscribe form requests the receiving address and optional feedback, and advises that removal may take up to 72 hours. Owner email notifications are enabled in Tally; submissions can also be reviewed in the form owner's Tally workspace.
2. Confirm the requested address against the private subscriber list. Process the request within 72 hours.
3. Edit `WEEKLY_RECIPIENTS` in the `live` environment and replace its value with the full list of remaining subscribers. For example, removing the third fictitious subscriber leaves:

   ```text
   first@example.com,second@example.com
   ```

4. Save the secret and update the private copy. Leave `REPORT_RECIPIENT_MAP` and Cloudflare access unchanged unless separately requested.
5. Check the sending Gmail account for any already-prepared Batspool draft or scheduled message addressed to the departing subscriber and cancel that message if applicable. Do not disturb other recipients' messages. Changing the secret does not retroactively remove existing drafts.
6. If removing the last subscriber, disable newsletter delivery rather than leaving an empty list while the report workflow remains active: the current validator requires at least one subscriber. Disable the report workflow and pause the separate scheduled send and delivery-check tasks as appropriate; leave the dashboard refresh enabled.

**Check the configuration without sending email**

Review the Cloudflare policy directly and compare the private address book and subscriber list with the intended membership. GitHub displays secret names and update metadata, not their values. No dedicated read-only secret audit is currently implemented. Do not trigger the report workflow merely to inspect the list: its preview modes send email and its production mode prepares drafts.

</details>
