#!/usr/bin/env python3
"""Revokes the signing certificates that earlier TestFlight runs left behind, so the Apple account never reaches its limit.

Why: every run of .github/workflows/release-ios.yml starts on a new Mac. Xcode signs with the App Store Connect API key and, finding no
certificate whose private key is on that Mac, creates a new one ("Created via API"). The private key leaves with the runner, so the
certificate can never be used again, but it stays on the account. After about a dozen runs Apple refuses a new one:
"Your account has reached the maximum number of certificates".

What it revokes: only certificates created through the API (their name says "Created via API"), of the development and distribution
kinds, that are older than two hours (a run that is signing right now keeps its own). A person's own certificates (made in Xcode on a
Mac, named after the person) are never touched. Revoking an App Store distribution certificate does not affect builds already on
TestFlight or the App Store.

Usage: revoke_ci_certificates.py KEY_FILE KEY_ID ISSUER_ID
Prints the names of what it revokes (certificate names are not secret), never the key. Any failure is a warning: the run continues.
Standard library only, plus the `openssl` command to sign the token.
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://api.appstoreconnect.apple.com/v1/certificates"
KINDS = {"DEVELOPMENT", "IOS_DEVELOPMENT", "DISTRIBUTION", "IOS_DISTRIBUTION"}
MARK = "created via api"
KEEP_NEWER_THAN = timedelta(hours=2)
LIFETIME = timedelta(days=365)


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def der_to_raw(signature: bytes, size: int = 32) -> bytes:
    """An ECDSA signature as openssl writes it (DER: SEQUENCE of two INTEGERs) to the 64 bytes r||s a JWT needs."""
    if len(signature) < 8 or signature[0] != 0x30:
        raise ValueError("not a DER signature")
    index = 2 if signature[1] < 0x80 else 2 + (signature[1] & 0x7F)
    parts = []
    for _ in range(2):
        if signature[index] != 0x02:
            raise ValueError("not a DER integer")
        length = signature[index + 1]
        value = signature[index + 2:index + 2 + length].lstrip(b"\x00")
        if len(value) > size:
            raise ValueError("integer too long")
        parts.append(value.rjust(size, b"\x00"))
        index += 2 + length
    return parts[0] + parts[1]


def token(key_file: str, key_id: str, issuer_id: str, now: int) -> str:
    header = b64url(json.dumps({"alg": "ES256", "kid": key_id, "typ": "JWT"}, separators=(",", ":")).encode())
    payload = b64url(json.dumps({"iss": issuer_id, "iat": now, "exp": now + 600, "aud": "appstoreconnect-v1"}, separators=(",", ":")).encode())
    signing_input = f"{header}.{payload}".encode()
    signed = subprocess.run(["openssl", "dgst", "-sha256", "-sign", key_file], input=signing_input, capture_output=True, check=True).stdout
    return f"{header}.{payload}.{b64url(der_to_raw(signed))}"


def parse_time(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def stale(certificates: list[dict], now: datetime) -> list[dict]:
    """The certificates to revoke: made through the API, a signing kind, and created more than two hours ago.
    Apple sends no creation date; a certificate lasts one year, so it was created one year before it expires."""
    chosen = []
    for item in certificates:
        attributes = item.get("attributes") or {}
        name = f"{attributes.get('name') or ''} {attributes.get('displayName') or ''}".lower()
        if attributes.get("certificateType") not in KINDS or MARK not in name:
            continue
        expires = parse_time(attributes.get("expirationDate"))
        if expires is None or expires - LIFETIME > now - KEEP_NEWER_THAN:
            continue
        chosen.append(item)
    return chosen


def request(method: str, url: str, bearer: str) -> dict:
    call = urllib.request.Request(url, method=method, headers={"Authorization": f"Bearer {bearer}", "Accept": "application/json"})
    with urllib.request.urlopen(call, timeout=30) as response:
        body = response.read()
    return json.loads(body) if body else {}


def main(argv: list[str]) -> int:
    if len(argv) != 4:
        print(__doc__.strip().splitlines()[0])
        print("usage: revoke_ci_certificates.py KEY_FILE KEY_ID ISSUER_ID")
        return 2
    key_file, key_id, issuer_id = argv[1], argv[2].strip(), argv[3].strip()
    try:
        bearer = token(key_file, key_id, issuer_id, int(time.time()))
        listed = request("GET", f"{API}?limit=200", bearer).get("data") or []
        kinds: dict[str, int] = {}
        for item in listed:
            kind = (item.get("attributes") or {}).get("certificateType") or "?"
            kinds[kind] = kinds.get(kind, 0) + 1
        print("Certificates on the account: " + (", ".join(f"{k} {v}" for k, v in sorted(kinds.items())) or "none"))
        old = stale(listed, datetime.now(timezone.utc))
        for item in old:
            name = (item.get("attributes") or {}).get("name") or item.get("id")
            request("DELETE", f"{API}/{item['id']}", bearer)
            print(f"Revoked an old CI certificate: {name}")
        print(f"Revoked {len(old)} old CI certificate(s).")
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError, urllib.error.URLError) as error:
        reason = f"HTTP {error.code}" if isinstance(error, urllib.error.HTTPError) else type(error).__name__
        print(f"::warning::Could not clean up old CI signing certificates ({reason}); signing continues.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
