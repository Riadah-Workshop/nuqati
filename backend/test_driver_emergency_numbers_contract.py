"""Emergency numbers in the driver app (the owner, 2026-12-21: "add the emergency numbers in Saudi Arabia to the driver app for quick
access ... optional in the app in case it is not wanted"). Read from the source; the helpers and the sheet run in
driver_app/test/driver_help_test.dart, the switch on the server in test_company_features_logic.py / test_company_features_postgres.py."""
import re
from pathlib import Path

from app import company_features_logic as rules

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "driver_app" / "main.dart").read_text(encoding="utf-8")
HELP = (ROOT / "driver_app" / "nuqati_driver_help.dart").read_text(encoding="utf-8")
ADAPTIVE = (ROOT / "driver_app" / "nuqati_adaptive.dart").read_text(encoding="utf-8")
ME = (ROOT / "backend" / "app" / "features" / "driver_accounts.py").read_text(encoding="utf-8")

# The Kingdom's public numbers (CST numbering plan and stc's emergency numbers page, read on 21 December 2026).
SAUDI = {'unified': '911', 'police': '999', 'ambulance': '997', 'civil_defence': '998', 'traffic': '993', 'road_security': '996', 'najm': '920000560'}


def test_the_company_can_turn_it_off_and_it_is_on_until_then():
    assert 'emergency_numbers' in rules.FEATURE_KEYS
    assert rules.all_on()['emergency_numbers'] is True
    assert rules.normalize({'emergency_numbers': False})['emergency_numbers'] is False
    english, arabic, _hides = rules.FEATURES['emergency_numbers']
    assert (english, arabic) == ('Emergency numbers', 'أرقام الطوارئ')


def test_the_saudi_numbers_are_written_in_the_app_so_they_work_with_no_internet():
    block = HELP[HELP.index("const Map<String, List<NuqatiEmergencyNumber>> nuqatiEmergencyByCountry = {"):HELP.index("List<NuqatiEmergencyNumber> nuqatiEmergencyNumbers(")]
    assert dict(re.findall(r"NuqatiEmergencyNumber\('(\w+)', '(\d+)',", block)) == SAUDI
    assert re.findall(r"^  '(\w\w)': \[", block, re.M) == ['SA'], "a country is added only with its own checked numbers"
    assert "return nuqatiEmergencyByCountry[code] ?? const <NuqatiEmergencyNumber>[];" in HELP, "no list for another country: no number is better than a wrong one"
    for kind in SAUDI:
        assert f"'{kind}' => Icons." in ADAPTIVE, kind


def test_the_button_is_in_the_title_bar_of_every_signed_in_page_and_follows_the_switch_and_the_country():
    bar = MAIN[MAIN.index(" @override Widget build(BuildContext context)=>Scaffold("):MAIN.index(" bottomNavigationBar:token.isEmpty||isPassenger?null:")]
    assert "actions:[if(emergencyShown)NuqatiEmergencyButton(key:const Key('emergency-numbers')," in bar
    assert bar.index("NuqatiEmergencyButton(") < bar.index("Icons.logout"), "before Log out"
    assert "bool get emergencyShown=>token.isNotEmpty&&featureOn('emergency_numbers')&&nuqatiEmergencyNumbers(companyCountry).isNotEmpty;" in MAIN


def test_the_country_comes_with_who_am_i_is_kept_and_is_forgotten_at_sign_out():
    me = ME[ME.index("@app.get('/api/v1/mobile/me')"):ME.index("# Company driver-app logos")]
    assert "'country':(getattr(db.get(Company,d.company_id),'country',None) or 'SA')" in me
    assert MAIN.count("await applyCompanyCountry(me['country']);") == 2, "at sign-in and every two minutes"
    assert "await applyCompanyCountry(kept,store:false);" in MAIN, "a start with no internet"
    apply = MAIN[MAIN.index(" Future<void> applyCompanyCountry("):MAIN.index(" bool get emergencyShown")]
    assert "if(value is! String||value.trim().length!=2)return;" in apply, "a server not yet updated: Saudi Arabia"
    assert "'nuqati_app_features','nuqati_company_country'," in MAIN, "the next driver may be of a company in another country"


def test_a_press_opens_the_dialer_and_never_calls_by_itself():
    dial = MAIN[MAIN.index(" Future<void> dialEmergency("):MAIN.index(" Future<void> loadAccountKind() async {")]
    assert "launchUrl(Uri(scheme:'tel',path:digits),mode:LaunchMode.externalApplication)" in dial
    assert "Cannot open the dialer. Call $digits from your phone." in dial, "the number is still shown when the dialer cannot be opened"
    # no permission to place calls: the app can only hand the number to the phone's dialer
    for path in (ROOT / "driver_app").rglob("*"):
        if path.is_file() and path.suffix in {'.xml', '.py', '.kt', '.gradle', '.yml', '.yaml'}:
            assert "android.permission.CALL_PHONE" not in path.read_text(encoding="utf-8", errors="ignore"), path
    for workflow in (ROOT / ".github" / "workflows").glob("*.yml"):
        assert "android.permission.CALL_PHONE" not in workflow.read_text(encoding="utf-8"), workflow


def test_calling_for_help_during_a_trip_is_not_phone_use():
    assert "if(line.kind!='office')emergencyDialAt=DateTime.now();" in MAIN, "only the emergency numbers, never the office"
    judge = MAIN[MAIN.index(" Future<void> evaluatePhoneUse(double speed) async {"):MAIN.index(" final Map<String,bool> inCabActive={};")]
    quiet = "if(nuqatiEmergencyQuiet(emergencyDialAt,now)){phoneUseWatch.reset();inCab('phone_use',false,speed);return;}"
    assert quiet in judge and judge.index(quiet) < judge.index("invokeMethod<Map<dynamic,dynamic>>('phoneUseState')"), "before anything is counted or sounded"
    assert "const Duration nuqatiEmergencyQuietFor = Duration(minutes: 10);" in HELP


def test_the_office_is_listed_only_when_the_app_may_show_its_number():
    lines = MAIN[MAIN.index(" List<NuqatiEmergencyLine> emergencyLines(){"):MAIN.index(" Future<void> showEmergencyNumbers() async {")]
    assert "isPassenger?riderHome.officePhone:(featureOn('workshop_help')?assistContacts['manager']:'')" in lines


def test_the_company_admin_has_the_switch_on_the_configuration_page():
    """The owner, 2026-12-21: "yes, I want him to control it"."""
    assert rules.COMPANY_ADMIN_KEYS == ('emergency_numbers',)
    web = ROOT / "web" / "src"
    page = (web / "App.tsx").read_text(encoding="utf-8")
    assert ("{ruleTab==='alerts'&&(me.role==='super_admin'||me.role==='company_admin')&&Number(configCid)>0&&<CompanyOwnSwitches key={'own'+configCid} "
            "companyId={Number(configCid)} lang={lang} request={request}/>}") in page, "beside the in-vehicle alerts, for the company he is of"
    panel = (web / "CompanyAppFeatures.tsx").read_text(encoding="utf-8")
    own = panel[panel.index("export function CompanyOwnSwitches("):panel.index("export default function CompanyAppFeatures(")]
    assert "setKeys(ownKeys(result.company_admin_keys))" in own, "the switches the server names, nothing else"
    assert "body: JSON.stringify(oneFeatureBody(key, on))" in own, "one switch is sent; the others and the score period are not touched"
    assert "if (features === null || !keys.length) return null;" in own

