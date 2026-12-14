"""The Overview's "needs attention" strip and safety picture: the rules (app/overview_insights_logic.py) and the wiring read from
the source. No database needed; the route runs on a real database in test_overview_insights_postgres.py."""
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from app import overview_insights_logic as o

ROOT = Path(__file__).resolve().parent
ROUTES = (ROOT / "app" / "features" / "overview_insights.py").read_text(encoding="utf-8")
TODAY = date(2026, 12, 7)


def test_the_strip_lists_what_is_serious_first_and_leaves_out_what_is_zero():
    items = o.attention_items({'sos_open': 2, 'tickets_open': 5, 'tickets_overdue': 1, 'services_overdue': 0, 'services_due_soon': 3,
                               'documents_expired': 4, 'documents_expiring': 0})
    assert [(i['key'], i['count'], i['serious']) for i in items] == [('sos_open', 2, True), ('tickets_overdue', 1, True), ('documents_expired', 4, True),
                                                                      ('services_due_soon', 3, False), ('tickets_open', 4, False)]
    assert items[0]['page'] == 'sos-alerts' and items[-1]['page'] == 'assistance'
    assert o.attention_items({}) == [] and o.attention_items({'tickets_open': 2, 'tickets_overdue': 2}) == [{'key': 'tickets_overdue', 'count': 2, 'page': 'assistance', 'serious': True}]


def test_eight_weeks_that_end_today():
    starts = o.week_starts(TODAY)
    assert len(starts) == 8 and starts[-1] == date(2026, 12, 1) and starts[0] == date(2026, 10, 13)
    assert all((b - a).days == 7 for a, b in zip(starts, starts[1:]))
    # the 28 days before the last 28 start where the trend starts
    assert (TODAY - starts[0]).days == 55


def test_a_moment_belongs_to_its_riyadh_day():
    assert o.in_days(datetime(2026, 12, 6, 21, 30, tzinfo=timezone.utc), TODAY, 1) is True     # 00:30 on the 7th in Riyadh
    assert o.in_days(datetime(2026, 12, 6, 20, 59, tzinfo=timezone.utc), TODAY, 1) is False
    assert o.in_days(datetime(2026, 12, 7, 12, 0), date(2026, 12, 1), 7) is True, "a time without a zone is UTC"
    assert o.in_days(datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc), date(2026, 12, 1), 7) is False


def test_change_against_the_period_before():
    assert o.change(88, 84) == 4 and o.change(80, 86.5) == -6.5 and o.change(None, 80) is None and o.change(80, None) is None


def test_the_target_is_a_whole_number_from_50_to_100_or_none():
    assert o.clean_target(90) == 90 and o.clean_target('85') == 85 and o.clean_target(None) is None and o.clean_target('') is None
    for bad in (49, 101, 'high', True, 3.7e9):
        with pytest.raises(ValueError):
            o.clean_target(bad)


def test_best_and_weakest_never_share_a_driver():
    rows = [{'driver_id': i, 'driver_name': f'D{i}', 'score': score, 'distance_km': km} for i, (score, km) in enumerate(
        [(95, 100), (95, 300), (60, 50), (None, 5), (82, 80), (70, 90), (99, 40), (88, 60)])]
    picked = o.pick_drivers(rows, size=3)
    assert [r['driver_id'] for r in picked['best']] == [6, 1, 0], "the higher score first; at the same score, more distance"
    assert [r['driver_id'] for r in picked['weakest']] == [2, 5, 4]
    assert picked['scored'] == 7 and picked['unscored'] == 1
    few = o.pick_drivers(rows[:3], size=5)
    assert len(few['best']) == 3 and few['weakest'] == [], "with few drivers nobody is named weakest who is also among the best"
    assert o.pick_drivers([]) == {'best': [], 'weakest': [], 'scored': 0, 'unscored': 0}


def test_the_behaviour_that_costs_most_is_first():
    rows = o.behaviour_rows({'speeding': 10, 'harsh_braking': 4, 'harsh_cornering': 0, 'excessive_speeding': 1}, {'speeding': 6.2, 'harsh_braking': 8.0, 'excessive_speeding': 1.5})
    assert [(r['kind'], r['events'], r['points']) for r in rows] == [('harsh_braking', 4, 8.0), ('speeding', 10, 6.2), ('excessive_speeding', 1, 1.5)]
    by_count = o.behaviour_rows({'speeding': 2, 'harsh_braking': 9, 'excessive_harsh_braking': 3}, {})
    assert [r['kind'] for r in by_count] == ['harsh_braking', 'excessive_harsh_braking', 'speeding'] and by_count[0]['points'] is None
    assert o.behaviour_rows({}, None) == []


def test_the_route_reads_one_company_uses_the_companys_own_score_and_changes_nothing():
    read = ROUTES.split("def overview_insights")[1].split("@app.put")[0]
    assert "cid = _company(db, user, company_id, *READERS)" in read
    assert "calculate_safety_score(events, km, policy, limits, db=db, trips=trips, flexible_policy=flexible)" in ROUTES, "the same score as everywhere else"
    assert "Trip.status == 'completed', REAL_TRIP" in read, "passenger trips are not driving"
    assert "db.commit()" not in read and "db.add(" not in read
    for table in ("sos_alerts", "workshop_assistance_requests", "fleet_documents"):
        assert f"FROM {table} WHERE company_id = :c" in ROUTES, table


def test_the_target_is_set_by_managers_and_recorded():
    save = ROUTES.split("def save_safety_target")[1]
    assert "_company(db, user, payload.company_id, 'super_admin', 'company_admin', 'fleet_manager')" in save
    assert "audit(db, 'overview.safety_target'" in save and "f'safety_target:{cid}'" in save


def test_the_dashboard_shows_the_strip_first_on_the_overview():
    web = ROOT.parent / "web" / "src"
    app = (web / "App.tsx").read_text(encoding="utf-8")
    page = app.split("{tab==='overview' && <>")[1]
    # December 2026: the owner put the band with the live motion first, what needs attention right under it
    assert page.index("<OverviewHero lang={lang}") < page.index("<OverviewInsights key={activeCompanyId}"), "the band with the live motion comes first"
    assert "canOpen={page=>Boolean(document.querySelector(`[data-nav=\"${page}\"]`))}" in page, "a line opens its page only for someone who has that page"
    view = (web / "OverviewInsights.tsx").read_text(encoding="utf-8")
    assert "`/api/v1/fleet/overview/insights${query}`" in view and "'/api/v1/fleet/overview/safety-target',{method:'PUT'" in view
    assert "{data.can_set_target&&<button" in view, "only someone who may set the target sees the button"
    assert "window.setInterval(()=>void read(),120000)" in view and "window.clearInterval(timer)" in view, "it stays current without a reload, and stops when the page is left"
    assert "localStorage" not in view and "dangerouslySetInnerHTML" not in view
    ui = (web / "overviewInsightsUi.ts").read_text(encoding="utf-8")
    for key, _page, _serious in o.ATTENTION:
        assert f"{key}:[" in ui, key
    for kind in o.BEHAVIOURS:
        assert f"{kind}:[" in ui, kind
    for _key, page_id, _serious in o.ATTENTION:
        assert f"{{id:'{page_id}'," in app, f"{page_id} is a page of the side menu"
