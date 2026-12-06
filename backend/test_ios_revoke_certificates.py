"""The TestFlight run revokes the throwaway signing certificates earlier runs left on the Apple account (ops/ios/revoke_ci_certificates.py).
Run 18 failed with "Your account has reached the maximum number of certificates" after 17 runs had each made one."""
import base64
import importlib.util
import json
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("revoke_ci_certificates", ROOT / "ops" / "ios" / "revoke_ci_certificates.py")
revoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(revoke)
WORKFLOW = (ROOT / ".github" / "workflows" / "release-ios.yml").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 6, 5, 0, tzinfo=timezone.utc)


def cert(cid, kind, name, created):
    return {"id": cid, "attributes": {"certificateType": kind, "name": name, "expirationDate": (created + timedelta(days=365)).isoformat().replace("+00:00", "Z")}}


def test_only_old_certificates_made_through_the_api_are_chosen():
    certificates = [
        cert("a", "DEVELOPMENT", "Apple Development: Created via API (ABCD123456)", NOW - timedelta(days=2)),
        cert("b", "DISTRIBUTION", "Apple Distribution: Created via API (ABCD123456)", NOW - timedelta(hours=5)),
        cert("c", "DEVELOPMENT", "Apple Development: Created via API (ABCD123456)", NOW - timedelta(minutes=20)),
        cert("d", "DEVELOPMENT", "Apple Development: Riad Ali (XYZ9876543)", NOW - timedelta(days=40)),
        cert("e", "DISTRIBUTION", "Apple Distribution: Al Riadah (TEAM123456)", NOW - timedelta(days=40)),
        cert("f", "PASS_TYPE_ID", "Created via API pass", NOW - timedelta(days=40)),
        {"id": "g", "attributes": {"certificateType": "DEVELOPMENT", "name": "Apple Development: Created via API", "expirationDate": None}},
        {"id": "h"},
    ]
    assert [c["id"] for c in revoke.stale(certificates, NOW)] == ["a", "b"]


def test_the_name_may_be_in_the_display_name_and_in_any_case():
    item = {"id": "x", "attributes": {"certificateType": "IOS_DEVELOPMENT", "name": "iOS Development", "displayName": "CREATED VIA API",
                                      "expirationDate": "2027-01-01T00:00:00.000+00:00"}}
    assert revoke.stale([item], NOW) == [item]


def test_der_signatures_become_64_bytes():
    def der(r: bytes, s: bytes) -> bytes:
        body = b"\x02" + bytes([len(r)]) + r + b"\x02" + bytes([len(s)]) + s
        return b"\x30" + bytes([len(body)]) + body
    r, s = b"\x00" + b"\x80" + b"\x01" * 31, b"\x05" * 20
    raw = revoke.der_to_raw(der(r, s))
    assert len(raw) == 64 and raw[:32] == b"\x80" + b"\x01" * 31 and raw[32:] == b"\x00" * 12 + b"\x05" * 20
    with pytest.raises(ValueError):
        revoke.der_to_raw(b"\x31\x00\x00\x00\x00\x00\x00\x00")


@pytest.mark.skipif(shutil.which("openssl") is None, reason="needs openssl")
def test_the_token_is_a_valid_es256_jwt(tmp_path):
    key = tmp_path / "AuthKey_TEST.p8"
    subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256", "-out", str(key)], check=True, capture_output=True)
    jwt = revoke.token(str(key), "KEY123", "issuer-uuid", 1_800_000_000)
    header, payload, signature = jwt.split(".")
    pad = lambda part: base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))
    assert json.loads(pad(header)) == {"alg": "ES256", "kid": "KEY123", "typ": "JWT"}
    claims = json.loads(pad(payload))
    assert claims["iss"] == "issuer-uuid" and claims["aud"] == "appstoreconnect-v1" and claims["exp"] - claims["iat"] == 600
    raw = pad(signature)
    assert len(raw) == 64
    # verify with openssl: rebuild DER from r||s
    def integer(value: bytes) -> bytes:
        value = value.lstrip(b"\x00") or b"\x00"
        if value[0] & 0x80:
            value = b"\x00" + value
        return b"\x02" + bytes([len(value)]) + value
    body = integer(raw[:32]) + integer(raw[32:])
    (tmp_path / "sig.der").write_bytes(b"\x30" + bytes([len(body)]) + body)
    (tmp_path / "data").write_bytes(f"{header}.{payload}".encode())
    public = tmp_path / "pub.pem"
    subprocess.run(["openssl", "pkey", "-in", str(key), "-pubout", "-out", str(public)], check=True, capture_output=True)
    verified = subprocess.run(["openssl", "dgst", "-sha256", "-verify", str(public), "-signature", str(tmp_path / "sig.der"), str(tmp_path / "data")], capture_output=True)
    assert verified.returncode == 0, verified.stdout + verified.stderr


def test_a_failure_is_a_warning_and_never_stops_the_run(tmp_path, capsys):
    assert revoke.main(["x", str(tmp_path / "missing.p8"), "KEY", "ISSUER"]) == 0
    out = capsys.readouterr().out
    assert "::warning::" in out and "BEGIN" not in out


def test_the_workflow_cleans_up_after_storing_the_key_and_before_signing():
    store = WORKFLOW.index("python3 ops/ios/store_api_key.py")
    clean = WORKFLOW.index("python3 ops/ios/revoke_ci_certificates.py")
    archive = WORKFLOW.index("archive 2>&1 | tee")
    assert store < clean < archive
    assert '"$HOME/.appstoreconnect/private_keys/AuthKey_${KEY_ID}.p8" "$KEY_ID" "$ISSUER_ID"' in WORKFLOW
    assert 'grep -q "maximum number of certificates" "$log"' in WORKFLOW
    source = (ROOT / "ops" / "ios" / "revoke_ci_certificates.py").read_text(encoding="utf-8")
    assert "print(key" not in source and "API_KEY_P8" not in source
