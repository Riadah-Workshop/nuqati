"""Requests to delete an account (app/features/account_lifecycle.py), December 2026.

    account_deletion_requests   one line per request: from the app or My account (a signed-in person, `user_id`), or from the
                                public page /delete-account (no sign-in: `contact` is how the person can be reached). The company
                                (or, for a public request, the workshop) completes or declines it; completing it removes the
                                person's details from the account (anonymises it) and ends every session.

At most one open request per account. The table holds a person's contact details and the request itself is recorded in the security
audit, so it is left out of the change log (the list of excluded tables is replaced with a longer one, as in 0028).
"""
from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None

EXCLUDED_BEFORE = """
        'change_log', 'alembic_version',
        'driver_locations', 'telematics_points', 'trips', 'driving_events', 'geofence_visits', 'driver_connection_alerts',
        'mobile_gps_sample_receipts', 'mobile_safety_event_receipts', 'mobile_safety_observation', 'mobile_tracking_heartbeat',
        'mobile_trip_client_ids', 'mobile_trip_numbers', 'deleted_mobile_trip_clients', 'mobile_diagnostics', 'push_devices',
        'announcement_recipients',
        'security_audit', 'admin_trip_deletion_audit', 'admin_trip_end_audit', 'company_delete_audit', 'handover_audit',
        'mobile_lifecycle_audit', 'mobile_notification_audit', 'mobile_privacy_audit',
        'auth_attempt_buckets', 'dashboard_account_tokens', 'driver_device_sessions', 'user_mfa', 'user_mfa_recovery_codes',
        'road_segments', 'road_speed_trips', 'road_speed_findings'"""
EXCLUDED_NOW = EXCLUDED_BEFORE + """,
        'account_deletion_requests'"""


def _excluded(names: str) -> str:
    return f"CREATE OR REPLACE FUNCTION nuqati_change_log_excluded() RETURNS text[] LANGUAGE sql IMMUTABLE AS $$\n    SELECT ARRAY[{names}\n    ]::text[]\n$$"


def upgrade():
    op.execute(_excluded(EXCLUDED_NOW))
    op.execute("""
        CREATE TABLE account_deletion_requests (
            id bigserial PRIMARY KEY,
            user_id integer REFERENCES users(id) ON DELETE SET NULL,
            company_id integer REFERENCES companies(id) ON DELETE CASCADE,
            source varchar(8) NOT NULL CHECK (source IN ('app', 'web', 'public')),
            contact varchar(255) NOT NULL DEFAULT '',
            reason varchar(500) NOT NULL DEFAULT '',
            status varchar(10) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'completed', 'declined', 'cancelled')),
            requested_at timestamp with time zone NOT NULL DEFAULT now(),
            handled_at timestamp with time zone,
            handled_by integer REFERENCES users(id) ON DELETE SET NULL,
            note varchar(500) NOT NULL DEFAULT '')""")
    op.execute("CREATE UNIQUE INDEX uq_account_deletion_requests_open ON account_deletion_requests (user_id) "
               "WHERE status = 'pending' AND user_id IS NOT NULL")
    op.execute("CREATE INDEX ix_account_deletion_requests_company ON account_deletion_requests (company_id, status, requested_at DESC)")


def downgrade():
    op.execute("DROP TABLE account_deletion_requests")
    op.execute(_excluded(EXCLUDED_BEFORE))
