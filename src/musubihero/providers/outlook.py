"""Microsoft Graph mail provider for personal Outlook / Live accounts."""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import msal
import requests

from musubihero.providers.base import MailProvider, RawMessage

GRAPH = "https://graph.microsoft.com/v1.0"
# offline_access is requested via Azure app permissions; MSAL adds it automatically
# and rejects it if listed here (reserved scope).
SCOPES = ["Mail.ReadWrite", "User.Read"]


class OutlookGraphProvider(MailProvider):
    def __init__(
        self,
        email_address: str,
        token_path: str,
        client_id: str,
        tenant: str = "consumers",
        authority: Optional[str] = None,
    ):
        self.email_address = email_address
        self.token_path = Path(token_path)
        self.client_id = client_id
        self.tenant = tenant
        self.authority = authority or f"https://login.microsoftonline.com/{tenant}"
        self._access_token: Optional[str] = None
        self._folder_ids: Dict[str, str] = {}
        self._app = msal.PublicClientApplication(self.client_id, authority=self.authority)

    def connect(self) -> None:
        self.refresh()
        self._load_folders()

    def refresh(self) -> None:
        cache = msal.SerializableTokenCache()
        if self.token_path.exists():
            cache.deserialize(self.token_path.read_text())
        self._app = msal.PublicClientApplication(
            self.client_id, authority=self.authority, token_cache=cache
        )
        accounts = self._app.get_accounts()
        result = None
        if accounts:
            result = self._app.acquire_token_silent(SCOPES, account=accounts[0])
        if not result or "access_token" not in result:
            raise FileNotFoundError(
                f"Outlook token missing/expired at {self.token_path}. "
                "Run: python auth_login.py outlook ..."
            )
        self._access_token = result["access_token"]
        if cache.has_state_changed:
            self.token_path.parent.mkdir(parents=True, exist_ok=True)
            self.token_path.write_text(cache.serialize())

    def ensure_folders(self, names: Sequence[str]) -> None:
        self._load_folders()
        for name in names:
            key = name.lower()
            if key in self._folder_ids:
                continue
            # Don't try to create well-known folders
            if key in ("inbox", "junkemail", "junk", "deleteditems"):
                continue
            if name.startswith("musubi"):
                resp = self._request("POST", f"{GRAPH}/me/mailFolders", json={"displayName": name})
                if resp.status_code in (200, 201):
                    data = resp.json()
                    self._folder_ids[data["displayName"].lower()] = data["id"]
                elif resp.status_code != 409:
                    resp.raise_for_status()
        self._load_folders()

    def fetch_all(self, folder: str) -> List[RawMessage]:
        folder_id = self._resolve_folder_id(folder)
        url = (
            f"{GRAPH}/me/mailFolders/{folder_id}/messages"
            f"?$top=50&$select=id,subject,body,bodyPreview,from,toRecipients,"
            f"replyTo,receivedDateTime"
        )
        return self._paginate_messages(url, folder)

    def fetch_since(self, folder: str, since: date) -> List[RawMessage]:
        folder_id = self._resolve_folder_id(folder)
        since_iso = datetime(since.year, since.month, since.day, tzinfo=timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        select = (
            "id,subject,body,bodyPreview,from,toRecipients,replyTo,receivedDateTime"
        )
        url = f"{GRAPH}/me/mailFolders/{folder_id}/messages"
        params = {
            "$top": "50",
            "$filter": f"receivedDateTime ge {since_iso}",
            "$select": select,
        }
        # Build first URL with params via requests prep
        req = requests.Request("GET", url, params=params).prepare()
        return self._paginate_messages(req.url, folder)

    def move(self, message_ids: Sequence[str], dest_folder: str) -> None:
        if not message_ids:
            return
        dest_id = self._resolve_folder_id(dest_folder)
        for mid in message_ids:
            resp = self._request(
                "POST",
                f"{GRAPH}/me/messages/{mid}/move",
                json={"destinationId": dest_id},
            )
            resp.raise_for_status()

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._access_token}"}

    def _request(self, method: str, url: str, **kwargs):
        resp = requests.request(method, url, headers=self._headers(), timeout=60, **kwargs)
        if resp.status_code == 401:
            self.refresh()
            resp = requests.request(method, url, headers=self._headers(), timeout=60, **kwargs)
        return resp

    def _load_folders(self) -> None:
        self._folder_ids = {}
        url = f"{GRAPH}/me/mailFolders?$top=100"
        while url:
            resp = self._request("GET", url)
            resp.raise_for_status()
            data = resp.json()
            for folder in data.get("value", []):
                self._folder_ids[folder["displayName"].lower()] = folder["id"]
                # well-known aliases
                if folder.get("displayName") == "Inbox":
                    self._folder_ids["inbox"] = folder["id"]
            url = data.get("@odata.nextLink")

        # well-known folder shortcuts
        for well_known in ("inbox", "junkemail"):
            resp = self._request("GET", f"{GRAPH}/me/mailFolders/{well_known}")
            if resp.status_code == 200:
                data = resp.json()
                self._folder_ids[well_known] = data["id"]
                self._folder_ids[data["displayName"].lower()] = data["id"]
        if "junkemail" in self._folder_ids:
            self._folder_ids["junk"] = self._folder_ids["junkemail"]

    def _resolve_folder_id(self, folder: str) -> str:
        key = folder.lower()
        if key in self._folder_ids:
            return self._folder_ids[key]
        self._load_folders()
        if key in self._folder_ids:
            return self._folder_ids[key]
        raise ValueError(f"Outlook folder not found: {folder}")

    def _paginate_messages(self, url: str, folder: str) -> List[RawMessage]:
        out: List[RawMessage] = []
        while url:
            resp = self._request("GET", url)
            resp.raise_for_status()
            data = resp.json()
            for item in data.get("value", []):
                out.append(self._raw_from_graph(item, folder))
            url = data.get("@odata.nextLink")
        return out

    def _raw_from_graph(self, item: dict, folder: str) -> RawMessage:
        from_addr = ""
        if item.get("from") and item["from"].get("emailAddress"):
            from_addr = item["from"]["emailAddress"].get("address", "") or ""

        to_addrs = [
            r.get("emailAddress", {}).get("address", "")
            for r in item.get("toRecipients", [])
            if r.get("emailAddress")
        ]
        reply_addrs = [
            r.get("emailAddress", {}).get("address", "")
            for r in item.get("replyTo", [])
            if r.get("emailAddress")
        ]

        body = item.get("body") or {}
        text = body.get("content") or item.get("bodyPreview") or ""
        if body.get("contentType", "").lower() == "html":
            # leave HTML; email_corrector cleans tags
            pass

        received = item.get("receivedDateTime") or datetime.now(timezone.utc).isoformat()
        try:
            dt = datetime.fromisoformat(received.replace("Z", "+00:00"))
        except ValueError:
            dt = datetime.now(timezone.utc)

        return RawMessage(
            sid=item["id"],
            from_=from_addr,
            to=[a for a in to_addrs if a],
            reply_to=[a for a in reply_addrs if a],
            date=dt,
            subject=item.get("subject") or "",
            text=text,
            folder=folder,
        )
