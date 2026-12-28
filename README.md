# Raid-Helper Tentative Reminder Bot

## About this project

Tentative-Pinger is a personal project and a community-made companion tool for
[Raid-Helper](https://raid-helper.dev/), created by [@lehmonen](https://github.com/lehmonen).

It monitors Raid-Helper events and sends Discord reminders to users whose
signup category is `Tentative`, approximately 24 and 8 hours before a raid.

This project is independent and is not affiliated with or officially endorsed
by Raid-Helper. It uses the Raid-Helper API to complement the existing event
and signup management workflow.

Raid-Helper and its related services remain the property of their respective
owners and developers. Production sending is enabled by default; set
`DRY_RUN=true` when testing without delivery.

## How it works

1. cron-job.org triggers the GitHub Actions workflow every 30 minutes.
2. The application fetches upcoming events from Raid-Helper.
3. It selects events in the configured Discord channel.
4. It checks whether an event is within the 24-hour or 8-hour reminder window.
5. It fetches the latest signup data immediately before sending.
6. It selects only users whose signup category is exactly `Tentative`.
7. It sends one Discord webhook message mentioning those users.
8. The delivery is recorded in SQLite or PostgreSQL to prevent duplicates.
9. The reminder message is deleted approximately three hours after delivery.

## Available execution modes

The project includes several execution and storage alternatives:

- **cron-job.org + GitHub Actions:** the production setup starts one check every
  30 minutes. GitHub Actions also supports manual `workflow_dispatch` runs.
- **One-shot local run:** `PYTHONPATH=src python -m raid_reminder.main` performs
  one check and exits.
- **Continuous local/VPS run:** `PYTHONPATH=src python -m raid_reminder.main --loop`
  keeps polling continuously. The interval is controlled by
  `POLL_INTERVAL_SECONDS`.
- **Diagnostic mode:** `--diagnostic` or `DIAGNOSTIC_MODE=true` prints raw event
  JSON and never sends Discord messages.
- **Dry-run mode:** `DRY_RUN=true` processes events and shows what would be sent,
  but does not send messages or record simulated deliveries.
- **Database options:** local development uses SQLite when `DATABASE_URL` is
  empty. GitHub Actions should use persistent PostgreSQL/Supabase storage by
  setting `DATABASE_URL`.

## Verified integration facts

The official documentation identifies these endpoints:

- `GET /api/v4/servers/{SERVER_ID}/events` returns an object containing `postedEvents`.
- `GET /api/v4/events/{EVENT_ID}` returns full event data.
- Full events contain `id`, `title`, `channelId`, `startTime` (Unix seconds), and `signUps`.
- Signup objects contain `userId` as the Discord user ID and `className` as the signup/class value. In the verified event response, `className` values `Tentative`, `Bench`, `Late`, and `Absence` identify those categories; ordinary class names such as `Tank` and `Healer` are regular `signed` signups. The `status` field (`primary`, for example) is placement metadata and is not used as the signup category.

The parser uses this verified `className` mapping and fails closed if `userId` or `className` is missing. It never treats `status` or `queued` as Tentative.

## Setup

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Obtain the Raid-Helper server API key with `/apikey` in the guild. Create a Discord webhook in the configured raid channel and copy its URL. Fill in `.env`; never commit it.

Run the diagnostic mode first:

```bash
PYTHONPATH=src python -m raid_reminder.main --diagnostic > event-samples.json
```

Review the redacted output and confirm the verified `className` mapping. Diagnostic mode never sends Discord messages. Set `DRY_RUN=true` while verifying.

## Production mode

Start the production check with `DRY_RUN=false` and:

```bash
PYTHONPATH=src python -m raid_reminder.main
```

The default startup performs exactly one check and exits. It fetches fresh event signup data immediately before each delivery, restricts Discord mentions with `allowed_mentions`, and records successful sends in the configured database. Sent reminder messages are deleted three hours after delivery; the message ID and deletion time are persisted so this also works across GitHub Actions runs. An atomic claim plus the unique `(event_id, reminder_interval)` key prevents concurrent instances and separate executions from sending duplicates. Failed API or webhook requests do not become successful records.

For a traditional long-running VPS process, use `python -m raid_reminder.main --loop`; it retains the five-minute polling loop.

## GitHub Actions and cron-job.org

The workflow in `.github/workflows/raid-reminder.yml` is started by cron-job.org every 30 minutes and also supports manual `workflow_dispatch` runs. GitHub's built-in schedule is intentionally commented out, but the previous `3,33 * * * *` schedule in the `Europe/Helsinki` timezone is preserved in the workflow file for reference. The workflow installs `requirements.txt` and starts one reminder check. GitHub-hosted runners are ephemeral, so the local SQLite file cannot be used for production history across runs. Configure a persistent PostgreSQL database, such as Supabase, and store its connection string in the `DATABASE_URL` secret.

Add these repository secrets under **Settings → Secrets and variables → Actions → New repository secret**:

- `RH_API_KEY`
- `DISCORD_WEBHOOK_URL`
- `DISCORD_GUILD_ID`
- `DISCORD_CHANNEL_ID`
- `DATABASE_URL` — Supabase/PostgreSQL connection string
- `DRY_RUN` — use `true` only for a no-delivery test run

Use `DRY_RUN=true` while validating locally. To perform a production test, open **Actions → Raid-Helper reminder → Run workflow**. Inspect the run logs; credentials are never logged. The GitHub Actions workflow runs with `DRY_RUN=false` and sends successful webhook deliveries.

Keep the cron-job.org job configured with a 30-minute interval.

### Supabase setup

Create a Supabase project, copy its PostgreSQL connection string, and save it as `DATABASE_URL`. The application creates the `reminder_history` table automatically. The table keeps the `(event_id, reminder_interval)` uniqueness rule and successful-send status across GitHub Actions runs. Local development can continue to use SQLite by leaving `DATABASE_URL` empty.

## Tests

```bash
pytest
```

Tests use fake API/webhook sessions and never send real Discord messages.

## systemd

Create `/etc/systemd/system/raid-helper-reminder.service`:

```ini
[Unit]
Description=Raid-Helper Tentative Reminder Bot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=/opt/raid-helper-reminder
EnvironmentFile=/opt/raid-helper-reminder/.env
ExecStart=/opt/raid-helper-reminder/.venv/bin/python -m raid_reminder.main --loop
Environment=PYTHONPATH=/opt/raid-helper-reminder/src
Restart=on-failure
RestartSec=30
User=raidhelper

[Install]
WantedBy=multi-user.target
```

Enable it with `sudo systemctl daemon-reload && sudo systemctl enable --now raid-helper-reminder`. Inspect logs with `journalctl -u raid-helper-reminder -f`.

## Troubleshooting

- A 401/403 usually means the API key is missing, invalid, or lacks server access.
- A 429 is reported with the server's `Retry-After` value; reduce polling or wait before retrying.
- A schema error means the event JSON did not expose one unambiguous category property. Run diagnostic mode and provide a redacted `signUps` sample before changing the parser.
- Webhook failures are logged and the reminder remains eligible for retry.
- GitHub Actions duplicate behavior requires `DATABASE_URL`; without it, each ephemeral runner starts with a new empty SQLite database.

## License

This project is licensed under the MIT License. See the [LICENSE](LICENSE)
file for details.

