"""One-time OAuth login for Gmail (browser/local) and Outlook (device code)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from musubihero.paths import CONFIG_DIR, CREDS_FILE, ensure_runtime_dirs
from musubihero.providers import resolve_token_path


def _load_account(email: str) -> dict:
    with open(CREDS_FILE, "r") as fh:
        users = json.load(fh)
    if not isinstance(users, list):
        raise SystemExit(
            f"{CREDS_FILE} must be a JSON array of users (copy config/creds-example.json). "
            "Do not replace the whole file with a single account object."
        )
    for user in users:
        if not isinstance(user, dict):
            raise SystemExit(
                f"{CREDS_FILE} has an invalid entry. Expected objects with an "
                '"accounts" array — see config/creds-example.json.'
            )
        for account in user.get("accounts", []):
            if not isinstance(account, dict):
                continue
            if account.get("email", "").lower() == email.lower():
                return account
    raise SystemExit(f"Account {email} not found in {CREDS_FILE}")


def auth_gmail(account: dict, open_browser: bool, port: int = 8085) -> Path:
    from google_auth_oauthlib.flow import InstalledAppFlow

    from musubihero.providers.gmail import SCOPES

    secrets = account.get("client_secrets") or str(CONFIG_DIR / "gmail_client_secrets.json")
    secrets_path = Path(secrets)
    if not secrets_path.is_absolute():
        secrets_path = CONFIG_DIR / secrets_path.name
    if not secrets_path.exists():
        raise SystemExit(
            f"Missing Gmail OAuth client secrets at {secrets_path}. "
            "Download a Desktop client JSON from Google Cloud Console."
        )

    token_path = Path(resolve_token_path(account))
    token_path.parent.mkdir(parents=True, exist_ok=True)

    flow = InstalledAppFlow.from_client_secrets_file(str(secrets_path), SCOPES)
    print(f"Authorizing Gmail for {account['email']} ...")
    print(
        f"Listening on localhost:{port}. "
        "From Docker, publish that port (e.g. -p 8085:8085) or auth on a desktop "
        "and copy the token file into tokens/."
    )
    creds = flow.run_local_server(
        port=port,
        open_browser=open_browser,
        authorization_prompt_message="Open this URL in a browser:\n{url}",
        success_message="Auth complete. You can close this tab and return to the terminal.",
    )
    token_path.write_text(creds.to_json())
    print(f"Wrote Gmail token → {token_path}")
    return token_path


def _outlook_device_flow_error(flow: dict, client_id: str, tenant: str) -> str:
    desc = flow.get("error_description") or flow.get("error") or flow
    text = str(desc)
    hint = ""
    if "AADSTS700016" in text or flow.get("error") == "unauthorized_client":
        hint = (
            "\n\nThis usually means the Azure app registration does not allow "
            "personal Microsoft accounts (Outlook.com / Live / Hotmail), or the "
            f"client_id is wrong.\n"
            f"  client_id: {client_id}\n"
            f"  tenant:    {tenant}\n\n"
            "Fix in Azure Portal → App registrations → your app → Overview:\n"
            "  1. Confirm Application (client) ID matches config/creds.json exactly.\n"
            "  2. Supported account types must include personal Microsoft accounts\n"
            "     (not 'Single tenant' / this organizational directory only).\n"
            "  3. If it is single-tenant only: create a NEW registration with\n"
            "     'Personal Microsoft accounts only' (or multitenant + personal),\n"
            "     enable Authentication → Allow public client flows = Yes,\n"
            "     add Graph delegated Mail.ReadWrite + User.Read, then paste the\n"
            "     new Application (client) ID into creds.json and re-run auth.\n"
            "See docs/outlook-api-setup.md (Step 2 and AADSTS700016 troubleshooting)."
        )
    return f"Failed to create device flow: {desc}{hint}"


def auth_outlook(account: dict) -> Path:
    import msal

    from musubihero.providers.outlook import SCOPES

    client_id = account.get("client_id")
    if not client_id:
        raise SystemExit("Outlook account requires client_id (Azure app registration).")

    tenant = account.get("tenant", "consumers")
    authority = f"https://login.microsoftonline.com/{tenant}"
    token_path = Path(resolve_token_path(account))
    token_path.parent.mkdir(parents=True, exist_ok=True)

    cache = msal.SerializableTokenCache()
    if token_path.exists():
        cache.deserialize(token_path.read_text())

    app = msal.PublicClientApplication(client_id, authority=authority, token_cache=cache)
    flow = app.initiate_device_flow(scopes=SCOPES)
    if "user_code" not in flow:
        raise SystemExit(_outlook_device_flow_error(flow, client_id, tenant))

    print(flow["message"])
    result = app.acquire_token_by_device_flow(flow)
    if "access_token" not in result:
        raise SystemExit(f"Outlook auth failed: {result.get('error_description') or result}")

    token_path.write_text(cache.serialize())
    print(f"Wrote Outlook token → {token_path}")
    return token_path


def main(argv=None):
    ensure_runtime_dirs()
    parser = argparse.ArgumentParser(description="Musubi Hero OAuth login")
    parser.add_argument("provider", choices=["gmail", "outlook"], help="Account provider")
    parser.add_argument("email", help="Account email address from config/creds.json")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Gmail only: print URL instead of opening a browser",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8085,
        help="Gmail only: localhost redirect port (publish this port from Docker)",
    )
    args = parser.parse_args(argv)

    if not CREDS_FILE.exists():
        raise SystemExit(f"Missing {CREDS_FILE}. Copy config/creds-example.json first.")

    account = _load_account(args.email)
    configured = (account.get("provider") or "").lower()
    if configured and configured not in (args.provider, "graph", "microsoft"):
        print(
            f"Warning: creds provider is '{configured}' but you asked for '{args.provider}'",
            file=sys.stderr,
        )

    if args.provider == "gmail":
        auth_gmail(account, open_browser=not args.no_browser, port=args.port)
    else:
        auth_outlook(account)


if __name__ == "__main__":
    main()
