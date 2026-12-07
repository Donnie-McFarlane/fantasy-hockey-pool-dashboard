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



## Routine monitoring and troubleshooting

- **Dashboard:** the refresh watchdog runs daily at 6:00 a.m. Toronto time. Check the [refresh workflow](../.github/workflows/live.yml) for scoring, checkpoint or deployment failures; confirm Access protection before publishing. A manual refresh can trigger newsletter draft preparation on report days.
- **Newsletter:** delivery and verification tasks run Wednesday, Friday and Sunday at 7:30 and 7:35 a.m. Toronto time. Check the [report workflow](../.github/workflows/weekly.yml), current checkpoint, Gmail drafts and Sent Mail, and the scheduled tasks before retrying. Avoid duplicate or unintended sends; preview modes send to the sender only.
- **Compatibility:** consult the [runtime reference](SETUP.md#runtime-environment-and-compatibility) and Actions logs. Do not disclose private data or credentials in troubleshooting records.
