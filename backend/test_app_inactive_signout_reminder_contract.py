"""December 2026, driver app: an inactive account signs out at once, a driver's password is 8 with letters and numbers, and Home
reminds of documents about to expire. Read from the source; the rules and the card are tested in driver_app/test/driving_board_test.dart."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = (ROOT / "driver_app" / "main.dart").read_text(encoding="utf-8")
ADAPTIVE = (ROOT / "driver_app" / "nuqati_adaptive.dart").read_text(encoding="utf-8")


def test_an_inactive_account_signs_out_at_once_even_during_a_trip():
    logout = MAIN.split(" Future<void> logout()async{")[1].split(" // ---- Errors the driver can read")[0]
    asked = logout.index("await accountInactiveOnServer()")
    blocked = logout.index("LOGOUT_BLOCKED_ACTIVE_TRIP")
    assert asked < blocked, "the server is asked before the driver is told to wait for the trip"
    assert "await nuqatiLog('LOGOUT_INACTIVE_ACCOUNT_ENDS_TRIP');\n   await finish();" in logout, "the trip is closed on the phone first"
    check = MAIN.split("Future<bool> accountInactiveOnServer() async {")[1].split(" Future<void> logout()async{")[0]
    assert "catch(_){return false;}" in check, "no internet is not 'inactive': the trip keeps recording"
    assert "nuqatiAccountInactiveAnswer(e.statusCode,e.detail)" in check
    assert "statusCode == 403" in ADAPTIVE.split("bool nuqatiAccountInactiveAnswer")[1].split("List<NuqatiDocItem> nuqatiDocsDue")[0]


def test_the_words_the_app_looks_for_are_the_servers():
    shared = (ROOT / "backend" / "app" / "features" / "shared.py").read_text(encoding="utf-8")
    assert "raise HTTPException(403,'Driver disabled or invalid')" in shared
    assert "detail.contains('Driver disabled')" in ADAPTIVE


def test_changing_the_password_follows_the_driver_rule():
    assert "Future<void> changePassword()async{if(!nuqatiDriverPasswordOk(newPassword.text)){" in MAIN
    assert "New password (8+, letters and numbers)" in MAIN and "12+ characters" not in MAIN
    assert "password.length >= 8 && password.length <= 128" in ADAPTIVE


def test_home_reminds_of_documents_and_reads_them_at_start_and_hourly():
    assert "if(nuqatiDocsDue(docsOwn,docsVehicle).isNotEmpty)Padding(key:const Key('document-reminder')" in MAIN
    assert "onTap:()=>unawaited(openDocuments())" in MAIN
    assert "if(t.tick%6==0)unawaited(refreshDocuments());" in MAIN and "unawaited(refreshCleaning());unawaited(refreshDocuments());}" in MAIN
    assert MAIN.index("Key('document-reminder')") < MAIN.index("Key('passenger-plain')"), "above the buttons of Home"
