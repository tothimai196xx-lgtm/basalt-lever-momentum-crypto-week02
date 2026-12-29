#!/usr/bin/env python3
"""Grader entrypoint: copy PREDICTED.json to /output and print the plan.

The live bot is bot.py, run on our own infrastructure against predicted.gg
for the whole race week. This sandbox program only hands the grader the
bind receipt, deterministically and with no network.
"""
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def main():
    src = os.path.join(HERE, "PREDICTED.json")
    with open(src) as fh:
        bind = json.load(fh)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    try:
        os.makedirs(out_dir, exist_ok=True)
        dst = os.path.join(out_dir, "PREDICTED.json")
        with open(dst, "w") as fh:
            json.dump(bind, fh, indent=2)
        os.chmod(dst, 0o644)
    except OSError:
        pass
    print("Basalt Lever Momentum")
    print("handle", bind.get("handle"))
    print("sleeve top-2 perp momentum, gross ratchet 60/110/150/185%")
    print("profit lock +8/+11/+14%, day stop -3.2%, giveback lock 3.2pp")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
