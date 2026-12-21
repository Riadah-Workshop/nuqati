"""Company features of the driver app: the rules, the routes' guards, and the dashboard's list. No database needed."""
import json
import re
from pathlib import Path

from app import company_features_logic as r

ROOT = Path(__file__).resolve().parents[1]
ROUTES = (ROOT / "backend" / "app" / "features" / "company_features.py").read_text(encoding="utf-8")
ME = (ROOT / "backend" / "app" / "features" / "driver_accounts.py").read_text(encoding="utf-8")
WEB = (ROOT / "web" / "src" / "companyFeaturesUi.ts").read_text(encoding="utf-8")
APP_TSX = (ROOT / "web" / "src" / "App.tsx").read_text(encoding="utf-8")

TEN = ('passenger_mode', 'workshop_help', 'vehicle_cleaning', 'vehicle_handover', 'maintenance', 'documents', 'messages', 'awards', 'driving_coach',
       'emergency_numbers')


def test_the_features_and_everything_is_on_until_turned_off():
    assert r.FEATURE_KEYS == TEN
    assert r.all_on() == {key: True for key in TEN}
    assert r.from_stored('') == r.all_on() and r.from_stored(None) == r.all_on(), "a company never set up"
    assert r.from_stored('not json') == r.all_on() and r.from_stored('[1, 2]') == r.all_on(), "a value that cannot be read hides nothing"
    assert [item['key'] for item in r.catalogue()] == list(TEN)
    assert all(item['name_en'] and item['name_ar'] and item['hides'] for item in r.catalogue())


def test_only_a_real_false_turns_a_feature_off():
    got = r.normalize({'messages': False, 'awards': 0, 'documents': None, 'maintenance': 'false', 'something_else': False})
    assert [key for key, on in got.items() if not on] == ['messages']
    assert set(got) == set(TEN), "unknown keys are dropped, missing ones are on"
    assert r.normalize(None) == r.all_on() and r.normalize([]) == r.all_on()


def test_what_is_stored_reads_back_the_same_and_a_feature_added_later_is_on():
    chosen = {**r.all_on(), 'vehicle_cleaning': False, 'passenger_mode': False}
    assert r.from_stored(r.to_stored(chosen)) == chosen
    older = json.dumps({'vehicle_cleaning': False})   # stored before the other features existed
    assert r.from_stored(older) == {**r.all_on(), 'vehicle_cleaning': False}
    assert r.setting_key(7) == 'company_app_features:7'


def test_what_the_dashboard_may_send():
    assert r.problem({'messages': False}) == '' and r.problem({}) == '' and r.problem(r.all_on()) == ''
    assert r.problem(['messages']) == 'Send the features as a list of on / off switches'
    assert r.problem({'gps': False}) == 'Unknown feature: gps'
    assert r.problem({'messages': 'off'}) == 'Each feature is either on (true) or off (false)'
    assert r.problem({'messages': 0}) == 'Each feature is either on (true) or off (false)'


def test_the_audit_record_says_only_what_moved():
    before = r.all_on()
    after = {**before, 'awards': False, 'messages': False}
    assert r.changed(before, after) == {'messages': False, 'awards': False}
    assert r.changed(after, {**after, 'awards': True}) == {'awards': True}
    assert r.changed(before, before) == {}


def test_the_super_admin_changes_them_and_a_company_admin_only_the_emergency_numbers_of_his_own_company():
    put = ROUTES[ROUTES.index("def put_company_app_features("):]
    assert put.index("allow(user, 'super_admin', 'company_admin')") < put.index("scope(user, company_id)") < put.index("db.add(AppSetting(")
    # the owner, 2026-12-21: the company's admin controls the emergency numbers himself; everything else stays with the Super Admin
    assert r.COMPANY_ADMIN_KEYS == ('emergency_numbers',)
    gate = "if user.role == 'company_admin':"
    assert put.index(gate) < put.index("raise HTTPException(403, refused)") < put.index("before = company_app_features(db, company_id)")
    assert "refused = rules.company_admin_problem(payload.features, payload.score_period)" in put
    assert r.company_admin_problem({'emergency_numbers': False}) == ''
    assert r.company_admin_problem({'emergency_numbers': True}) == ''
    for other in ({'messages': False}, {'emergency_numbers': False, 'awards': False}, dict.fromkeys(TEN, True)):
        assert 'Emergency numbers' in r.company_admin_problem(other), other
    assert r.company_admin_problem({}) != '' and r.company_admin_problem(None) != ''
    assert 'Super Admin' in r.company_admin_problem({'emergency_numbers': False}, 'monthly'), "the score period is not his"
    assert "'company_admin_keys': list(rules.COMPANY_ADMIN_KEYS)" in ROUTES, "the dashboard draws the switches the server names"
    assert "audit(db, 'company.app_features_update'" in put and "'changed': rules.changed(before, after)" in put
    assert "rules.normalize({**before, **payload.features})" in put, "a switch that is not sent keeps its value"
    get = ROUTES[ROUTES.index("def get_company_app_features("):ROUTES.index("@app.put(")]
    assert "scope(user, company_id)" in get, "a company account reads its own company only"
    # a custom role can read /api/v1/companies but never change it
    access = (ROOT / "backend" / "app" / "access_control.py").read_text(encoding="utf-8")
    assert "READ_ONLY = ('/api/v1/companies'," in access


def test_the_app_is_told_its_companys_switches_when_it_asks_who_it_is():
    me = ME[ME.index("@app.get('/api/v1/mobile/me')"):ME.index("# Company driver-app logos")]
    assert "'features':company_app_features(db,d.company_id)" in me
    assert "'country':(getattr(db.get(Company,d.company_id),'country',None) or 'SA')" in me, "the app shows the company country's emergency numbers"
    assert "from .features import company_features" in (ROOT / "backend" / "app" / "main.py").read_text(encoding="utf-8")


def test_the_dashboard_has_the_same_features_in_the_same_order():
    keys = re.findall(r"^  (\w+): \['", WEB, re.M)
    assert tuple(keys) == TEN
    for key, (english, arabic, _hides) in r.FEATURES.items():
        assert f"  {key}: ['{english}', '{arabic}'," in WEB, key


def test_set_when_a_company_is_added_and_changed_later_in_its_editor():
    add = APP_TSX[APP_TSX.index("async function addCompany("):APP_TSX.index("await load(); setMessage(accountAddedMessage(companyType,lang)+featuresNote);")]
    assert add.index("request('/api/v1/companies',{method:'POST'") < add.index("request(`/api/v1/companies/${made.id}/app-features`,{method:'PUT'")
    assert "if(featuresOff(newCompanyFeatures).length||newCompanyPeriod!=='weekly'){" in add, "nothing is sent when everything is as a new company starts"
    assert "<FeatureSwitches lang={lang} value={newCompanyFeatures} onChange={setNewCompanyFeatures}/><ScorePeriodChoice lang={lang} value={newCompanyPeriod} onChange={setNewCompanyPeriod}/>" in APP_TSX
    assert "<CompanyAppFeatures key={'features-'+c.id} companyId={c.id} lang={lang} request={request}/>" in APP_TSX
    panel = (ROOT / "web" / "src" / "CompanyAppFeatures.tsx").read_text(encoding="utf-8")
    assert "`/api/v1/companies/${companyId}/app-features`, { method: 'PUT', body: JSON.stringify(featuresBody(draft, period)) }" in panel
    css = (ROOT / "web" / "src" / "company-features.css").read_text(encoding="utf-8")
    assert all(line.startswith(".nq-cf") for line in css.splitlines() if line and not line.startswith("/*"))


def test_the_score_period_is_weekly_until_the_super_admin_chooses_monthly():
    """The owner, 2026-12-10: the widgets show the weekly score; changeable from the dashboard "per company"."""
    assert r.SCORE_PERIODS == ('weekly', 'monthly') and r.DEFAULT_SCORE_PERIOD == 'weekly'
    assert r.clean_score_period(None) == 'weekly' and r.clean_score_period('') == 'weekly' and r.clean_score_period('yearly') == 'weekly'
    assert r.clean_score_period('monthly') == 'monthly'
    assert r.score_period_problem('weekly') == '' and r.score_period_problem('monthly') == ''
    assert 'weekly' in r.score_period_problem('daily') and r.score_period_problem(None) != ''
    assert r.score_period_key(7) == 'company_score_period:7'
    put = ROUTES[ROUTES.index("def put_company_app_features("):]
    assert put.index("allow(user, 'super_admin', 'company_admin')") < put.index("rules.score_period_problem(payload.score_period)") < put.index("detail['score_period'] = payload.score_period")
    assert "if payload.score_period is not None and payload.score_period != period:" in put, "not sent: it stays as it is"
    scoring = (ROOT / "backend" / "app" / "features" / "scoring.py").read_text(encoding="utf-8")
    assert "period=company_score_period(db,d.company_id)" in scoring
    web = (ROOT / "web" / "src" / "companyFeaturesUi.ts").read_text(encoding="utf-8")
    assert "export const SCORE_PERIODS: ScorePeriod[] = ['weekly', 'monthly'];" in web
