# Administration

[Back to project overview](../README.md) · [Setup and technical reference](SETUP.md)

## Dashboard access (Cloudflare)

Dashboard access is independent of newsletter subscriptions. Granting access does not subscribe anyone to the newsletter.

1. Sign in to [Cloudflare Zero Trust](https://one.dash.cloudflare.com/) and select the account hosting the private Pages project.
2. Open **Access → Applications** (sometimes listed under **Access controls**) and select the application protecting the private pool dashboard.
3. Open **Policies** and edit the existing Allow policy containing the authorized email addresses.
4. Under the email-based Include rule, add the desired address to grant access, or remove the address to revoke it. Preserve the other authorized addresses and existing policy settings.
5. Save the policy and verify the address list. Do not remove the administrator's own access. Check for other Allow policies that might still authorize a removed address; revoke active sessions if immediate revocation is needed.

Adding an address does not itself send an invitation or passcode. An authorized participant can open the private dashboard and request a one-time PIN when prompted. No Pages redeployment is required.


## Newsletter subscriptions (GitHub)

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
5. Make changes before the next report workflow starts. The updated list applies to subsequent runs. A run already in progress may have loaded the previous list.

**Remove a subscriber or process an unsubscribe request**

1. The recipient can use the Unsubscribe link in the newsletter. The configured unsubscribe form requests the receiving address and optional feedback, and advises that removal may take up to 72 hours. Owner email notifications are enabled in Tally; submissions can also be reviewed in the form owner's Tally workspace.
2. Confirm the requested address against the private subscriber list. Process the request within 72 hours.
3. Edit `WEEKLY_RECIPIENTS` in the `live` environment and replace its value with the full list of remaining subscribers. For example, removing the third fictitious subscriber leaves:

   ```text
   first@example.com,second@example.com
   ```

4. Save the secret and update the private copy. Leave `REPORT_RECIPIENT_MAP` and Cloudflare access unchanged unless separately requested.
5. Check whether a production report run is already in progress. If urgent removal is required, cancel that run before it sends the message. Copies already sent cannot be recalled. If the mailbox contains a draft or scheduled message from the previous delivery setup, cancel only the affected copy.
6. If removing the last subscriber, disable the report workflow and pause the silent report-day task. Leave the dashboard refresh and its watchdog enabled.

**Check the configuration without sending email**

Review the Cloudflare policy directly and compare the private address book and subscriber list with the intended membership. GitHub displays secret names and update metadata, not their values. No dedicated read-only secret audit is currently implemented. Do not trigger the report workflow merely to inspect the list: its preview modes send email and its production mode sends to current subscribers.



## Routine monitoring and troubleshooting

- **Dashboard:** the silent 4:07 a.m. Toronto stage is the primary guarded refresh trigger. The 5:07 a.m. stage is a silent retry, and 9:07 a.m. handles routine status and recovery. Five experimental native UTC backup schedules are 22:07, 02:17, 06:00, 08:07 and 11:17 (5:07 and 9:17 p.m. previous evening; 1:00, 3:07 and 6:17 a.m. EST; one hour later in EDT). See the [refresh workflow](../.github/workflows/live.yml). Automatic executions skip before 3 a.m. Toronto or after a verified same-day publication marker in `live-state`. Read `live-state:refresh-status.json`, check its Toronto publication date/time and scoring cutoff through yesterday (capped at season end), and look up the referenced run and attempt directly. Confirm successful scoring cutoff, Cloudflare deployment, post-deploy Access and encrypted checkpoint in actual publish-job steps and logs. Search across recent runs, commits and rerun attempts if the marker is unavailable or stale. A green skip does not establish publication. Each stage resolves current main before any write. Only if a fresh publication is conclusively missing or failed, with no active run or unresolved trigger, may it change a dated watchdog comment using current file SHA and `[force-refresh]`. One request per stage; never duplicate an unknown or pending request. For an intentional rebuild use workflow dispatch with `override_refresh=true`, or a marked `[force-refresh] [override-refresh]` push changing `live.yml`; `[force-refresh] [absence-only]` remains a maintenance override. Overrides never weaken scoring or access validation. The 9:07 a.m. stage reports the first verified daily publication once, or unresolved failure/pending status; earlier checks never notify. The 12:07 p.m. stage independently verifies required work when the morning report is missing, incomplete or unresolved. Recovery requires conclusively missing, failed or incomplete work and no active or unresolved trigger. Missing or conflicting verification remains unknown. Noon may report a newly confirmed failure or a material update on an explicitly declared failure. Report refresh success once; late success may be included in the next day's report only if neither prior notification already reported it. Review telemetry on December 22, 2026 and January 9, 2027, automatically implementing strong evidence-supported improvements and reporting optional recommendations only.
- **Newsletter:** [GitHub Actions](../.github/workflows/weekly.yml) sends the report from 7:30 a.m. Toronto time on Wednesday, Friday and Sunday. Native fallbacks run at 12:37 and 12:53 UTC (7:37 and 7:53 a.m. EST or 8:37 and 8:53 a.m. EDT). Successful refresh completions can also prompt delivery. Every production send verifies the current scoring checkpoint and the publication run referenced by `live-state:refresh-status.json`, including when a later refresh skips because the dashboard is already current. Automatic runs finish early when `newsletter-state:newsletter-status.json` confirms all expected sends for that date and cutoff. Otherwise they use Gmail Sent to skip copies already sent before retrying. A deferred or preview run is not delivery.
- The silent 7:30 and 8:30 a.m. checks may request one `[force-report]` run per stage when fresh publication is verified, delivery is conclusively missing or incomplete, and no production run or marked request is active. The 9:07 a.m. check reports status and the conditional 12:07 p.m. stage can recover unresolved delivery. For manual recovery or a same-day subscriber change, run the workflow in `full` mode after 7:30 a.m. to reconcile the current subscriber list against Gmail Sent. GitHub Actions owns sending and keeps recipient addresses private.
- **Notifications:** GitHub Actions must retain true failure conclusions and diagnostic logs. For no separate GitHub failure emails or web notifications, turn off Actions notifications in [GitHub notification settings](https://github.com/settings/notifications) for the relevant account (account-level preferences are not controlled by workflow YAML). This may affect other repositories; do not disable unrelated notification categories. ChatGPT early tasks suppress all operational status notifications; 9:07 a.m. is the sole routine reporting check; noon may report a confirmed failure or a material update on a declared failure.
- **Compatibility:** consult the [runtime reference](SETUP.md#runtime-environment-and-compatibility) and Actions logs. Do not disclose private data or credentials in troubleshooting records.


### Scheduled task organization

Three active tasks cover daily dashboard operations (04:07, 05:07, 09:07 and conditional 12:07), report-day operations (07:30/08:30 Wednesday, Friday and Sunday), and infrastructure reviews (December 22, 2026 and January 9, 2027). The first two daily stages are silent; 09:07 issues the consolidated status, and 12:07 independently verifies required work if the morning result is missing, incomplete or unresolved. Separate legacy refresh and noon automations are disabled. Determine recovery stage from the scheduled occurrence, not delayed execution time. The reviews assess actual timing, productive and redundant executions, first verified publication and delivery, and recovery dependence; implement strong evidence-supported recommendations, document changes, and report optional recommendations without implementing them. All existing privacy, freshness, validation, deduplication and override safeguards remain mandatory.

## Scheduled task definitions and season end

The [privacy-screened task snapshot](BATSPOOL_TASKS.json) records active and retired task prompts and recurrence schedules. Update it whenever task definitions change; exclude private identities, credentials and resource identifiers. Retired tasks are archival only. The daily dashboard operations task remains enabled through April 11, 2027 (inclusive, Toronto time), one day after the currently scheduled April 10 regular-season finale. Recheck the official NHL schedule if the season end changes. This expiration applies to the dashboard ChatGPT task, not the GitHub workflows or other tasks.

### Newsletter delivery verification

The `newsletter-state` branch holds `newsletter-status.json` with aggregate expected and Gmail-confirmed counts, scoring cutoff, run ID and attempt, verification time and the number sent in that attempt. When a run only reconfirms earlier sends, use Gmail Sent or the original production logs for the delivery time. Missing, stale or partial evidence calls for run and Sent reconciliation. The status branch is separate from the scoring checkpoint branch.

The dashboard and report tasks use exact Toronto schedules through April 11, 2027, the day after the configured season end. Production newsletter runs also observe the cutoff. The 9:07 a.m. consolidated status flags any report-day delivery deadline missed or still unverified at 8:30 a.m. Track scheduled time, actual start and verified send completion separately. Reassess the corrected 7:30 a.m. trigger in the scheduled infrastructure reviews before adding an external scheduler.

## Scoring foundation releases

Use the protected validation and activation procedure in [Roster and scoring foundation](ROSTER_MANAGEMENT.md). Record the current production run and matching encrypted checkpoint before enabling foundation scoring. A protected parity run does not publish. Verify release completion from the production refresh run and its checkpoint marker.
