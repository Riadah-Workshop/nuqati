"""The driver's Apple Wallet card in the app (the owner, 2026-12-10). Read from the source; the server's side runs in
test_wallet_card_logic.py and, on a real database, test_wallet_card_postgres.py. The Swift compiles only in the iOS jobs of CI."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "driver_app" / "main.dart").read_text(encoding="utf-8")
NATIVE = (ROOT / "driver_app" / "ios_native_tracking" / "NuqatiIOSNativeTracking.swift").read_text(encoding="utf-8")


def test_the_button_is_only_on_iphone_only_for_drivers_and_only_when_the_server_can_make_cards():
    assert "if(walletCardAvailable&&!isPassenger)...[NuqatiActionTile(key:const Key('wallet-card')," in MAIN
    apply = MAIN[MAIN.index(" void applyWalletCard(dynamic me){"):MAIN.index(" Future<void> addWalletCard() async {")]
    assert "final next=Platform.isIOS&&me is Map&&me['wallet_card']==true;" in apply, "iPhone only; a server not yet updated says nothing: no button"
    assert MAIN.count("applyWalletCard(me);") == 2, "at sign-in and with the two-minute check"
    assert " bool walletCardAvailable=false;" in MAIN


def test_the_card_comes_from_the_server_with_the_drivers_own_session_and_is_shown_by_apples_sheet():
    add = MAIN[MAIN.index(" Future<void> addWalletCard() async {"):MAIN.index(" // The score on the phone's home screen")]
    assert "if(walletBusy||!Platform.isIOS)return;" in add
    assert "'$api/api/v1/mobile/wallet/card?language=${language=='ar'?'ar':'en'}'" in add and "'Authorization':'Bearer ${bearer??token}'" in add
    assert "invokeMethod<String>('addWalletCard',<String,dynamic>{'data':r.bodyBytes})" in add
    assert add.index("if(r.statusCode!=200){") < add.index("invokeMethod<String>('addWalletCard'"), "a refusal is never handed to Wallet"
    native = NATIVE[NATIVE.index('case "addWalletCard":'):NATIVE.index('case "updateScoreWidget":')]
    assert "import PassKit" in NATIVE
    assert native.index("PKAddPassesViewController.canAddPasses()") < native.index("try? PKPass(data: typed.data)") < native.index("host.present(sheet, animated: true)")
    assert "PKPassLibrary" not in NATIVE, "nothing is added without the driver pressing Add (no entitlement, no silent replace)"
    for answer in ('reply("unavailable")', 'reply("invalid")', 'reply("shown")'):
        assert answer in native


def test_the_driver_is_told_when_it_does_not_work_in_three_languages():
    add = MAIN[MAIN.index(" Future<void> addWalletCard() async {"):MAIN.index(" // The score on the phone's home screen")]
    assert "say('The card is not available right now. Try again later.','البطاقة غير متاحة الآن. حاول لاحقاً.'," in add
    assert "say('This iPhone could not open the card.'," in add
    assert "say('My card in Apple Wallet','بطاقتي في محفظة Apple','ایپل والیٹ میں میرا کارڈ')" in MAIN
