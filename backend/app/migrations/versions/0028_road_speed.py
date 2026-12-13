"""Speeding judged by the road's own limit (app/road_speed_logic.py, features/road_speed.py, road_speed_check.py).

    road_segments        the main roads and highways of Saudi Arabia from OpenStreetMap, in pieces of at most 800 m, filed by a grid
                         cell of 0.01 degrees; loaded in full each time (a new `version`), the old version removed afterwards
    road_speed_trips     one line per completed trip that was checked: kilometres by where the limit came from (a sign, the road
                         type, a street, unknown) and how many findings
    road_speed_findings  one line per stretch of speeding against the road's limit, with the manager's review ("correct" / "wrong")

All three are machine data written by the server, so they are left out of the change log (the list of excluded tables is replaced
with a longer one); a manager's review is recorded in the security audit instead.
"""
from alembic import op

revision = "0028"
down_revision = "0027"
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
        'auth_attempt_buckets', 'dashboard_account_tokens', 'driver_device_sessions', 'user_mfa', 'user_mfa_recovery_codes'"""
EXCLUDED_NOW = EXCLUDED_BEFORE + """,
        'road_segments', 'road_speed_trips', 'road_speed_findings'"""


def _excluded(names: str) -> str:
    return f"CREATE OR REPLACE FUNCTION nuqati_change_log_excluded() RETURNS text[] LANGUAGE sql IMMUTABLE AS $$\n    SELECT ARRAY[{names}\n    ]::text[]\n$$"


def upgrade():
    op.execute(_excluded(EXCLUDED_NOW))
    op.execute("""
        CREATE TABLE road_segments (
            id bigserial PRIMARY KEY,
            version integer NOT NULL,
            cell_y integer NOT NULL,
            cell_x integer NOT NULL,
            category smallint NOT NULL CHECK (category IN (2, 3)),
            sign smallint,
            one_way boolean NOT NULL DEFAULT false,
            lat1 double precision NOT NULL,
            lon1 double precision NOT NULL,
            lat2 double precision NOT NULL,
            lon2 double precision NOT NULL)""")
    op.execute("CREATE INDEX ix_road_segments_cell ON road_segments (version, cell_y, cell_x)")
    op.execute("""
        CREATE TABLE road_speed_trips (
            trip_id integer PRIMARY KEY REFERENCES trips(id) ON DELETE CASCADE,
            company_id integer NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
            checked_at timestamp with time zone NOT NULL DEFAULT now(),
            mode varchar(8) NOT NULL,
            road_data_version integer,
            km_sign real NOT NULL DEFAULT 0,
            km_road real NOT NULL DEFAULT 0,
            km_street real NOT NULL DEFAULT 0,
            km_unknown real NOT NULL DEFAULT 0,
            findings integer NOT NULL DEFAULT 0)""")
    op.execute("CREATE INDEX ix_road_speed_trips_company ON road_speed_trips (company_id, checked_at DESC)")
    op.execute("""
        CREATE TABLE road_speed_findings (
            id bigserial PRIMARY KEY,
            company_id integer NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
            driver_id integer NOT NULL REFERENCES drivers(id) ON DELETE CASCADE,
            trip_id integer NOT NULL REFERENCES trips(id) ON DELETE CASCADE,
            vehicle_class varchar(2) NOT NULL DEFAULT 'LV',
            kind varchar(24) NOT NULL,
            started_at timestamp with time zone NOT NULL,
            ended_at timestamp with time zone NOT NULL,
            seconds integer NOT NULL,
            peak_kmh real NOT NULL,
            limit_kmh smallint NOT NULL,
            source varchar(8) NOT NULL,
            category varchar(8) NOT NULL,
            latitude double precision,
            longitude double precision,
            phone_flagged boolean NOT NULL DEFAULT false,
            mode varchar(8) NOT NULL,
            event_id integer REFERENCES driving_events(id) ON DELETE SET NULL,
            review varchar(8) CHECK (review IN ('correct', 'wrong')),
            reviewed_by integer REFERENCES users(id) ON DELETE SET NULL,
            reviewed_at timestamp with time zone,
            created_at timestamp with time zone NOT NULL DEFAULT now())""")
    op.execute("CREATE INDEX ix_road_speed_findings_company ON road_speed_findings (company_id, started_at DESC)")
    op.execute("CREATE INDEX ix_road_speed_findings_trip ON road_speed_findings (trip_id)")


def downgrade():
    op.execute("DROP TABLE road_speed_findings")
    op.execute("DROP TABLE road_speed_trips")
    op.execute("DROP TABLE road_segments")
    op.execute(_excluded(EXCLUDED_BEFORE))
