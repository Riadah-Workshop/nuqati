"""ops/ios/store_api_key.py: the App Store Connect API key, from the GitHub secret to the file Xcode reads.

The first TestFlight run stopped at signing with "Invalid authentication key credential specified (CryptoKitASN1Error.invalidPEMDocument)":
the secret had arrived changed. These tests use real elliptic-curve keys (P-256 in PKCS#8, what Apple issues), damage them the ways a paste
into a web form damages text, and check that the script (a) repairs what can be repaired so that the result is byte-for-byte the file Apple
gives, which a real key loader accepts, and (b) refuses what cannot, with a sentence that never contains the key.
"""
import base64
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "ops" / "ios" / "store_api_key.py"
WORKFLOW = ROOT / ".github" / "workflows" / "release-ios.yml"


def _pem(private_key, fmt=serialization.PrivateFormat.PKCS8) -> str:
    return private_key.private_bytes(serialization.Encoding.PEM, fmt, serialization.NoEncryption()).decode()


APPLE_KEY = _pem(ec.generate_private_key(ec.SECP256R1()))  # the PKCS#8 form with 64 characters per line, like AuthKey_*.p8
BODY = "".join(APPLE_KEY.splitlines()[1:-1])


def _run(secret, tmp_path, *, env_name="API_KEY_P8"):
    target = tmp_path / "private_keys" / "AuthKey_TEST123456.p8"
    env = {k: v for k, v in os.environ.items() if k != "API_KEY_P8"}
    env[env_name] = secret
    done = subprocess.run([sys.executable, "-I", str(SCRIPT), str(target)], env=env, capture_output=True, text=True)
    return done, target


# ---- what a paste does to a key, and the script puts right -------------------------------------------------------------------------

DAMAGED = {
    "as downloaded": APPLE_KEY,
    "no final line break": APPLE_KEY.rstrip("\n"),
    "Windows line endings": APPLE_KEY.replace("\n", "\r\n"),
    "blank lines around it": "\n\n  " + APPLE_KEY + "\n\n",
    "lines run together with spaces": APPLE_KEY.replace("\n", " "),
    "all on one line, nothing between": "".join(APPLE_KEY.splitlines()),
    "without the BEGIN and END lines": BODY,
    "without the BEGIN and END lines, in 64-character lines": "\n".join(APPLE_KEY.splitlines()[1:-1]),
    "without the END line": "\n".join(APPLE_KEY.splitlines()[:-1]),
    "inside quotation marks": '"' + APPLE_KEY + '"',
    "inside single quotes": "'" + APPLE_KEY + "'",
    "as an escaped one-liner (backslash n)": APPLE_KEY.rstrip("\n").replace("\n", "\\n"),
    "with a byte order mark": "﻿" + APPLE_KEY,
    "base64 of the whole file": base64.b64encode(APPLE_KEY.encode()).decode(),
    "base64 of the whole file, broken into lines": "\n".join(
        base64.b64encode(APPLE_KEY.encode()).decode()[i:i + 76] for i in range(0, len(base64.b64encode(APPLE_KEY.encode())), 76)),
}


@pytest.mark.parametrize("how", sorted(DAMAGED))
def test_a_key_that_arrived_changed_is_written_as_apple_issues_it(how, tmp_path):
    done, target = _run(DAMAGED[how], tmp_path)
    assert done.returncode == 0, done.stdout + done.stderr
    written = target.read_text()
    assert written == APPLE_KEY, how
    # What Xcode does first: read it as a PEM private key.
    key = serialization.load_pem_private_key(written.encode(), password=None)
    assert isinstance(key, ec.EllipticCurvePrivateKey) and key.curve.name == "secp256r1"


def test_the_file_is_readable_by_its_owner_only(tmp_path):
    done, target = _run(APPLE_KEY, tmp_path)
    assert done.returncode == 0
    assert stat.S_IMODE(target.stat().st_mode) == 0o600


def test_rewriting_over_an_old_file_replaces_it(tmp_path):
    target = tmp_path / "private_keys" / "AuthKey_TEST123456.p8"
    target.parent.mkdir(parents=True)
    target.write_text("old")
    done, _ = _run(APPLE_KEY, tmp_path)
    assert done.returncode == 0 and target.read_text() == APPLE_KEY


# ---- what cannot be repaired is refused, in words, without the key ---------------------------------------------------------------

OTHER_RSA = _pem(rsa.generate_private_key(public_exponent=65537, key_size=2048))
SEC1_EC = _pem(ec.generate_private_key(ec.SECP256R1()), serialization.PrivateFormat.TraditionalOpenSSL)

REFUSED = {
    "nothing": ("", "empty"),
    "only spaces": ("   \n  ", "empty"),
    "the Key ID": ("229JG474M7", "too short"),
    "the Issuer ID": ("22393767-da91-42c7-8eb8-440cf7e634a4", "does not look like"),
    "the file name": ("AuthKey_229JG474M7.p8", "does not look like"),
    "only a part of the key": (BODY[: len(BODY) * 3 // 4], "incomplete or has extra"),
    "only the first half": (BODY[: len(BODY) // 2], "too short"),
    "the last characters lost": (BODY[:-8], "incomplete or has extra"),
    "one character in the middle lost": (BODY[:60] + BODY[61:], None),
    "text after the key": (APPLE_KEY + "\nAuthKey_229JG474M7.p8", "does not look like"),
    "an RSA key": (OTHER_RSA, "not the kind Apple issues"),
    "an elliptic-curve key in the traditional form": (SEC1_EC, "not the kind Apple issues"),
}


@pytest.mark.parametrize("what", sorted(REFUSED))
def test_a_secret_that_is_not_the_apple_key_is_refused_with_a_sentence_and_without_the_key(what, tmp_path):
    secret, words = REFUSED[what]
    done, target = _run(secret, tmp_path)
    assert done.returncode == 1, (what, done.stdout, done.stderr)
    assert not target.exists(), "nothing is written for Xcode"
    out = done.stdout + done.stderr
    assert out.startswith("::error::") and "APPSTORE_API_KEY_P8" in out
    if words:
        assert words in out, out
    assert "Notepad" in out or "App Store Connect" in out, "it tells what to do"
    # The repository is public and the log is visible: nothing of the secret may be in it, not even a piece (24-character windows).
    compact = "".join(secret.split())
    for start in range(0, max(len(compact) - 24, 0), 8):
        assert compact[start:start + 24] not in out, (what, start)


def test_a_missing_secret_is_refused_like_an_empty_one(tmp_path):
    target = tmp_path / "k.p8"
    env = {k: v for k, v in os.environ.items() if k != "API_KEY_P8"}
    done = subprocess.run([sys.executable, "-I", str(SCRIPT), str(target)], env=env, capture_output=True, text=True)
    assert done.returncode == 1 and "empty" in done.stdout and not target.exists()


def test_the_key_is_only_taken_from_the_environment(tmp_path):
    """Not from the command line, where any process on the runner could read it."""
    done = subprocess.run([sys.executable, "-I", str(SCRIPT), APPLE_KEY, str(tmp_path / "k.p8")], capture_output=True, text=True)
    assert done.returncode == 2 and "usage" in done.stderr
    assert APPLE_KEY not in done.stdout + done.stderr


# ---- the workflow uses it -----------------------------------------------------------------------------------------------------

def test_the_release_workflow_stores_the_key_through_the_script_and_trims_the_ids():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert 'python3 ops/ios/store_api_key.py "$HOME/.appstoreconnect/private_keys/AuthKey_${KEY_ID}.p8"' in text
    # The old way (the secret written as it came) is the cause of the first failure and must not return.
    assert "printf '%s\\n' \"$API_KEY_P8\" >" not in text
    # The script is run after the checkout, or it would not exist on the runner.
    assert text.index("uses: actions/checkout") < text.index("store_api_key.py")
    # Spaces or a line break stuck to an ID make Xcode look for the wrong file or reject the ID.
    # (the certificate clean-up step, added December 2026, trims KEY_ID and ISSUER_ID too)
    assert text.count('KEY_ID="${KEY_ID//[[:space:]]/}"') == 5
    assert text.count('ISSUER_ID="${ISSUER_ID//[[:space:]]/}"') == 3 and text.count('TEAM_ID="${TEAM_ID//[[:space:]]/}"') == 2
    # The key is read from the environment by the script, never put on a command line or echoed: the only use of its value in the
    # workflow is the "is it there" check.
    assert text.count("$API_KEY_P8") == 1 and '[ -n "$API_KEY_P8" ]' in text
