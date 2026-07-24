import traceback

import jsonlines
import pendulum
from shortuuid import ShortUUID as uuid

from musubihero.paths import LOG_FILE, LOGS_DIR, ensure_runtime_dirs

msg_keys = set(["loglevel", "name", "info"])


def logit(log_dict):
    if not isinstance(log_dict, dict):
        raise TypeError("Log message is not a dictionary")

    if not msg_keys.issubset(log_dict.keys()):
        raise KeyError("check logit required keys: loglevel, name, info")

    ensure_runtime_dirs()
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    log_dict["eid"] = uuid().random(length=12)
    log_dict["ts"] = pendulum.now().to_iso8601_string()

    with jsonlines.open(str(LOG_FILE), "a") as lf:
        lf.write(log_dict)


def my_exception_hook(type, value, tb):
    traceback_details = "\n".join(traceback.extract_tb(tb).format())
    except_msg = {
        "loglevel": "error",
        "name": "caught exception",
        "info": {
            "except_type": str(type),
            "except_value": str(value),
            "traceback": traceback_details,
        },
    }
    logit(except_msg)
