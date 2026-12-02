"""The iPhone with the screen locked (December 2026): the upload service and the heartbeat could not read the app's own keychain entries.

What was wrong. The app keeps its sign-in token, the driver and vehicle it records for, the driving policy and its switches in flutter_secure_storage.
On iPhone that plugin's default is "readable only while the phone is unlocked" (KeychainAccessibility.unlocked). The recorder keeps the app running in
the background, so the Dart upload service and the heartbeat did run with the screen locked, but every keychain read failed there: no token, no
recording owner, nothing sent until the driver unlocked the phone. With the phone unlocked and the app in the background everything worked, which is
why the first test looked fine and the locked one did not.

Fix: one shared storage with "after first unlock" (the level Apple recommends for background work; the option does nothing on Android), and a one-time
move of what earlier builds saved under the old setting. Neither Flutter nor an iPhone can run here: these tests read the sources, and the iOS
simulator job runs integration_test/ios_smoke_test.dart, which checks the move on a real keychain. That a locked phone can really read the entries is
only proven by the real-iPhone check in docs/IOS.md section 5.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DART = (ROOT / "driver_app" / "main.dart").read_text(encoding="utf-8")
SMOKE = (ROOT / "driver_app" / "integration_test" / "ios_smoke_test.dart").read_text(encoding="utf-8")


def _function(signature_start):
    start = DART.index(signature_start)
    return DART[start:DART.index("\n}\n", start)]


def test_one_storage_with_after_first_unlock_is_the_only_way_the_driver_app_keeps_anything():
    assert ("const nuqatiSecureStorage=FlutterSecureStorage(iOptions:IOSOptions(accessibility:KeychainAccessibility.first_unlock));") in DART
    constructors = [m.start() for m in re.finditer(r"FlutterSecureStorage\(", DART)]
    assert len(constructors) == 2, "the new storage, and the old setting inside the one-time move: nothing else may build its own"
    move = _function("Future<void> nuqatiMoveKeychainToFirstUnlock()")
    assert "const legacy=FlutterSecureStorage();" in move
    assert DART.count("nuqatiSecureStorage") >= 15, "every read and write of the app goes through it"


def test_the_move_runs_first_and_only_on_iphone_and_only_once():
    main = _function("Future<void> main() async {")
    assert main.index("await nuqatiMoveKeychainToFirstUnlock();") < main.index("openTrackingDatabase()")
    move = _function("Future<void> nuqatiMoveKeychainToFirstUnlock()")
    assert "if(!Platform.isIOS)return;" in move
    assert "if(await nuqatiSecureStorage.read(key:nuqatiKeychainMovedFlag)=='1')return;" in move
    assert "if(failed==0)await nuqatiSecureStorage.write(key:nuqatiKeychainMovedFlag,value:'1');" in move, "a failed entry is tried again at the next start"


def test_the_move_takes_an_entry_out_saves_it_again_checks_it_and_puts_it_back_if_anything_fails():
    move = _function("Future<void> nuqatiMoveKeychainToFirstUnlock()")
    steps = ["await legacy.delete(key:key);", "await nuqatiSecureStorage.write(key:key,value:value);",
             "if(await nuqatiSecureStorage.read(key:key)!=value)throw StateError('read back differs');"]
    positions = [move.index(step) for step in steps]
    assert positions == sorted(positions), "delete, write, read back: in that order, so the entry really gets the new setting"
    assert "try{await legacy.write(key:key,value:value);}catch(_){}" in move, "put back the old way: the worst case is signing in again"
    assert "catch(e){await nuqatiLog('KEYCHAIN_MOVE_ABORTED',e);}" in move, "never stops the app from starting"


def test_nothing_secret_is_ever_written_to_the_diagnostics_by_the_move():
    move = _function("Future<void> nuqatiMoveKeychainToFirstUnlock()")
    for line in re.findall(r"nuqatiLog\([^;]*;", move):
        assert "$value" not in line and "${value" not in line and "entry.value" not in line, line   # key names only
    assert "KEYCHAIN_MOVE_FAILED key=$key" in move and "KEYCHAIN_MOVE entries=$moved failed=$failed" in move


def test_the_ios_simulator_job_checks_the_move_on_a_real_keychain():
    assert "app.nuqatiMoveKeychainToFirstUnlock()" in SMOKE
    assert "legacy.write(key: probe, value: 'token-123')" in SMOKE
    assert "expect(await app.nuqatiSecureStorage.read(key: probe), 'token-123');" in SMOKE, "an old entry is carried over unchanged"
    assert "expect(await app.nuqatiSecureStorage.read(key: '${probe}_new'), 'v2');" in SMOKE, "a new entry reads back"
