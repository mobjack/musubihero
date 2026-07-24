from musubihero.classifier import junknotjunk

testemail = {
    "from": "ericparker4@live.com",
    "ts": "2023-01-18T11:49:20-08:00",
    "urls": ["https://query.ai"],
    "subject": "budget approval",
    "body": (
        "I do realize that the proposed dues rate, per this draft, is showing a huge "
        "jump in dues.  The main reason is per the recommended reserve funding amount "
        "in the reserve study.  We are only legally allowed to increase the dues 20% "
        "from one year to the next, so this will likely be where we have to cut "
        "significantly to keep it under this level."
    ),
    "junk": "notjunk",
}


def main():
    jnj = junknotjunk("m23462113")
    is_isnot_junk = jnj.get_junk_stats(testemail)
    print(is_isnot_junk)


if __name__ == "__main__":
    main()
