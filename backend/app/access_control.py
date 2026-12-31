"""Custom roles: a company admin decides, page by page, what one of his users may see and change. The rules, with no database, so
they are tested without one (test_access_control.py).

* A role belongs to one company and gives each dashboard page a level: 'none', 'view' or 'manage' (add, change and delete).
* A role only ever REDUCES what the user's account type allows. Every check that existed before (the fixed roles, the company
  boundary) still runs; this is one more check, made first, on the request's path. So a role can never give more than the account
  type has, and a mistake in this file can only refuse too much to someone holding a custom role, never grant.
* A user without a custom role is not touched by any of this.
* Nobody can give more than he has: someone who himself holds a custom role can only make or assign roles his own role covers.

How a request is judged: its path is matched to the longest prefix below. Reading (GET) needs 'view' on any of the rule's pages
(or on one of its extra `read` pages); anything else needs 'manage' on one of its pages. Paths every signed-in person needs are
'open'; paths that are never for a custom role are 'closed' for changes. A path that matches nothing is refused, and a test fails
when a route has no rule, so a new route cannot be forgotten.

The routes are in features/access_roles.py; the check is in auth.current_user."""

LEVELS = ('none', 'view', 'manage')
RANK = {'none': 0, 'view': 1, 'manage': 2}

# The pages a role speaks about, by the dashboard's own page ids, in menu order.
PAGES = ('overview', 'vehicles', 'drivers', 'passengers', 'handover', 'assignment-board', 'messages', 'recognition',
         'live-tracking', 'live-video', 'video-gallery', 'historical-tracking', 'passenger-trips', 'attendance', 'sos-alerts', 'assistance', 'maintenance',
         'mobile-diagnostics', 'safety', 'driving-hours', 'journeys', 'road-speed', 'configuration', 'privacy-audit', 'reports', 'users', 'change-log')

MAX_NAME = 60
READ_METHODS = ('GET', 'HEAD', 'OPTIONS')

# Any method, for everyone signed in: signing in and out, one's own account, the app's routes (a driver never has a custom role).
OPEN = ('/api/v1/auth/', '/api/v1/account/', '/api/v1/public/', '/api/v1/health', '/api/v1/ready', '/api/v1/mobile/',
        '/api/v1/admin/impersonate', '/api/v1/invitations/accept')

# Reading is for everyone signed in (names for pickers, the company's own name and logo, the subscription state shown in the
# shell); changing is never for a custom role.
READ_ONLY = ('/api/v1/companies', '/api/v1/billing', '/api/v1/admin/branding', '/api/v1/whatsapp',
             '/api/v1/admin/wallet-card')   # the handlers themselves let only a Super Admin in

# (prefix, pages, extra pages that may read, True when the list itself (the exact path, nothing under it) is read by everyone
# signed in, because other pages need the names for their pickers)
RULES = (
    ('/api/v1/vehicles', ('vehicles',), (), True),
    ('/api/v1/hardware', ('vehicles',), ('live-tracking', 'historical-tracking'), False),
    ('/api/v1/drivers', ('drivers', 'passengers'), (), True),
    ('/api/v1/driver-accounts', ('drivers', 'passengers'), (), False),
    # documents are kept inside the vehicle's and the driver's own form; cleaning photos are part of Vehicle Handover (December 2026)
    ('/api/v1/fleet/documents', ('vehicles', 'drivers', 'passengers'), (), False),
    ('/api/v1/fleet/document-settings', ('vehicles', 'drivers', 'passengers'), (), False),   # reminder days (18 December 2026)
    ('/api/v1/handover', ('handover',), (), False),
    ('/api/v1/fleet/assignment-board', ('assignment-board',), (), False),
    ('/api/v1/fleet/vehicle-checks', ('handover',), ('assignment-board', 'historical-tracking'), False),
    ('/api/v1/fleet/cleaning', ('handover',), (), False),
    ('/api/v1/announcements', ('messages',), (), False),
    ('/api/v1/recognition', ('recognition',), ('messages',), False),
    ('/api/v1/fleet/live-snapshot', ('live-tracking',), (), False),
    ('/api/v1/fleet/live-position-request', ('live-tracking',), (), False),
    ('/api/v1/fleet/location-shares', ('live-tracking',), (), False),   # share a vehicle's live location (17 December 2026)
    ('/api/v1/fleet/live-active-events', ('live-tracking',), ('configuration',), False),
    ('/api/v1/fleet/trips', ('historical-tracking', 'passenger-trips'), ('live-tracking', 'reports'), False),
    # the dashcam's video (21 December 2026): the list of vehicles with cameras is read by both pages
    ('/api/v1/fleet/videos', ('video-gallery',), ('live-video',), False),
    ('/api/v1/fleet/live-video', ('live-video',), (), False),
    ('/api/v1/fleet/vehicle-trips', ('historical-tracking',), ('live-tracking', 'reports', 'vehicles'), False),   # the vehicle's own trips (21 December 2026)
    ('/api/v1/fleet/events-map', ('historical-tracking',), (), False),
    ('/api/v1/fleet/passed-through', ('historical-tracking',), (), False),
    ('/api/v1/fleet/speeding-sessions', ('historical-tracking',), ('reports', 'safety'), False),
    ('/api/v1/fleet/geofence-crossings', ('safety',), ('historical-tracking', 'reports'), False),
    ('/api/v1/fleet/geofence-visits', ('safety',), ('historical-tracking', 'reports'), False),
    ('/api/v1/fleet/driving-hours', ('driving-hours',), ('safety', 'reports'), False),
    ('/api/v1/fleet/journeys', ('journeys',), ('reports',), False),   # journey management (31 December 2026)
    ('/api/v1/fleet/attendance', ('attendance',), (), False),
    ('/api/v1/fleet/vehicles', ('attendance',), (), False),          # the code of a bus's boarding sticker
    ('/api/v1/fleet/sos-alerts', ('sos-alerts',), (), False),
    ('/api/v1/fleet/crash-checks', ('sos-alerts',), ('safety', 'reports'), False),
    ('/api/v1/fleet/road-speed', ('road-speed',), ('safety', 'reports', 'driving-hours'), False),
    ('/api/v1/workshop', ('assistance',), (), False),
    ('/api/v1/maintenance/mobile-diagnostics', ('mobile-diagnostics',), (), False),
    ('/api/v1/maintenance', ('maintenance',), ('vehicles',), False),
    ('/api/v1/maintenance-schedules', ('maintenance',), ('vehicles',), False),
    ('/api/v1/service-reminders', ('maintenance',), ('vehicles',), False),
    ('/api/v1/service-programs', ('maintenance',), ('vehicles',), False),
    ('/api/v1/odometer-readings', ('maintenance',), ('vehicles',), False),
    ('/api/v1/service-records', ('maintenance',), ('vehicles',), False),
    ('/api/v1/tracking-heartbeats', ('mobile-diagnostics',), (), False),
    ('/api/v1/notification-audit', ('mobile-diagnostics',), ('privacy-audit',), False),
    ('/api/v1/fleet/lifecycle-audit', ('mobile-diagnostics',), ('privacy-audit',), False),
    ('/api/v1/fleet/connection-alerts', ('mobile-diagnostics',), ('overview',), False),
    ('/api/v1/fleet/phase4', ('safety', 'configuration'), ('live-tracking', 'historical-tracking', 'reports', 'overview'), False),
    ('/api/v1/fleet/event-rules', ('configuration',), ('vehicles', 'safety', 'reports'), False),
    ('/api/v1/fleet/in-vehicle-alerts', ('configuration',), ('vehicles', 'safety', 'reports'), False),   # buzzer and voice (19 December 2026)
    ('/api/v1/fleet/truck-bans', ('configuration',), ('vehicles', 'safety', 'reports'), False),   # truck ban times (20 December 2026)
    ('/api/v1/fleet/truck-ban-updates', ('configuration',), (), False),   # Muroor watcher (20 December 2026)
    ('/api/v1/fleet/places', ('drivers',), ('configuration', 'vehicles', 'safety', 'reports'), False),   # countries and cities (20 December 2026)
    ('/api/v1/fleet/company-place', ('drivers',), ('configuration', 'vehicles', 'safety', 'reports'), False),
    ('/api/v1/fleet/truck-bans-settings', ('configuration',), (), False),
    ('/api/v1/fleet/truck-bans-vehicles', ('configuration',), (), False),
    ('/api/v1/fleet/event-policy', ('configuration',), ('safety', 'reports'), False),
    ('/api/v1/fleet/event-conditions', ('configuration',), ('safety', 'reports'), False),
    ('/api/v1/fleet/driving-policy', ('configuration',), ('drivers', 'reports'), False),
    ('/api/v1/fleet/safety-score', ('configuration',), ('reports', 'overview'), False),
    ('/api/v1/fleet/flexible-rag', ('reports', 'configuration'), ('overview',), False),
    ('/api/v1/fleet/settings', ('configuration',), ('live-tracking', 'historical-tracking', 'safety', 'reports', 'overview'), False),
    ('/api/v1/fleet/privacy-requests', ('privacy-audit',), (), False),
    ('/api/v1/privacy-audit', ('privacy-audit',), (), False),
    ('/api/v1/safety-observations', ('privacy-audit', 'safety'), (), False),
    ('/api/v1/fleet/report-subscriptions', ('reports',), (), False),
    ('/api/v1/fleet/report', ('reports',), ('overview',), False),
    ('/api/v1/fleet/monthly-reports', ('reports',), (), False),
    ('/api/v1/fleet/concept-reports', ('reports',), (), False),
    ('/api/v1/fleet/overview', ('overview',), (), False),
    ('/api/v1/dashboard', ('overview',), (), False),
    ('/api/v1/users', ('users',), (), False),
    ('/api/v1/invitations', ('users',), (), False),
    ('/api/v1/roles', ('users',), (), False),
    ('/api/v1/change-log', ('change-log',), (), False),
    ('/api/v1/security-audit', ('change-log',), (), False),
)
_RULES_LONGEST_FIRST = tuple(sorted(RULES, key=lambda rule: -len(rule[0])))


def _under(path: str, prefix: str) -> bool:
    """`path` is the prefix itself or below it ('/api/v1/vehicles' covers '/api/v1/vehicles/5', not '/api/v1/vehicles-x')."""
    if prefix.endswith('/'):
        return path.startswith(prefix)
    return path == prefix or path.startswith(prefix + '/')


def rule_for(path: str):
    """'open', 'read_only', the matching rule, or None when the path has no rule."""
    path = str(path or '').split('?')[0]
    if any(_under(path, prefix) for prefix in OPEN):
        return 'open'
    for rule in _RULES_LONGEST_FIRST:
        if _under(path, rule[0]):
            return rule
    if any(_under(path, prefix) for prefix in READ_ONLY):
        return 'read_only'
    return None


def clean_permissions(raw) -> dict:
    """A level for every page: what was given where it is a level, 'none' for everything else (so a page added later starts closed)."""
    given = raw if isinstance(raw, dict) else {}
    return {page: (given.get(page) if given.get(page) in LEVELS else 'none') for page in PAGES}


def clean_name(name) -> str:
    return ' '.join(str(name or '').split())[:MAX_NAME]


def level(permissions: dict, page: str) -> int:
    return RANK.get((permissions or {}).get(page, 'none'), 0)


def decide(method: str, path: str, permissions: dict) -> tuple:
    """(allowed, why not) for a request made by someone holding a custom role with these permissions."""
    rule = rule_for(path)
    reading = str(method or '').upper() in READ_METHODS
    if rule == 'open':
        return True, ''
    if rule == 'read_only':
        return (True, '') if reading else (False, 'Your role cannot change this')
    if rule is None:
        return False, 'Your role does not include this'
    prefix, pages, read_pages, lookup = rule
    if reading:
        if (lookup and str(path or '').split('?')[0].rstrip('/') == prefix) or any(level(permissions, page) >= 1 for page in pages + read_pages):
            return True, ''
        return False, 'Your role does not include this page'
    if any(level(permissions, page) >= 2 for page in pages):
        return True, ''
    return False, 'Your role can view this page but not change it' if any(level(permissions, page) >= 1 for page in pages) \
        else 'Your role does not include this page'


def covers(mine: dict | None, theirs: dict) -> bool:
    """May someone whose own permissions are `mine` (None = no custom role: everything his account type allows) give `theirs`?"""
    if mine is None:
        return True
    return all(level(mine, page) >= level(theirs, page) for page in PAGES)


# Account types that can be given a custom role, and who may give one to whom.
ASSIGNABLE = ('fleet_manager', 'representative', 'workshop_staff', 'company_admin')


def assign_problem(actor_role: str, actor_id: int, target) -> str:
    """'' when the actor may set the custom role of `target` (id, role, is_active); otherwise why not."""
    if actor_role not in ('super_admin', 'company_admin'):
        return 'Only a company admin can set roles'
    if target is None:
        return 'User not found'
    if getattr(target, 'id', None) == actor_id:
        return 'You cannot change your own role'
    role = getattr(target, 'role', None)
    if role not in ASSIGNABLE:
        return 'A custom role is for a dashboard account of a company'
    if role == 'company_admin' and actor_role != 'super_admin':
        return 'Only a Super Admin can limit a company admin'
    return ''
