#!/usr/bin/env python3
"""Base64-encode a keystore file for the ANDROID_KEYSTORE_BASE64 secret.

Usage (run by the user, on their own machine — never in CI, never in a
workflow, and never commit the output anywhere):

    python3 scripts/encode_keystore.py ~/workspace/kithwell-signing/kithwell-release.keystore

The base64 text is printed to stdout only. Paste it into the GitHub
repository secret ANDROID_KEYSTORE_BASE64 (Settings -> Secrets and
variables -> Actions). Keep the original .keystore file backed up
offline; losing it means Android updates can never be signed with the
same key again.
"""

from __future__ import annotations

import base64
import sys
from pathlib import Path


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(f"Usage: {Path(argv[0]).name} <path-to-keystore>", file=sys.stderr)
        return 2
    path = Path(argv[1])
    if not path.is_file():
        print(f"Keystore not found: {path}", file=sys.stderr)
        return 1
    print(base64.b64encode(path.read_bytes()).decode("ascii"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
