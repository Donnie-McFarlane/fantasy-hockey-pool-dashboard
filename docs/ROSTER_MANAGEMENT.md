# Roster and scoring foundation

The September 29, 2026 opening-day draft has eleven rosters of twelve players. A goal and an assist are each worth one point. Only finalized NHL regular-season games count. The dashboard benchmark is 4.5 points per calendar day.

## Data and provenance

| Record | Source and use |
| --- | --- |
| Draft metadata | `scripts/draft.json` records original rounds, positions and draft-era teams. |
| Original rosters | `rosterState.originalDraft` records stable contestant IDs, NHL player IDs, original slots and draft rounds. The initial version is checked against the original rosters in the scoring checkpoint. |
| Official amendments | `rosterState.amendments` is empty for this release. The shared engine understands complete effective-date batches. The importer validates and stages a batch. Official activation belongs to the roster cutover. |
| NHL game facts | `leagueScoring.days` covers each calendar day from opening day to the validated cutoff. Each game contributes its NHL game ID and player lines containing player ID, team, goals, assists and an appearance flag. Finalized no-game dates have an empty game list. |
| NHL player catalogue | `leagueScoring.catalogue` is derived from the verified box scores. It includes players outside the pool, including zero-point appearances and dressed goalies. A team and name here describe a box-score record. Current eligibility and absence reasons require their own evidence. |

Both new checkpoint fields use schema version 1. Player ownership comes from NHL IDs and roster slots. Changes in display names do not modify the roster records. Within a batch, outgoing players are resolved against the starting rosters and uniqueness is checked across the resulting rosters. A replacement occupies its original slot with a null draft-round field. The full official eligibility policy will be enforced at import time.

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

## What If

Open **What If** near the top of the protected dashboard or from the jump menu. Choose a contestant, an outgoing player, and an incoming player from the verified NHL box-score catalogue. The date defaults to opening day. A later date credits the replacement from that date forward, including games on that date. Add all sides of a trade with the same date and apply them together. A rejected edit leaves the last applied scenario displayed. **Undo** returns to the preceding applied scenario and **Reset to official** clears the comparison. Reloading always starts with official results.

The displayed scenario follows the current protected snapshot. Changed cumulative lines have a dashed official comparison. Changed range bars have an official outline. The standings, prize race, daily update, movement list, puck board, scoresheet and player leaderboard include the applicable official changes. The editor's summary uses the chart's selected dates and visible contestants. It reports points, calendar-day and player-game scoring rates, ending rank and the gap to third place. A percentage change from zero is unavailable. A player who changes owners may have points credited under both owners on different dates. For incoming players outside the official rosters, current injuries, team status and upcoming appearances may be unverified. A box-score team identifies the latest observed team.

The site loads scoring inputs on first expansion from a separate protected asset with a private, no-store response policy. It receives finalized game facts, the NHL catalogue and the roster versions needed by the scorer. The private checkpoint retains source profiles and administrative audit fields. The public build emits no What If scoring asset. Hypothetical edits stay in page memory and generate no edit requests, storage writes or newsletter changes. Team logos use local copies, including during a scenario.

### Release and recovery

1. Require passing fixture, browser and newsletter regressions on the PR. The browser suite uses only generated fixture records for protected scoring.
2. Run **Validate scoring foundation** on `main` with **protected what if** enabled, or use the `[validate-what-if]` merge marker. The job renders the current encrypted checkpoint in a temporary directory, compares it to the dashboard, tries a hypothetical substitution and removes the temporary files. Check the protected job specifically.
3. Enable What If in the private refresh and trigger the normal protected workflow. Check the deployment, both unauthenticated Access probes for the dashboard and scoring asset, and the matching encrypted checkpoint. Confirm the public demo build and existing newsletter tests.
4. If a feature issue requires rollback, set the Actions variable `WHAT_IF_ENABLED=false` and run a normal protected refresh with the explicit refresh override if needed. The feature is also disabled whenever the scoring foundation is disabled. Keep the previous verified deployment and checkpoint available until the new refresh and post-deploy checks pass.

## Preparing the official substitution batch

Use `scripts/prepare_roster_batch.py` in a private administrator session with a restricted temporary copy of the decrypted scoring checkpoint. Keep the incoming CSV, eligibility file, comparison and encrypted archive outside the repository and any web root. Use stable internal pool IDs and NHL IDs in the UTF-8 CSV. The header is:

```csv
contestant_id,remove_player_id,add_player_id
```

Supply a JSON array of verified eligible incoming NHL player IDs and the confirmed per-contestant limit for the event. Begin with a dry run.

```sh
umask 077
python3 scripts/prepare_roster_batch.py /private/scores.json /private/swaps.csv \
  --eligible /private/eligible.json --max-per-contestant "$POOL_SUBSTITUTION_LIMIT" \
  > /private/batch-review.json
```

Review the complete batch, its deterministic ID, scoring cutoff, original slots and before/after comparison. The importer checks both sides of every substitution, shared ownership, roster sizes, the per-contestant limit and the eligible catalogue. All changes score from opening day. A conflict rejects the whole batch. Once approved by the pool administrator, rerun the same command without redirecting stdout and add `--expect-batch`, `--expect-review`, `--stage-encrypted` and `--recipient` with the reviewed ID, review digest, new archive path and the authorized GPG key fingerprint. The archive write is atomic and refuses to overwrite an existing archive. Retain the previous official checkpoint and deployment for the Stage 3 cutover and rollback. The importer ends at review or encrypted staging. Official roster activation is a separate release.
