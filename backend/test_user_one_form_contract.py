"""Dashboard: ONE page adds a user (and sends the invitation) and edits a user (web/src/UserEditPage.tsx, rules in web/src/userFormUi.ts, opened from App.tsx).

No database or browser needed: these read the source. What each field does in a browser is checked by web/scripts/check-user-form.mjs
("Web UI in a real browser" workflow), the rules by web/tests/user_form.test.ts, the server by the invitation and user tests.

Why these pins: before, "+ Add user and send invitation" was a separate small form inside App.tsx (with its own state and rules, next to two
older unused add-user helpers) and the editor was another page with its own boxes and rules. Two places meant two sets of rules that drift.
Now there is one, and what it sends is exactly what the server's two routes accept.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web" / "src"
FORM = (WEB / "userFormUi.ts").read_text(encoding="utf-8")
EDITOR = (WEB / "UserEditPage.tsx").read_text(encoding="utf-8")
APP = (WEB / "App.tsx").read_text(encoding="utf-8")
INVITATIONS = (ROOT / "backend" / "app" / "features" / "invitations.py").read_text(encoding="utf-8")
RECORDS = (ROOT / "backend" / "app" / "features" / "admin_records.py").read_text(encoding="utf-8")
MODELS = (ROOT / "backend" / "app" / "models.py").read_text(encoding="utf-8")
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
BROWSER = (ROOT / ".github" / "workflows" / "web-ui-browser.yml").read_text(encoding="utf-8")


def _fields(source: str, cls: str) -> set[str]:
    body = source.split(f"class {cls}(BaseModel):", 1)[1].split("\n\n", 1)[0]
    return set(re.findall(r"^\s{4}(\w+):", body, re.M))


def _type_keys(name: str) -> set[str]:
    body = FORM.split(f"export type {name} = {{", 1)[1].split("};", 1)[0]
    return set(re.findall(r"(\w+)\??:", body))


def _list(source: str, name: str) -> list[str]:
    body = source.split(f"export const {name} = [", 1)[1].split("]", 1)[0]
    return re.findall(r"'(\w+)'", body)


def test_adding_sends_exactly_the_fields_the_server_takes_for_an_invitation():
    server = _fields(INVITATIONS, "InvitationIn")
    assert _type_keys("UserCreateBody") == server
    returned = FORM.split("export function createBody", 1)[1].split("\n}\n", 1)[0]
    sent = set(re.findall(r"(\w+):", returned.split("return {", 1)[1]))
    assert sent == server, sent ^ server


def test_editing_sends_only_fields_the_server_accepts_for_a_user_change_and_never_an_email():
    server = _fields(RECORDS, "UserEdit")
    assert _type_keys("UserUpdateBody") == server
    changed = set(re.findall(r"changes\.(\w+) =", FORM))
    assert changed == server, "every field the person can change is sent, nothing else"
    assert "email" not in FORM.split("export function updateBody", 1)[1].split("\n}\n", 1)[0], "an e-mail changes only through the verified flow"
    assert "/api/v1/users/${editingUserId}`,{method:'PATCH'" in APP


def test_the_limits_and_the_roles_in_the_form_are_the_servers():
    assert re.search(r"full_name: str = Field\(min_length=2, max_length=160\)", INVITATIONS)
    assert re.search(r"full_name: str \| None = Field\(default=None, min_length=2, max_length=160\)", RECORDS)
    assert "export const MIN_NAME = 2;" in FORM and "export const MAX_NAME = 160;" in FORM
    assert re.search(r"email: Mapped\[str\] = mapped_column\(String\(255\)", MODELS) and "export const MAX_EMAIL = 255;" in FORM
    # every role the editor can give is a role the PATCH accepts, and the add form offers only roles an invitation can carry
    patch_roles = set(re.findall(r"'(\w+)'", re.search(r"not in \{([^}]*)\}", RECORDS.split("def edit_user", 1)[1]).group(1)))
    assert set(_list(FORM, "ROLES")) == patch_roles
    invite_roles = set(re.findall(r"'(\w+)'", re.search(r"allowed=\{([^}]*)\}", INVITATIONS).group(1)))
    assert set(_list(FORM, "CREATE_ROLES")) <= invite_roles
    assert "DEFAULT_CREATE_ROLE = 'company_admin'" in FORM
    for needle in ("minLength={MIN_NAME} maxLength={MAX_NAME} value={form.name}", "maxLength={MAX_EMAIL}", 'type="email" required'):
        assert needle in EDITOR, needle


def test_a_company_user_needs_a_company_and_only_a_platform_administrator_has_none():
    assert "if cid is not None: raise HTTPException(422,'Super Admin cannot belong to a client company')" in RECORDS
    assert "return role !== 'super_admin';" in FORM
    assert "company_id: Number(form.companyId)" in FORM, "adding sends the company the top bar selected"
    assert "companyId={Number(activeCompanyId)}" in APP
    assert "elif cid is None or not db.get(Company,cid): raise HTTPException(422,'Valid company required')" in INVITATIONS
    # editing: the company is sent as null for a platform administrator, whatever is left in the box
    assert "if (nextCompany(form) !== user.company_id) changes.company_id = nextCompany(form);" in FORM


def test_there_is_one_page_for_both_and_the_old_inline_form_and_its_dead_helpers_are_gone():
    assert "<UserEditPage key=\"new-user\" user={null}" in APP, "adding opens the editor with no user"
    assert "onCreate={createUserFromEditor}" in APP
    assert "<UserEditPage key={u.id} user={u}" in APP, "editing opens the same editor with the user"
    for old in ("accountForm", "setAccountForm", "submitAccount", "sendInvite", "setInvite", "newUser", "setNewUser", "addUser",
                "+ Add user and send invitation", "Create user + Send invitation"):
        assert not re.search(rf"(?<![\w]){re.escape(old)}(?![\w])", APP), f"{old}: the separate add form (or a helper nobody used) was removed"
    # the list is its own page (December 2026 redesign): Add user at the top, inviting and reminding in each row's ⋮ menu
    page = (ROOT / 'web' / 'src' / 'UsersAccess.tsx').read_text(encoding='utf-8')
    listing = APP.split("tab==='users' && canCreateUsers && (creatingUser", 1)[1].split("<UsersAccess ", 1)[1].split("/>)}", 1)[0]
    assert "onAdd={beginUserCreate}" in listing and "onMail={u=>{void mailUser(u);}}" in listing
    assert "className=\"entry-form\"" not in page and "Registered users" not in page and "Registered users" not in APP, "no second form, no Registered users"
    assert "<button type=\"button\" className=\"primary\" onClick={p.onAdd}><Plus size={16}/> {en ? 'Add user' : 'إضافة مستخدم'}</button>" in page
    # the server lets only a super administrator invite, and only a super administrator sees the Users tab at all
    assert "allow(admin,'super_admin')" in INVITATIONS.split("def invite_user", 1)[1][:120]
    assert "const canCreateUsers=me.role==='super_admin';" in APP
    # resending an invitation to a pending user is a different job and stays where it was
    assert "async function resendInvite" in APP
    helpers = (ROOT / 'web' / 'src' / 'usersAccessUi.ts').read_text(encoding='utf-8')
    assert "if (!u.is_active) return lang === 'en' ? 'Send invitation' : 'إرسال دعوة';" in helpers
    assert "return lang === 'en' ? 'Send sign-in reminder' : 'إرسال تذكير بالدخول';" in helpers


def test_adding_posts_to_the_invitation_route_and_refreshes_and_closes_like_editing_does():
    creator = APP.split("async function createUserFromEditor", 1)[1].split("\n  }\n", 1)[0]
    assert "request('/api/v1/invitations',{method:'POST',body:JSON.stringify(user)})" in creator
    assert "setCreatingUser(false);await loadUsers();" in creator
    assert creator.index("request(") < creator.index("setCreatingUser(false)"), "the page stays open when the server refuses"
    opener = APP.split("function beginUserCreate()", 1)[1].split("\n  }\n", 1)[0]
    assert "if(!activeCompanyId)" in opener and "Select a company in the top bar first." in opener
    assert "setCreatingUser(false);setTab('users');setEditingUserId(u.id)" in APP, "opening a user closes the new-user page"


def test_the_editor_asks_before_throwing_work_away_and_shows_a_refusal_on_the_page():
    assert "if(changed&&!window.confirm(words.discard))return;" in EDITOR
    assert "setError(err instanceof Error?err.message:String(err))" in EDITOR
    assert "const problem=formProblem(user,form,companies.map(c=>c.id),isSelf,lang);" in EDITOR
    assert EDITOR.index("formProblem(") < EDITOR.index("setBusy(true)"), "checked before anything is sent"
    assert "if(busy||!changed)return;" in EDITOR, "a double click cannot create the user twice"


def test_a_new_user_has_no_status_box_and_no_two_step_section_because_nothing_exists_yet():
    assert "{!creating&&<section className=\"nq-ve-section\" id=\"nq-user-status\">" in EDITOR
    assert "{!creating&&api&&token&&user&&!isSelf&&user.role!=='driver'&&<section" in EDITOR or "{api&&token&&user&&!isSelf&&user.role!=='driver'&&<section" in EDITOR
    assert "{!creating&&<span className=\"nq-ve-availability\">" in EDITOR
    assert "(creating?CREATE_ROLES:ROLES).map" in EDITOR


def test_the_form_module_has_no_imports_and_the_tests_run_in_ci():
    assert not re.search(r"^\s*import\s", FORM, re.M), "no imports, so plain Node can test it"
    for forbidden in ("fetch(", "localStorage", "sessionStorage", "document.", "window."):
        assert forbidden not in FORM, forbidden
    assert "node --experimental-strip-types --disable-warning=ExperimentalWarning --test tests/*.test.ts" in CI
    assert (ROOT / "web" / "tests" / "user_form.test.ts").exists()
    assert "node scripts/check-user-form.mjs" in BROWSER


def test_every_text_has_both_languages_and_the_arabic_is_not_a_copy_of_the_english():
    block = FORM.split("export function modeText", 1)[1]
    pairs = re.findall(r"(\w+): ar\s*\?\s*'([^']+)'\s*:\s*'([^']+)'", block)
    assert len(pairs) >= 16, len(pairs)
    for key, arabic, english in pairs:
        assert arabic != english, key
        assert re.search(r"[؀-ۿ]", arabic), key
    for role, english, arabic in re.findall(r"(\w+): \['([^']+)', '([^']+)'\]", FORM):
        assert re.search(r"[؀-ۿ]", arabic), role
