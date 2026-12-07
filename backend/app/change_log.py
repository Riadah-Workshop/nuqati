"""Change log: tells the database who is making the changes of a request, and reads the log back.

The log itself is written by database triggers (migrations/versions/0017_change_log.sql), so it covers every way a row can change.
A trigger cannot know which signed-in account sent the request, so the API states it at the start of every transaction of the request:
two transaction-local settings (`nuqati.actor_id`, `nuqati.actor_label`) that the trigger copies into the row. Transaction-local on
purpose: connections are shared through a pool, and a setting that outlived its transaction would put one person's name on the next
person's change.

Not stated for the phone's high-volume uploads (GPS samples, heartbeats and similar): they write only tables that are not logged, and
one more statement per upload would be paid thousands of times a minute for nothing.
"""
import re
from datetime import datetime

from sqlalchemy import event, text
from sqlalchemy.orm import Session

ACTOR_KEY = 'change_log_actor'
_STATE_ACTOR = text("SELECT set_config('nuqati.actor_id', :actor_id, true), set_config('nuqati.actor_label', :actor_label, true)")
# The phone's uploads that only write unlogged tables (see the module text).
_UPLOADS = re.compile(r'^/api/v1/mobile/(trips/\d+/(sample|samples|safety-event)|tracking-heartbeat|lifecycle-event|notification-evidence'
                      r'|privacy-evidence|safety-observation|diagnostics|live-position-reply)/?$')


def actor_label(user) -> str:
    return f"{(getattr(user, 'full_name', '') or getattr(user, 'email', '') or '').strip()} · {getattr(user, 'role', '')}"[:200]


def remember_actor(db, user, request=None) -> None:
    """Called once per request, when the signed-in account is known (auth.current_user)."""
    if db is None or not hasattr(db, 'info') or getattr(user, 'id', None) is None:
        return
    if request is not None and _UPLOADS.match(getattr(getattr(request, 'url', None), 'path', '') or ''):
        return
    actor = (str(int(user.id)), actor_label(user))
    by = getattr(user, 'impersonator', None)
    if by is not None and getattr(by, 'id', None) is not None:
        # a Super Admin signed in as this user: the change is his, and the label says for whom
        from .impersonation import label
        actor = (str(int(by.id)), label(actor_label(by), actor_label(user)))
    db.info[ACTOR_KEY] = actor
    # Finding out who is signed in has already opened this request's first transaction, so `after_begin` below will not run for it:
    # state the account for that transaction now. Later transactions of the request are covered by `after_begin`.
    try:
        open_on_postgres = db.in_transaction() and db.get_bind().dialect.name == 'postgresql'
    except Exception:  # a stand-in session in a unit test
        open_on_postgres = False
    if open_on_postgres:
        db.execute(_STATE_ACTOR, {'actor_id': actor[0], 'actor_label': actor[1]})


@event.listens_for(Session, 'after_begin')
def _state_actor(session, transaction, connection):
    actor = session.info.get(ACTOR_KEY)
    if actor and connection.dialect.name == 'postgresql':
        connection.execute(_STATE_ACTOR, {'actor_id': actor[0], 'actor_label': actor[1]})


def erase_company(db, company_id: int) -> int:
    """For the permanent deletion of a company: removes the company's rows from the log and keeps the rest of the current transaction
    (the deletion itself) out of it, so nothing of the company survives in the log of its own deletion. The deletion stays on record
    in `company_delete_audit` and the security audit. Returns the number of log rows removed."""
    if db.get_bind().dialect.name != 'postgresql':
        return 0
    db.execute(text("SELECT set_config('nuqati.change_log_off', 'on', true), set_config('nuqati.change_log_prune', 'on', true)"))
    return db.execute(text('DELETE FROM change_log WHERE company_id = :cid'), {'cid': company_id}).rowcount or 0


# ---- reading ---------------------------------------------------------------------------------------------------------------------------

ACTIONS = ('INSERT', 'UPDATE', 'DELETE')
_TABLE_NAME = re.compile(r'^[a-z_]{1,64}$')


def read(db, *, company_id: int | None, platform_rows: bool, table: str | None = None, row_id: str | None = None,
         action: str | None = None, actor_user_id: int | None = None, since: datetime | None = None, until: datetime | None = None,
         search: str | None = None, limit: int = 100, offset: int = 0) -> list[dict]:
    """Newest first. `company_id` limits the rows to one company (None = every company); `platform_rows` adds the rows that belong to
    no company (platform settings, platform accounts)."""
    predicates, args = [], {'limit': limit, 'offset': offset}
    if company_id is not None:
        predicates.append('(l.company_id = :cid' + (' OR l.company_id IS NULL)' if platform_rows else ')'))
        args['cid'] = company_id
    elif not platform_rows:
        predicates.append('l.company_id IS NOT NULL')
    if table:
        predicates.append('l.table_name = :table'); args['table'] = table
    if row_id:
        predicates.append('l.row_id = :row_id'); args['row_id'] = row_id
    if action:
        predicates.append('l.action = :action'); args['action'] = action
    if actor_user_id is not None:
        predicates.append('l.actor_user_id = :actor'); args['actor'] = actor_user_id
    if since is not None:
        predicates.append('l.changed_at >= :since'); args['since'] = since
    if until is not None:
        predicates.append('l.changed_at <= :until'); args['until'] = until
    if search:
        predicates.append("(l.actor_label ILIKE :q OR l.row_id ILIKE :q OR l.changes::text ILIKE :q)")
        args['q'] = '%' + search.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
    where = 'WHERE ' + ' AND '.join(predicates) if predicates else ''
    rows = db.execute(text(f"""SELECT l.id, l.changed_at, l.table_name, l.row_id, l.action, l.company_id, c.name AS company_name,
        l.actor_user_id, l.actor_label, l.db_role, l.changes
        FROM change_log l LEFT JOIN companies c ON c.id = l.company_id
        {where} ORDER BY l.id DESC LIMIT :limit OFFSET :offset"""), args).mappings().all()
    return [dict(row) for row in rows]


def logged_tables(db) -> list[str]:
    """The tables that carry the trigger right now."""
    return list(db.execute(text("""SELECT c.relname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid
        WHERE g.tgname = 'nuqati_change_log' ORDER BY c.relname""")).scalars())


def valid_table(name: str | None) -> bool:
    return name is None or bool(_TABLE_NAME.match(name))
