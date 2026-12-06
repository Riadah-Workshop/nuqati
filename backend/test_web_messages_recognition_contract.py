"""The Messages and Recognition tabs (web/src/Messages.tsx, Recognition.tsx, recognitionUi.ts, App.tsx).

No browser needed: these read the TypeScript source. They keep the two screens wired to the API routes that exist, keep them away from
the managers-only boundary, and stop the tour contract from drifting (the sidebar keeps exactly six groups). The rules the screens use
(recipient counts, form checks, publish blocker) are tested in plain Node: web/tests/ui_logic.test.ts, run by the Web job.
"""
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "web" / "src"
CERTIFICATE = (SRC / "Certificate.tsx").read_text(encoding="utf-8")
CERTIFICATE_CSS = (SRC / "certificate.css").read_text(encoding="utf-8")
APP = (SRC / "App.tsx").read_text(encoding="utf-8")
MESSAGES = (SRC / "Messages.tsx").read_text(encoding="utf-8")
RECOGNITION = (SRC / "Recognition.tsx").read_text(encoding="utf-8")
LOGIC = (SRC / "recognitionUi.ts").read_text(encoding="utf-8")
FEATURES = ROOT / "backend" / "app" / "features"
MANAGER_ROLES = "['super_admin','company_admin','fleet_manager']"


def _routes() -> set[str]:
    """Every '/api/v1/...' path a feature module serves, with {params} normalised."""
    paths = set()
    for name in ("announcements.py", "recognition.py", "driver_accounts.py"):
        for found in re.finditer(r"@app\.(?:get|post|put|delete)\('([^']+)'", (FEATURES / name).read_text(encoding="utf-8")):
            paths.add(re.sub(r"\{[^}]+\}", "{}", found.group(1)))
    return paths


def _called(source: str) -> set[str]:
    """Paths the screen requests: ${query} (the optional ?company_id=) dropped, other ${...} parts normalised."""
    paths = set()
    for found in re.finditer(r"[`'](/api/v1/[^`'?]*)", source):
        path = found.group(1).replace("${query}", "")
        paths.add(re.sub(r"\$\{[^}]+\}", "{}", path))
    return paths


def test_every_request_the_screens_make_is_a_real_route():
    served = _routes()
    assert served, "no routes found: the pattern in this test is out of date"
    for source in (MESSAGES, RECOGNITION):
        calls = _called(source)
        assert calls, "the screen makes no API calls?"
        for path in calls:
            assert path in served, f"{path} is not served by announcements.py, recognition.py or driver_accounts.py"


def test_tabs_are_in_the_navigation_for_managers_only():
    assert "'handover'|'messages'|'recognition'" in APP.replace(" ", ""), "both tabs belong to the tab union"
    # line icons since the slim shell (December 2026); emoji are no longer part of the menu
    for tab, icon in (("messages", "Megaphone"), ("recognition", "Trophy")):
        assert re.search(rf"\{{id:'{tab}',label:label\('{tab}',[^}}]*,icon:{icon}\}}", APP), tab
        assert f"tab==='{tab}'&&{MANAGER_ROLES}.includes(me.role)" in APP, f"{tab} must also be refused when rendering, not only hidden"
    assert f"(n.id!=='messages'&&n.id!=='recognition')||{MANAGER_ROLES}.includes(me.role)" in APP


def test_sidebar_keeps_the_six_tour_groups():
    groups = re.search(r"\(\[(\[.*?\])\] as const\)\.map\(\(ids,index\)", APP, flags=re.S)
    assert groups, "the sidebar group list moved"
    assert len(re.findall(r"\[(?:'[a-z-]+',?)+\]", groups.group(1))) == 6, "the guided tour has one step per group: do not add a group"
    assert "'drivers','messages','handover'" in APP and "'privacy-audit','recognition'" in APP


def test_screens_follow_the_company_and_remount_when_it_changes():
    for tag in ("<Messages", "<Recognition"):
        assert re.search(rf"{tag} key=\{{activeCompanyId\}}[^>]*companyId=\{{activeCompanyId\}}", APP), tag
    for source in (MESSAGES, RECOGNITION):
        assert "Select a company first" in source and "اختر الشركة أولاً" in source, "a super admin with no company chosen must not call the API"


def test_sending_publishing_and_revoking_ask_first_and_revoking_needs_a_reason():
    assert "window.confirm(" in MESSAGES and "window.confirm(" in RECOGNITION
    assert MESSAGES.count("window.confirm(") >= 2, "sending and retracting both ask"
    assert RECOGNITION.count("window.confirm(") >= 2, "publishing and announcing both ask"
    # exclusion and revocation need a written reason (the server refuses an empty one as well)
    assert RECOGNITION.count("window.prompt(") == 2
    assert RECOGNITION.count("!reason.trim()") == 2
    assert "fingerprint: preview.fingerprint" in RECOGNITION, "publishing sends the fingerprint of the ranking the manager reviewed"


def test_message_text_is_shown_as_plain_text_only():
    for source in (MESSAGES, RECOGNITION):
        assert "dangerouslySetInnerHTML" not in source and "innerHTML" not in source
    assert "<pre className=\"nq-msg-body\"" in MESSAGES, "the body keeps its line breaks without becoming markup"


def test_both_languages_and_right_to_left_layout():
    for source in (MESSAGES, RECOGNITION):
        assert "dir={ar ? 'rtl' : 'ltr'}" in source
        assert len(re.findall(r"[؀-ۿ]{3,}", source)) > 30, "Arabic strings are missing"
    # user-written text and names follow their own direction
    assert 'dir="auto"' in MESSAGES and 'dir="auto"' in RECOGNITION


def test_logic_module_has_no_imports_so_plain_node_can_test_it():
    assert not re.search(r"^\s*import\s", LOGIC, flags=re.M), "recognitionUi.ts must stay import-free (the Node test loads it directly)"
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "node --experimental-strip-types" in ci and "tests/*.test.ts" in ci


def test_certificate_is_only_for_valid_awards_and_carries_the_company_logo():
    assert "canIssueCertificate(award)" in RECOGNITION, "opening a certificate must re-check that the award is not revoked"
    assert RECOGNITION.count("canIssueCertificate(") == 2, "the menu item is disabled for a revoked award, and opening re-checks"
    assert "/api/v1/companies/${cid}/driver-logo" in RECOGNITION, "each company's own logo goes on its certificates"
    assert "companyName={companies.find(" in APP and "companyName: string" in RECOGNITION
    # a missing or unreadable logo must never block the certificate
    assert re.search(r"catch \{ data = ''; \}", RECOGNITION)
    # only a data URL image is ever put in <img src>
    assert "logo.startsWith('data:image/')" in CERTIFICATE


def test_certificate_is_plain_markup_and_prints_as_one_a4_landscape_page():
    assert "dangerouslySetInnerHTML" not in CERTIFICATE and "innerHTML" not in CERTIFICATE
    assert re.search(r"@page\s*\{[^}]*size:\s*A4 landscape[^}]*margin:\s*0", CERTIFICATE_CSS)
    assert "297mm" in CERTIFICATE_CSS and "209.5mm" in CERTIFICATE_CSS, "the sheet stays a hair under 210 mm so it never spills onto a second page"
    printing = CERTIFICATE_CSS[CERTIFICATE_CSS.index("@media print"):]
    assert "body > *:not(.nq-cert-overlay)" in printing and ".nq-cert-toolbar{display:none !important}" in printing
    assert "createPortal(" in CERTIFICATE and "document.body" in CERTIFICATE, "the print rule hides every other child of <body>"
    for needle in ('lang="ar"', 'lang="en"', 'dir="rtl"', 'dir="auto"'):
        assert needle in CERTIFICATE, needle
    # Esc closes it, and it is a labelled modal dialog
    assert "'Escape'" in CERTIFICATE and 'role="dialog"' in CERTIFICATE and 'aria-modal="true"' in CERTIFICATE


def test_browser_workflow_runs_the_certificate_check():
    workflow = (ROOT / ".github" / "workflows" / "web-ui-browser.yml").read_text(encoding="utf-8")
    assert "node scripts/check-certificate.mjs" in workflow and "poppler-utils" in workflow
    script = (ROOT / "web" / "scripts" / "check-certificate.mjs").read_text(encoding="utf-8")
    for needle in ("--print-to-pdf", "print: exactly one page", "control catches: a certificate that spills onto a second page", "process.exit(failures ? 1 : 0)"):
        assert needle in script, needle
