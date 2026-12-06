"""Source-level checks of the iPhone notifications that need neither a database nor Apple: the table, the way the pieces are connected, that no
key, address or message text can reach a log line, and that every setting is listed in compose, the example file and the operations guide."""
import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "backend" / "app"
VERSIONS = APP / "migrations" / "versions"

ENV_NAMES = ["NUQATI_APNS_KEY", "NUQATI_APNS_KEY_ID", "NUQATI_APNS_TEAM_ID", "NUQATI_APNS_TOPIC", "NUQATI_APNS_ENVIRONMENT"]


def read(path) -> str:
    return Path(path).read_text(encoding="utf-8")


# ---- the table ------------------------------------------------------------------------------------------------------------

def test_the_migration_creates_one_table_that_follows_the_driver_and_keeps_a_token_unique():
    source = read(VERSIONS / "0011_push_devices.py")
    assert 'revision = "0011"' in source and 'down_revision = "0010"' in source
    assert source.count("CREATE TABLE ") == 1 and "CREATE TABLE push_devices" in source
    assert "CONSTRAINT push_devices_token_key UNIQUE (token)" in source
    assert "FOREIGN KEY (driver_id) REFERENCES drivers (id) ON DELETE CASCADE" in source
    assert "CHECK (language IN ('en', 'ar', 'ur'))" in source and "CHECK (platform IN ('ios'))" in source
    assert "DROP TABLE push_devices" in source
    assert not re.search(r"ALTER TABLE|DROP COLUMN|UPDATE |DELETE FROM", source), "the migration may only add the new table"


def test_ci_pins_the_newest_revision_and_builds_its_probe_revisions_on_top_of_it():
    newest = sorted(p.name[:4] for p in VERSIONS.glob("0*.py"))[-1]
    ci = read(ROOT / ".github" / "workflows" / "ci.yml")
    assert newest >= "0016"  # the exact newest revision is pinned by the newest revision's own test (test_change_log_contract.py)
    assert ci.count(f'= "{newest}"') >= 3
    assert "|push_devices" in ci.split("must_not grep -qvE", 1)[1].split("added.txt", 1)[0], "the table must be on the list of objects an adopted database may gain"
    assert "--ignore=backend/test_push_postgres.py" in ci and ci.count("backend/test_push_postgres.py") == 2, "the database tests must run in the PostgreSQL step"
    probe = f"{int(newest) + 1:04d}"
    assert f'down_revision = "{newest}"' in ci and f'revision = "{probe}"' in ci


def test_the_second_migration_only_widens_the_list_for_android_and_undoes_itself():
    source = read(VERSIONS / "0012_push_devices_android.py")
    assert 'revision = "0012"' in source and 'down_revision = "0011"' in source
    assert "CREATE TABLE" not in source and "DROP TABLE" not in source, "no table is made or removed"
    assert "CHECK (platform IN ('ios', 'android'))" in source and "TYPE character varying(512)" in source
    upgrade, downgrade = source.split("def downgrade()")
    assert "DELETE FROM push_devices WHERE platform <> 'ios'" in downgrade, "an older application knows only iPhones"
    assert downgrade.index("DELETE FROM") < downgrade.index("TYPE character varying(200)") < downgrade.index("CHECK (platform IN ('ios'))")
    assert not re.search(r"UPDATE |DROP COLUMN", source)


# ---- the dependency -----------------------------------------------------------------------------------------------------

def test_httpx_with_http2_is_a_declared_and_hash_locked_dependency():
    wanted = read(ROOT / "backend" / "requirements.in")
    assert re.search(r"^httpx\[http2\]>=", wanted, re.M), "Apple's push service is reachable over HTTP/2 only"
    lock = read(ROOT / "backend" / "requirements.txt")
    for package in ("httpx", "h2", "hpack", "hyperframe", "httpcore", "certifi"):
        block = re.search(rf"^{package}==[^\s\\]+ \\\n((?:    .*\n)+)", lock, re.M)
        assert block, f"{package} is not locked"
        assert "--hash=sha256:" in block.group(1), f"{package} has no hash"


# ---- the pieces are connected -------------------------------------------------------------------------------------------

def test_sending_a_message_tells_the_phones_after_the_commit_and_nothing_else_depends_on_it():
    source = read(APP / "features" / "announcements.py")
    body = source[source.index("def create_announcement"):source.index("class AudienceIn")]
    assert "from .push import notify_drivers" in source
    assert body.index("db.commit()") < body.index("notify_drivers(recipients)") < body.index("return {'id': announcement_id")
    assert "import announcements" not in read(APP / "features" / "push.py") and "from . import announcements" not in read(APP / "features" / "push.py")


def test_the_feature_is_registered_and_notify_drivers_cannot_raise():
    assert re.search(r"^from \.features import push\b", read(APP / "main.py"), re.M)
    tree = ast.parse(read(APP / "features" / "push.py"))
    notify = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "notify_drivers")
    body = [n for n in notify.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
    assert len(body) == 1 and isinstance(body[0], ast.Try), "notify_drivers must be one try block"
    assert any(h.type is not None and ast.unparse(h.type) == "Exception" for h in body[0].handlers)


def test_the_driver_routes_need_a_driver_login_and_the_test_route_is_limited():
    source = read(APP / "features" / "push.py")
    tree = ast.parse(source)
    handlers = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name.startswith("push_")}
    assert set(handlers) == {"push_register", "push_unregister", "push_test"}
    for name, node in handlers.items():
        assert "own_driver(db, user)" in ast.get_source_segment(source, node), name
    assert "limit('push_test')" in source and "limit('report')" in source


# ---- nothing secret reaches a log ---------------------------------------------------------------------------------------

def test_no_log_line_of_the_push_modules_can_carry_a_key_an_address_or_a_message():
    risky = re.compile(r"token|key|payload|body|content|secret|settings|text|language", re.I)
    checked = 0
    for name in ("push_logic.py", "fcm_logic.py", "features/push.py"):
        tree = ast.parse(read(APP / name))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("debug", "info", "warning", "error", "exception", "critical")
                    and isinstance(node.func.value, ast.Name) and node.func.value.id == "log"):
                checked += 1
                for argument in node.args[1:]:
                    shown = ast.unparse(argument)
                    assert not risky.search(shown), f"{name}:{node.lineno} logs {shown}"
                    assert shown in ("exc", "type(exc).__name__", "last.reason", "exc.status"), f"{name}:{node.lineno} logs {shown}: review it, then allow it here"
                assert not isinstance(node.args[0], ast.JoinedStr), f"{name}:{node.lineno}: use %s arguments, not an f-string"
    assert checked >= 10
    assert not re.search(r"\blog\.exception\b|print\(", read(APP / "push_logic.py") + read(APP / "fcm_logic.py") + read(APP / "features" / "push.py")), "a traceback can contain an address"


def test_the_key_and_the_tokens_are_never_written_to_the_security_audit_trail():
    for name in ("push_logic.py", "fcm_logic.py", "features/push.py"):
        assert "audit(" not in read(APP / name)


# ---- every setting is listed ------------------------------------------------------------------------------------------

def test_every_apns_setting_is_in_compose_the_example_file_and_the_operations_guide():
    compose, example, guide = read(ROOT / "compose.yml"), read(ROOT / ".env.example"), read(ROOT / "docs" / "OPERATIONS.md")
    section = guide[guide.index("## 14. Notifications on the iPhone"):]
    for name in ENV_NAMES:
        assert f"{name}: ${{{name}:-}}" in compose, name
        assert f"# {name}=" in example, name
        assert name in section, name
        assert name in read(APP / "push_logic.py") or name == "NUQATI_APNS_TOPIC" or name == "NUQATI_APNS_ENVIRONMENT"
    assert "NUQATI_APNS_TOPIC" in read(APP / "push_logic.py") and "NUQATI_APNS_ENVIRONMENT" in read(APP / "push_logic.py")
    assert "NUQATI_APNS_KEY" in read(ROOT / "docs" / "compliance" / "SECRET_ROTATION.md")
    assert not re.search(r"^NUQATI_APNS_KEY=.+", example, re.M), "the example file must not carry a key"


def test_the_default_topic_is_the_bundle_identifier_the_ios_build_uses():
    sources = read(ROOT / "ops" / "ios" / "prepare_ios_project.py") + read(ROOT / "docs" / "IOS.md")
    logic = read(APP / "push_logic.py")
    topic = re.search(r"DEFAULT_TOPIC = '([^']+)'", logic).group(1)
    assert topic in sources, "the default push topic must be the driver app's bundle identifier"


def test_every_fcm_setting_is_in_compose_the_example_file_and_the_operations_guide():
    compose, example, guide = read(ROOT / "compose.yml"), read(ROOT / ".env.example"), read(ROOT / "docs" / "OPERATIONS.md")
    section = guide[guide.index("## 16. Notifications on Android phones"):]
    logic = read(APP / "fcm_logic.py")
    for name in ("NUQATI_FCM_SERVICE_ACCOUNT", "NUQATI_FCM_PROJECT_ID"):
        assert f"{name}: ${{{name}:-}}" in compose, name
        assert f"# {name}=" in example, name
        assert name in section and name in logic, name
    assert "NUQATI_FCM_SERVICE_ACCOUNT" in read(ROOT / "docs" / "compliance" / "SECRET_ROTATION.md")
    assert not re.search(r"^NUQATI_FCM_SERVICE_ACCOUNT=.+", example, re.M), "the example file must not carry a key"


def test_android_push_is_wired_beside_the_iphone_one():
    source = read(APP / "features" / "push.py")
    assert "from .. import fcm_logic, push_logic" in source and "def fcm_client()" in source and "def client_for(platform" in source
    notify = source[source.index("def notify_drivers"):source.index("# ---- the routes")]
    assert "apns_client()[0]" in notify and "fcm_client()[0]" in notify, "both senders are started by one message"
    assert "platform: str = 'ios'" in source, "an older iPhone build sends no platform: it means iOS"
    # the channel the server names is the one the app creates, so the notification looks and sounds like the app's own
    channel = re.search(r"CHANNEL_ID = '([^']+)'", read(APP / "fcm_logic.py")).group(1)
    assert f"'{channel}'" in read(ROOT / "driver_app" / "main.dart")
    tag = re.search(r"TAGS = \{'message': '([^']+)'", read(APP / "fcm_logic.py")).group(1)
    assert f"'{tag}'" in read(ROOT / "driver_app" / "main.dart"), "the app removes the generic notification by its tag"
