"""The account type (company or individual): the model, migration 0008, the API schemas, the one rule that differs (a driver of an
individual needs no site / department) and the web screens must agree.

No database needed: these read the source. The behaviour on a real database is in test_account_type_postgres.py.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "backend" / "app"


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


MODELS = read("backend", "app", "models.py")
SCHEMAS = read("backend", "app", "schemas.py")
DIRECTORY = read("backend", "app", "features", "directory.py")
EDIT = read("backend", "app", "features", "admin_records.py")
MIGRATION = read("backend", "app", "migrations", "versions", "0008_account_type.py")
UI = read("web", "src", "accountTypeUi.ts")
APP_TSX = read("web", "src", "App.tsx")
EDITOR = read("web", "src", "CompanyEditPage.tsx")
CSS = read("web", "src", "vehicle-editor.css")
CI = read(".github", "workflows", "ci.yml")


def test_the_model_and_the_migration_describe_the_same_column_and_rule():
    assert re.search(r'account_type: Mapped\[str\] = mapped_column\(String\(12\), nullable=False, default="company"', MODELS)
    assert "companies_account_type_check" in MODELS and "companies_account_type_check" in MIGRATION
    assert "IN ('company','individual')" in MODELS and "IN ('company','individual')" in MIGRATION
    assert "account_type character varying(12) DEFAULT 'company' NOT NULL" in MIGRATION, "existing accounts stay companies"
    assert 'revision = "0008"' in MIGRATION and 'down_revision = "0007"' in MIGRATION
    assert "DROP COLUMN account_type" in MIGRATION, "the revision can be undone"


def test_the_api_takes_and_returns_only_the_two_types():
    assert 'AccountType = Literal["company", "individual"]' in SCHEMAS
    assert re.search(r'class CompanyCreate.*?account_type: AccountType = "company"', SCHEMAS, re.S), "create defaults to company"
    assert re.search(r"class CompanyOut.*?account_type: AccountType", SCHEMAS, re.S)
    assert "account_type: Literal['company','individual'] | None = None" in EDIT, "an edit that leaves it out keeps it"


def test_creating_and_editing_are_for_the_super_admin_and_audited():
    create = DIRECTORY.split("def create_company", 1)[1].split("@app.", 1)[0]
    assert "allow(user,'super_admin')" in create
    assert "account_type=payload.account_type" in create
    assert "detail={'account_type':row.account_type}" in create
    edit = EDIT.split("def edit_company", 1)[1].split("@app.", 1)[0]
    assert "allow(user,'super_admin')" in edit
    assert "type_changed=payload.account_type is not None and payload.account_type!=row.account_type" in edit
    assert "'account_type':row.account_type" in edit


def test_only_a_company_driver_needs_a_site_and_the_web_asks_the_same():
    onboarding = DIRECTORY.split("class DriverOnboarding", 1)[1].split("def onboard_driver", 1)[0]
    assert "site_name: str = Field(default='',max_length=160)" in onboarding
    handler = DIRECTORY.split("def onboard_driver", 1)[1].split("@app.", 1)[0]
    assert "account.account_type!='individual' and len(site_name)<2" in handler
    assert "raise HTTPException(422" in handler.split("len(site_name)<2", 1)[1][:80]
    assert "site_name=site_name" in handler, "the cleaned text is what is stored"
    # the web keeps the same number (two characters) and sends nothing for an individual: that rule lives in the driver form module
    form = (ROOT / "web" / "src" / "driverFormUi.ts").read_text(encoding="utf-8")
    assert "export const MIN_SITE = 2;" in form and "form.site.trim().length < MIN_SITE" in form
    assert "site_name: needsSite ? form.site.trim() : ''" in form
    assert "return !isIndividual(account);" in UI, "needsSite comes from the account type"


def test_the_web_and_the_server_know_the_same_two_types():
    web = re.search(r"ACCOUNT_TYPES: readonly AccountType\[\] = \[(.*?)\]", UI).group(1)
    server = re.search(r'AccountType = Literal\[(.*?)\]', SCHEMAS).group(1)
    pick = lambda text: re.findall(r"['\"](\w+)['\"]", text)
    assert pick(web) == pick(server) == ["company", "individual"]
    assert "type AccountType = 'company' | 'individual'" in UI
    assert "account_type?:AccountType" in APP_TSX and "account_type?:AccountType" in EDITOR


def test_the_web_screens_use_the_helpers():
    assert "createBody(companyName,companyType)" in APP_TSX, "the add form sends the chosen type"
    assert 'type="radio" name="account-type"' in APP_TSX
    assert "nq-account-badge" in APP_TSX and "accountTypeOf(c)" in APP_TSX
    # the driver page (adding and editing) is told whether a site is wanted, from the account's type, and asks for it only then
    assert "needsSite={siteRequired(activeAccount)}" in APP_TSX
    assert "needsSite={siteRequired(companies.find(c=>c.id===d.company_id))}" in APP_TSX
    driver_page = (ROOT / "web" / "src" / "DriverEditPage.tsx").read_text(encoding="utf-8")
    assert "{needsSite&&<label>" in driver_page
    assert "site_name: needsSite ? form.site.trim() : ''" in (ROOT / "web" / "src" / "driverFormUi.ts").read_text(encoding="utf-8")
    assert "{!isIndividual(companies.find" in APP_TSX, "the history site filter is left out for a person"
    assert "colSpan={7}" in APP_TSX and APP_TSX.count("<th>{lang==='en'?'Type':'النوع'}</th>") == 1, "header and rows have the same number of columns"
    # the editor sends the type only when it changed, so an old value is never rewritten by an unrelated edit
    assert "if(type!==originalType)changes.account_type=type;" in EDITOR
    assert "changed=name.trim()!==company.name||logo!==initialLogo||type!==originalType" in EDITOR
    for selector in (".nq-account-type", ".nq-account-badge.is-company", ".nq-account-badge.is-individual", ".nq-ve-hint"):
        assert selector in CSS


def test_the_web_helper_module_stays_free_of_imports_so_node_can_test_it():
    assert not re.search(r"^\s*import\s", UI, re.M)
    assert not re.search(r"\b(fetch|request|localStorage|sessionStorage)\(", UI)


def test_ci_expects_the_new_head_runs_the_postgres_test_and_allows_the_new_column():
    # CI names the newest revision in three places; a later migration moves them (this test follows the real newest file)
    versions = sorted(p.name[:4] for p in (APP / "migrations" / "versions").glob("[0-9][0-9][0-9][0-9]_*.py"))
    head = versions[-1]
    assert head >= "0008" and versions == [f"{n:04d}" for n in range(1, int(head) + 1)], "one unbroken chain"
    assert CI.count(f'test "$(version_of fresh)" = "{head}"') >= 1 and f'test "$(version_of existing)" = "{head}"' in CI
    assert f'test "$(version_of service)" = "{head}"' in CI
    assert "backend/test_account_type_postgres.py" in CI
    assert "account_type" in CI.split("must_not grep -qvE", 1)[1].split("added.txt", 1)[0], "the added column of 0008 is allowed in the upgrade check"
    # the probe revisions that the tests of the migration runner add sit on top of the newest revision
    probe = f"{int(head) + 1:04d}"
    assert f'cat > ci_rev/{probe}_ci_good.py' in CI and f'down_revision = "{head}"' in CI


def test_documentation_mentions_the_new_pieces():
    dev = read("docs", "DEVELOPMENT.md")
    assert "test_account_type_postgres.py" in dev and "test_account_type_contract.py" in dev
    assert "account_type" in read("docs", "compliance", "DATA_INVENTORY.md")
    assert "0008" in read("docs", "ARCHITECTURE.md")
    assert "Phase 8.5" in read("CHANGELOG.md")
