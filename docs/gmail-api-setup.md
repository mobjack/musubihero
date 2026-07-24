# Gmail API setup (free)

Configure a personal Gmail inbox so Musubi Hero can read mail, move messages, and manage labels via the **Gmail API**. This path uses only free Google Cloud / Gmail API features suitable for personal use — no paid Google Workspace plan and no Cloud billing required for normal personal traffic.

Related: [Outlook / Microsoft Graph setup](outlook-api-setup.md) · [main README](../README.md)

---

## What you get (and what it costs)

| Item | Cost for personal Musubi use |
|------|------------------------------|
| Google account + Gmail | Free |
| Google Cloud project | Free |
| Gmail API enablement | Free |
| OAuth “Desktop app” client | Free |
| Standard Gmail API usage under published quotas | Free |

Musubi uses OAuth as **you** (delegated access), not a service account or Workspace admin APIs. Stay on a personal Gmail account and keep usage modest (one or a few inboxes). Do **not** enable Cloud Billing, buy Workspace seats, or request paid quota increases for this app.

> **Note (2026):** Google publishes Gmail API quota units and a large daily “billing threshold.” Standard personal use stays under that threshold and does not incur charges. If Google later enables billable overages, they have committed to advance notice — Musubi’s design assumes staying within free standard quotas.

---

## What Musubi needs from Gmail

| Need | Detail |
|------|--------|
| API | Gmail API (`gmail.modify` scope) |
| Auth | OAuth 2.0 **Desktop** client + refresh token |
| Access | Read messages, change labels, create labels (`musubi-*`) |
| Config | `config/gmail_client_secrets.json` + `config/creds.json` |

Scope used by the app:

```text
https://www.googleapis.com/auth/gmail.modify
```

That lets Musubi modify your mailbox (move / label) without full account takeover. It does **not** require Gmail send scope.

---

## Before you start

1. A personal `@gmail.com` (or Google account that has Gmail).
2. A browser you can sign into that account with.
3. This repo cloned locally (or Docker ready), with write access to `config/` and `tokens/`.

Google’s console menus change labels occasionally. This guide uses the current **Google Cloud Console** + **Google Auth platform** names. If a left-nav label differs slightly, use the search box at the top of the console.

---

## Step 1 — Create a free Google Cloud project

1. Open [https://console.cloud.google.com/](https://console.cloud.google.com/) in your browser.
2. Sign in with the Google account that owns the inbox (or an account you control).
3. At the **top of the page**, click the project picker (it may show **Select a project** or an existing project name next to “Google Cloud”).
4. In the dialog that opens, click **New Project** (top-right of the dialog).
5. On **New Project**:
   - **Project name:** e.g. `musubi-hero`
   - **Organization / Location:** leave defaults unless you know you need otherwise
6. Click **Create**.
7. Wait for the notification that the project was created, then open the project picker again and **select** `musubi-hero` so the top bar shows that project name.

**Stay free**

- If a banner asks you to **Activate** / **Enable billing** or attach a credit card, dismiss or ignore it for this guide.
- You only need APIs + OAuth credentials; billing is not required for standard personal Gmail API use.

---

## Step 2 — Enable the Gmail API

1. Confirm the top bar still shows your **musubi-hero** project.
2. Open the console navigation menu: click the **☰** (hamburger) icon in the **top-left**.
3. In the menu, click **APIs & Services** → **Library**  
   (if you do not see it, type `API Library` in the top search bar and open **Library** under APIs & Services).
4. On the **API Library** page, use the search box and type: `Gmail API`
5. Click the result titled **Gmail API** (publisher Google).
6. On the Gmail API product page, click the blue **Enable** button.
7. Wait until the page shows the API is enabled (you may land on the Gmail API overview / metrics page).

Only enable Gmail API for Musubi. Skip unrelated APIs.

**Direct link (after you select the project):**  
[https://console.cloud.google.com/apis/library/gmail.googleapis.com](https://console.cloud.google.com/apis/library/gmail.googleapis.com) → **Enable**.

---

## Step 3 — Configure the OAuth consent screen (Testing)

Google now groups this under **Google Auth platform** (older docs said “OAuth consent screen”).

1. Click **☰** (top-left) → **APIs & Services**.
2. Look for one of these in the left submenu and open it:
   - **Google Auth platform**, or
   - **OAuth consent screen** (older label that redirects into Auth platform)
3. If you see **Google Auth platform not configured yet** / **Get started**, click **Get started**.

### 3a — App information (Branding)

1. Open **Branding** in the Auth platform left menu (or complete the first wizard page).
2. Fill at least:
   - **App name:** `Musubi Hero`
   - **User support email:** choose your Google address from the dropdown
3. Click **Save** or **Next** (depending on whether you are in the wizard or the Branding page).

### 3b — Audience (External + test users)

1. Open **Audience** in the Auth platform left menu (or the Audience step of the wizard).
2. For **User type**, select **External** → continue.  
   - External is correct for personal `@gmail.com`.  
   - Do **not** require Google Workspace “Internal.”
3. Under **Publishing status**, leave the app in **Testing** (do not click **Publish app**).
4. Scroll to **Test users**.
5. Click **+ Add users** (or **Add users**).
6. Enter **every** Gmail address Musubi will access (including yourself), one per line or one at a time.
7. Click **Save**.

While status is **Testing**, only listed test users can complete OAuth. Add a new address here before authorizing that inbox.

### 3c — Contact / finish (wizard only)

If the first-time wizard asks for **Developer contact information**, enter your email, accept the User Data Policy if prompted, and click **Create** / **Finish**.

### 3d — Scopes (optional for Testing)

Musubi requests `gmail.modify` at login time. You can skip adding scopes in the console for personal Testing use. If the UI forces **Data Access** / scopes:

1. Open **Data Access** (Auth platform left menu).
2. Click **Add or remove scopes**.
3. Filter/search for `gmail.modify` or browse Gmail scopes and select  
   `https://www.googleapis.com/auth/gmail.modify`
4. Click **Update** → **Save**.

**Why stay in Testing**

- No Google verification review.
- No public listing.
- Only accounts you add as test users can authorize — ideal for a private junk filter.

---

## Step 4 — Create a Desktop OAuth client and download JSON

1. Still in the same Cloud project, open **Google Auth platform** → **Clients**  
   **or** **☰** → **APIs & Services** → **Credentials**.
2. Click **+ Create client** (Auth platform) **or** **+ Create credentials** → **OAuth client ID** (Credentials page).
3. If Google says you must configure the consent screen first, finish Step 3, then return here.
4. For **Application type**, select **Desktop app** (sometimes labeled **Desktop**).  
   Do **not** choose Web application, iOS, Android, or Chrome extension.
5. **Name:** e.g. `Musubi Desktop`
6. Click **Create**.
7. A dialog shows the new client. Click **Download JSON** (or the download icon).  
   If you closed the dialog: on the Clients / Credentials list, find your OAuth 2.0 Client ID → click the download icon on that row.
8. Rename the downloaded file to:

```text
gmail_client_secrets.json
```

9. Move it into the Musubi repo’s `config/` folder so the full path is:

```text
config/gmail_client_secrets.json
```

**Do not create**

| Avoid | Why |
|-------|-----|
| Web application client | Needs redirect URIs; Musubi’s login expects a Desktop client |
| Service account | Wrong model for reading *your* Gmail |
| API keys | Not used for mailbox OAuth access |

**Never commit** `gmail_client_secrets.json`. Treat it like a secret for the *app*.

---

## Step 5 — Wire the account into `creds.json`

`creds.json` is a **JSON array of users**. Each user has an `accounts` array. Do **not** replace the whole file with a single account object.

```bash
cp config/creds-example.json config/creds.json
```

Open `config/creds.json` and keep the outer structure. A Gmail-only example:

```json
[
  {
    "useremail": "you@gmail.com",
    "user_id": "m23462113",
    "musubi-junk": "musubi-junk",
    "musubi-ok": "musubi-ok",
    "accounts": [
      {
        "email": "you@gmail.com",
        "provider": "gmail",
        "client_secrets": "gmail_client_secrets.json",
        "token_path": "you__gmail.com.json",
        "inbox": "INBOX",
        "spambox": "[Gmail]/Spam",
        "enabled": true
      }
    ]
  }
]
```

| Field | Notes |
|-------|--------|
| `accounts[].email` | Exact address you will authorize (must be listed under Auth platform → **Audience** → **Test users**) |
| `accounts[].client_secrets` | Filename under `config/` (the JSON you downloaded) |
| `accounts[].token_path` | Filename under `tokens/` (created by login) |
| `accounts[].inbox` / `spambox` | Use `INBOX` and `[Gmail]/Spam` unless you know otherwise |

**Shape check:** the file must start with `[` and contain `"accounts": [ ... ]`.

---

## Step 6 — Authorize once (save a refresh token)

`musubi` is the CLI entry point from this repo’s Python package (`pyproject.toml` → `musubi = musubihero.cli:main`). It is **not** a system binary until you install the package (or run it via Docker, where the image already has it).

Work from the **repo root** (the folder with `config/`, `tokens/`, `docker-compose.yml`). Replace `you@gmail.com` with the exact `accounts[].email` from `creds.json`.

### Option A — Docker (recommended)

Publish port **8085** so Google’s redirect can reach the container, and print the URL instead of opening a browser:

```bash
docker compose build
docker compose run --rm -p 8085:8085 musubi auth gmail you@gmail.com --no-browser
```

1. Copy the printed URL from the terminal into a browser on your computer.
2. Sign in as the Gmail address in `creds.json`.
3. If Google warns the app is unverified, choose **Advanced** → **Go to Musubi Hero (unsafe)** (wording varies) — expected for Testing apps you own.
4. Click **Allow** / **Continue** for Gmail access.
5. The redirect goes to `http://localhost:8085/...` on the published port — leave the Docker command running until it says the token was written under `tokens/`.

### Option B — Local install (venv)

Needs **Python 3.11+**. On many Macs, plain `python3` is still Apple’s 3.9 and `pip install -e .` fails with `requires a different Python: 3.9.x not in '>=3.11'`. Install a newer interpreter first (e.g. `brew install python@3.13`), then create the venv with that binary — not `/usr/bin/python3`.

One-time setup in the repo root:

```bash
python3.13 --version               # must be 3.11+ (3.12 / 3.13 are fine)
python3.13 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python --version                   # confirm the venv is 3.11+
pip install -e .
python -c "import nltk; nltk.download('stopwords')"
```

If `.venv` was created with 3.9, delete it and recreate: `rm -rf .venv`.

Then authorize (with the venv still activated):

```bash
musubi auth gmail you@gmail.com
```

`musubi` lives at `.venv/bin/musubi` after `pip install -e .`. If the shell says `musubi: command not found`, activate the venv (`source .venv/bin/activate`) or use Option A.

What happens locally:

1. The terminal starts a small server on port **8085** (by default).
2. Your browser opens a Google sign-in / consent page (or the terminal prints a URL to open).
3. Complete sign-in and consent as above.
4. The terminal writes `tokens/<token_path>`.

### Headless tip

If Docker auth on a server is awkward, run Option B on a laptop, then copy the resulting file from `tokens/` into the server’s `tokens/` volume.

---

## Step 7 — Sanity checks

1. Confirm `tokens/you__gmail.com.json` (or your `token_path`) exists and is non-empty.
2. Start Musubi (`docker compose up -d`, or with a venv activated: `musubi monitor`).
3. In Gmail, confirm labels appear (Musubi creates them if missing):
   - `musubi-junk`
   - `musubi-ok`
   - `musubi-scored`

First run may pull recent mail for training; that uses free API quota.

---

## Security checklist

- [ ] `config/creds.json`, `config/gmail_client_secrets.json`, and `tokens/*.json` are **not** committed to git
- [ ] Auth platform **Audience** publishing status stays **Testing**; only your accounts are test users
- [ ] You did **not** share client secrets or tokens
- [ ] You created a **Desktop** OAuth client (not Web / service account)

### Revoke later

1. Open [https://myaccount.google.com/permissions](https://myaccount.google.com/permissions)
2. Remove the Musubi / Cloud app entry.
3. Delete the local token under `tokens/`.
4. Run `musubi auth gmail ...` again when needed.

---

## Troubleshooting

| Symptom | Exact place to fix it |
|---------|------------------------|
| “Access blocked” / app not verified / not on test users | Console → **Google Auth platform** → **Audience** → **Test users** → **Add users** → add your Gmail → **Save**. Stay in **Testing**; do not publish unless you intend to. |
| Missing client secrets | Confirm `config/gmail_client_secrets.json` exists (Desktop client download from **Clients** / **Credentials**). |
| Asked for billing | Dismiss billing. Re-check you only enabled **Gmail API** on a free project. |
| Browser never finishes (Docker) | Use `-p 8085:8085` and `--no-browser`; open the printed URL where `localhost:8085` reaches the container. |
| Wrong Google account authorized | Use an incognito window, or sign out of other Google sessions, then re-run auth. |
| Token invalid / refresh failed | Delete `tokens/<token_path>` → run `musubi auth gmail ...` again. |
| API not enabled | **☰** → **APIs & Services** → **Enabled APIs & services** → confirm **Gmail API** is listed for **this** project (same project as the OAuth client). |

---

## Free-tier do’s and don’ts

**Do**

- One free Cloud project + **Desktop** OAuth client for personal use
- Keep publishing status **Testing** with yourself as a test user
- Use personal Gmail (or Google accounts you own)
- Rely on Musubi’s OAuth refresh (no paid proxy APIs)

**Don’t**

- Enable Cloud Billing “just in case”
- Create service accounts or Domain-Wide Delegation
- Buy Google Workspace only to run Musubi
- Use third-party paid mail sync APIs (Nylas, etc.)
- Request quota increases that require a billing account

For typical home use (a few accounts, periodic polling), you remain well within free standard Gmail API limits.
