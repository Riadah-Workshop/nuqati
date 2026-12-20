"""Keeping the truck ban times up to date (20 December 2026, the owner): the rules that need no database (test_truck_ban_watch_logic.py).

Muroor publishes the times on its X account (@eMoroor), often as table pictures, and the news repeats them; there is no data feed.
So nothing is applied by itself (a wrong time means a missed ban, a 1,000 to 2,000 riyal fine, or false alarms). Instead:

* reminders to the Super Admin: three weeks before Ramadan, on the day a seasonal rule ends, and at the start of each quarter;
* a watcher: every week (every day in the month before Ramadan and before Hajj) the server asks an AI with web search for new Muroor
  announcements, reads the times, compares them with the national rules, and when they differ files a proposal the Super Admin applies
  or ignores with one tap (features/truck_ban_watch.py)."""
from datetime import date, datetime, timedelta
import hashlib
import json

from hijridate import Gregorian, Hijri

from . import places_logic as places
from . import truck_bans_logic as bans

CITY_GROUPS = ('riyadh', 'jeddah', 'eastern', 'riyadh-roads')
REMINDER_DAYS_BEFORE_RAMADAN = 21
BUSY_DAYS = 30            # daily checks in the month before Ramadan and before Hajj
WEEK = timedelta(days=7)
DAY = timedelta(days=1)


def next_hijri_start(today: date, month: int) -> date:
    """The next first day of a Hijri month (9 = Ramadan, 12 = Dhu al-Hijjah) on or after today (Umm al-Qura)."""
    year = Gregorian(today.year, today.month, today.day).to_hijri().year
    for y in (year, year + 1):
        start = Hijri(y, month, 1).to_gregorian()
        start = date(start.year, start.month, start.day)
        if start >= today:
            return start
    raise ValueError('no start found')


def check_every(today: date) -> timedelta:
    """How often the watcher looks: a day in the busy month before Ramadan or Hajj, otherwise a week."""
    for month in (9, 12):
        if (next_hijri_start(today, month) - today).days <= BUSY_DAYS:
            return DAY
    return WEEK


def watch_due(now: datetime, last_check) -> bool:
    if last_check is None:
        return True
    return now - last_check >= check_every(now.astimezone(bans.RIYADH).date())


def reminders_due(today: date, seasonal_rules: list) -> list:
    """(key, title, body) of the reminders due today; each key is sent once (the caller keeps the keys)."""
    out = []
    ramadan = next_hijri_start(today, 9)
    left = (ramadan - today).days
    if 0 <= left <= REMINDER_DAYS_BEFORE_RAMADAN:
        hijri_year = Gregorian(ramadan.year, ramadan.month, ramadan.day).to_hijri().year
        out.append((f'ramadan-{hijri_year}', f'Ramadan {hijri_year} starts on {ramadan.isoformat()}: check the truck ban times',
                    f'Ramadan starts in {left} day(s). Muroor announces the Ramadan truck ban times on @eMoroor shortly before. '
                    'Open Configuration > Event rules > Heavy truck > Truck ban times and check the Ramadan rules and their dates.'))
    for rule in seasonal_rules:
        if rule.get('valid_to') == today.isoformat():
            out.append((f"season-end-{rule.get('group')}-{rule['valid_to']}", f"Seasonal truck ban ends today: {rule.get('name_en', '')}",
                        'The ordinary truck ban times apply again from tomorrow. Check that they are still current.'))
    if today.day <= 7 and today.month in (1, 4, 7, 10):
        quarter = (today.month - 1) // 3 + 1
        out.append((f'quarter-{today.year}-Q{quarter}', f'Quarterly check of the truck ban times (Q{quarter} {today.year})',
                    'Check the latest announcements on @eMoroor for Riyadh, Jeddah, Dammam, Khobar and Dhahran against the national rules.'))
    return out


def signature(rule: dict) -> tuple:
    """What makes two rules the same ban."""
    return (rule.get('group'), bool(rule.get('seasonal')), tuple(sorted(rule.get('days') or [])), tuple(tuple(w) for w in rule.get('windows') or []),
            rule.get('audience', 'normal'), rule.get('valid_from') or None, rule.get('valid_to') or None)


def prompt(today: date, since: date, current: list) -> str:
    """What the AI is asked. `current` are the national rules now (one copy per ban, not per truck class)."""
    shown = [{k: r.get(k) for k in ('name_en', 'group', 'days', 'windows', 'audience', 'seasonal', 'valid_from', 'valid_to')} for r in current]
    return (
        "You check the official Saudi truck entry ban times of the General Directorate of Traffic (Muroor, X account @eMoroor) for "
        "Riyadh, Jeddah and the Eastern Province cities (Dammam, Khobar, Dhahran). Search the web (Arabic and English) for announcements "
        f"published after {since.isoformat()}. Today is {today.isoformat()}.\n"
        f"The rules we have now (days: 0 = Sunday ... 6 = Saturday; times are local; an end earlier than the start runs past midnight):\n"
        f"{json.dumps(shown, ensure_ascii=False)}\n"
        "If you find an announcement made by Muroor (or reported as Muroor's by a news site) whose times differ from ours or add a new "
        "period, reply with JSON only:\n"
        '{"found": true, "source_url": "...", "source_title": "...", "published": "YYYY-MM-DD", "summary_en": "...", "summary_ar": "...", '
        '"rules": [{"name_en": "Riyadh: truck ban (Ramadan)", "name_ar": "...", "group": "riyadh|jeddah|eastern|riyadh-roads", '
        '"days": [0,1,2,3,4], "windows": [["08:00","01:00"]], "audience": "normal|service|all", "seasonal": true, '
        '"valid_from": "YYYY-MM-DD or null", "valid_to": "YYYY-MM-DD or null"}]}\n'
        'Give every rule of that announcement, not only the changed ones. "normal" means all trucks except service trucks, "service" '
        'the special ban for service trucks, "all" every truck. If there is nothing new, reply {"found": false}. JSON only, no other text.'
    )


def parse_answer(text: str):
    """The AI's JSON reply, or None when there is none to read."""
    if not text:
        return None
    start, end = text.find('{'), text.rfind('}')
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def proposed_rules(data: dict, areas: dict) -> list:
    """The announcement's rules, checked like any rule (truck_bans_logic.clean_rule), with the area of their city. Unreadable ones are
    left out. `areas` maps a group to the area the national rules already use."""
    out = []
    for raw in data.get('rules') or []:
        if not isinstance(raw, dict) or raw.get('group') not in CITY_GROUPS or raw['group'] not in areas:
            continue
        note = f"From Muroor ({data.get('published') or 'date unknown'}): {data.get('source_url') or ''}"[:300]
        try:
            out.append(bans.clean_rule({**raw, 'area': areas[raw['group']], 'note': note, 'country': 'SA', 'enabled': True,
                                        'cities': places.rule_cities({'group': raw['group']})}))
        except bans.BanError:
            continue
    return out


def what_changes(current: list, proposed: list) -> dict:
    """{'new': rules not among ours, 'replaced': our rules of the same city and kind (seasonal or not) whose dates meet the new ones}."""
    ours = {signature(r) for r in current}
    new = [r for r in proposed if signature(r) not in ours]
    replaced = []
    for r in current:
        for p in new:
            if r.get('group') != p['group'] or bool(r.get('seasonal')) != bool(p.get('seasonal')) or r.get('audience', 'normal') != p['audience']:
                continue
            if p.get('seasonal'):
                a1, a2 = r.get('valid_from') or '0000', r.get('valid_to') or '9999'
                b1, b2 = p.get('valid_from') or '0000', p.get('valid_to') or '9999'
                if a1 > b2 or b1 > a2:
                    continue
            elif set(r.get('days') or []).isdisjoint(p.get('days') or []):
                continue
            replaced.append(r)
            break
    return {'new': new, 'replaced': replaced}


def fingerprint(rules: list) -> str:
    return hashlib.sha256(json.dumps(sorted(signature(r) for r in rules), default=str).encode()).hexdigest()[:32]
