"""Monitor mailboxes via Gmail API / Microsoft Graph and score mail."""

from __future__ import annotations

import json
import time
import traceback
import datetime as dt
from copy import deepcopy
from random import randint
from typing import Any, Dict, List, Optional

import pendulum
import shortuuid

from musubihero import corrector as ec
from musubihero.classifier import bayes_training as bayes
from musubihero.classifier import junknotjunk
from musubihero.logging_util import logit
from musubihero.paths import DATA_DIR
from musubihero.providers import build_provider
from musubihero.providers.base import MailProvider, RawMessage


class Ecrawler:
    def __init__(
        self,
        uAccount: Dict[str, Any],
        musubi_junk: str = "musubi-junk",
        musubi_ok: str = "musubi-ok",
    ):
        self.uAccount = uAccount
        self.musubi_junk = musubi_junk
        self.musubi_ok = musubi_ok
        self.musubi_scored = "musubi-scored"
        now = self._getnow()
        self.today = dt.datetime.now().date()
        self.todays_email_ids: List[str] = []
        self.uAccount.update(
            {
                "folders": {
                    musubi_junk: now,
                    musubi_ok: now,
                    self.musubi_scored: now,
                    uAccount["inbox"]: now,
                    uAccount["spambox"]: now,
                }
            }
        )
        # Do not poll spam vendor folders or scored archive for scoring/feedback.
        self.dontcheckfolders = {
            "Junk",
            "[Gmail]/Spam",
            "SPAM",
            "JunkEmail",
            self.musubi_scored,
        }
        # Folders used for initial training labels (exclude auto-scored archive).
        self.training_folders = [
            uAccount["inbox"],
            uAccount["spambox"],
            musubi_junk,
            musubi_ok,
        ]
        self.msg_db: List[dict] = []
        safe_email = str(self.uAccount["email"]).replace("@", "__")
        self.msg_file = str(DATA_DIR / f"{safe_email}.json")
        self.provider: MailProvider = build_provider(self.uAccount)
        self._connect()
        self.jnk: Optional[junknotjunk] = None
        self._try_load_scorer()

    def _connect(self) -> None:
        print(f'Connecting to Account {self.uAccount["email"]}')
        self.provider.connect()
        ensure_names = [
            self.musubi_junk,
            self.musubi_ok,
            self.musubi_scored,
            self.uAccount["inbox"],
            self.uAccount["spambox"],
        ]
        self.provider.ensure_folders(ensure_names)

    def _try_load_scorer(self) -> None:
        try:
            self.jnk = junknotjunk(self.uAccount["musubi_id"])
        except FileNotFoundError:
            self.jnk = None
        except Exception:
            self.jnk = None

    def reload_scorer(self) -> None:
        self.jnk = junknotjunk(self.uAccount["musubi_id"])

    def get_training(self, daysback: int = 120) -> None:
        since = pendulum.now().subtract(days=daysback).date()

        for foldername in self.training_folders:
            # Label: inbox + musubi-ok => ok; spam + musubi-junk => junk
            # musubi-scored intentionally excluded (auto-moves pollute training).
            if str(foldername).lower() in (
                str(self.uAccount["inbox"]).lower(),
                "inbox",
                self.musubi_ok.lower(),
            ):
                junk_text = "ok"
                junk_bool = False
            else:
                junk_text = "junk"
                junk_bool = True

            try:
                batch = self.provider.fetch_since(foldername, since)
            except Exception as exc:
                print(f"Training fetch error {self.uAccount['email']} {foldername}: {exc}")
                continue

            for raw in batch:
                fixed_email = self._norm_email(raw, training=True)
                if fixed_email is None:
                    continue
                fixed_email.update(
                    {
                        "folder": foldername,
                        "junktext": junk_text,
                        "junk_bool": junk_bool,
                    }
                )
                self.msg_db.append(fixed_email)

        with open(self.msg_file, "w") as account_file:
            json.dump(self.msg_db, account_file)

    def monitor_mailbox(self) -> None:
        print("monitor-->", self.uAccount["email"])
        reconnect_every = 2 * 3600
        last_reconnect = self._getnow()

        while True:
            try:
                monitor_now = self._getnow()
                if monitor_now - last_reconnect >= reconnect_every:
                    print(f"Refreshing connection {self.uAccount['email']}")
                    self.provider.refresh()
                    last_reconnect = monitor_now

                checked_any = False
                for mfolder, last_check in list(self.uAccount["folders"].items()):
                    if mfolder in self.dontcheckfolders:
                        continue

                    if monitor_now - last_check < 60:
                        continue

                    checked_any = True
                    print("-->folder check", self.uAccount["email"], mfolder)
                    try:
                        self._process_folder(mfolder, monitor_now)
                    except Exception as exc:
                        traceback.print_exc()
                        logit(
                            {
                                "loglevel": "error",
                                "name": "folder check failed",
                                "info": {
                                    "folder": mfolder,
                                    "account": self.uAccount["email"],
                                    "error": str(exc),
                                },
                            }
                        )
                        try:
                            self.provider.refresh()
                        except Exception:
                            pass
                    self.uAccount["folders"][mfolder] = monitor_now

                if not checked_any:
                    time.sleep(randint(8, 15))
                else:
                    time.sleep(randint(2, 5))

            except Exception as exc:
                traceback.print_exc()
                logit(
                    {
                        "loglevel": "error",
                        "name": "monitor loop error",
                        "info": {
                            "account": self.uAccount["email"],
                            "error": str(exc),
                        },
                    }
                )
                time.sleep(30)
                try:
                    self._connect()
                except Exception:
                    time.sleep(60)

    def _process_folder(self, mfolder: str, monitor_now: int) -> None:
        if str(mfolder).startswith("musubi-"):
            monitor_messages = self._fetch_mail("all", self.uAccount["email"], mfolder)
            if not monitor_messages:
                return

            mjunk = []
            move_ids = []
            for monitor_msg in monitor_messages:
                musubi_jemail = deepcopy(monitor_msg)
                if mfolder == self.musubi_junk:
                    musubi_jemail.update(
                        {
                            "junktext": "junk",
                            "junk_bool": True,
                            "folder": "moved2junk",
                        }
                    )
                else:
                    musubi_jemail.update(
                        {
                            "junktext": "ok",
                            "junk_bool": False,
                            "folder": "moved2inbox",
                        }
                    )

                logit(
                    {
                        "loglevel": "info",
                        "name": "Junk email moved",
                        "info": {
                            "folder": mfolder,
                            "account": self.uAccount["email"],
                            "count": 1,
                            "eid": musubi_jemail["eid"],
                            "subject": musubi_jemail["subject"],
                            "to": musubi_jemail["to"],
                            "from": musubi_jemail["from"],
                        },
                    }
                )
                mjunk.append(musubi_jemail)
                move_ids.append(musubi_jemail["sid"])

            self.update_msg_db(mjunk)
            user_db_file = DATA_DIR / f"{self.uAccount['musubi_id']}.json"
            with open(user_db_file) as udf:
                new_msg_db = json.load(udf)
            bayes(new_msg_db)
            self.reload_scorer()

            if mfolder == self.musubi_junk:
                print("moving emails to scored")
                self.provider.move(move_ids, self.musubi_scored)
            else:
                print(f"moving emails to {self.uAccount['inbox']}")
                self.provider.move(move_ids, self.uAccount["inbox"])
            return

        # Scoring path (inbox etc.)
        if self.jnk is None:
            self._try_load_scorer()
        if self.jnk is None:
            print(f"No models yet for {self.uAccount['musubi_id']}; skip scoring")
            return

        new_emails = self._fetch_mail("monitor", self.uAccount["email"], mfolder)
        if not new_emails:
            return

        for new_msg in new_emails:
            is_isnot_junk = self.jnk.get_junk_stats(new_msg)
            print(new_msg.get("subject"), is_isnot_junk)
            print("--------")
            logit(
                {
                    "loglevel": "info",
                    "name": "Scored Email",
                    "info": {
                        "folder": mfolder,
                        "account": self.uAccount["email"],
                        "count": 1,
                        "eid": new_msg["eid"],
                        "subject": new_msg["subject"],
                        "to": new_msg["to"],
                        "scores": is_isnot_junk,
                    },
                }
            )
            if is_isnot_junk["is_junk"] is True:
                self.provider.move([new_msg["sid"]], self.musubi_scored)

    def _fetch_mail(
        self, fetch_type: str, account: str, afolder: str
    ) -> Optional[List[dict]]:
        if self.today != dt.datetime.now().date():
            self.today = dt.datetime.now().date()
            self.todays_email_ids = []

        if fetch_type == "monitor":
            raw_emails = self.provider.fetch_since(afolder, self.today)
        else:
            raw_emails = self.provider.fetch_all(afolder)

        new_msg_list = []
        for email_trk in raw_emails:
            if fetch_type == "monitor":
                if email_trk.sid in self.todays_email_ids:
                    continue
                new_msg_list.append(self._norm_email(email_trk, training=False))
                self.todays_email_ids.append(email_trk.sid)
            else:
                new_msg_list.append(self._norm_email(email_trk, training=False))

        if not new_msg_list:
            return None

        logit(
            {
                "loglevel": "info",
                "name": "new emails found",
                "info": {
                    "folder": afolder,
                    "account": account,
                    "count": len(new_msg_list),
                },
            }
        )
        return new_msg_list

    def get_filename(self) -> str:
        return self.msg_file

    def update_msg_db(self, msg_list: List[dict]) -> None:
        user_db_file = DATA_DIR / f"{self.uAccount['musubi_id']}.json"
        if user_db_file.exists():
            with open(user_db_file, "r") as umdb:
                msg_db_list = json.load(umdb)
        else:
            msg_db_list = []
        msg_db_list.extend(msg_list)
        with open(user_db_file, "w") as newdb:
            json.dump(msg_db_list, newdb, indent=2)

    def _norm_email(
        self, pulld_email_data: RawMessage, training: bool = True
    ) -> Optional[dict]:
        text = pulld_email_data.text or ""
        subject = pulld_email_data.subject or ""
        fix_body = ec.clean_body(text)
        fix_sub = ec.clean_body(subject, bodytype="subject")

        if training is True:
            if fix_body is None or fix_sub is None:
                return None

        return {
            "eid": shortuuid.uuid(),
            "aid": self.uAccount["musubi_id"],
            "sid": pulld_email_data.sid,
            "from": ec.lcase_email(pulld_email_data.from_ or ""),
            "to": ec.lcase_email(pulld_email_data.to or []),
            "replyto": ec.lcase_email(pulld_email_data.reply_to or []),
            "ts": ec.fix_ts(pulld_email_data.date),
            "urls": ec.find_urls(text),
            "subject": fix_sub if fix_sub is not None else "",
            "body": fix_body if fix_body is not None else "",
        }

    def _getnow(self) -> int:
        return int(pendulum.now().format("X"))
