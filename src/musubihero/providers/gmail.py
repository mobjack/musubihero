"""Gmail API mail provider (OAuth2)."""

from __future__ import annotations

import base64
import email
import email.utils
from datetime import date, datetime, timezone
from email.header import decode_header
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from musubihero.providers.base import MailProvider, RawMessage

SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]

SYSTEM_LABELS = {
    "INBOX": "INBOX",
    "inbox": "INBOX",
    "[Gmail]/Spam": "SPAM",
    "SPAM": "SPAM",
}


class GmailProvider(MailProvider):
    def __init__(self, email_address: str, token_path: str, client_secrets: Optional[str] = None):
        self.email_address = email_address
        self.token_path = Path(token_path)
        self.client_secrets = Path(client_secrets) if client_secrets else None
        self.creds: Optional[Credentials] = None
        self.service = None
        self._label_ids: Dict[str, str] = {}

    def connect(self) -> None:
        self.refresh()
        self.service = build("gmail", "v1", credentials=self.creds, cache_discovery=False)
        self._load_labels()

    def refresh(self) -> None:
        if not self.token_path.exists():
            raise FileNotFoundError(
                f"Gmail token missing at {self.token_path}. Run: python auth_login.py gmail ..."
            )
        self.creds = Credentials.from_authorized_user_file(str(self.token_path), SCOPES)
        if self.creds and self.creds.expired and self.creds.refresh_token:
            self.creds.refresh(Request())
            self.token_path.write_text(self.creds.to_json())
        if not self.creds or not self.creds.valid:
            raise RuntimeError(f"Invalid Gmail credentials for {self.email_address}")
        if self.service is not None:
            self.service = build("gmail", "v1", credentials=self.creds, cache_discovery=False)

    def ensure_folders(self, names: Sequence[str]) -> None:
        self._load_labels()
        for name in names:
            if name in SYSTEM_LABELS:
                continue
            if name not in self._label_ids:
                body = {
                    "name": name,
                    "labelListVisibility": "labelShow",
                    "messageListVisibility": "show",
                }
                created = self.service.users().labels().create(userId="me", body=body).execute()
                self._label_ids[name] = created["id"]

    def fetch_all(self, folder: str) -> List[RawMessage]:
        return self._fetch(folder, query=None)

    def fetch_since(self, folder: str, since: date) -> List[RawMessage]:
        # Gmail `after:` is epoch seconds (exclusive of that second's day boundary quirks);
        # using YYYY/MM/DD is the common search form.
        query = f"after:{since.year}/{since.month:02d}/{since.day:02d}"
        return self._fetch(folder, query=query)

    def move(self, message_ids: Sequence[str], dest_folder: str) -> None:
        if not message_ids:
            return

        if dest_folder in ("INBOX", "inbox"):
            add_labels = ["INBOX"]
        else:
            add_labels = [self._resolve_label_id(dest_folder)]

        remove = set()
        for label_name in ("INBOX", "SPAM", "musubi-junk", "musubi-ok", "musubi-scored"):
            if label_name in ("INBOX", "SPAM"):
                lid = label_name
            else:
                lid = self._label_ids.get(label_name)
            if lid and lid not in add_labels:
                remove.add(lid)

        for mid in message_ids:
            body = {"addLabelIds": add_labels, "removeLabelIds": list(remove)}
            self.service.users().messages().modify(userId="me", id=mid, body=body).execute()

    def _load_labels(self) -> None:
        resp = self.service.users().labels().list(userId="me").execute()
        self._label_ids = {lbl["name"]: lbl["id"] for lbl in resp.get("labels", [])}

    def _resolve_label_id(self, folder: str) -> str:
        if folder in SYSTEM_LABELS:
            name = SYSTEM_LABELS[folder]
            if name in ("INBOX", "SPAM"):
                return name
        if folder in self._label_ids:
            return self._label_ids[folder]
        # refresh cache once
        self._load_labels()
        if folder in self._label_ids:
            return self._label_ids[folder]
        raise ValueError(f"Gmail label not found: {folder}")

    def _fetch(self, folder: str, query: Optional[str]) -> List[RawMessage]:
        label_id = self._resolve_label_id(folder)
        messages: List[RawMessage] = []
        page_token = None
        list_kwargs = {"userId": "me", "labelIds": [label_id], "maxResults": 100}
        if query:
            list_kwargs["q"] = query

        while True:
            if page_token:
                list_kwargs["pageToken"] = page_token
            resp = self.service.users().messages().list(**list_kwargs).execute()
            for stub in resp.get("messages", []):
                full = (
                    self.service.users()
                    .messages()
                    .get(userId="me", id=stub["id"], format="raw")
                    .execute()
                )
                messages.append(self._raw_from_gmail(full, folder))
            page_token = resp.get("nextPageToken")
            if not page_token:
                break
        return messages

    def _raw_from_gmail(self, payload: dict, folder: str) -> RawMessage:
        raw_b64 = payload.get("raw", "")
        raw_bytes = base64.urlsafe_b64decode(raw_b64.encode("utf-8"))
        msg = email.message_from_bytes(raw_bytes)

        subject = _decode_mime_header(msg.get("Subject", "") or "")
        from_ = email.utils.parseaddr(msg.get("From", "") or "")[1]
        to_addrs = [a for _, a in email.utils.getaddresses(msg.get_all("To", []) or [])]
        reply_addrs = [a for _, a in email.utils.getaddresses(msg.get_all("Reply-To", []) or [])]

        date_hdr = msg.get("Date")
        if date_hdr:
            try:
                dt = email.utils.parsedate_to_datetime(date_hdr)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
            except (TypeError, ValueError, IndexError):
                dt = datetime.now(timezone.utc)
        else:
            internal = int(payload.get("internalDate", "0")) / 1000.0
            dt = datetime.fromtimestamp(internal, tz=timezone.utc)

        text = _extract_text(msg)
        return RawMessage(
            sid=payload["id"],
            from_=from_,
            to=to_addrs,
            reply_to=reply_addrs,
            date=dt,
            subject=subject,
            text=text,
            folder=folder,
        )


def _decode_mime_header(value: str) -> str:
    parts = decode_header(value)
    out = []
    for chunk, charset in parts:
        if isinstance(chunk, bytes):
            out.append(chunk.decode(charset or "utf-8", errors="replace"))
        else:
            out.append(chunk)
    return "".join(out)


def _extract_text(msg: email.message.Message) -> str:
    if msg.is_multipart():
        texts = []
        for part in msg.walk():
            ctype = part.get_content_type()
            disp = str(part.get("Content-Disposition") or "")
            if "attachment" in disp:
                continue
            if ctype == "text/plain":
                payload = part.get_payload(decode=True) or b""
                charset = part.get_content_charset() or "utf-8"
                texts.append(payload.decode(charset, errors="replace"))
            elif ctype == "text/html" and not texts:
                payload = part.get_payload(decode=True) or b""
                charset = part.get_content_charset() or "utf-8"
                texts.append(payload.decode(charset, errors="replace"))
        return "\n".join(texts)
    payload = msg.get_payload(decode=True) or b""
    charset = msg.get_content_charset() or "utf-8"
    return payload.decode(charset, errors="replace")
