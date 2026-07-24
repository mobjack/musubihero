"""Mail provider interface shared by Gmail and Outlook Graph clients."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import List, Optional, Sequence


@dataclass
class RawMessage:
    """Provider-agnostic message before Musubi normalization."""

    sid: str
    from_: str
    to: List[str]
    reply_to: List[str]
    date: datetime
    subject: str
    text: str
    folder: str = ""


class MailProvider(ABC):
    """Read / move mail and ensure feedback folders or labels exist."""

    @abstractmethod
    def connect(self) -> None:
        """Authenticate and warm any caches."""

    @abstractmethod
    def ensure_folders(self, names: Sequence[str]) -> None:
        """Create missing folders/labels (musubi-* only as needed)."""

    @abstractmethod
    def fetch_all(self, folder: str) -> List[RawMessage]:
        """Fetch all messages in a folder/label."""

    @abstractmethod
    def fetch_since(self, folder: str, since: date) -> List[RawMessage]:
        """Fetch messages on or after ``since`` (local/date semantics)."""

    @abstractmethod
    def move(self, message_ids: Sequence[str], dest_folder: str) -> None:
        """Move messages into ``dest_folder``."""

    @abstractmethod
    def refresh(self) -> None:
        """Refresh credentials / recreate API clients if needed."""


@dataclass
class FolderState:
    """Last-check timestamps keyed by folder name."""

    folders: dict = field(default_factory=dict)

    def touch(self, name: str, when: Optional[int] = None) -> None:
        import time

        self.folders[name] = when if when is not None else int(time.time())
