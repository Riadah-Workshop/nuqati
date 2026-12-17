"""Share a vehicle's live location (17 December 2026, approved by the owner): location_shares keeps each link (only the hash of its
secret), how long it lasts, what it shows, who stopped it and how often it was opened (app/location_share_logic.py).
"""
from alembic import op

revision = "0036"
down_revision = "0035"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE location_shares (
            id SERIAL PRIMARY KEY,
            company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
            vehicle_id INTEGER NOT NULL REFERENCES vehicles(id) ON DELETE CASCADE,
            secret_hash VARCHAR(64) NOT NULL UNIQUE,
            created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            expires_at TIMESTAMPTZ NOT NULL,
            trip_id INTEGER,
            show_driver BOOLEAN NOT NULL DEFAULT false,
            show_speed BOOLEAN NOT NULL DEFAULT false,
            note VARCHAR(120),
            revoked_at TIMESTAMPTZ,
            revoked_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            opens INTEGER NOT NULL DEFAULT 0,
            last_opened_at TIMESTAMPTZ
        )""")
    op.execute("CREATE INDEX ix_location_shares_company_id ON location_shares (company_id)")
    op.execute("CREATE INDEX ix_location_shares_vehicle ON location_shares (vehicle_id, created_at)")


def downgrade():
    op.execute("DROP TABLE location_shares")
