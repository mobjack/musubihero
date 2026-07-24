"""Train (first run) then monitor all configured mail accounts."""

from __future__ import annotations

import json
import sys
import time
from threading import Thread, enumerate as thread_enumerate, main_thread

from musubihero.classifier import bayes_training as bayes
from musubihero.corrector import merge_account_emails as emerge
from musubihero.crawler import Ecrawler
from musubihero.paths import CREDS_FILE, DATA_DIR, TRAINED_DB, ensure_runtime_dirs


def get_users():
    with open(CREDS_FILE, "r") as cd:
        return json.load(cd)


def get_trainings():
    if not TRAINED_DB.exists() or TRAINED_DB.stat().st_size == 0:
        return {}
    with open(TRAINED_DB, "r") as trd:
        return json.load(trd)


def update_trainings(user_id, status_bool):
    try:
        with open(TRAINED_DB, "r") as uptr:
            update_db = json.load(uptr)
    except (json.decoder.JSONDecodeError, FileNotFoundError):
        update_db = {}

    update_db[user_id] = status_bool
    with open(TRAINED_DB, "w") as newtr:
        json.dump(update_db, newtr, indent=2, sort_keys=True)


def main():
    ensure_runtime_dirs()
    if not CREDS_FILE.exists():
        raise SystemExit(f"Missing {CREDS_FILE}. Copy config/creds-example.json first.")

    users = get_users()
    train_dict = get_trainings()
    monitor_threads = []

    for user in users:
        user_files = {user["user_id"]: []}
        musubi_id = user["user_id"]
        musubi_junk = user.get("musubi-junk", "musubi-junk")
        musubi_ok = user.get("musubi-ok", "musubi-ok")
        train_bool = train_dict.get(user["user_id"], False)

        train_threads = []
        clients = []
        for account in user["accounts"]:
            if account.get("enabled") is False:
                continue
            account["musubi_id"] = musubi_id
            client = Ecrawler(account, musubi_junk=musubi_junk, musubi_ok=musubi_ok)
            clients.append(client)
            user_files[user["user_id"]].append(client.get_filename())

            if train_bool is False:
                t = Thread(
                    target=client.get_training,
                    name=f"train-{account['email']}",
                    daemon=True,
                )
                train_threads.append(t)
            else:
                t = Thread(
                    target=client.monitor_mailbox,
                    name=f"monitor-{account['email']}",
                    daemon=True,
                )
                monitor_threads.append(t)

        if train_bool is False:
            for t in train_threads:
                t.start()
            for t in train_threads:
                t.join()

            account_emails = emerge(user_files)
            out_path = DATA_DIR / f"{musubi_id}.json"
            with open(out_path, "w") as ojson:
                json.dump(account_emails, ojson, indent=2)

            bayes(account_emails)
            update_trainings(user["user_id"], True)
            print(f"Training complete for {musubi_id}; starting monitors.")

            for client in clients:
                client.reload_scorer()
                t = Thread(
                    target=client.monitor_mailbox,
                    name=f"monitor-{client.uAccount['email']}",
                    daemon=True,
                )
                monitor_threads.append(t)

    for t in monitor_threads:
        t.start()

    if not monitor_threads:
        raise SystemExit("No enabled accounts to monitor.")

    try:
        while True:
            time.sleep(60)
            alive = [
                t
                for t in thread_enumerate()
                if t is not main_thread() and t.is_alive() and t.name.startswith("monitor-")
            ]
            if not alive:
                print("All monitor threads stopped; exiting.")
                sys.exit(1)
    except KeyboardInterrupt:
        print("Shutting down.")
        sys.exit(0)


if __name__ == "__main__":
    main()
