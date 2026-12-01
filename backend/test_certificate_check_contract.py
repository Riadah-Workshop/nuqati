"""The QR code on a printed certificate, the issue date and the public check page: the server route, the web page that calls it, the
printed certificate and the files that carry them must agree.

No database needed: these read the source. The behaviour on a real database is in test_certificate_check_postgres.py, the real browser
checks (printing, the QR code on the page, the public page on desktop and phone) are in web/scripts/check-certificate.mjs.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


RECOGNITION = read("backend", "app", "features", "recognition.py")
LOGIC = read("backend", "app", "recognition_logic.py")
UI = read("web", "src", "recognitionUi.ts")
CHECK_PAGE = read("web", "src", "CertificateCheck.tsx")
SHEET = read("web", "src", "Certificate.tsx")
RECOGNITION_TAB = read("web", "src", "Recognition.tsx")
APP = read("web", "src", "App.tsx")
ENCODER = read("web", "src", "qrEncoder.ts")
QR_COMPONENT = read("web", "src", "QrCode.tsx")
CI = read(".github", "workflows", "ci.yml")
BROWSER = read(".github", "workflows", "web-ui-browser.yml")
RUNNER = read("web", "scripts", "check-certificate.mjs")
GUARDS = read("backend", "test_security_guards.py")


def handler():
    return RECOGNITION.split("def check_certificate", 1)[1]


def test_the_server_route_is_the_one_the_public_page_calls():
    assert "@app.get('/api/v1/public/certificates/{number}')" in RECOGNITION
    assert "`${API}/api/v1/public/certificates/${encodeURIComponent(number)}`" in CHECK_PAGE
    assert "cache: 'no-store'" in CHECK_PAGE


def test_the_route_answers_only_four_fields_and_reads_nothing_private():
    body = handler()
    assert "return {'status': 'revoked' if row['revoked_at'] else 'valid', 'kind': row['kind'], 'rank': row['rank'], 'month': row['month']}" in body
    select = body.split('SELECT', 1)[1].split('"""', 1)[0]
    for private in ("full_name", "d.name", "score", "revoke_reason", "company", "distance", "driver_id", "JOIN drivers", "JOIN companies"):
        assert private not in select, f"the public route must not read {private}"
    assert "WHERE a.certificate_no = :n" in select


def test_the_route_is_throttled_not_cached_and_listed_as_reviewed_public():
    body = handler()
    assert "enforce_auth_limit(db, request, 'certificate-check'," in body
    assert body.index("enforce_auth_limit(") < body.index("db.execute("), "the throttle counts before the database is asked"
    assert "response.headers['Cache-Control'] = 'no-store'" in body
    assert "'Cache-Control': 'no-store'" in RECOGNITION.split("def _not_found", 1)[1].split("\n\n", 1)[0]
    assert "current_user" not in body and "Depends(current_user)" not in RECOGNITION.split("def check_certificate", 1)[0].rsplit("@app.get", 1)[1]
    assert '("features/recognition.py", "GET", "/api/v1/public/certificates/{number}")' in GUARDS
    assert '"check_certificate"' in GUARDS.split("THROTTLED_PUBLIC_HANDLERS", 1)[1]


def test_a_wrong_number_and_a_made_up_one_get_the_same_answer():
    body = handler()
    assert body.count("raise _not_found()") == 2
    assert "Certificate not found" in RECOGNITION


def test_the_web_and_the_server_use_the_same_certificate_number_alphabet_and_rule():
    server = re.search(r"_ALPHABET = '([^']+)'", LOGIC).group(1)
    web = re.search(r"CERTIFICATE_ALPHABET = '([^']+)'", UI).group(1)
    assert server == web
    assert "len(body) != 12" in LOGIC and "body.length !== 12" in UI


def test_the_qr_code_address_is_the_page_the_app_opens():
    assert "`${origin.replace(/\\/+$/, '')}/?certificate=${number}`" in UI
    # App.tsx opens the check page for that query before it shows the sign-in screen
    check = "if(/[?&]certificate=/.test(window.location.search)) return <CertificateCheck number={certificateNumberFromSearch(window.location.search)} />;"
    assert check in APP
    assert APP.index(check) < APP.index("if(!token || !me) return <div className=\"login-screen\">")
    assert "certificateNumberFromSearch" in UI


def test_the_public_page_has_no_session_and_no_storage():
    for forbidden in ("Authorization", "localStorage", "sessionStorage", "request(", "credentials", "token"):
        assert forbidden not in CHECK_PAGE, forbidden
    assert "name = 'robots'" in CHECK_PAGE and "noindex" in CHECK_PAGE


def test_the_printed_certificate_has_the_date_and_the_qr_only_when_it_is_given_them():
    assert "{text.issued && <small className=\"nq-cert-issued\">" in SHEET
    assert "{verifyUrl && <div className=\"nq-cert-qr\">" in SHEET
    assert "issuedAt={result.published_at}" in RECOGNITION_TAB
    assert "verifyUrl={cert.award.certificate_no ? verifyUrl(window.location.origin, cert.award.certificate_no) : null}" in RECOGNITION_TAB


def test_the_qr_encoder_and_component_make_nothing_leave_the_page():
    assert not re.search(r"^\s*import\s", ENCODER, re.M), "the encoder has no imports so Node can test it"
    for source in (ENCODER, QR_COMPONENT):
        assert not re.search(r"\b(fetch|XMLHttpRequest|WebSocket|localStorage)\b|https?://", source.replace("https?://", "")), "no network, no storage"
    assert "<svg" in QR_COMPONENT and "<img" not in QR_COMPONENT, "the code is drawn inline"


def test_no_two_web_source_files_differ_only_by_letter_case():
    names = [p.name for p in (ROOT / "web" / "src").iterdir() if p.is_file()]
    lower = [n.lower() for n in names]
    clashes = sorted({n for n in lower if lower.count(n) > 1})
    assert not clashes, f"these file names differ only by case and break on macOS and Windows: {clashes}"


def test_the_checks_run_in_ci():
    assert "backend/test_certificate_check_postgres.py" in CI
    assert "node scripts/check-certificate.mjs" in BROWSER
    for scene in ("check-page", "QR code", "public check page"):
        assert scene in RUNNER, scene
    assert RUNNER.count("'Issued on 2 December 2026'") == 1


def test_documentation_mentions_the_new_pieces():
    assert "Phase 6.6" in read("CHANGELOG.md")
    inventory = read("docs", "compliance", "DATA_INVENTORY.md")
    assert "/api/v1/public/certificates" in inventory
    dev = read("docs", "DEVELOPMENT.md")
    assert "test_certificate_check_postgres.py" in dev and "test_certificate_check_contract.py" in dev
