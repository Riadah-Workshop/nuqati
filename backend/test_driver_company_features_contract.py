"""Company features in the driver app (the owner, 2026-12-09): the Super Admin turns parts of the app off for a company, and the
app hides them. Read from the source; the helpers run in driver_app/test/driver_help_test.dart, the server in
test_company_features_postgres.py."""
import re
from pathlib import Path

from app import company_features_logic as rules

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "driver_app" / "main.dart").read_text(encoding="utf-8")
HELP = (ROOT / "driver_app" / "nuqati_driver_help.dart").read_text(encoding="utf-8")


def test_the_app_knows_the_servers_features_by_the_same_names():
    keys = re.search(r"const List<String> nuqatiFeatureKeys = \[([^\]]+)\];", HELP).group(1)
    assert tuple(re.findall(r"'(\w+)'", keys)) == rules.FEATURE_KEYS
    assert "key: !(value is Map && value[key] == false)" in HELP, "only a real false hides something"


def test_every_feature_named_in_the_app_is_a_real_one_and_every_one_is_used():
    used = set(re.findall(r"featureOn\('(\w+)'\)", MAIN))
    assert used == set(rules.FEATURE_KEYS), sorted(used ^ set(rules.FEATURE_KEYS))


def test_the_switches_come_with_who_am_i_and_follow_within_two_minutes():
    assert MAIN.count("await applyAppFeatures(me['features']);") == 2
    periodic = MAIN[MAIN.index(" Future<void> refreshAccountKindFromServer() async {"):]
    assert periodic.index("await applyAppFeatures(me['features']);") < periodic.index("if(next==accountKind)return;"), "also when the account type did not change"
    apply = MAIN[MAIN.index(" Future<void> applyAppFeatures("):MAIN.index(" Future<void> loadAccountKind() async {")]
    assert "if(value is! Map)return;" in apply, "a server not yet updated hides nothing"
    assert "key:'nuqati_app_features'" in apply, "kept for a start with no internet"
    load = MAIN[MAIN.index(" Future<void> loadAccountKind() async {"):MAIN.index(" Future<void> refreshAccountKindFromServer() async {")]
    assert "await applyAppFeatures(jsonDecode(kept),store:false);" in load
    assert "'nuqati_driver_vehicle_id','nuqati_app_features'," in MAIN, "forgotten at sign-out: the next driver may be of another company"


def test_each_feature_is_hidden_where_it_is_drawn():
    home = MAIN[MAIN.index(" Widget homeTab()=>"):MAIN.index(" Future<void> getAssistanceContacts() async {")]
    for needle in ("if(featureOn('passenger_mode'))Padding(key:const Key('passenger-plain')",
                   "if(featureOn('workshop_help'))action(tr('Request workshop help'",
                   "if(featureOn('vehicle_cleaning'))Padding(key:const Key('cleaning-button')",
                   "if(featureOn('documents'))\n  if(nuqatiDocsDue(docsOwn,docsVehicle).isNotEmpty)Padding(key:const Key('document-reminder')",
                   "if(featureOn('maintenance')&&careReminders.isNotEmpty)",
                   "if(featureOn('maintenance')&&monthlyOdometerDue)",
                   "if(featureOn('maintenance')&&shouldShowSmartOil)",
                   "if(nuqatiAnyFeatureOn(appFeatures,const['messages','awards','vehicle_handover','maintenance']))\n  NuqatiShortcutsPanel("):
        assert needle in home, needle
    assert "Widget messagesAction()=>!featureOn('messages')?const SizedBox.shrink():action(" in MAIN
    assert "Widget awardsAction()=>!featureOn('awards')?const SizedBox.shrink():action(" in MAIN
    assert "Widget coachingCard()=>!featureOn('driving_coach')?const SizedBox.shrink():panel(" in MAIN
    assert "if(featureOn('documents'))NuqatiActionTile(key:const Key('my-documents')," in MAIN
    vehicle = MAIN[MAIN.index(" Widget vehicleActions()=>"):]
    assert vehicle.index("if(!featureOn('vehicle_handover')&&!featureOn('maintenance'))return const SizedBox.shrink();") < vehicle.index("if(box.maxWidth<340)")
    assert "final shown=featureOn('messages')?unread:0;" in MAIN, "no 'new' mark for messages that cannot be opened"


def test_driving_itself_is_not_behind_a_switch():
    for word in ('trip', 'score', 'speed', 'gps', 'sos', 'phone_use'):
        assert not any(word in key for key in rules.FEATURE_KEYS), word
