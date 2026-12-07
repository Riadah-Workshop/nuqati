"""Errors reported by the driver app and the manager app (December 2026).

Rules only: no database and no web framework, so they are tested directly (backend/test_app_errors_logic.py).

- A report says what went wrong and where in the code. It must not carry a person's data: on the phone and again here, long
  numbers (phone, Iqama, plate numbers with digits), e-mail addresses, tokens, addresses of pages with their query, and anything
  that looks like a coordinate are replaced. What is left is the kind of error and the code path.
- The same error from the same account is one line that counts: the fingerprint is the app, the kind, the type of the error and
  the first frames of the stack with line numbers removed.
- The person sees a short reference (E-7KQ2M9). Support finds the report by it.
- Reports are kept 90 days after they were last seen.
"""
from __future__ import annotations

import hashlib
import re
import secrets

APPS = ('driver', 'manager')
KINDS = ('flutter', 'unhandled', 'handled', 'widget')
KEEP_DAYS = 90
MAX_REPORTS = 10
MAX_MESSAGE = 400
MAX_STACK = 6000
MAX_STACK_LINES = 40
_ALPHABET = '23456789ABCDEFGHJKMNPQRSTVWXYZ'   # no 0 O 1 I L U: a reference read aloud cannot be mistaken
_REFERENCE = re.compile(r'^E-[23456789ABCDEFGHJKMNPQRSTVWXYZ]{6}$')

_SCRUB = (
    (re.compile(r'(?i)bearer\s+[A-Za-z0-9._\-]+'), 'Bearer <token>'),
    (re.compile(r'eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}'), '<token>'),
    (re.compile(r'[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}'), '<email>'),
    (re.compile(r'(https?://[^\s?#"\']+)[?#][^\s"\']*'), r'\1'),
    (re.compile(r'-?\d{1,3}\.\d{4,}'), '<coordinate>'),
    (re.compile(r'\d{6,}'), '<number>'),
    (re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f‪-‮⁦-⁩]'), ''),
)


def scrub(text) -> str:
    """The text with anything that could name a person or a place replaced."""
    out = '' if text is None else str(text)
    for pattern, replacement in _SCRUB:
        out = pattern.sub(replacement, out)
    return out.strip()


def new_reference(rng=None) -> str:
    rng = rng or secrets.SystemRandom()
    return 'E-' + ''.join(rng.choice(_ALPHABET) for _ in range(6))


def clean_reference(value) -> str:
    """The phone's reference when it has the right form, otherwise a new one."""
    text = str(value or '').strip().upper()
    return text if _REFERENCE.match(text) else new_reference()


def clean_stack(stack) -> str:
    lines = [line.rstrip() for line in scrub(stack).splitlines() if line.strip()][:MAX_STACK_LINES]
    return '\n'.join(lines)[:MAX_STACK]


def fingerprint(app: str, kind: str, message: str, stack: str) -> str:
    error_type = message.split(':', 1)[0].strip()[:80]
    frames = [re.sub(r':\d+(:\d+)?', '', line.strip()) for line in stack.splitlines()[:5]]
    return hashlib.sha1('\n'.join([app, kind, error_type, *frames]).encode('utf-8')).hexdigest()


def clean(report: dict):
    """A report ready to store, or None when it says nothing. `report`: app, kind, message, stack, screen, reference, platform,
    app_version, os_version, count."""
    app = str(report.get('app') or '').strip().lower()
    kind = str(report.get('kind') or '').strip().lower()
    message = scrub(report.get('message'))[:MAX_MESSAGE]
    if app not in APPS or not message:
        return None
    if kind not in KINDS:
        kind = 'handled'
    stack = clean_stack(report.get('stack'))
    try:
        count = max(1, min(1000, int(report.get('count') or 1)))
    except (TypeError, ValueError):
        count = 1
    short = lambda key, size: re.sub(r'[^A-Za-z0-9 ._+()\-/]', '', str(report.get(key) or ''))[:size]  # noqa: E731
    return {'app': app, 'kind': kind, 'message': message, 'stack': stack, 'screen': short('screen', 80),
            'platform': short('platform', 12).lower(), 'app_version': short('app_version', 32), 'os_version': short('os_version', 48),
            'reference': clean_reference(report.get('reference')), 'fingerprint': fingerprint(app, kind, message, stack), 'count': count}
