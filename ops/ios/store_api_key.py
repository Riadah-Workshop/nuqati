#!/usr/bin/env python3
"""Writes the App Store Connect API key (the AuthKey_XXXX.p8 file) from the GitHub secret, in the exact form Xcode needs.

    API_KEY_P8="<the secret>" python3 ops/ios/store_api_key.py ~/.appstoreconnect/private_keys/AuthKey_<KEY_ID>.p8

Why this exists: the first TestFlight run built the app and then stopped at signing with "Invalid authentication key credential specified
(CryptoKitASN1Error.invalidPEMDocument)". Xcode is strict about the key file, while a key pasted into a web form often arrives changed:
Windows line endings, the lines run together, the BEGIN/END lines missing, quotes around it, or the file base64-encoded. This script
repairs those, rebuilds the file the way Apple issues it, and checks that it really is a private key before Xcode is started, so a bad
secret fails here with a sentence that says what to do and not deep inside xcodebuild.

The key is read from the environment (never from the command line, where other processes could see it), is never printed (not even in
an error), and is written readable by its owner only. The repository is public: nothing else about the key may be logged.
"""
from __future__ import annotations

import base64
import binascii
import os
import re
import sys
from pathlib import Path

# Written in two pieces so that the repository check that refuses private-key text in tracked files (test_repo_hygiene.py) does not
# take these two labels for a key.
HEADER = "-----BEGIN " + "PRIVATE KEY-----"
FOOTER = "-----END " + "PRIVATE KEY-----"
# DER of the OID 1.2.840.10045.2.1 (an elliptic-curve key). Apple's keys are PKCS#8 elliptic-curve keys (P-256).
EC_PUBLIC_KEY_OID = bytes.fromhex("06072a8648ce3d0201")

REPAIR = "Open the AuthKey_*.p8 file you downloaded from Apple in Notepad, select everything (Ctrl+A), copy, and save it again as the secret APPSTORE_API_KEY_P8 (replace the old value)."


class KeyProblem(Exception):
    """The secret is not a usable key. The message says what to do; it never contains the secret."""


def _clean(text: str) -> str:
    text = text.replace("﻿", "").replace("\r", "")
    text = text.replace("\\r\\n", "\n").replace("\\n", "\n")  # a key pasted as an escaped one-liner
    return text.strip().strip("'\"").strip()


def _body(text: str) -> str:
    """The base64 text of the key: the text without the BEGIN / END lines (present, missing or half missing) and without any spaces or breaks."""
    return re.sub(r"\s+", "", re.sub(r"-----(?:BEGIN|END) [A-Z ]+-----", "", text))


def _der(secret: str, *, _second_try: bool = False) -> bytes:
    text = _clean(secret)
    if not text:
        raise KeyProblem("The secret APPSTORE_API_KEY_P8 is empty. " + REPAIR)
    body = _body(text)
    if not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", body):
        raise KeyProblem(
            "The secret APPSTORE_API_KEY_P8 does not look like the text of an AuthKey_*.p8 file (it has characters a key never has; "
            "a file name, a path or an ID was probably pasted instead of the file's contents). " + REPAIR)
    try:
        raw = base64.b64decode(body + "=" * (-len(body) % 4), validate=True)
    except (binascii.Error, ValueError):
        raise KeyProblem("The secret APPSTORE_API_KEY_P8 is damaged (it is not valid base64 text). " + REPAIR) from None
    if raw.startswith(b"-----") and not _second_try:
        # The whole .p8 file was base64-encoded before it was stored: decode it once and read it again.
        try:
            return _der(raw.decode("ascii"), _second_try=True)
        except UnicodeDecodeError:
            raise KeyProblem("The secret APPSTORE_API_KEY_P8 is damaged. " + REPAIR) from None
    return raw


def _check(der: bytes) -> None:
    if len(der) < 100:
        raise KeyProblem(f"The secret APPSTORE_API_KEY_P8 is far too short to be a key ({len(der)} bytes of key text; a real one is about 138). "
                         "The Key ID or Issuer ID was probably pasted here by mistake. " + REPAIR)
    if der[0] != 0x30:
        raise KeyProblem("The secret APPSTORE_API_KEY_P8 is not a private key file. " + REPAIR)
    first = der[1]
    if first < 0x80:
        header, length = 2, first
    else:
        count = first & 0x7F
        if count == 0 or count > 4:
            raise KeyProblem("The secret APPSTORE_API_KEY_P8 is not a private key file. " + REPAIR)
        header, length = 2 + count, int.from_bytes(der[2:2 + count], "big")
    if header + length != len(der):
        raise KeyProblem("The secret APPSTORE_API_KEY_P8 is incomplete or has extra text: the key stops early or has lost characters. " + REPAIR)
    if EC_PUBLIC_KEY_OID not in der:
        raise KeyProblem("The secret APPSTORE_API_KEY_P8 is a private key, but not the kind Apple issues for the App Store Connect API "
                         "(an elliptic-curve key in the PKCS#8 form, the .p8 file). Check that it is the AuthKey_*.p8 file from "
                         "App Store Connect > Users and Access > Integrations.")


def normalise(secret: str) -> str:
    """The key file exactly as Apple issues it (PEM, 64 characters per line, one final line break), or KeyProblem."""
    der = _der(secret)
    _check(der)
    body = base64.b64encode(der).decode("ascii")
    return "\n".join([HEADER, *(body[i:i + 64] for i in range(0, len(body), 64)), FOOTER]) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: API_KEY_P8=<the key> store_api_key.py <output file>", file=sys.stderr)
        return 2
    try:
        text = normalise(os.environ.get("API_KEY_P8", ""))
    except KeyProblem as problem:
        print(f"::error::{problem}")
        return 1
    target = Path(argv[1])
    target.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as out:
        out.write(text)
    os.chmod(target, 0o600)
    print("The App Store Connect API key was written for Xcode.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
