"""Both apps: the account basics (December 2026): saved sign-in, forgot password, change password, sign out everywhere.

Accounts are created and managed by the company, so neither app offers account deletion (a Company Admin deactivates an account).
Source-level checks; the Dart itself is compiled and tested by Flutter in CI."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
DRIVER = (ROOT / "driver_app" / "main.dart").read_text(encoding="utf-8")
MANAGER = (ROOT / "manager_app" / "main.dart").read_text(encoding="utf-8")
ACCOUNTS = (ROOT / "backend" / "app" / "features" / "auth_accounts.py").read_text(encoding="utf-8")


def _between(text: str, start: str, end: str) -> str:
    assert start in text, start
    return text.split(start, 1)[1].split(end, 1)[0]


def test_every_route_the_apps_call_exists_on_the_server():
    for method, route in (("post", "/api/v1/auth/password-reset/request"), ("post", "/api/v1/account/password"),
                          ("post", "/api/v1/auth/logout")):
        assert f"@app.{method}('{route}'" in ACCOUNTS, (method, route)
    for route in ("'/api/v1/auth/password-reset/request'", "'/api/v1/account/password'", "'/api/v1/auth/logout'"):
        assert route in MANAGER, route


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
    driver = _between(DRIVER, " Future<void> forgotPassword()async{", " Future<void> changePassword()")
    # a driver has no email on file: the company resets it, and nobody asks for the password
    assert "temporary password" in driver and "كلمة مرور مؤقتة" in driver and "عارضی پاس ورڈ" in driver
    assert "call(" not in driver
    manager = _between(MANAGER, "Future<void> forgotPassword() async {", "Future<void> openAccount()")
    assert "'/api/v1/auth/password-reset/request'" in manager
    assert "'If an eligible account exists, a reset link will be emailed.'" in manager


def test_nuqati_manager_has_a_my_account_sheet():
    assert "Key('my-account')" in MANAGER and "onPressed:()=>unawaited(openAccount())" in MANAGER
    sheet = _between(MANAGER, "Future<void> openAccount() async {", "Future<void> changePassword()")
    for wanted in ("userName", "userEmail", "changePassword()", "signOutEverywhere()"):
        assert wanted in sheet, wanted
    change = _between(MANAGER, "Future<void> changePassword() async {", "Future<void> signOutEverywhere()")
    assert "next.length<12" in change and "next!=repeat" in change and "await logout();" in change
    everywhere = _between(MANAGER, "Future<void> signOutEverywhere() async {", "  String driverName(")
    assert "showDialog<bool>" in everywhere and "'/api/v1/auth/logout'" in everywhere and "await logout();" in everywhere


def test_neither_app_offers_account_deletion():
    # owner's decision (2026-12-14): drivers' records are company safety and audit records and the company creates the accounts
    for app in (DRIVER, MANAGER):
        for gone in ("/api/v1/account/deletion-request", "Key('delete-account')", "Delete my account", "deleteAccount",
                     "حذف حسابي"):
            assert gone not in app, gone
    assert not (ROOT / "backend" / "app" / "features" / "account_lifecycle.py").exists()


def test_the_manager_texts_are_in_arabic_too():
    labels = dict(re.findall(r"^  '([^']+)': '([^']+)',$", MANAGER.split("const Map<String,String> _arLabels = {", 1)[1].split("\n};", 1)[0], re.M))
    flows = _between(MANAGER, "Future<void> forgotPassword() async {", "  String driverName(")
    used = set(re.findall(r"(?:LText|tr|title)\('([^'$]+)'", flows)) | set(re.findall(r"message='([^'$]+)'", flows))
    assert len(used) > 15
    used |= {"Current password is incorrect", "Choose a different password", "My account"}
    missing = sorted(u for u in used if u not in labels)
    assert not missing, missing
