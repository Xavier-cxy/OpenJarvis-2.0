# Copyright (c) 2026 [OWNER NAME]. All rights reserved.
"""Show or change Jarvis's persistent response preferences."""
import sys

from openjarvis.jarvis_routing.personal import database, guidance, handle

KEYS = ("style", "language", "project")


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        for key in KEYS:
            print(handle("/" + key))
        note = guidance()
        if note:
            print("guidance: " + note)
        return 0
    if args == ["path"]:
        print(database())
        return 0
    if len(args) == 1 and args[0] in KEYS:
        print(handle("/" + args[0]))
        return 0
    if len(args) == 2 and args[0] in KEYS:
        print(handle(f"/{args[0]} {args[1]}"))
        return 0
    print("Usage: memory.py [style|language|project] [value] | path", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
