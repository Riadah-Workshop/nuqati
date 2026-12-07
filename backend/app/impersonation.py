"""A Super Admin signs in as a company's user to see what that user sees and to help (add a driver, draw a geofence), without ever
asking for the user's password. The rules, with no database, so they are tested without one (test_impersonation.py).

* Only a Super Admin can start it, with a written reason, and only for a dashboard account of a company (never another Super Admin,
  never a driver's phone login, never a deactivated account).
* The session lasts 30 minutes and cannot be renewed; it ends at once when the Super Admin signs out or either account changes.
* Everything done in it is recorded under the Super Admin's own name, marked "as <user>" (the audit trail and the change log).
* What belongs to the user alone cannot be touched in it: the password, the e-mail address, two-step sign-in, signing the user out,
  and other users' accounts.

The routes are in features/impersonation.py; the token is checked in auth.current_user."""

LIFETIME_SECONDS = 30 * 60
MIN_REASON = 5
TARGET_ROLES = ('company_admin', 'fleet_manager', 'representative', 'workshop_staff')
# What may be asked for with any method while signed in as someone else.
ALWAYS_ALLOWED = ('/api/v1/admin/impersonate/stop',)
# Changes under these paths are the user's own to make (reading stays possible).
BLOCKED_PREFIXES = ('/api/v1/auth/', '/api/v1/account/', '/api/v1/users', '/api/v1/roles', '/api/v1/invitations', '/api/v1/admin/')
READ_METHODS = ('GET', 'HEAD', 'OPTIONS')


def target_problem(actor_role, actor_id, target) -> str:
    """'' when `target` (anything with id, role, is_active) may be signed in as by this actor; otherwise why not."""
    if actor_role != 'super_admin':
        return 'Only a Super Admin can sign in as another user'
    if target is None:
        return 'User not found'
    if getattr(target, 'id', None) == actor_id:
        return 'This is your own account'
    if getattr(target, 'role', None) not in TARGET_ROLES:
        return 'Only a company dashboard account can be opened this way (not a Super Admin, not a driver login)'
    if not getattr(target, 'is_active', False):
        return 'This account is deactivated'
    return ''


def clean_reason(reason) -> str:
    """The reason as it is stored: trimmed, one line, at most 200 characters; '' when it is too short to mean anything."""
    text = ' '.join(str(reason or '').split())[:200]
    return text if len(text) >= MIN_REASON else ''


def blocked(method, path) -> bool:
    """True for a request that must be refused while signed in as someone else."""
    path = str(path or '')
    if path in ALWAYS_ALLOWED:
        return False
    if str(method or '').upper() in READ_METHODS:
        return False
    return any(path.startswith(prefix) for prefix in BLOCKED_PREFIXES)


def session_stands(actor, target, actor_version_in_token) -> bool:
    """Checked on every request: the Super Admin is still an active Super Admin with the same sign-in version, and the user is still
    a company dashboard account."""
    if actor is None or not getattr(actor, 'is_active', False) or getattr(actor, 'role', None) != 'super_admin':
        return False
    try:
        if int(actor_version_in_token) != int(getattr(actor, 'auth_version', 0) or 0):
            return False
    except (TypeError, ValueError):
        return False
    return getattr(target, 'role', None) in TARGET_ROLES and getattr(target, 'id', None) != getattr(actor, 'id', None)


def label(actor_label: str, target_label: str) -> str:
    return f'{actor_label} as {target_label}'[:200]
