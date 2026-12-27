# Raid-Helper Tentative Reminder Bot

This service checks Raid-Helper events and reminds users whose current signup category is exactly `tentative`, approximately 24 and 12 hours before a raid. It uses the Raid-Helper REST API, a Discord webhook, and persistent reminder history. It is dry-run by default.

## Verified integration facts

The official documentation identifies these endpoints:

- `GET /api/v4/servers/{SERVER_ID}/events` returns an object containing `postedEvents`.
- `GET /api/v4/events/{EVENT_ID}` returns full event data.
- Full events contain `id`, `title`, `channelId`, `startTime` (Unix seconds), and `signUps`.
- Signup objects document `userId` as the Discord user ID.
- The Advanced documentation documents the logical categories `signed`, `bench`, `late`, and `tentative`; the parser also recognizes `absent` from the API export categories supplied for this project.

The public documentation does not name the JSON property that stores the logical signup category. The parser therefore discovers it from the payload by finding exactly one property whose values are documented categories. If it cannot do so, it fails closed and asks for diagnostic output instead of guessing `status` or treating `queued` as `tentative`.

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

Review the redacted output and confirm the parser discovers one category property. Diagnostic mode never sends Discord messages. Keep `DRY_RUN=true` while verifying.

## Production mode

After the real event JSON has been verified, set `DRY_RUN=false` and start:

```bash
PYTHONPATH=src python -m raid_reminder.main
```

The default startup performs exactly one check and exits. It fetches fresh event signup data immediately before each delivery, restricts Discord mentions with `allowed_mentions`, and records successful sends in the configured database. An atomic claim plus the unique `(event_id, reminder_interval)` key prevents concurrent instances and separate executions from sending duplicates. Failed API or webhook requests do not become successful records.

For a traditional long-running VPS process, use `python -m raid_reminder.main --loop`; it retains the five-minute polling loop.

## GitHub Actions

The workflow in `.github/workflows/raid-reminder.yml` runs hourly at `0 * * * *`, also supports `workflow_dispatch`, installs `requirements.txt`, and starts one reminder check. GitHub-hosted runners are ephemeral, so the local SQLite file cannot be used for production history across runs. Configure a persistent PostgreSQL database, such as Supabase, and store its connection string in the `DATABASE_URL` secret.

Add these repository secrets under **Settings → Secrets and variables → Actions → New repository secret**:

- `RH_API_KEY`
- `DISCORD_WEBHOOK_URL`
- `DISCORD_GUILD_ID`
- `DISCORD_CHANNEL_ID`
- `DATABASE_URL` — Supabase/PostgreSQL connection string
- Optional `DRY_RUN` — leave unset to use the safe default `true`

Keep `DRY_RUN=true` while validating. To perform a manual test, open **Actions → Raid-Helper reminder → Run workflow**. Inspect the run logs; credentials are never logged. After the real API payload and dry-run behavior are verified, set the `DRY_RUN` secret to `false` to enable webhook delivery.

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

