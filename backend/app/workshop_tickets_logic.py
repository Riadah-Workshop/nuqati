"""Workshop requests as tickets (December 2026): the rules that need no database (test_workshop_tickets_logic.py).

A request a driver sends from the app, or one a manager opens, is a ticket: it has a priority, someone it is assigned to, a day it
is due, and a timeline of everything that happened to it. The seven states are the ones the page always had.

    priority   critical, high, medium, low. A driver's towing request starts high, the others medium.
    due        set from the priority when the ticket is opened (critical: the same day; high: 1 day; medium: 3; low: 7); a manager
               can change it. A ticket that is still open after its due day is overdue.
    timeline   one line for the opening and one for every change (state, priority, assignee, due day, cost) and every note,
               with who did it and when. Lines are only added, never changed.

The routes are in features/assistance.py; the table is the one that existed (`workshop_assistance_requests`) with new columns."""
from datetime import date, timedelta

STATUSES = ('new', 'assigned', 'in_progress', 'awaiting_parts', 'at_workshop', 'resolved', 'cancelled')
CLOSED = ('resolved', 'cancelled')
PRIORITIES = ('critical', 'high', 'medium', 'low')
SLA_DAYS = {'critical': 0, 'high': 1, 'medium': 3, 'low': 7}
CATEGORIES = ('manager', 'mechanic', 'electrician', 'towing')
SOURCES = ('driver', 'manager', 'reminder')
MANAGERS = ('super_admin', 'workshop_staff', 'company_admin', 'fleet_manager')
TEXT_MAX = 120

STATUS_WORDS = {'new': ('New', 'جديد'), 'assigned': ('Assigned', 'تم الإسناد'), 'in_progress': ('In progress', 'قيد التنفيذ'),
                'awaiting_parts': ('Awaiting parts', 'بانتظار القطع'), 'at_workshop': ('At workshop', 'في الورشة'),
                'resolved': ('Resolved', 'تم الحل'), 'cancelled': ('Cancelled', 'ملغي')}


def default_priority(category: str) -> str:
    return 'high' if category == 'towing' else 'medium'


def due_for(priority: str, opened_on: date) -> date:
    return opened_on + timedelta(days=SLA_DAYS[priority])


def is_overdue(status: str, due_on, today: date) -> bool:
    return status not in CLOSED and due_on is not None and due_on < today


def clean(value, limit: int = TEXT_MAX) -> str:
    return ' '.join(str(value or '').split())[:limit]


def changes(before: dict, after: dict) -> list:
    """The timeline lines for one save: (kind, from, to) for each thing that differs. Values are compared as the words shown."""
    out = []
    for kind, key in (('status', 'status'), ('priority', 'priority'), ('assign', 'assignee'), ('due', 'due_on'), ('cost', 'cost')):
        old, new = before.get(key), after.get(key)
        old_text, new_text = ('' if old is None else str(old)), ('' if new is None else str(new))
        if kind == 'cost' and old is not None and new is not None and float(old) == float(new):
            continue
        if old_text != new_text:
            out.append((kind, old_text, new_text))
    return out


def driver_notice(ticket_id: int, status: str, note: str = '') -> tuple:
    """(title, body) of the message a driver gets when the state of his request changes: English, then Arabic."""
    english, arabic = STATUS_WORDS[status]
    title = f'Workshop request #{ticket_id}: {english} · طلب الورشة: {arabic}'
    lines = [f'Your workshop request #{ticket_id} is now: {english}.']
    if note:
        lines.append(f'Note: {note}')
    lines += ['', f'طلب الورشة رقم {ticket_id} أصبح: {arabic}.']
    if note:
        lines.append(f'ملاحظة: {note}')
    return title[:160], '\n'.join(lines)


def counters(tickets, today: date) -> dict:
    """What the top of the page counts. `tickets` are dicts with status and due_on."""
    out = {status: 0 for status in STATUSES}
    out.update(open=0, overdue=0)
    for ticket in tickets:
        out[ticket['status']] = out.get(ticket['status'], 0) + 1
        if ticket['status'] not in CLOSED:
            out['open'] += 1
        if is_overdue(ticket['status'], ticket.get('due_on'), today):
            out['overdue'] += 1
    return out
