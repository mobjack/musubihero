# Outlook / Microsoft Graph setup (free)

Configure a personal Outlook, Hotmail, Live, or Microsoft 365 **personal** mailbox so Musubi Hero can read and move mail via **Microsoft Graph**. This path uses a free Entra (Azure AD) **app registration** and public-client device-code login — no paid Azure subscription and no client secret.

Related: [Gmail API setup](gmail-api-setup.md) · [main README](../README.md)

---

## What you get (and what it costs)

| Item | Cost for personal Musubi use |
|------|------------------------------|
| Personal Microsoft account (Outlook.com / Hotmail / Live / MSA) | Free |
| Entra ID / Azure **app registration** | Free |
| Microsoft Graph mail APIs for *your* mailbox (delegated) | Free |
| Public client + device code OAuth | Free (no secret, no paid SKU) |

Musubi signs in **as you** with delegated Graph permissions. It does **not** need:

- A paid Azure subscription or credit card
- An Azure Virtual Machine, Functions, or Logic Apps plan
- A client secret or certificate (those are for confidential / server apps)
- Microsoft 365 business / enterprise licenses (personal Outlook.com is enough)

> **Work/school accounts:** This guide targets **personal** Microsoft accounts (`tenant: consumers`). Company Exchange / Entra tenants often require admin consent and may block personal app registrations. Prefer a personal `@outlook.com` / `@hotmail.com` inbox for the free path, or ask your admin — that is outside free personal setup.

---

## What Musubi needs from Outlook

| Need | Detail |
|------|--------|
| API | Microsoft Graph `/me/mailFolders` and `/me/messages` |
| Auth | Public client app + device code + refresh token cache |
| Permissions (delegated) | `Mail.ReadWrite`, `User.Read`, `offline_access` |
| Config | Azure **Application (client) ID** in `config/creds.json` |

Scopes used by the app:

```text
Mail.ReadWrite
User.Read
offline_access
```

`Mail.ReadWrite` is required so Musubi can move messages and create the `musubi-*` folders. No `Mail.Send` is required.

---

## Before you start

1. A **personal** Microsoft account with mail (Outlook.com, Hotmail, Live, or MSA-linked mail).
2. A browser to complete the device-code prompt.
3. This repo ready with write access to `config/` and `tokens/`.

You do **not** need the Azure CLI, an Azure resource group, or a paid subscription.

This guide uses the **Azure Portal** click path first (easiest search box). The same screens exist in the [Microsoft Entra admin center](https://entra.microsoft.com/) — notes at the end of each step.

---

## Step 1 — Sign in and open App registrations

1. Open this URL in your browser:  
   [https://portal.azure.com/](https://portal.azure.com/)
2. Sign in with a Microsoft account you control (the same personal account you will use for mail is fine).
3. If Azure shows a welcome tour, subscription upsell, or **Start free** / **Activate trial**, close or skip it. You only need **App registrations**, not a paid subscription.
4. At the top of the page, find the search box that says **Search resources, services, and docs (G+/)**.
5. Type: `App registrations`
6. In the results under **Services**, click **App registrations**.

You should land on a page titled **App registrations** with tabs like **Owned applications** and **All applications**, and a button **+ New registration** near the top.

**If search is missing:** click the portal menu (☰ hamburger, top-left) → **All services** → search `App registrations` → open it.

**Entra admin center alternative:** open [https://entra.microsoft.com/](https://entra.microsoft.com/) → in the left sidebar expand **Identity** → expand **Applications** → click **App registrations**.

---

## Step 2 — Create the app registration

1. On the **App registrations** page, click **+ New registration** (top-left of the main content area).
2. You should see a form titled **Register an application**. Fill it in as follows:

   | Field on the form | What to enter / select |
   |-------------------|------------------------|
   | **Name** | `Musubi Hero` (any name you will recognize later) |
   | **Supported account types** | Select the radio button: **Accounts in any organizational directory (Any Microsoft Entra ID tenant - Multitenant) and personal Microsoft accounts (e.g. Skype, Xbox)** *or* (preferred if shown) **Personal Microsoft accounts only** |
   | **Redirect URI (optional)** | Leave this **blank**. Do not pick Web / SPA / Public client here yet. Device code does not need a redirect URI. |

   For personal Outlook.com / Hotmail / Live, prefer **Personal Microsoft accounts only** when that option is listed. If your portal only shows the “any org directory + personal” option, that still works for personal mail.

3. Click the blue **Register** button at the bottom of the form.

4. Azure opens the app’s **Overview** page. Confirm you see headings like **Display name**, **Application (client) ID**, and **Directory (tenant) ID**.

5. On this Overview page, find **Application (client) ID**. Click the **Copy to clipboard** icon next to the GUID (looks like `xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx`).

6. Paste that GUID somewhere temporary (Notes, a scratch file). You will put it in `creds.json` as `client_id` later.

7. On the same **Overview** page, find **Supported account types** (sometimes under **Essentials**). It must say something that includes **personal Microsoft accounts** (or “Accounts in any organizational directory … and personal Microsoft accounts”).

   | If Overview says… | Result for `@live.com` / `@outlook.com` |
   |-------------------|----------------------------------------|
   | **Personal Microsoft accounts only** | Good |
   | **… and personal Microsoft accounts** (multitenant + personal) | Good |
   | **My organization only** / **Single tenant** / one directory only | **Wrong** — auth with `"tenant": "consumers"` fails with `unauthorized_client` / `AADSTS700016`. Create a **new** registration with personal accounts enabled (editing later is often blocked). |

**Do not** open **Certificates & secrets** and create a secret. Musubi does not use one. Skip that menu entirely.

---

## Step 3 — Turn on public client / device code (Authentication)

You must still be on **this app’s** pages (the Overview you just opened). If you navigated away:

1. Go back to **App registrations** (portal search → **App registrations**).
2. Under **Owned applications**, click the display name of your app (e.g. **Musubi Hero**).
3. You should be back on that app’s **Overview**.

Now open Authentication:

1. Look at the **left-hand menu** inside the app (not the far-left Azure portal menu). Under the heading **Manage**, click **Authentication**.

   Path reminder:  
   `App registrations` → click **Musubi Hero** → left menu **Manage** → **Authentication**

2. The main pane shows **Authentication** settings (Platform configurations, Redirect URIs, etc.). Scroll down until you see a section titled **Advanced settings**.

3. In **Advanced settings**, find the setting labeled:

   - **Allow public client flows**  
     or sometimes: **Enable the following mobile and desktop flows**

4. Set the toggle / radio to **Yes**.

5. Click **Save** at the top of the Authentication page (toolbar just above the settings).

6. Wait for the notification (top-right) that the update succeeded.

Musubi uses MSAL **device code** login (`musubi auth outlook ...`). If this stays **No**, auth will fail.

You do **not** need to click **+ Add a platform** or add redirect URIs for Musubi’s device-code flow.

---

## Step 4 — Add Microsoft Graph mail permissions

Stay on the same app. In the left menu under **Manage**:

1. Click **API permissions**.

   Path:  
   `App registrations` → **Musubi Hero** → **Manage** → **API permissions**

2. You should see a table **Configured permissions**. `User.Read` (Microsoft Graph, Delegated) is often already listed — that is fine.

3. Click **+ Add a permission** (above the table).

4. A right-hand blade opens: **Request API permissions**. On the first screen, click the large tile **Microsoft Graph** (not “APIs my organization uses” unless you already know what you need).

5. On the next screen you are asked for permission type. Click **Delegated permissions**  
   (do **not** click **Application permissions**).

6. You get a searchable list of permissions. Use the search box at the top of the list:

   | Search for | Checkbox to tick | Why |
   |------------|------------------|-----|
   | `Mail.ReadWrite` | **Mail.ReadWrite** — Read and write access to user mail | Move mail + create folders |
   | `offline_access` | **offline_access** — Maintain access to data you have given it access to | Refresh tokens so Musubi keeps working |
   | `User.Read` | **User.Read** (add only if it is missing) | Basic sign-in profile |

   Expand **Mail** or **Openid permissions** groups if the search does not jump straight to the row. Tick the checkbox on the left of each permission name.

7. At the bottom of the blade, click **Add permissions**.

8. Back on the **API permissions** page, confirm the table includes at least:

   | API / Permissions name | Type |
   |------------------------|------|
   | `Mail.ReadWrite` | Delegated |
   | `User.Read` | Delegated |
   | `offline_access` | Delegated |

For **personal** Microsoft accounts you do **not** need the button **Grant admin consent for …**. Leave it alone. You will approve access yourself during the device-code browser step later.

**Wrong path to avoid:** anything under **Application permissions** (names like `Mail.ReadWrite.All`). Those are for daemon apps and often need an admin — not Musubi.

---

## Step 5 — Wire the account into `creds.json`

`creds.json` is a **JSON array of users**. Each user has an `accounts` array. Do **not** replace the whole file with a single account object — that breaks auth (`AttributeError` / “must be a JSON array”).

On your machine, in the Musubi Hero **repo root** (not inside `config/` only):

```bash
cp config/creds-example.json config/creds.json
```

Open `config/creds.json`. Keep the outer structure. Edit values so an Outlook-only setup looks like this (replace the sample emails / IDs with yours):

```json
[
  {
    "useremail": "you@outlook.com",
    "user_id": "m23462113",
    "musubi-junk": "musubi-junk",
    "musubi-ok": "musubi-ok",
    "accounts": [
      {
        "email": "you@outlook.com",
        "provider": "outlook",
        "client_id": "paste-the-application-client-id-guid-here",
        "tenant": "consumers",
        "token_path": "you__outlook.com.json",
        "inbox": "Inbox",
        "spambox": "Junk",
        "enabled": true
      }
    ]
  }
]
```

| Field | Where the value came from |
|-------|---------------------------|
| `useremail` / `user_id` | Labels for this Musubi “user” profile (`user_id` is also used in training state) |
| `accounts[].email` | Your personal Outlook / Hotmail / Live address — must match the address you pass to `musubi auth` |
| `accounts[].client_id` | **Application (client) ID** copied from the app **Overview** in Step 2 |
| `accounts[].tenant` | Leave as `"consumers"` for personal Microsoft accounts |
| `accounts[].inbox` / `spambox` | Usually `Inbox` and `Junk` on Outlook.com |
| `accounts[].token_path` | Any filename; Musubi will create it under `tokens/` |

You can delete the sample Gmail account block from the example if you only use Outlook. Save the file. Do not commit it to git.

**Shape check:** the file must start with `[` and contain `"accounts": [ ... ]`. If it starts with `{` and has `"provider": "outlook"` at the top level, it is wrong — wrap it as shown above.

---

## Step 6 — Authorize once (device code in the browser)

This step links your Outlook inbox to Musubi. You run one command, Microsoft shows a short code, you approve access in a browser, and Musubi saves a token file. You only need to do this once per account (until you revoke access or delete the token).

### 6a — Check these first

Before you run anything:

1. Steps 1–4 are done (app registration, public client flows **Yes**, Graph permissions added).
2. `config/creds.json` exists in the **full** shape from Step 5 (array → user → `accounts` → Outlook object), with:
   - your real email under `accounts[].email` (not `you@outlook.com`)
   - the real **Application (client) ID** GUID in `accounts[].client_id`
   - `"tenant": "consumers"`
   - `"provider": "outlook"`
   - `"enabled": true`
3. You are in the Musubi Hero **repo root** (the folder that contains `config/`, `tokens/`, `docker-compose.yml`).  
   Running Docker from inside `config/` is fine **if** compose still finds `docker-compose.yml` above you — prefer the repo root to avoid confusion.

If `client_id` is still `YOUR-AZURE-APP-CLIENT-ID`, stop and finish Step 5.

### 6b — Pick how you will run the command

Use **one** of these. Replace `you@outlook.com` with the **exact** `email` value from `creds.json`.

**Option A — Docker (recommended if you follow the README quick start)**

Open a terminal in the repo root and run:

```bash
docker compose run --rm musubi auth outlook you@outlook.com
```

Example with a real address:

```bash
docker compose run --rm musubi auth outlook jane.doe@outlook.com
```

You do **not** need `-p 8085:8085` for Outlook. Leave this command running; it waits until you finish the browser steps below.

**Option B — Local install** (venv with **Python 3.11+**, package installed with `pip install -e .`)

```bash
# One-time, if needed — do not use macOS /usr/bin/python3 (often 3.9):
#   brew install python@3.13
#   python3.13 -m venv .venv && source .venv/bin/activate && pip install -e .

musubi auth outlook you@outlook.com
```

Same rule: use your real email from `creds.json`.

If the shell says `musubi: command not found`, either use Option A (Docker) or activate your venv first (`source .venv/bin/activate`), then retry. If install failed with `not in '>=3.11'`, recreate the venv with Python 3.11+ (see README “Local (non-Docker)”).

### 6c — Read the code from the terminal

After a few seconds the terminal should print a message similar to:

```text
To sign in, use a web browser to open the page https://www.microsoft.com/link and enter the code ABCD1234 to authenticate.
```

(Wording varies. You might see `https://microsoft.com/devicelogin` or `https://login.microsoft.com/device` instead of `microsoft.com/link`.)

Write down or copy:

| Piece | Example | Where it comes from |
|-------|---------|---------------------|
| URL | `https://www.microsoft.com/link` | Printed in the terminal |
| Code | `ABCD1234` | Printed in the terminal (short, case-sensitive) |

**Do not** close the terminal or press Ctrl+C yet. Musubi is waiting for Microsoft to confirm you signed in.

If the command exits immediately with an error (missing `client_id`, account not found, device flow failed), fix that message first — you will not get a code until the flow starts successfully.

### 6d — Complete sign-in in the browser

1. On any phone or computer, open the **exact URL** from the terminal (copy-paste; do not guess).
2. If Microsoft asks **Enter code**, paste the code from the terminal (e.g. `ABCD1234`) → click **Next** / **Continue**.
3. On the sign-in page, enter the **same** personal Microsoft account as in `creds.json`  
   (e.g. `jane.doe@outlook.com`).  
   Use a private/incognito window if your browser is signed into a different Microsoft account.
4. Complete any password / Microsoft Authenticator / email code prompts for that account.
5. When Microsoft shows **Permissions requested** (or similar) for your app name (e.g. **Musubi Hero**), review the list. You should see mail-related access. Click **Accept** / **Yes**.
6. The browser should show a success page such as **You have signed in** / **You can close this window**. You can close the tab.

### 6e — Confirm the terminal finished

Go back to the terminal that is still running the auth command. Within a few seconds it should print something like:

```text
Wrote Outlook token → /path/to/musubihero/tokens/you__outlook.com.json
```

(The filename matches `token_path` in `creds.json`.)

Then the command exits with no error (Docker option returns you to your shell).

Check that the file exists:

```bash
ls -la tokens/
```

You should see your `token_path` file. That file is your login; do not commit it to git.

### If something goes wrong in this step

| What you see | What to do |
|--------------|------------|
| `AttributeError: 'str' object has no attribute 'get'` or “must be a JSON array” | `creds.json` is the wrong shape. Re-copy `creds-example.json` and edit **inside** `accounts` (see Step 5). Do not use a lone `{ "email": ..., "provider": "outlook", ... }` file. |
| `Account … not found in …/creds.json` | Email on the command line must match an `accounts[].email` in `config/creds.json` (case-insensitive, but spelling must match). |
| `Outlook account requires client_id` | Put the Application (client) ID GUID into that account’s `client_id` field; save; re-run. |
| `Failed to create device flow` / public client error | Azure → your app → **Authentication** → **Allow public client flows** = **Yes** → **Save**, then re-run. |
| `unauthorized_client` / `AADSTS700016` (application not found in the directory) | See **Fix AADSTS700016** below. |
| Browser says code invalid / expired | Re-run the auth command to get a **new** code; use that new code promptly. |
| Signed in but terminal still waits, then fails | You may have approved a different Microsoft account. Sign out in the browser, re-run auth, use the email from `creds.json`. |
| `musubi: command not found` | Use the Docker command in Option A, or install/activate the local package. |

No port publishing is required for Outlook (unlike Gmail’s localhost redirect).

---

## Step 7 — Sanity checks

1. In the repo, open `tokens/` and confirm your `token_path` file exists and is not empty.
2. Start Musubi (`docker compose up -d` or `musubi monitor`).
3. In Outlook on the web ([https://outlook.live.com/](https://outlook.live.com/)) or your mail client, confirm these folders appear (Musubi creates them if missing):
   - `musubi-junk`
   - `musubi-ok`
   - `musubi-scored`

First run may pull recent mail for training via Graph; that remains within free personal Graph usage for normal volumes.

---

## Security checklist

- [ ] Only a **client ID** is stored in config — **no** client secret was created under **Certificates & secrets**
- [ ] `config/creds.json` and `tokens/*.json` are **not** committed to git
- [ ] On **API permissions**, you only added **Delegated** Graph permissions
- [ ] On **Authentication**, **Allow public client flows** is **Yes**

### Revoke later

1. Open [https://account.microsoft.com/privacy](https://account.microsoft.com/privacy) (or search Microsoft account → **Privacy** → apps that can access your data).
2. Remove the Musubi / your app name entry.
3. Delete the matching file under `tokens/` in the repo.
4. Re-run `musubi auth outlook ...` if you want to connect again.

To remove the registration entirely: Azure Portal → **App registrations** → click the app → top toolbar **Delete** → confirm.

---

## Troubleshooting

| Symptom | Exact place to fix it |
|---------|------------------------|
| Device flow / public client error | Azure → **App registrations** → your app → left **Authentication** → scroll to **Advanced settings** → **Allow public client flows** = **Yes** → **Save** |
| Consent / permission denied | Same app → **API permissions** → confirm Delegated `Mail.ReadWrite`, `User.Read`, `offline_access` → re-run `musubi auth outlook ...` and click **Accept** in the browser |
| Wrong account / org tenant | Use a personal `@outlook.com` / `@hotmail.com` / `@live.com` address; keep `"tenant": "consumers"` in `creds.json` |
| `client_id` missing / invalid | App **Overview** → copy **Application (client) ID** again into `creds.json` (full GUID, no spaces) |
| `unauthorized_client` / `AADSTS700016` (application not found in the directory) | See **Fix AADSTS700016** below. |
| Token expired | Delete `tokens/<token_path>` → run `musubi auth outlook ...` again |
| Folder not found | Use `Inbox` / `Junk` (or your locale’s folder display names). Musubi also resolves well-known `inbox` / `junkemail` |
| Azure asks for a subscription | Stay on **App registrations** only. Do not create Virtual Machines, Storage, or other billable resources |

### Fix AADSTS700016 / `unauthorized_client`

Musubi signs in through the **personal Microsoft accounts** endpoint (`tenant: consumers`). Azure only accepts that if your app registration was created for personal accounts. A single-tenant **work/school** app produces exactly this error for `@live.com` / `@outlook.com`.

1. Open [https://portal.azure.com/](https://portal.azure.com/) → top search → **App registrations**.
2. Click your app (e.g. **Musubi Hero**) so you are on its **Overview** page.
3. Check two fields under **Essentials**:
   - **Application (client) ID** — must match `accounts[].client_id` in `config/creds.json` character-for-character.
   - **Supported account types** — must include **personal Microsoft accounts**.
4. If **Supported account types** is only **My organization only** / single tenant:
   1. Click **+ New registration** (do not keep using the old app for personal mail).
   2. **Name:** e.g. `Musubi Hero Personal`
   3. **Supported account types:** choose **Personal Microsoft accounts only**  
      (or **Accounts in any organizational directory and personal Microsoft accounts**).
   4. Leave **Redirect URI** blank → **Register**.
   5. Copy the new **Application (client) ID**.
   6. Left menu **Manage** → **Authentication** → **Advanced settings** → **Allow public client flows** = **Yes** → **Save**.
   7. Left menu **Manage** → **API permissions** → **+ Add a permission** → **Microsoft Graph** → **Delegated permissions** → add `Mail.ReadWrite` and `User.Read` (and `offline_access` if listed) → **Add permissions**.
   8. Paste the new client ID into `config/creds.json` → `accounts[].client_id` → save.
5. From the repo root, rebuild is not required for a config-only change. Re-run:

```bash
docker compose run --rm musubi auth outlook ericparker4@live.com
```

(Use your real address.) You should now get a device-login URL and code instead of `unauthorized_client`.

---

## Free-tier do’s and don’ts

**Do**

- Register one free personal-account app under **App registrations**
- Use **Authentication** → **Allow public client flows** = **Yes** (no secret)
- Add only **Delegated** Graph permissions on **API permissions**
- Keep `tenant` as `consumers` for Outlook.com / Hotmail / Live

**Don’t**

- Create entries under **Certificates & secrets**
- Click **Application permissions** on the Graph permission picker
- Attach a paid Azure subscription or deploy billable cloud resources for auth
- Route mail through paid third-party sync APIs
- Assume a corporate M365 tenant is free to automate without admin approval

For a personal junk filter on one or a few Outlook.com inboxes, this setup stays at **$0**.
