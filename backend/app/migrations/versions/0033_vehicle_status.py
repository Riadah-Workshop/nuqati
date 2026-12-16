"""Vehicle status (16 December 2026, approved by the owner): Active, Parked, In workshop, Accident, Inactive; only an Active vehicle
can have a driver (app/vehicle_status_logic.py). Every vehicle starts Active. vehicle_status_events keeps each change and each trip
driven in a vehicle that was not Active.
"""
from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE vehicles ADD COLUMN status VARCHAR(20) NOT NULL DEFAULT 'active'")
    op.execute("ALTER TABLE vehicles ADD COLUMN status_changed_at TIMESTAMPTZ")
    op.execute("ALTER TABLE vehicles ADD CONSTRAINT vehicles_status_check CHECK (status IN ('active','parked','in_workshop','accident','inactive'))")
    op.execute("""
        CREATE TABLE vehicle_status_events (
            id SERIAL PRIMARY KEY,
            company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
            vehicle_id INTEGER NOT NULL REFERENCES vehicles(id) ON DELETE CASCADE,
            kind VARCHAR(10) NOT NULL CONSTRAINT vehicle_status_events_kind_check CHECK (kind IN ('change','driven')),
            from_status VARCHAR(20),
            to_status VARCHAR(20) NOT NULL,
            note TEXT,
            accident_on DATE,
            actor_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            driver_id INTEGER,
            trip_id INTEGER,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )""")
    op.execute("CREATE INDEX ix_vehicle_status_events_company_id ON vehicle_status_events (company_id)")
    op.execute("CREATE INDEX ix_vehicle_status_events_vehicle ON vehicle_status_events (vehicle_id, created_at)")


def downgrade():
    op.execute("DROP TABLE vehicle_status_events")
    op.execute("ALTER TABLE vehicles DROP CONSTRAINT vehicles_status_check")
    op.execute("ALTER TABLE vehicles DROP COLUMN status_changed_at")
    op.execute("ALTER TABLE vehicles DROP COLUMN status")
