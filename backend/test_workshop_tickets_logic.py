"""Workshop requests as tickets: the rules (app/workshop_tickets_logic.py) and the wiring read from the source. No database needed;
the routes run on a real database in test_workshop_tickets_postgres.py."""
from datetime import date
from pathlib import Path

from app import workshop_tickets_logic as t

ROOT = Path(__file__).resolve().parent
APP = ROOT / "app"
ROUTES = (APP / "features" / "assistance.py").read_text(encoding="utf-8")
TODAY = date(2026, 12, 7)


def test_the_seven_states_stay_and_two_of_them_close_a_ticket():
    assert t.STATUSES == ('new', 'assigned', 'in_progress', 'awaiting_parts', 'at_workshop', 'resolved', 'cancelled')
    assert t.CLOSED == ('resolved', 'cancelled') and set(t.STATUS_WORDS) == set(t.STATUSES)
    for english, arabic in t.STATUS_WORDS.values():
        assert english and arabic and english != arabic


def test_priority_sets_the_due_day():
    assert t.default_priority('towing') == 'high' and t.default_priority('mechanic') == 'medium'
    assert [t.due_for(p, TODAY).isoformat() for p in t.PRIORITIES] == ['2026-12-07', '2026-12-08', '2026-12-10', '2026-12-14']


def test_overdue_is_an_open_ticket_past_its_day():
    assert t.is_overdue('in_progress', date(2026, 12, 6), TODAY) is True
    assert t.is_overdue('in_progress', TODAY, TODAY) is False, "the due day itself is not late"
    assert t.is_overdue('resolved', date(2026, 12, 1), TODAY) is False and t.is_overdue('cancelled', date(2026, 12, 1), TODAY) is False
    assert t.is_overdue('new', None, TODAY) is False


def test_the_timeline_gets_one_line_for_each_thing_that_changed():
    before = {'status': 'new', 'priority': 'medium', 'assignee': '', 'due_on': date(2026, 12, 10), 'cost': None}
    assert t.changes(before, dict(before)) == []
    after = {'status': 'assigned', 'priority': 'high', 'assignee': 'Khalid (mechanic)', 'due_on': date(2026, 12, 8), 'cost': 350.0}
    assert t.changes(before, after) == [('status', 'new', 'assigned'), ('priority', 'medium', 'high'), ('assign', '', 'Khalid (mechanic)'),
                                        ('due', '2026-12-10', '2026-12-08'), ('cost', '', '350.0')]
    assert t.changes({**before, 'cost': 350}, {**before, 'cost': 350.00}) == [], "the same amount written differently is not a change"
    assert t.changes(before, {**before, 'due_on': None}) == [('due', '2026-12-10', '')]


def test_the_driver_is_told_in_both_languages():
    title, body = t.driver_notice(12, 'at_workshop', 'Bring the vehicle at 4 pm')
    assert 'Workshop request #12: At workshop' in title and 'في الورشة' in title
    assert body.index('is now: At workshop.') < body.index('Note: Bring the vehicle at 4 pm') < body.index('طلب الورشة رقم 12') < body.index('ملاحظة: Bring')
    assert 'Note' not in t.driver_notice(12, 'resolved')[1]


def test_the_counters_of_the_page():
    rows = [{'status': 'new', 'due_on': date(2026, 12, 1)}, {'status': 'in_progress', 'due_on': date(2026, 12, 20)}, {'status': 'resolved', 'due_on': date(2026, 12, 1)},
            {'status': 'awaiting_parts', 'due_on': None}]
    counted = t.counters(rows, TODAY)
    assert (counted['open'], counted['overdue'], counted['new'], counted['resolved'], counted['at_workshop']) == (3, 1, 1, 1, 0)


def test_text_is_tidied():
    assert t.clean('  Al-Riadah   workshop ') == 'Al-Riadah workshop' and t.clean(None) == '' and len(t.clean('x' * 500)) == t.TEXT_MAX


def test_an_earlier_caller_that_sends_only_state_and_note_still_works():
    model = ROUTES.split("class AssistanceUpdate(BaseModel):")[1].split("class TicketCreate")[0]
    for field in ("priority: str | None = None", "assignee: str | None", "due_on: date | None = None", "cost: float | None"):
        assert field in model, field
    update = ROUTES.split("def update_assistance_request")[1].split("def _own_ticket")[0]
    assert "payload.priority if payload.priority is not None else before['priority']" in update, "left out = unchanged"
    assert "allow(user,*tickets.MANAGERS)" in update and "scope(user,company)" in update


def test_every_change_is_on_the_timeline_and_the_driver_is_told_of_a_new_state():
    update = ROUTES.split("def update_assistance_request")[1].split("def _own_ticket")[0]
    assert "changed=tickets.changes(dict(before),after)" in update and "_event(db,request_id,company,user,kind,old,new" in update
    assert "resolved_at=CASE WHEN :status IN ('resolved','cancelled') THEN COALESCE(resolved_at,CURRENT_TIMESTAMP) ELSE NULL END" in update
    assert "if before['status']!=payload.status:\n        _tell_driver(" in update
    tell = ROUTES.split("def _tell_driver")[1].split("@app.")[0]
    assert "except Exception:" in tell and "reachable_drivers(db,company_id)" in tell, "a failed message never undoes the save"
    created = ROUTES.split("def create_assistance")[1].split("@app.get('/api/v1/mobile/assistance/requests')")[0]
    assert "tickets.default_priority(payload.category)" in created and "'opened','new'" in created, "a driver's request is a ticket from the start"


def test_a_manager_opens_a_ticket_for_a_vehicle_of_his_company_once_per_reminder():
    opened = ROUTES.split("def open_assistance_ticket")[1]
    assert "allow(user,*tickets.MANAGERS)" in opened and "scope(user,vehicle.company_id)" in opened
    assert "driver.company_id!=vehicle.company_id" in opened
    assert "This vehicle has no driver: choose the driver the ticket is for" in opened
    assert "'This reminder already has an open ticket'" in opened and "AND vehicle_id=:v AND company_id=:c" in opened
    for action in ("assistance.update", "assistance.note", "assistance.open"):
        assert f"audit(db,'{action}'" in ROUTES, action


def test_the_migration_adds_and_changes_nothing_that_exists():
    migration = (APP / "migrations" / "versions" / "0024_workshop_tickets.py").read_text(encoding="utf-8")
    assert 'revision = "0024"' in migration and 'down_revision = "0023"' in migration
    assert "ALTER COLUMN" not in migration and migration.count("ADD COLUMN") == 9
    assert "ADD COLUMN priority varchar(8) NOT NULL DEFAULT 'medium'" in migration
    assert "REFERENCES workshop_assistance_requests(id) ON DELETE CASCADE" in migration
    purge = (APP / "features" / "admin_records.py").read_text(encoding="utf-8")
    assert purge.index("DELETE FROM workshop_ticket_events WHERE company_id") < purge.index("DELETE FROM workshop_assistance_requests WHERE company_id")


def test_the_dashboard_has_the_ticket_desk():
    web = ROOT.parent / "web" / "src"
    app = (web / "App.tsx").read_text(encoding="utf-8")
    assert "{assistanceSection==='requests'&&<WorkshopTickets key={assistCompany}" in app
    assert "canManage={['super_admin','workshop_staff','company_admin','fleet_manager'].includes(me.role)}" in app
    assert "{assistanceSection==='contacts'&&me.role==='super_admin'&&" in app, "the workshop phone numbers stay the Super Admin's"
    page = (web / "WorkshopTickets.tsx").read_text(encoding="utf-8")
    for call in ("`/api/v1/workshop/assistance/requests?${query}`", "`/api/v1/workshop/assistance/requests/${openId}/events`",
                 "`/api/v1/workshop/assistance/requests/${opened.id}`,{method:'PATCH'", "`/api/v1/workshop/assistance/requests/${opened.id}/notes`,{method:'POST'",
                 "'/api/v1/workshop/assistance/requests',{method:'POST'"):
        assert call in page, call
    assert "if(edit.due)body.due_on=edit.due;else body.clear_due=true;" in page, "an emptied due day is cleared, not ignored"
    assert page.count("disabled={!canManage}") >= 6 and "{canManage&&!draft&&<button" in page, "someone who only reads changes nothing"
    assert 'rel="noreferrer"' in page and "localStorage" not in page and "dangerouslySetInnerHTML" not in page
    ui = (web / "workshopTicketsUi.ts").read_text(encoding="utf-8")
    for word in t.STATUSES + t.PRIORITIES:
        assert f"{word}:[" in ui or f"'{word}'" in ui, word
    reminders = (web / "ServiceReminders.tsx").read_text(encoding="utf-8")
    assert "reminder_id:item.id" in reminders and "...((item.status==='OVERDUE'||item.status==='DUE_SOON')?[{id:'ticket'" in reminders, "a due reminder can be sent to the workshop"
