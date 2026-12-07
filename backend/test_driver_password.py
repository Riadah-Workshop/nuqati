"""A driver's password: 8 or more characters with letters and numbers (app/driver_password.py), in every place one is set."""
from pathlib import Path

from app import driver_password as p

ROOT = Path(__file__).resolve().parent
FEATURES = ROOT / "app" / "features"


def test_eight_with_letters_and_numbers():
    for good in ("riyadh26", "A1b2c3d4", "سائق2026xx", "long-passphrase-2026", "x" * 127 + "1"):
        assert p.problem(good) == "", good
    for bad in ("", "short1", "abcdefgh", "12345678", "x" * 128 + "1", None, 12345678):
        assert p.problem(bad) == p.MESSAGE, bad
    assert "8" in p.MESSAGE and "letters and numbers" in p.MESSAGE


def test_symbols_are_allowed_and_not_required():
    assert p.problem("pass#2026") == "" and p.problem("pass2026") == ""


def test_the_rule_is_applied_where_a_drivers_password_is_set():
    directory = (FEATURES / "directory.py").read_text(encoding="utf-8")
    assert "initial_password: str = Field(min_length=8,max_length=128)" in directory
    assert "if driver_password.problem(data.initial_password): raise HTTPException(422,driver_password.MESSAGE)" in directory
    accounts = (FEATURES / "auth_accounts.py").read_text(encoding="utf-8")
    reset = accounts.split("def admin_reset_driver_password")[1].split("class DriverChangePasswordIn")[0]
    assert "if not generated and driver_password.problem(payload.new_password): raise HTTPException(422,driver_password.MESSAGE)" in reset
    change = accounts.split("def driver_change_password")[1].split("@app.post('/api/v1/mobile/login-ack')")[0]
    assert "if driver_password.problem(payload.new_password): raise HTTPException(422,driver_password.MESSAGE)" in change
    assert accounts.count("new_password:str=Field(min_length=8,max_length=128)") == 1 and "new_password:str|None=Field(default=None,min_length=8,max_length=128)" in accounts


def test_dashboard_accounts_keep_twelve():
    accounts = (FEATURES / "auth_accounts.py").read_text(encoding="utf-8")
    assert "password: str = Field(min_length=12, max_length=128)" in accounts, "a manager's password stays 12 or more"
    assert accounts.count("new_password:str=Field(min_length=12,max_length=128)") == 2, "reset and change of a dashboard password"


def test_the_dashboard_and_the_app_say_the_same():
    web = (ROOT.parent / "web" / "src" / "driverFormUi.ts").read_text(encoding="utf-8")
    assert "export const MIN_PASSWORD = 8;" in web and "export function passwordProblem(" in web
    page = (ROOT.parent / "web" / "src" / "DriverEditPage.tsx").read_text(encoding="utf-8")
    assert "passwordProblem(typedPassword,lang)" in page and "minLength={MIN_PASSWORD} maxLength={MAX_PASSWORD} value={typedPassword}" in page
