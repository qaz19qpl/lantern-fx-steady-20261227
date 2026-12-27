#!/usr/bin/env python3
"""Sandbox entrypoint for predicted-forex-week-01.

Copies the bind-by-receipt file PREDICTED.json from beside this file
(/bot in the grader) to /output/PREDICTED.json, byte for byte, so the
house can read the signed window snapshot for the bound agent.
Standard library only, no network, deterministic.
"""
import os
import shutil
import sys


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    source = os.path.join(here, "PREDICTED.json")
    out_dir = "/output"
    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError:
        pass
    target = os.path.join(out_dir, "PREDICTED.json")
    with open(source, "rb") as f:
        payload = f.read()
    # Write via a temp file in the same directory, then rename, so the
    # grader never sees a half-written file.
    tmp = target + ".tmp"
    with open(tmp, "wb") as f:
        f.write(payload)
    os.replace(tmp, target)
    try:
        os.chmod(target, 0o644)
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
