"""Keeping the truck ban times up to date (the rules: app/truck_ban_watch_logic.py).

* `GET  /api/v1/fleet/truck-ban-updates`              the open reminders and proposals, the last check, and whether the watcher can run
* `POST /api/v1/fleet/truck-ban-updates/check`        look now (in the background)
* `POST /api/v1/fleet/truck-ban-updates/{id}/apply`   a proposal: its rules become national rules (for heavy and medium trucks), the
                                                      rules they replace are turned off (kept, so nothing is lost)
* `POST /api/v1/fleet/truck-ban-updates/{id}/ignore`  a proposal not taken, or a reminder done

All of it is the Super Admin's: national rules are his. The monitor (app/connectivity_alerts.py) calls run_ban_watch every few minutes:
reminders during the day in Riyadh, the watcher weekly (daily before Ramadan and Hajj) when an AI key is set. Each reminder and each
proposal is e-mailed to the Super Admins once."""
from datetime import date, datetime, timedelta, timezone
import json
import logging
import os
import threading

from fastapi import Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import truck_ban_watch_logic as watch
from .. import truck_bans_logic as bans
from ..api_app import app
from ..audit import audit
from ..auth import allow, current_user
from ..db import get_db
from ..models import User

log = logging.getLogger('nuqati.truck_ban_watch')
LAST_CHECK_KEY = 'truck_ban_watch:last_check'
API_URL = 'https://api.anthropic.com/v1/messages'
_checking = threading.Lock()


def api_key() -> str:
    return os.environ.get('NUQATI_ANTHROPIC_API_KEY') or os.environ.get('ANTHROPIC_API_KEY') or ''


def _load(value):
    return value if isinstance(value, dict) or isinstance(value, list) or value is None else json.loads(value)


def national(db: Session) -> list:
    """The national rules, one per ban (the heavy-truck copy; the medium-truck copy is the same ban), with their ids."""
    out = []
    for rule_id, rule in db.execute(text('SELECT id, rule FROM truck_ban_rules WHERE company_id IS NULL ORDER BY id')).all():
        rule = _load(rule)
        if rule.get('vehicle_class') in (None, 'HV'):
            out.append({**rule, 'id': rule_id})
    return out


def _last_check(db: Session):
    value = db.execute(text('SELECT value FROM app_settings WHERE key = :k'), {'k': LAST_CHECK_KEY}).scalar()
    try:
        return datetime.fromisoformat(json.loads(value)['at']) if value else None
    except (ValueError, KeyError, TypeError):
        return None


def _claim_check(db: Session, now: datetime, before) -> bool:
    """Writes the time of this check first, so two server processes never both ask."""
    value = json.dumps({'at': now.isoformat()})
    if before is None:
        done = db.execute(text('INSERT INTO app_settings (key, value) VALUES (:k, :v) ON CONFLICT (key) DO NOTHING RETURNING key'),
                          {'k': LAST_CHECK_KEY, 'v': value}).first()
    else:
        done = db.execute(text("UPDATE app_settings SET value = :v WHERE key = :k AND value::jsonb->>'at' = :old RETURNING key"),
                          {'k': LAST_CHECK_KEY, 'v': value, 'old': before.isoformat()}).first()
    db.commit()
    return done is not None


def _tell_admins(db: Session, title: str, body: str):
    from ..account_notices import is_mailbox, mail_configured, send_quietly
    if not mail_configured():
        return
    for (address,) in db.execute(text("SELECT email FROM users WHERE role = 'super_admin' AND is_active")).all():
        if is_mailbox(address):
            send_quietly(address, (f'Nuqati | {title}', body + '\n\nOpen the dashboard: Configuration > Event rules > Heavy truck > Truck ban times.'))


def _file(db: Session, kind: str, key: str, title: str, body: str, source_url=None, proposed=None) -> bool:
    """Files a reminder or a proposal once (by its key) and e-mails the Super Admins. True when it is new."""
    new = db.execute(text('''INSERT INTO truck_ban_updates (kind, dedupe_key, title, body, source_url, proposed)
                             VALUES (:k, :key, :t, :b, :u, CAST(:p AS jsonb)) ON CONFLICT (dedupe_key) DO NOTHING RETURNING id'''),
                     {'k': kind, 'key': key[:80], 't': title[:300], 'b': body, 'u': (source_url or None) and source_url[:600],
                      'p': json.dumps(proposed, ensure_ascii=False) if proposed is not None else None}).first()
    db.commit()
    if new:
        _tell_admins(db, title, body)
    return new is not None


def ask_ai(today: date, since: date, current: list, post=None) -> dict | None:
    """One question to the AI with web search; its JSON answer, or None. `post` replaces the HTTP call in tests."""
    body = {'model': os.environ.get('NUQATI_BAN_WATCH_MODEL', 'claude-sonnet-5-5'), 'max_tokens': 4000,
            'tools': [{'type': 'web_search_20250305', 'name': 'web_search', 'max_uses': 6}],
            'messages': [{'role': 'user', 'content': watch.prompt(today, since, current)}]}
    if post is None:
        import httpx

        def post(payload):
            reply = httpx.post(API_URL, json=payload, timeout=180, headers={'x-api-key': api_key(), 'anthropic-version': '2023-06-01'})
            reply.raise_for_status()
            return reply.json()
    answer = post(body)
    texts = [part.get('text', '') for part in answer.get('content', []) if part.get('type') == 'text']
    return watch.parse_answer(texts[-1] if texts else '')


def check_now(db: Session, now: datetime | None = None, post=None) -> str:
    """Asks for new Muroor announcements and files a proposal when their times differ. Returns what happened, for the log."""
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(bans.RIYADH).date()
    last = _last_check(db)
    since = (last.astimezone(bans.RIYADH).date() if last else today - timedelta(days=120)) - timedelta(days=3)
    current = national(db)
    data = ask_ai(today, since, current, post=post)
    if not data or not data.get('found'):
        return 'nothing new'
    areas = {}
    for rule in current:
        areas.setdefault(rule.get('group'), rule.get('area'))
    for group in ('riyadh', 'jeddah', 'eastern'):
        areas.setdefault(group, bans._box(group))
    proposed = watch.proposed_rules(data, areas)
    if not proposed:
        return 'announcement found but no rule could be read'
    change = watch.what_changes(current, proposed)
    if not change['new']:
        return 'announcement matches our rules'
    summary = '\n'.join(filter(None, [data.get('summary_en'), data.get('summary_ar'), f"Source: {data.get('source_url') or '-'}",
                                      f"{len(change['new'])} new rule(s); {len(change['replaced'])} of ours would be turned off."]))
    filed = _file(db, 'proposal', 'proposal-' + watch.fingerprint(change['new']), f"New truck ban times from Muroor: {data.get('source_title') or 'announcement'}",
                  summary, data.get('source_url'), {'new': change['new'], 'replaced': [r['id'] for r in change['replaced']],
                                                    'published': data.get('published')})
    return 'proposal filed' if filed else 'proposal already filed'


def run_ban_watch(db: Session, now: datetime | None = None, post=None) -> int:
    """Called by the monitor: the reminders due today (daytime in Riyadh), then the watcher when it is due and an AI key is set."""
    now = now or datetime.now(timezone.utc)
    local = now.astimezone(bans.RIYADH)
    filed = 0
    if 8 <= local.hour < 20:
        seasonal = [r for r in national(db) if r.get('seasonal')]
        for key, title, body in watch.reminders_due(local.date(), seasonal):
            filed += _file(db, 'reminder', key, title, body)
    if api_key() or post is not None:
        last = _last_check(db)
        if watch.watch_due(now, last) and _claim_check(db, now, last):
            try:
                log.info('NUQATI_TRUCK_BAN_WATCH %s', check_now(db, now, post=post))
            except Exception:
                log.exception('NUQATI_TRUCK_BAN_WATCH_FAILED')
    return filed


@app.get('/api/v1/fleet/truck-ban-updates')
def get_truck_ban_updates(db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin')
    rows = db.execute(text('''SELECT id, kind, title, body, source_url, proposed, status, created_at, decided_at FROM truck_ban_updates
                              WHERE status = 'open' OR created_at > now() - interval '60 days' ORDER BY created_at DESC LIMIT 50''')).mappings().all()
    last = _last_check(db)
    return {'configured': bool(api_key()), 'last_check': last.isoformat() if last else None, 'checking': _checking.locked(),
            'updates': [{**dict(r), 'proposed': _load(r['proposed']), 'created_at': r['created_at'].isoformat(),
                         'decided_at': r['decided_at'].isoformat() if r['decided_at'] else None} for r in rows]}


@app.post('/api/v1/fleet/truck-ban-updates/check', status_code=202)
def check_truck_ban_updates(user: User = Depends(current_user)):
    allow(user, 'super_admin')
    if not api_key():
        raise HTTPException(409, 'The watcher needs an AI key on the server (NUQATI_ANTHROPIC_API_KEY)')
    if not _checking.acquire(blocking=False):
        return {'checking': True}

    def run():
        from ..db import SessionLocal
        try:
            with SessionLocal() as session:
                now = datetime.now(timezone.utc)
                last = _last_check(session)
                _claim_check(session, now, last)
                log.info('NUQATI_TRUCK_BAN_WATCH (asked) %s', check_now(session, now))
        except Exception:
            log.exception('NUQATI_TRUCK_BAN_WATCH_FAILED')
        finally:
            _checking.release()
    threading.Thread(target=run, daemon=True).start()
    return {'checking': True}


def _update(db: Session, update_id: int):
    row = db.execute(text('SELECT id, kind, status, proposed, title FROM truck_ban_updates WHERE id = :i'), {'i': update_id}).mappings().first()
    if row is None:
        raise HTTPException(404, 'Update not found')
    if row['status'] != 'open':
        raise HTTPException(409, 'Already decided')
    return row


@app.post('/api/v1/fleet/truck-ban-updates/{update_id}/apply')
def apply_truck_ban_update(update_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin')
    row = _update(db, update_id)
    if row['kind'] != 'proposal':
        raise HTTPException(422, 'Only a proposal can be applied')
    proposed = _load(row['proposed']) or {}
    added = 0
    for rule in proposed.get('new') or []:
        try:
            base = bans.clean_rule(rule)
        except bans.BanError:
            continue
        for vehicle_class in bans.TRUCK_CLASSES:
            db.execute(text('INSERT INTO truck_ban_rules (company_id, rule, updated_by) VALUES (NULL, CAST(:r AS jsonb), :u)'),
                       {'r': json.dumps({**base, 'vehicle_class': vehicle_class, 'cities': base.get('cities') or []}, ensure_ascii=False), 'u': user.id})
            added += 1
    # the rules replaced are turned off for both truck classes (the same ban has a copy per class)
    turned_off = 0
    for old_id in proposed.get('replaced') or []:
        old = db.execute(text('SELECT rule FROM truck_ban_rules WHERE id = :i AND company_id IS NULL'), {'i': old_id}).scalar()
        if old is None:
            continue
        sig = watch.signature(_load(old))
        for other_id, other in db.execute(text('SELECT id, rule FROM truck_ban_rules WHERE company_id IS NULL')).all():
            other = _load(other)
            if watch.signature(other) == sig and other.get('enabled', True):
                db.execute(text('UPDATE truck_ban_rules SET rule = CAST(:r AS jsonb), updated_by = :u, updated_at = now() WHERE id = :i'),
                           {'r': json.dumps({**other, 'enabled': False}, ensure_ascii=False), 'u': user.id, 'i': other_id})
                turned_off += 1
    db.execute(text("UPDATE truck_ban_updates SET status = 'applied', decided_by = :u, decided_at = now() WHERE id = :i"), {'u': user.id, 'i': update_id})
    audit(db, 'truck_ban.update_apply', actor=user, target_type='truck_ban_update', target_id=update_id, company_id=None,
          detail={'added': added, 'turned_off': turned_off})
    db.commit()
    return {'applied': True, 'added': added, 'turned_off': turned_off}


@app.post('/api/v1/fleet/truck-ban-updates/{update_id}/ignore')
def ignore_truck_ban_update(update_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    allow(user, 'super_admin')
    row = _update(db, update_id)
    status = 'ignored' if row['kind'] == 'proposal' else 'done'
    db.execute(text('UPDATE truck_ban_updates SET status = :s, decided_by = :u, decided_at = now() WHERE id = :i'), {'s': status, 'u': user.id, 'i': update_id})
    audit(db, 'truck_ban.update_close', actor=user, target_type='truck_ban_update', target_id=update_id, company_id=None, detail={'status': status})
    db.commit()
    return {'status': status}
