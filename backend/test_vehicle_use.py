"""Vehicle use on the Overview (December 2026): used in the last 7 days, the idle list, the busiest three."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app import vehicle_use_logic as use

NOW = datetime(2026, 12, 15, 9, 0, tzinfo=timezone.utc)
V = [{'id': i, 'plate': p, 'make_model': 'Hilux', 'driver': d} for i, p, d in
     [(1, 'AAA 1', 'Sara'), (2, 'BBB 2', None), (3, 'CCC 3', 'Omar'), (4, 'DDD 4', None), (5, 'EEE 5', 'Ali')]]


def test_a_vehicle_is_idle_after_seven_days_without_a_trip_and_never_used_ones_come_first():
    last = {1: NOW - timedelta(days=1), 2: NOW - timedelta(days=7, hours=1), 3: NOW - timedelta(days=6, hours=23), 4: NOW - timedelta(days=30)}
    out = use.summarise(V, last, {}, NOW)
    assert out['used'] == 2 and out['idle_count'] == 3 and out['used_pct'] == 40 and out['vehicle_count'] == 5
    assert [r['plate'] for r in out['idle']] == ['EEE 5', 'DDD 4', 'BBB 2'], 'never used first, then the longest idle'
    assert out['idle'][0]['days_idle'] is None and out['idle'][0]['last_trip_at'] is None
    assert out['idle'][1]['days_idle'] == 30 and out['idle'][2]['days_idle'] == 7 and out['idle'][2]['driver'] is None


def test_the_busiest_three_by_distance_and_an_empty_fleet():
    recent = {1: (420.5, 9), 2: (0, 1), 3: (980.25, 12), 4: (55, 2), 5: (300, 4)}
    out = use.summarise(V, {i: NOW for i in range(1, 6)}, recent, NOW)
    assert [(r['plate'], r['km']) for r in out['busiest']] == [('CCC 3', 980.2), ('AAA 1', 420.5), ('EEE 5', 300)]
    empty = use.summarise([], {}, {}, NOW)
    assert empty['used_pct'] == 0 and empty['idle'] == [] and empty['busiest'] == []


def test_the_idle_list_is_capped_and_the_route_is_company_scoped():
    many = [{'id': i, 'plate': f'P{i:02d}', 'driver': None} for i in range(20)]
    assert len(use.summarise(many, {}, {}, NOW)['idle']) == use.IDLE_LIST_MAX and use.summarise(many, {}, {}, NOW)['idle_count'] == 20
    route = (Path(__file__).resolve().parent / 'app' / 'features' / 'fleet_overview.py').read_text(encoding='utf-8').split("'/api/v1/fleet/overview/vehicle-use'")[1]
    assert 'company_id = _overview_company_scope(user, company_id)' in route and 'REAL_TRIP' in route, 'own company only; passenger trips are not vehicle use'


def test_the_overview_puts_the_band_first_and_drops_the_charts_the_owner_found_useless():
    web = Path(__file__).resolve().parent.parent / 'web' / 'src'
    page = (web / 'App.tsx').read_text(encoding='utf-8').split("{tab==='overview' && <>")[1].split("{tab==='vehicles'")[0]
    assert page.index('<OverviewHero lang={lang}') < page.index('<OverviewInsights key={activeCompanyId}')
    for gone in ("showOverviewWidget('activity')", "showOverviewWidget('utilization')", "showOverviewWidget('vehicleTrips')", "showOverviewWidget('motion')"):
        assert gone not in page, gone
    assert "showOverviewWidget('vehicleUse')&&<VehicleUseCard" in page
    hero = (web / 'OverviewHero.tsx').read_text(encoding='utf-8')
    assert "'/api/v1/fleet/overview/vehicle-use${q}'" not in hero and '`/api/v1/fleet/overview/vehicle-use${q}`' in hero
    assert 'Smarter Driving. Safer Behavior. Better Fleet Performance.' in hero and 'By Al-Riadah Workshop' in hero
    css = (web / 'overview-hero.css').read_text(encoding='utf-8')
    assert '@media (prefers-reduced-motion:reduce)' in css, 'motion stops for people who ask for less'


def test_parked_workshop_inactive_and_accident_vehicles_are_counted_by_status_not_listed_idle():
    rows = [{'id': i, 'plate': f'P{i}', 'status': s} for i, s in enumerate(['active', 'parked', 'in_workshop', 'inactive', 'accident', None])]
    out = use.summarise(rows, {}, {}, NOW)
    assert [r['plate'] for r in out['idle']] == ['P0', 'P5'] and out['idle_count'] == 2
    assert out['by_status'] == {'active': 2, 'parked': 1, 'in_workshop': 1, 'accident': 1, 'inactive': 1}
