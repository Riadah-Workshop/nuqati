"""A tracker's inputs: which one is the ignition and which one is the panic button (22 December 2026, the owner).

* telematics_devices.ignition_source: 'auto' (the tracker's own ignition signal when the make has one, otherwise its first
  input), 'tracker', 'input:<n>', 'power' (the vehicle's voltage) or 'movement'. app/tracker_params.py.
* telematics_devices.panic_input: 'auto' (the input after the ignition's), 'none', or the input's number.
* telematics_devices.panic_on: the panic input's last state, so that one press raises one alert.
* sos_alerts.source: 'app' (a person pressed SOS in the app) or 'tracker' (the panic button wired to the vehicle's tracker).
  A tracker's alert has no driver when nobody is linked to the vehicle, so sos_alerts.driver_id may now be empty.
* The change log no longer records an update that only moved a device's bookkeeping (last_seen_at, trip_cursor_at, panic_on):
  the receiver moves those with every batch of records, which wrote two rows to the log each time.
"""
from alembic import op

revision = "0048"
down_revision = "0047"
branch_labels = None
depends_on = None

BOOKKEEPING_BEFORE = "body - 'auth_version' - 'updated_at' = "
BOOKKEEPING_NOW = "body - 'auth_version' - 'updated_at' - 'last_seen_at' - 'trip_cursor_at' - 'panic_on' = "


def _swap_in_row_function(old: str, new: str) -> str:
    return f"""DO $do$
DECLARE src text;
BEGIN
    SELECT pg_get_functiondef('nuqati_change_log_row()'::regprocedure) INTO src;
    IF position($a${old}$a$ IN src) = 0 THEN
        RAISE EXCEPTION 'nuqati_change_log_row() is not the function this revision expects';
    END IF;
    EXECUTE replace(src, $a${old}$a$, $b${new}$b$);
END $do$"""


def upgrade():
    op.execute("ALTER TABLE telematics_devices ADD COLUMN ignition_source character varying(20) NOT NULL DEFAULT 'auto'")
    op.execute("ALTER TABLE telematics_devices ADD COLUMN panic_input character varying(10) NOT NULL DEFAULT 'auto'")
    op.execute("ALTER TABLE telematics_devices ADD COLUMN panic_on boolean NOT NULL DEFAULT false")
    op.execute("ALTER TABLE sos_alerts ALTER COLUMN driver_id DROP NOT NULL")
    op.execute("ALTER TABLE sos_alerts ADD COLUMN source character varying(20) NOT NULL DEFAULT 'app'")
    op.execute(_swap_in_row_function(BOOKKEEPING_BEFORE, BOOKKEEPING_NOW))


def downgrade():
    op.execute(_swap_in_row_function(BOOKKEEPING_NOW, BOOKKEEPING_BEFORE))
    op.execute("DELETE FROM sos_alerts WHERE driver_id IS NULL")
    op.execute("ALTER TABLE sos_alerts DROP COLUMN source")
    op.execute("ALTER TABLE sos_alerts ALTER COLUMN driver_id SET NOT NULL")
    op.execute("ALTER TABLE telematics_devices DROP COLUMN panic_on")
    op.execute("ALTER TABLE telematics_devices DROP COLUMN panic_input")
    op.execute("ALTER TABLE telematics_devices DROP COLUMN ignition_source")
