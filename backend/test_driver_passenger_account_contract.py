"""Passenger accounts in the app (December 2026): the wiring, read from the source. The widgets are tested on screens in
driver_app/test/driving_board_test.dart; the server's side is in test_passenger_accounts_contract.py (with that pull request).

The server says what the account is (`kind` in /mobile/me). A passenger sees the passenger home and none of a driver's pages, and the
phone starts no tracking for him."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "driver_app"
MAIN = (APP / "main.dart").read_text(encoding="utf-8")
ADAPTIVE = (APP / "nuqati_adaptive.dart").read_text(encoding="utf-8")
TESTS = (APP / "test" / "driving_board_test.dart").read_text(encoding="utf-8")


def piece(start: str, end: str, source: str = MAIN) -> str:
    return source[source.index(start):source.index(end, source.index(start) + len(start))]


def test_the_kind_is_kept_with_the_identity_and_a_passenger_stops_tracking():
    owner = piece("Future<void> persistRecordingOwner(Map<String,dynamic> me) async {", "\n}\n")
    assert "final kind=(me['kind']??'driver').toString()=='passenger'?'passenger':'driver';" in owner, "an older server sends no kind: a driver"
    assert "await secure.write(key:'nuqati_account_kind',value:kind);" in owner
    assert "if(kind=='passenger' && (Platform.isAndroid || Platform.isIOS)){try{await nuqatiNative.invokeMethod('stop');}catch(_){ }}" in owner
    monitoring = piece("Future<void> ensureAutomaticMonitoring() async {", "\n}\n")
    assert "if(await store.read(key:'nuqati_account_kind')=='passenger')return;" in monitoring
    assert monitoring.index("'nuqati_account_kind'") < monitoring.index("await nuqatiStartNative();")
    assert "await _secureStore.delete(key:'nuqati_account_kind');" in MAIN, "signing out forgets it"


def test_a_passenger_gets_none_of_a_drivers_duties_at_sign_in_or_when_the_app_opens():
    login = piece(" Future<void> login()async{", " }catch(e,s){")
    assert login.index("await loadAccountKind();") < login.index("if(isPassenger){startInboxPolling();return;}") < login.index("await reconcileBackendTripStateAtLogin();")
    saved = piece(" Future<void> enterSavedSession(String saved,{required bool offline}) async {", "\n }\n")
    assert saved.index("await loadAccountKind();") < saved.index("if(isPassenger){startInboxPolling();return;}") < saved.index("await restoreActiveTrip();")
    for gate in ("if(!mounted||token.isEmpty||privacyMode||permissionWarningOpen||isPassenger)return;",   # "Always" location is never asked of a passenger
                 "if(permissionPromptInProgress||!mounted||isPassenger)return;"):
        assert gate in MAIN, gate
    # the tour: a passenger gets his own short one, of the passenger home, and it never moves the app to a driver's page
    assert MAIN.count("if(isPassenger)unawaited(showTourIfNew());") == 2 and "onPage:tourGoTo,passenger:isPassenger" in MAIN
    assert "if(!mounted||token.isEmpty||isPassenger)return;" in MAIN.split(" void tourGoTo(NuqatiTourPage page){")[1].split(" Future<void> showTourIfNew()")[0]


def test_the_passenger_home_replaces_the_drivers_pages_and_tabs():
    build = MAIN[MAIN.index(" @override Widget build(BuildContext context)=>Scaffold("):]
    assert "bottomNavigationBar:token.isEmpty||isPassenger?null:SafeArea(" in build
    assert "child:(token.isNotEmpty&&isPassenger)?passengerHome(box):(token.isNotEmpty&&tab==1)?drivingPage(box):ListView(" in build
    assert "say('NUQATI · Passenger','نقاطي · الراكب','نقاطی · مسافر')" in build
    home = piece(" Widget passengerHome(BoxConstraints box){", "\n }\n")
    for part in ("NuqatiSosButton(", "NuqatiRiderBoardCard(", "NuqatiRiderBusCard(", "messagesAction()", "NuqatiRiderAttendanceCard("):
        assert part in home, part
    for driver_only in ("NuqatiScoreRing", "passengerButton()", "vehicleActions()", "awardsAction()", "coachingCard()", "showAssistance"):
        assert driver_only not in home, driver_only
    assert "Your location is sent only when you check in, check out or send an SOS." in home


def test_the_place_is_read_once_for_an_action_and_never_followed():
    place = piece(" Future<Map<String,dynamic>> riderPlace(", "\n }\n")
    assert "Geolocator.getCurrentPosition(" in place and "getPositionStream" not in place
    rider = piece(" // ---- Passenger accounts (December 2026)", " Widget passengerButton()=>")
    assert "getPositionStream" not in rider and "startBackgroundTrip" not in rider and "FlutterBackgroundService" not in rider
    assert rider.count("riderPlace(") == 4, "defined once; used by check-in, check-out and the SOS"


def test_the_sos_goes_out_before_the_phone_looks_for_a_better_place_and_a_failure_is_said():
    sos = piece(" Future<void> raiseSos() async {", "\n }\n")
    first = sos.index("await call('/api/v1/mobile/sos',method:'POST',body:await riderLastPlace(const Duration(minutes:2)));")
    assert first < sos.index("sosState=NuqatiSosState.sent") < sos.index("await riderPlace(wait:const Duration(seconds:10));")
    assert "sosState=NuqatiSosState.failed" in sos and "SOS was NOT sent." in sos and "SOS_NOT_SENT" in sos
    home = piece(" Widget passengerHome(BoxConstraints box){", "\n }\n")
    assert "if(sosState==NuqatiSosState.failed&&riderHome.officePhone.isNotEmpty)" in home, "when it could not be sent, the call button is right there"
    button = piece("class NuqatiSosButton extends StatefulWidget {", "/// The boarding card", ADAPTIVE)
    assert "static const Duration hold = Duration(seconds: 3);" in button
    assert "onPointerUp: (_) => _up()," in button and "onPointerCancel: (_) => _up()," in button, "letting go early cancels"


def test_check_in_is_by_the_scanned_or_typed_code_and_the_rule_is_the_servers():
    rules = (ROOT / "backend" / "app" / "rider_rules.py")
    code = piece("String nuqatiBusCodeFrom(String scanned) {", "\n}\n", ADAPTIVE)
    assert "const alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';" in code and "const prefix = 'NUQATI-BUS:';" in code and "value.length != 6" in code
    if rules.exists():  # the server change is a separate pull request
        text = rules.read_text(encoding="utf-8")
        assert "CODE_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'" in text and "QR_PREFIX = 'NUQATI-BUS:'" in text and "CODE_LENGTH = 6" in text
    check_in = piece(" Future<void> riderCheckIn(String scanned) async {", "\n }\n")
    assert "final code=nuqatiBusCodeFrom(scanned);" in check_in and "'/api/v1/mobile/passenger/check-in'" in check_in
    assert "import 'package:mobile_scanner/mobile_scanner.dart';" in MAIN and "MobileScanner(onDetect: _read)" in MAIN
    assert "mobile_scanner: ^7.0.0" in (APP / "pubspec.yaml").read_text(encoding="utf-8")
    assert "Key('rider-code-field')" in MAIN, "typing the code works without the camera"
    assert "scan the boarding code of a bus" in (ROOT / "ops" / "ios" / "prepare_ios_project.py").read_text(encoding="utf-8")


def test_a_change_made_by_the_administrator_reaches_a_signed_in_phone():
    check = piece(" Future<void> refreshAccountKindFromServer() async {", "\n }\n")
    assert "if(token.isEmpty||tripId!=null||!online)return;" in check, "never in the middle of a trip"
    assert "if(next==accountKind)return;" in check and "await persistRecordingOwner(me);" in check
    assert "if(next=='passenger'){stopDriverDuties();}" in check and "await startDriverDuties();" in check
    assert "kindTimer??=Timer.periodic(const Duration(minutes:2)," in MAIN
    home = piece(" Future<void> refreshRiderHome() async {", "\n }\n")
    assert "if(e is NuqatiApiException&&e.statusCode==403)unawaited(refreshAccountKindFromServer());" in home


def test_the_pieces_have_widget_tests():
    for name in ("passenger account: the bus code is read from the sticker or from typing",
                 "passenger account: the SOS circle fires only after a hold of three seconds, and letting go early cancels",
                 "passenger account: while an SOS is being sent the circle takes no second hold",
                 "passenger account: not on a bus offers scan and type; on a bus offers check out",
                 "passenger account: my bus shows the bus, the map button only with a place",
                 "passenger account: the whole home fits",
                 "passenger account: my attendance says the days and rides"):
        assert name in TESTS, name
