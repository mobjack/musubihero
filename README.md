# Musubi Hero

Personal junk-mail helper: monitors Gmail and Outlook, scores new mail with stacked models, and learns from folders you already use in your mail client.

Spam Musubi is delicious. Email spam is not.

## Layout

```text
src/musubihero/     # installable package (CLI: musubi)
tests/              # manual/smoke helpers
config/             # creds + ignore words (mounted in Docker)
tokens/             # OAuth tokens (gitignored, mounted)
data/               # training JSON + model pickles (mounted)
logs/               # runtime logs (mounted)
```

## How it works

1. **Score** new mail in Inbox (body / from / subject / urls → meta-classifier).
2. Junk is moved to **`musubi-scored`** (do not use this folder for manual training).
3. Move a miss into **`musubi-junk`** → retrain as junk → archive to `musubi-scored`.
4. Move a false positive into **`musubi-ok`** → retrain as ok → back to Inbox.

Models: TF-IDF + LogisticRegression per field, plus a LogisticRegression meta-model on their junk probabilities.

## Quick start (Docker)

Image base: `python:3.13-slim-trixie`.

```bash
cp config/creds-example.json config/creds.json
# Edit creds.json with your accounts, Gmail client secrets path, Outlook client_id

docker compose build

# One-time OAuth per account
docker compose run --rm -p 8085:8085 musubi auth gmail you@gmail.com --no-browser
docker compose run --rm musubi auth outlook you@outlook.com

docker compose up -d
docker compose logs -f
```

Volumes persist `config/`, `tokens/`, `data/`, and `logs/`.

### First run

If `config/trained_db.json` has no entry for your `user_id`, Musubi pulls ~120 days of training mail from Inbox, spam, `musubi-junk`, and `musubi-ok`, trains models, then monitors. Set `"your_user_id": false` (or remove the key) to force retrain.

## OAuth setup (free)

Musubi is meant for personal inboxes at **no API cost**: free Gmail API + free Microsoft Graph via your own OAuth app. No paid mail proxies, no Cloud/Azure billing required for normal personal use.

| Provider | Detailed guide |
|----------|----------------|
| Gmail | [docs/gmail-api-setup.md](docs/gmail-api-setup.md) |
| Outlook / Live / Hotmail | [docs/outlook-api-setup.md](docs/outlook-api-setup.md) |

### Gmail (summary)

1. Google Cloud Console → free project → enable **Gmail API** (do not enable billing).
2. OAuth consent screen **External**, stay in **Testing**, add yourself as a test user.
3. Credentials → **OAuth client ID** → **Desktop app** → save as `config/gmail_client_secrets.json`.
4. Run `musubi auth gmail ...` (use `--no-browser` on a server; publish port `8085` from Docker).

### Outlook / Live / Hotmail (summary)

1. [Entra](https://entra.microsoft.com/) or [Azure](https://portal.azure.com/) → **App registrations** → **New registration** (no paid subscription needed).
2. Supported account types: **Personal Microsoft accounts only**.
3. Enable **Allow public client flows** (device code). Do **not** create a client secret.
4. API permissions: Microsoft Graph **delegated** `Mail.ReadWrite`, `User.Read`, `offline_access`.
5. Copy **Application (client) ID** into `creds.json` → `client_id` (`tenant`: `consumers`).
6. Run `musubi auth outlook ...` and complete the device-code prompt.

## Config

See [`config/creds-example.json`](config/creds-example.json):

| Field | Meaning |
|-------|---------|
| `provider` | `gmail` or `outlook` |
| `token_path` | Filename under `tokens/` |
| `client_secrets` | Gmail Desktop client JSON (under `config/`) |
| `client_id` | Azure app id (Outlook) |
| `inbox` / `spambox` | Folder or label names |
| `enabled` | Skip account when `false` |

## Local (non-Docker)

Needs **Python 3.11+** (`requires-python` in `pyproject.toml`). On macOS, `/usr/bin/python3` is often still 3.9 — that will fail with `requires a different Python: 3.9.x not in '>=3.11'`. Use Homebrew (or similar), then point `venv` at that binary:

```bash
# Example: brew install python@3.13
python3.13 --version   # must print 3.11+

python3.13 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python --version                   # confirm 3.11+
pip install -e .
python -c "import nltk; nltk.download('stopwords')"
musubi auth gmail you@gmail.com
musubi monitor
```

If you already created `.venv` with 3.9, remove it (`rm -rf .venv`) and recreate with 3.11+.

`MUSUBI_ROOT` defaults to the repo root (parent of `src/`).

## Feedback folders / labels

Create these in each mailbox (Musubi also creates `musubi-*` if missing):

- `musubi-junk` — “this is junk; learn it”
- `musubi-ok` — “this was fine; unlearn junk”
- `musubi-scored` — auto-junk landing zone (not used as fresh training labels)

## Notes

- No IMAP. Gmail API + Microsoft Graph only.
- Container uses `restart: unless-stopped`; the app also refreshes OAuth tokens and continues after transient API errors.
- Do not commit `config/creds.json`, client secrets, or `tokens/*.json`.
