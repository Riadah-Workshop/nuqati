"""Rules for manager announcements to drivers: what a message may contain and who receives it.

This module imports only the standard library, so it is tested without the web framework or a database
(test_announcement_logic.py). The routes in features/announcements.py use it and add the database work.

Why the rules are strict
- Text only. A message is shown as plain text in the apps and the dashboard. Nothing is interpreted as HTML or as a
  link, so a stolen manager account cannot push a clickable phishing link to every driver.
- The audience is fixed when the message is sent (who was a driver of the company, active and able to read it at that
  moment). A driver who changes site afterwards neither gains nor loses an old message.
- A message can only reach active drivers of the sender's own company.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone

CATEGORIES = ('announcement', 'advertising', 'meeting', 'recognition', 'other')
AUDIENCE_KINDS = ('all', 'sites', 'drivers')

TITLE_MAX = 160
BODY_MAX = 4000
MAX_SITES = 50
MAX_RECIPIENTS = 5000

# C0 and C1 control characters except tab and new line, plus the bidirectional override and isolate marks that can make
# text read differently from how it is stored (used in spoofing); ordinary Arabic and Urdu text does not need them.
_FORBIDDEN = re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f‪-‮⁦-⁩]')


class MessageError(ValueError):
    """A message or an audience that cannot be sent. The text is safe to show to the sender."""


def clean_text(value, *, name: str, max_len: int, multiline: bool) -> str:
    if not isinstance(value, str):
        raise MessageError(f'{name} must be text')
    text = unicodedata.normalize('NFC', value).replace('\r\n', '\n').replace('\r', '\n')
    text = _FORBIDDEN.sub('', text)
    if not multiline:
        text = ' '.join(text.split())
    else:
        text = '\n'.join(line.rstrip() for line in text.strip().split('\n'))
        text = re.sub(r'\n{3,}', '\n\n', text)
    text = text.strip()
    if not text:
        raise MessageError(f'{name} is required')
    if len(text) > max_len:
        raise MessageError(f'{name} is too long (at most {max_len} characters)')
    return text


def clean_message(title, body, category) -> tuple[str, str, str]:
    if category not in CATEGORIES:
        raise MessageError('Unknown category')
    return (clean_text(title, name='Title', max_len=TITLE_MAX, multiline=False),
            clean_text(body, name='Message', max_len=BODY_MAX, multiline=True),
            category)


def clean_times(meeting_at, expires_at, now: datetime | None = None):
    """Both are optional. Naive values are refused: a meeting time without a time zone is a mistake waiting to happen."""
    now = now or datetime.now(timezone.utc)
    for label, value in (('Meeting time', meeting_at), ('Expiry', expires_at)):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise MessageError(f'{label} must include a time zone')
    if expires_at is not None and expires_at <= now:
        raise MessageError('Expiry must be in the future')
    return meeting_at, expires_at


@dataclass(frozen=True)
class Audience:
    kind: str
    sites: tuple[str, ...] = ()
    driver_ids: tuple[int, ...] = ()


def clean_audience(kind, sites=None, driver_ids=None) -> Audience:
    if kind not in AUDIENCE_KINDS:
        raise MessageError('Choose who receives the message: all drivers, sites or chosen drivers')
    if kind == 'all':
        return Audience('all')
    if kind == 'sites':
        names = []
        for raw in sites or []:
            if not isinstance(raw, str):
                raise MessageError('Site names must be text')
            name = ' '.join(unicodedata.normalize('NFC', raw).split())
            if name and name not in names:
                names.append(name)
        if not names:
            raise MessageError('Choose at least one site')
        if len(names) > MAX_SITES:
            raise MessageError(f'Choose at most {MAX_SITES} sites')
        return Audience('sites', sites=tuple(names))
    ids = []
    for raw in driver_ids or []:
        if isinstance(raw, bool) or not isinstance(raw, int) or raw <= 0:
            raise MessageError('Driver ids must be positive whole numbers')
        if raw not in ids:
            ids.append(raw)
    if not ids:
        raise MessageError('Choose at least one driver')
    if len(ids) > MAX_RECIPIENTS:
        raise MessageError(f'Choose at most {MAX_RECIPIENTS} drivers')
    return Audience('drivers', driver_ids=tuple(ids))


def pick_recipients(audience: Audience, drivers) -> tuple[list[int], list[int]]:
    """`drivers` are the active drivers of the sender's company that can read messages: (driver_id, site_name) pairs.

    Returns (recipient ids in the order given, ids the sender asked for that cannot receive it). The second list is only
    ever filled for the 'drivers' kind: it holds ids that are not an active driver of this company with an app account,
    which includes ids of other companies, so the sender learns nothing about them except that they are not valid."""
    rows = [(int(d), (s or '').strip()) for d, s in drivers]
    if audience.kind == 'all':
        chosen = [d for d, _ in rows]
        missing: list[int] = []
    elif audience.kind == 'sites':
        wanted = {s.casefold() for s in audience.sites}
        chosen = [d for d, site in rows if site.casefold() in wanted]
        missing = []
    else:
        known = {d for d, _ in rows}
        chosen = [d for d in audience.driver_ids if d in known]
        missing = [d for d in audience.driver_ids if d not in known]
    if len(chosen) > MAX_RECIPIENTS:
        raise MessageError(f'A message can reach at most {MAX_RECIPIENTS} drivers')
    return chosen, missing


def audience_json(audience: Audience) -> dict:
    """What is stored for display (the recipients themselves are stored one by one)."""
    out: dict = {}
    if audience.sites:
        out['sites'] = list(audience.sites)
    if audience.driver_ids:
        out['driver_ids'] = list(audience.driver_ids)
    return out
