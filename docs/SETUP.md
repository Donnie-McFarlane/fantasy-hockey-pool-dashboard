# Setup and technical reference

[Back to project overview](../README.md) · [Administration](ADMINISTRATION.md)

## Build the demo locally

Run `python3 render_chart.py --output _site` from the repository root and open `_site/index.html`.

## First-time setup checklist (private pool and optional newsletter)

The local demo needs no external accounts or credentials. To reproduce the automated private deployment, complete the following in order:

- [ ] **Pool data:** obtain the season, opening date, scoring rules, rosters, NHL player IDs and draft rounds from the official pool or draft records. Adapt the seed dataset (`data/demo.json`), scoring configuration, benchmarks and season-specific settings. Use aliases in public data; keep the real-name mapping private.
- [ ] **GitHub:** create or fork a repository, enable Actions and create the `live` environment. Configure the secrets listed below. Allow the refresh workflow to maintain its encrypted `live-state` checkpoint. Keep a secure backup of the encryption key.
- [ ] **Cloudflare:** create a Pages project and Zero Trust organization. Enable email one-time PIN authentication, restrict the Access policy to authorized addresses, and protect production and preview deployments. Create a scoped API token with the permissions below; record the account ID. Update the deployment project and host references in the workflow, Access verification script and report generator for your own project. Verify protection before deploying real names.
- [ ] **Gmail (newsletter only):** designate an administrator-controlled Gmail account, enable two-step verification, create a Google App Password if supported by the account, and configure the sender and app-password secrets below. Use this mailbox for SMTP delivery, Sent Mail checks over IMAP, and replies. Check that IMAP and SMTP authentication work. A dedicated pool mailbox is recommended but not required.
- [ ] **Subscriptions (newsletter only):** configure the private recipient map and active subscriber list with consenting recipients. Keep secure copies outside GitHub; stored secret values cannot be retrieved. See [Administration](ADMINISTRATION.md).
- [ ] **Tally (newsletter only):** create a free account with an administrator-controlled email address. Publish an unsubscribe form with a required receiving email address, optional multi-select reasons including a custom Other response, and a confirmation advising that removal may take up to 72 hours. Enable owner email notifications and verify they reach the administrator. Replace the unsubscribe URL in `weekly_report.py` with the new form URL. Removal remains manual; a paid plan is not needed for default notifications.
- [ ] **ChatGPT (monitoring and recovery):** connect GitHub with write access and the sending Gmail account with read access. Configure one daily dashboard operations task at 4:07, 5:07, 9:07 a.m. and 12:07 p.m. Toronto time. Use 4:07 as the primary guarded refresh trigger and 5:07 as its silent retry. Both stages are silent. The 9:07 stage sends the routine consolidated status. The 12:07 p.m. stage independently verifies required work when the morning report is missing, incomplete or unresolved. Keep one separate silent newsletter task at 7:30 and 8:30 a.m. Wednesday, Friday and Sunday, and one infrastructure review task on December 22, 2026 and January 9, 2027. Use the safeguards in [Administration](ADMINISTRATION.md#routine-monitoring-and-troubleshooting). GitHub Actions alone sends production mail; pause legacy ChatGPT mail-sending tasks. Configure GitHub's account-level Actions failure notifications separately if unwanted.
- [ ] **Validate and activate:** run the dashboard refresh and verify scoring, the encrypted checkpoint and authorized/unauthorized access. Test a sender-only newsletter preview and a test unsubscribe submission before enabling normal delivery. Ensure the sender is mapped to a contestant if using personalized previews. Set `LIVE_ENABLED` to `true` after verification.

The NHL API is used for daily scoring and does not currently require a separately configured API key in this project. This is a season-specific implementation, not a one-click installer: review hard-coded season, pool branding, links, deployment targets and roster assumptions before adapting it to another pool.

**Privacy:** never include participant names, personal email addresses, private mappings, authentication tokens, credentials or decrypted pool data in public documentation, commits, screenshots, logs or artifacts. Use placeholders and aliases, and keep only relevant project-maintainer contact information public. Review staged changes before committing.


## Live deployment setup

Both builds use the same template and renderer. The live workflow refreshes NHL scoring and deploys to the existing Cloudflare Pages project behind Access. Real contestant names are applied during the live render.

Create a GitHub Actions environment named `live`, restricted to the default branch, and add these environment secrets.

- `CONTESTANT_NAMES` maps `pool-01` through `pool-11` to display names in the fixed order of contestants in `data/demo.json`.
- `CLOUDFLARE_API_TOKEN` needs Cloudflare Pages Edit and Access Applications and Policies Read permissions for the account that owns the Pages project.
- `CLOUDFLARE_ACCOUNT_ID` identifies that Cloudflare account.
- `LIVE_STATE_KEY` is a randomly generated encryption passphrase for the scoring checkpoint in the `live-state` branch. Keep a private backup.

Run **Refresh private DonniesPool dashboard** manually to verify the first deployment. Set the repository Actions variable `LIVE_ENABLED` to `true` to enable the daily scheduled refresh. The GitHub scheduling experiment retains five native UTC backup triggers: 22:07, 02:17, 06:00, 08:07 and 11:17 (5:07 and 9:17 p.m. the previous evening; 1:00, 3:07 and 6:17 a.m. EST; one hour later in EDT). The daily dashboard task initiates a guarded marked `live.yml` push at 4:07 a.m. as the primary trigger when needed, with retry or recovery at 5:07 a.m., 9:07 a.m. and conditionally 12:07 p.m. Verify publication by reading the publication marker and looking up its referenced run and attempt for the successful scoring cutoff, Cloudflare deploy, post-deploy Access and encrypted checkpoint steps and logs. Search recent runs and reruns across events and commits if the marker is unavailable or stale. Automatic invocations before 3 a.m. local or after a verified same-day publication skip all scoring, rendering, deployment and checkpoint writes. `live-state:refresh-status.json` stores only the Toronto publication date, scoring cutoff, run ID/attempt and completion time; it is committed with the encrypted checkpoint after successful deployment and Access verification. A skip is not a new publication. The scheduling gate logs the cron expression, actual Toronto time, gate decision and estimated latency from the latest nominal UTC occurrence (not an authoritative scheduler queue timestamp). Review all triggers, checks, skips and fallbacks on December 22, 2026 and January 9, 2027; implement strong evidence-supported improvements and report optional recommendations only. Explicit manual override (`override_refresh=true` on workflow dispatch, or a `live.yml` push marked with both `[force-refresh]` and `[override-refresh]`) bypasses only the timing/duplicate gate, never scoring cutoff, reconciliation or security checks. Existing `[force-refresh] [absence-only]` maintenance pushes also bypass the timing/duplicate gate. Ordinary watchdog pushes never override.


## Personalized newsletter setup

The newsletter uses the live scoring checkpoint saved after the private dashboard deployment and Access checks. On Wednesday, Friday and Sunday, [the report workflow](../.github/workflows/weekly.yml) validates scoring through yesterday and today's injury data, runs the regression tests, and sends an individual HTML email to each active subscriber through Gmail SMTP.

Add these additional secrets to the same `live` environment:

- `WEEKLY_SENDER` is the sending Gmail address.
- `GMAIL_APP_PASSWORD` authenticates the Python report generator with Gmail.
- `REPORT_RECIPIENT_MAP` is a JSON object mapping email addresses to their exact contestant display names.
- `WEEKLY_RECIPIENTS` is the comma-separated list of active subscriber addresses. Each subscriber must have a unique, valid contestant mapping. The address book can include participants who haven't subscribed yet; update only the subscriber list to add or remove existing mapped participants.

Use fictitious addresses and names when documenting or testing configuration publicly. Keep real names, addresses and credentials in secrets.

The silent 7:30 and 8:30 a.m. Toronto checks can request a marked `weekly.yml` run when publication is verified and delivery is missing or incomplete. GitHub also schedules runs at 12:37 and 12:53 UTC on Wednesday, Friday and Sunday (7:37 and 7:53 a.m. EST or 8:37 and 8:53 a.m. EDT). Successful refresh completions also prompt a check. If the refresh that prompted the check skipped because the dashboard was already current, the workflow uses `live-state:refresh-status.json` to verify the actual publication run and attempt, including the scoring cutoff, Cloudflare deployment, Access and encrypted checkpoint. Each production send still needs `LIVE_ENABLED=true`, report-day and time eligibility, and current scoring and injuries.

Automatic checks stop when `newsletter-state:newsletter-status.json` already records complete confirmation for that date and scoring cutoff. If confirmation is missing or partial, the workflow checks Gmail Sent using the stable date-and-recipient Message-ID and sends only missing copies. A manual `full` run checks the configured subscriber list against Gmail Sent even when the aggregate marker is complete. Job logs record counts without addresses.

Run **Send Batspool report** manually in `format-test` or `personalized-preview` mode for a sender-only preview. The latter uses the sender's contestant mapping. The `report_date` input applies to previews. Choose `full` to retry today's production report on a report day from 7:30 a.m. onward. The silent 8:30 a.m. verification task can conditionally trigger one retry; native fallback and later eligible refresh triggers remain available. The daily 9:07 a.m. task consolidates verified refresh and (on report days) delivery status, including unresolved failures or pending recovery. It reports each day's refresh success once only; earlier checks stay silent. The 12:07 p.m. stage independently verifies required work when the morning report is missing, incomplete or unresolved. A retry requires conclusively missing, failed or incomplete work and no active or unresolved trigger. An unresolved verification stays unknown. Noon may report newly confirmed failures and material updates on declared failures, with refresh success reported once. GitHub job failures remain visible in logs; personal GitHub Actions failure-email preferences must be configured at account level.

Run the report tests locally with:

```sh
python3 -m unittest discover -s tests -p test_weekly_report.py -v
```

The dashboard and newsletter run in the cloud; no personal computer or phone needs to remain online.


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

See the [dashboard](../.github/workflows/live.yml), [demo](../.github/workflows/demo.yml) and [newsletter](../.github/workflows/weekly.yml) workflows for current configuration. Runtime versions are recorded in Actions logs; runner images, patch versions and unpinned packages can change. Cloudflare Access, Gmail, ChatGPT and Tally are hosted services whose interfaces may change independently. Configured versions are not a guarantee of compatibility.

## System architecture

The dashboard and optional newsletter share a validated scoring checkpoint. The [roster and scoring foundation](ROSTER_MANAGEMENT.md) adds original roster records and league-wide game facts to that encrypted checkpoint after protected validation and activation. The public demo is rendered from its fixture.

```mermaid
flowchart TD
    A[Official pool and draft records] --> B[Aliased seed data]
    B --> D[GitHub Actions refresh]
    C[NHL API] --> D
    Draft[Original draft metadata] --> D
    D --> E[Encrypted scoring checkpoint]
    D --> F[Private dashboard build]
    F --> G[Cloudflare Pages]
    H[Zero Trust access policy] --> G
    G --> P[Authorized pool participants]
    D -->|Successful refresh| I[GitHub Actions report workflow]
    E --> I
    C --> I
    I --> J[Gmail SMTP]
    J --> L[Newsletter subscribers]
    J --> K[Gmail Sent Mail]
    S[Five native refresh triggers] --> D
    T[Native report cron fallbacks] --> I
    M["Daily dashboard task: silent 04:07 primary / 05:07 retry"] -.->|Marked force-refresh push| D
    R[Silent report checks 07:30 / 08:30] -.->|Marked force-report push| I
    R -.->|Read-only delivery verification| K
    Z[Same daily task: 09:07 stage] -.-> D
    Z -.-> K
    Z --> U[One consolidated morning notification]
    Z -->|Required work unverified| V[Same task: conditional 12:07 stage]
    V -.-> D
    V -.-> I
    V -->|Conditional follow-up| U
    L -->|Optional unsubscribe| N[Tally form]
    N --> O[Administrator notification]
    O --> Q[Manual subscriber-list update]
    Q --> I
```

- **Dashboard:** GitHub Actions refreshes NHL statistics, validates scoring, saves the encrypted checkpoint and publishes the private dashboard behind Cloudflare Access.
- **Newsletter:** the report workflow uses the checkpoint and NHL data to send and confirm individually addressed reports through Gmail. The independent report-day task initiate delivery if needed and verify Sent Mail; only GitHub Actions sends.
- **Administration:** dashboard access and newsletter subscriptions are independent. Tally collects unsubscribe requests and notifies the administrator, who manually updates the subscriber list.

Real participant identities, email addresses and credentials remain in private configuration, not in public repository documentation.

## Scheduled task definitions and season end

The [privacy-screened task snapshot](BATSPOOL_TASKS.json) records active and retired task prompts and recurrence schedules. Update it whenever task definitions change; exclude private identities, credentials and resource identifiers. Retired tasks are archival only. The daily dashboard operations task remains enabled through April 11, 2027 (inclusive, Toronto time), one day after the currently scheduled April 10 regular-season finale. Recheck the official NHL schedule if the season end changes. This expiration applies to the dashboard ChatGPT task, not the GitHub workflows or other tasks.

### Newsletter delivery verification

The `newsletter-state` branch holds `newsletter-status.json` with aggregate expected and Gmail-confirmed counts, scoring cutoff, run ID and attempt, verification time and the number sent in that attempt. When a run only reconfirms earlier sends, use Gmail Sent or the original production logs for the delivery time. Missing, stale or partial evidence calls for run and Sent reconciliation. The status branch is separate from the scoring checkpoint branch.

The dashboard and report tasks use exact Toronto schedules through April 11, 2027, the day after the configured season end. Production newsletter runs also observe the cutoff. The 9:07 a.m. consolidated status flags any report-day delivery deadline missed or still unverified at 8:30 a.m. Track scheduled time, actual start and verified send completion separately. Reassess the corrected 7:30 a.m. trigger in the scheduled infrastructure reviews before adding an external scheduler.
