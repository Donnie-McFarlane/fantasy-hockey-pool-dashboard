# Roster and scoring foundation

The September 29, 2026 opening-day draft has eleven rosters of twelve players. A goal and an assist are each worth one point. Only finalized NHL regular-season games count. The dashboard benchmark is 4.5 points per calendar day.

## Data and provenance

| Record | Source and use |
| --- | --- |
| Draft metadata | `scripts/draft.json` records original rounds, positions and draft-era teams. |
| Original rosters | `rosterState.originalDraft` records stable contestant IDs, NHL player IDs, original slots and draft rounds. The initial version is checked against the preserved original roster and draft metadata even after an official roster change. |
| Official amendments | `rosterState.amendments` holds the active approved batch. The encrypted checkpoint retains the immutable original players and a separate audit of activation and rollback. |
| NHL game facts | `leagueScoring.days` covers each calendar day from opening day to the validated cutoff. Each game contributes its NHL game ID and player lines containing player ID, team, goals, assists and an appearance flag. Finalized no-game dates have an empty game list. |
| NHL player catalogue | `leagueScoring.catalogue` is derived from the verified box scores. It includes players outside the pool, including zero-point appearances and dressed goalies. A team and name here describe a box-score record. Current eligibility and absence reasons require their own evidence. |

Both new checkpoint fields use schema version 1. Player ownership comes from NHL IDs and roster slots. Changes in display names do not modify the roster records. Within a batch, outgoing players are resolved against the starting rosters and uniqueness is checked across the resulting rosters. A replacement occupies its original slot with a null draft-round field. The official import accepts verified NHL IDs, unique ownership across the final pool and exactly twelve slots for each contestant.

The scoring module is `scripts/scoring.mjs`. It consumes game facts and roster versions, returns player contributions and pool-wide daily standings, and calculates range statistics from those results. It is a native ES module that runs in Node.js 22 and can run in the browser. `scripts/scoring_cli.mjs` is its Node adapter. Python handles NHL requests, checkpoint validation and the existing dashboard and newsletter projections.

The existing refresh remains an independent parity check during this release. When foundation scoring is enabled, the refresh backfills the opening-day history on the first run and then rechecks a rolling seven calendar days. It confirms the NHL schedule and final box scores, including existing shootout and goal-event reconciliation. The player board reuses those verified recent game lines. If the shared engine disagrees with any dated cumulative total, a current player total or the applicable player-board figures, the candidate checkpoint is rejected before publication.

## Validation and activation

Run both fixture suites and render the public fixture before review:

```sh
python3 -m unittest discover -s tests
node --test tests/test_*.mjs
python3 render_chart.py --output /tmp/batspool-demo
```

The [foundation validation workflow](../.github/workflows/foundation-validation.yml) checks fixtures on PRs. Once the reviewed code is on the default branch, run it from `main` with **live parity** enabled. An explicit `[foundation-validate]` marker in a push to `main` also requests this check. The protected job reads the existing encrypted checkpoint, rebuilds game facts from opening day and verifies scoring through the saved cutoff. Check the parity step and cleanup step in the run summary. This job only needs permission to read repository contents and the existing checkpoint key. It leaves publishing and newsletter delivery to their existing workflows.

Record the last successful private deployment, pinned code commit and matching encrypted checkpoint before activating. The production workflow enables foundation scoring by default after private parity passes. The repository Actions variable `FOUNDATION_ENABLED=false` temporarily restores the legacy refresh. Run the existing protected dashboard workflow on `main` with its normal freshness and Access checks. If a same-day publication exists, use its explicit refresh override and verify the new run actually executed the deployment, post-deploy Access check and encrypted checkpoint save. Verify the private dashboard against PickupHockey through the same cutoff and check that the public demo still builds from its fixture.

If validation fails, set `FOUNDATION_ENABLED=false` and investigate the earliest parity disagreement in the protected environment. If a foundation refresh fails before deployment, apply that setting and retry the existing protected refresh. If deployment succeeds but encrypted state saving fails, restore the previous verified deployment or retry publication from the last matching checkpoint using the administration runbook. Never advance the refresh marker independently of the encrypted checkpoint or use a status-only run as proof of deployment.

`scripts/refresh.py <temporary-checkpoint> --validate-foundation --rebuild-foundation` runs the full-season check against a private temporary copy. Use the protected workflow for live data. A correction older than the rolling window needs a verified full historical rebuild before the foundation is activated or resumed.

## Privacy

League source records and roster state are stored only inside the existing encrypted checkpoint. The renderer excludes both fields from published HTML. Keep logs, examples, PRs and fixtures free of live roster records, identifying mappings and credentials. The validation workflow removes its temporary checkpoint files and publishes no build artifacts. What If changes live in page memory until the user reloads.

## What if..?

Open **What if..?** near the top of the protected dashboard or from the jump menu. Choose a contestant, an outgoing player, and an incoming player from the verified NHL box-score catalogue. Incoming players are ordered by full-season NHL goals plus assists through the published scoring date, with points shown next to each name. Search by name or team to narrow the top 60 matches; check **Undrafted only** to exclude players already on a pool roster as of the effective date, including earlier hypothetical substitutions. Same-date trades remain possible by leaving the checkbox unchecked. The date defaults to opening day. A later date credits the replacement from that date forward, including games on that date. Add all sides of a trade with the same date and apply them together. A rejected edit leaves the last applied scenario displayed. **Undo** returns to the preceding applied scenario and **Reset to official** clears the comparison. Reloading always starts with official results.

The displayed scenario follows the current protected snapshot. Changed cumulative lines have a dashed official comparison. Changed range bars have an official outline. The standings, prize race, daily update, movement list, puck board, scoresheet and player leaderboard include the applicable official changes. The editor's summary uses the chart's selected dates and visible contestants. It reports points, calendar-day and player-game scoring rates, ending rank and the gap to third place. A percentage change from zero is unavailable. A player who changes owners may have points credited under both owners on different dates. Player details show NHL season statistics separately from points credited to a contestant. An official-only row displays the player's official figure with the scenario effect. The comparison notes use signed numbers and rank arrows. Current NHL club rosters and the published injury and schedule feeds supply availability for incoming players when verified. A box-score team identifies the latest observed team if the current club is unavailable.

### Undrafted player leaderboard

In **Player leaderboard**, choose **Player group → Undrafted players** to see all eligible catalogue entries not currently on a roster in the displayed official, original-draft or What if..? view, including released players. Season, last-night and last-seven-day points are NHL statistics (not pool credit); players with zero points are included, and a dash still denotes no appearance in the period. Position, availability, points sorting and pagination remain available. Contestant and draft-round filters do not apply. Unknown injury or schedule status remains unverified. The catalogue covers NHL identities observed in finalized regular-season box scores and retained original-roster profiles, not all NHL-contracted players who have yet to appear. No additional NHL API calls are made.

The site loads scoring inputs on first expansion, original-roster comparison or undrafted leaderboard selection from a shared separate protected asset with a private, no-store response policy. It receives finalized game facts, the NHL catalogue and the roster versions needed by the scorer. The private checkpoint retains source profiles and administrative audit fields. The public build emits no What If scoring asset. Hypothetical edits stay in page memory and generate no edit requests, storage writes or newsletter changes. Team logos use local copies, including during a scenario.

### Release and recovery

1. Require passing fixture, browser and newsletter regressions on the PR. The browser suite uses only generated fixture records for protected scoring.
2. Run **Validate scoring foundation** on `main` with **protected what if** enabled, or use the `[validate-what-if]` merge marker. The job renders the current encrypted checkpoint in a temporary directory, compares it to the dashboard, tries a hypothetical substitution and removes the temporary files. Check the protected job specifically.
3. Enable What If in the private refresh and trigger the normal protected workflow. Check the deployment, both unauthenticated Access probes for the dashboard and scoring asset, and the matching encrypted checkpoint. Confirm the public demo build and existing newsletter tests.
4. If a feature issue requires rollback, set the Actions variable `WHAT_IF_ENABLED=false` and run a normal protected refresh with the explicit refresh override if needed. The feature is also disabled whenever the scoring foundation is disabled. Keep the previous verified deployment and checkpoint available until the new refresh and post-deploy checks pass.

## Official roster changes

Use the pool's Tally roster changes form to collect a contestant ID, an outgoing NHL player ID, an incoming NHL player ID, and an optional effective date. The private dashboard's **Roster reference and Tally CSV upload** page lists the original slots and verified NHL player IDs. Tally accepts one replacement in the required fields plus any additional rows. A multi-roster trade can be entered together or collected in separate submissions for the administrator to combine. Keep names and contact details out of Tally responses and CSV exports.

A single batch can replace up to all twelve slots per contestant. The same player can move to another roster when the batch also releases that player from their original slot. Every move is evaluated simultaneously against the original rosters. The new roster earns points beginning on the effective calendar date, including any finalized games on that date. Blank Tally dates mean September 29, 2026. All responses in the batch must settle on one date between opening day and the current completed scoring cutoff.

### Review and apply

1. Export the approved Tally submissions as CSV. The protected upload page converts the export to the required format. Its **Download roster CSV** button supports local inspection. A directly prepared CSV is accepted in the same format.
2. Select the CSV and choose **Encrypt for upload**. Save the private review key and retain the encrypted packet for the apply run. The form encrypts before the packet goes to GitHub. The private decryption key remains inside the encrypted live checkpoint.
3. Open **Refresh private DonniesPool dashboard** on `main`. Run it with **Roster action = review** and paste the encrypted **Roster packet**. Download the `encrypted-roster-review` artifact, extract `roster-review.json`, and open it on the protected page using the locally saved review key. Check every lineup change and the standings comparison.
4. Run the same workflow with **Roster action = apply**, the same packet, and the review's **Approval code** as **Roster confirmation**. If the scoring cutoff or reviewed inputs have moved, generate a fresh review. A repeated apply of the active batch exits without a new publication.
5. Confirm the successful production deployment, both protected asset probes, and the saved encrypted checkpoint. The live dashboard offers **Official rosters**, **Original draft**, and **Compare** once a batch is active. Future refreshes and newsletters assign each game to the roster that owned the NHL player on its game date. A roster cutover does not modify PickupHockey or resend an already delivered report.

```csv
contestant_id,remove_player_id,add_player_id,effective_date
```

An administrator can also use `scripts/prepare_roster_batch.py` for offline review with a private checkpoint. Keep plaintext CSVs, exports, review keys and decrypted reports outside the repository and web roots. GitHub repository write access and the protected `live` workflow environment control official activation.

### Rollback and recovery

Run **Roster action = rollback** using the exact active batch ID as **Roster confirmation**. This regenerates the original scoring through the same verified cutoff, publishes it through the guarded workflow, and retains the audit trail. If a cutover deploys but cannot save the new checkpoint, the workflow first checks the remote scoring marker and then attempts to restore the previous protected deployment. If either provider's state is uncertain, inspect both before resuming publication. Preserve the previous Cloudflare deployment and encrypted checkpoint during the cutover.
