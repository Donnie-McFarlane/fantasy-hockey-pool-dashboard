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
6. If removing the last subscriber, disable the report workflow and pause the delivery verification task. Leave the dashboard refresh and its watchdog enabled.

**Check the configuration without sending email**

Review the Cloudflare policy directly and compare the private address book and subscriber list with the intended membership. GitHub displays secret names and update metadata, not their values. No dedicated read-only secret audit is currently implemented. Do not trigger the report workflow merely to inspect the list: its preview modes send email and its production mode sends to current subscribers.



## Routine monitoring and troubleshooting

- **Dashboard:** the refresh watchdog runs daily at 5:15 a.m. Toronto time. Check the [refresh workflow](../.github/workflows/live.yml) for scoring, checkpoint or deployment failures. The watchdog triggers recovery if no current refresh has succeeded or is active. A successful recovery at or after 7:30 a.m. on a report day also triggers delivery.
- **Newsletter:** [GitHub Actions](../.github/workflows/weekly.yml) sends through Gmail starting at 7:30 a.m. Toronto time on Wednesday, Friday and Sunday. The read-only verification task checks Gmail Sent and the workflow's expected and confirmed counts at 8:30 a.m. If delivery is incomplete, check the latest refresh and newsletter logs for a stale checkpoint, a deferred run, or a Gmail error. Scheduled retries at 9:10 and 11:10 a.m. continue after the alert. For an immediate same-day retry after 7:30 a.m., run the workflow in `full` mode. The Sent Mail check skips copies already delivered.
- **Compatibility:** consult the [runtime reference](SETUP.md#runtime-environment-and-compatibility) and Actions logs. Do not disclose private data or credentials in troubleshooting records.
