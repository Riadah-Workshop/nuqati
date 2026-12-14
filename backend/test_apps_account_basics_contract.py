"""Both apps: the account basics (December 2026): saved sign-in, forgot password, change password, sign out everywhere, delete the account.

Source-level checks; the Dart itself is compiled and tested by Flutter in CI."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
DRIVER = (ROOT / "driver_app" / "main.dart").read_text(encoding="utf-8")
MANAGER = (ROOT / "manager_app" / "main.dart").read_text(encoding="utf-8")
LIFECYCLE = (ROOT / "backend" / "app" / "features" / "account_lifecycle.py").read_text(encoding="utf-8")
ACCOUNTS = (ROOT / "backend" / "app" / "features" / "auth_accounts.py").read_text(encoding="utf-8")


def _between(text: str, start: str, end: str) -> str:
    assert start in text, start
    return text.split(start, 1)[1].split(end, 1)[0]


def test_every_route_the_apps_call_exists_on_the_server():
    server = LIFECYCLE + ACCOUNTS
    for method, route in (("get", "/api/v1/account/deletion-request"), ("post", "/api/v1/account/deletion-request"),
                          ("post", "/api/v1/account/deletion-request/cancel"), ("post", "/api/v1/auth/password-reset/request"),
                          ("post", "/api/v1/account/password"), ("post", "/api/v1/auth/logout")):
        assert f"@app.{method}('{route}'" in server, (method, route)
    for route in ("'/api/v1/account/deletion-request'", "'/api/v1/account/deletion-request/cancel'"):
        assert route in DRIVER and route in MANAGER, route
    for route in ("'/api/v1/auth/password-reset/request'", "'/api/v1/account/password'", "'/api/v1/auth/logout'"):
        assert route in MANAGER, route


def test_the_post_cancel_is_the_same_as_delete():
    # the apps' helpers send only GET and POST
    assert "method=='POST'?nuqatiHttpPost(" in DRIVER and "method == 'POST' ? http.post(" in MANAGER
    alias = _between(LIFECYCLE, "@app.post('/api/v1/account/deletion-request/cancel')", "\n\n\n")
    assert "return cancel_account_deletion(request, db, user)" in alias


def test_the_phone_password_manager_can_fill_and_save_the_sign_in():
    sign_in = _between(DRIVER, "if(token.isEmpty)...[panel(", "]else ...[")
    assert "AutofillGroup(child:Column(" in sign_in
    assert "hints:const[AutofillHints.username]" in sign_in and "autofillHints:const[AutofillHints.password]" in sign_in
    assert "Iterable<String>? hints=const<String>[]})=>TextField(controller:c,obscureText:secret,autofillHints:hints," in DRIVER
    login = _between(DRIVER, " Future<void> login()async{", " }catch(e,s){")
    assert "TextInput.finishAutofillContext();" in login
    assert "hints:const[AutofillHints.newPassword]" in DRIVER

    sign_in = _between(MANAGER, "Widget loginView()", "Widget ")
    assert "AutofillGroup(child:Column(" in sign_in
    assert "autofillHints:const[AutofillHints.username,AutofillHints.email]" in sign_in and "autofillHints:const[AutofillHints.password]" in sign_in
    assert "import 'package:flutter/services.dart';" in MANAGER
    assert "TextInput.finishAutofillContext();" in _between(MANAGER, "Future<void> _finishLogin(", "Future<void> _initialize()")


def test_forgot_password_on_both_sign_in_screens():
    assert "Key('forgot-password')" in DRIVER and "Key('forgot-password')" in MANAGER
    driver = _between(DRIVER, " Future<void> forgotPassword()async{", " Future<void> deleteAccountTapped()")
    # a driver has no email on file: the company resets it, and nobody asks for the password
    assert "temporary password" in driver and "كلمة مرور مؤقتة" in driver and "عارضی پاس ورڈ" in driver
    assert "call(" not in driver
    manager = _between(MANAGER, "Future<void> forgotPassword() async {", "Future<void> openAccount()")
    assert "'/api/v1/auth/password-reset/request'" in manager
    assert "'If an eligible account exists, a reset link will be emailed.'" in manager


def test_nuqati_manager_has_a_my_account_sheet():
    assert "Key('my-account')" in MANAGER and "onPressed:()=>unawaited(openAccount())" in MANAGER
    sheet = _between(MANAGER, "Future<void> openAccount() async {", "Future<void> changePassword()")
    for wanted in ("userName", "userEmail", "changePassword()", "signOutEverywhere()", "deleteAccount()"):
        assert wanted in sheet, wanted
    change = _between(MANAGER, "Future<void> changePassword() async {", "Future<void> signOutEverywhere()")
    assert "next.length<12" in change and "next!=repeat" in change and "await logout();" in change
    everywhere = _between(MANAGER, "Future<void> signOutEverywhere() async {", "Future<void> deleteAccount()")
    assert "showDialog<bool>" in everywhere and "'/api/v1/auth/logout'" in everywhere and "await logout();" in everywhere


def test_deleting_the_account_asks_for_the_password_and_can_be_taken_back():
    driver = _between(DRIVER, " Future<void> deleteAccountTapped()async{", " Future<void> changePassword()")
    manager = _between(MANAGER, "Future<void> deleteAccount() async {", "  String driverName(")
    for flow in (driver, manager):
        assert "'current_password':entered" in flow and "'source':'app'" in flow
        assert "if(entered==null||entered.isEmpty)return;" in flow
        assert "'/api/v1/account/deletion-request/cancel',method:'POST'" in flow
        assert "30" in flow and "obscureText:true" in flow
    assert "Key('delete-account')" in DRIVER and "Key('delete-account')" in MANAGER
    # the driver's tile sits in Settings, before Log out
    settings = _between(DRIVER, " Widget settingsTab(){", " Widget navItem(")
    assert settings.index("Key('delete-account')") < settings.index("OutlinedButton.icon(onPressed:logout,")


def test_the_manager_texts_are_in_arabic_too():
    labels = dict(re.findall(r"^  '([^']+)': '([^']+)',$", MANAGER.split("const Map<String,String> _arLabels = {", 1)[1].split("\n};", 1)[0], re.M))
    flows = _between(MANAGER, "Future<void> forgotPassword() async {", "  String driverName(")
    used = set(re.findall(r"(?:LText|tr|title)\('([^'$]+)'", flows)) | set(re.findall(r"message='([^'$]+)'", flows))
    assert len(used) > 20
    used |= {"Current password is incorrect", "Choose a different password", "My account"}
    missing = sorted(u for u in used if u not in labels)
    assert not missing, missing
