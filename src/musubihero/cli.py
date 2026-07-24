"""CLI entry points: ``musubi monitor`` and ``musubi auth``."""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("monitor", "run"):
        from musubihero.monitor import main as monitor_main

        monitor_main()
        return

    if args[0] == "auth":
        from musubihero.auth import main as auth_main

        auth_main(args[1:])
        return

    if args[0] in ("-h", "--help", "help"):
        print(
            "Usage:\n"
            "  musubi monitor\n"
            "  musubi auth gmail EMAIL [--no-browser] [--port N]\n"
            "  musubi auth outlook EMAIL\n"
        )
        return

    raise SystemExit(f"Unknown command: {args[0]!r}. Try: musubi monitor | musubi auth ...")


if __name__ == "__main__":
    main()
