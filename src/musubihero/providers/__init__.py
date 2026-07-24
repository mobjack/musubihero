"""Factory for mail providers."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

from musubihero.paths import CONFIG_DIR, TOKENS_DIR
from musubihero.providers.base import MailProvider
from musubihero.providers.gmail import GmailProvider
from musubihero.providers.outlook import OutlookGraphProvider


def resolve_token_path(account: Dict[str, Any]) -> str:
    email_address = account["email"]
    token_path = account.get("token_path")
    if not token_path:
        safe = email_address.replace("@", "__")
        return str(TOKENS_DIR / f"{safe}.json")

    path = Path(token_path)
    if path.is_absolute():
        return str(path)
    return str(TOKENS_DIR / path)


def build_provider(account: Dict[str, Any]) -> MailProvider:
    provider = (account.get("provider") or "").lower()
    email_address = account["email"]
    token_path = resolve_token_path(account)

    if provider == "gmail":
        secrets = account.get("client_secrets") or str(CONFIG_DIR / "gmail_client_secrets.json")
        if not Path(secrets).is_absolute():
            secrets = str(CONFIG_DIR / Path(secrets).name)
        return GmailProvider(email_address, token_path, client_secrets=secrets)

    if provider in ("outlook", "graph", "microsoft"):
        client_id = account.get("client_id")
        if not client_id:
            raise ValueError(f"Outlook account {email_address} requires client_id")
        return OutlookGraphProvider(
            email_address,
            token_path,
            client_id=client_id,
            tenant=account.get("tenant", "consumers"),
        )

    raise ValueError(
        f"Unknown provider '{provider}' for {email_address}. Use 'gmail' or 'outlook'."
    )
