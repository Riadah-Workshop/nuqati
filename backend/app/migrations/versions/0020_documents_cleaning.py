"""Vehicle and driver documents, and the daily cleaning photos (app/fleet_documents_logic.py).

    fleet_documents             one current document per vehicle or driver and kind: a photo (optional) and the day it expires.
                                Vehicle: mvpi (periodic inspection), insurance, registration. Driver: licence, iqama.
                                A vehicle's documents stay with the vehicle whoever drives it.
    vehicle_cleaning            one line per driver and day: he photographed the cleaned vehicle
    vehicle_cleaning_photos     its 1 to 4 photos; removed 72 hours after they were taken (the line stays)
"""
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE fleet_documents (
            id bigserial PRIMARY KEY,
            company_id integer NOT NULL REFERENCES companies(id),
            vehicle_id integer REFERENCES vehicles(id),
            driver_id integer REFERENCES drivers(id),
            kind varchar(16) NOT NULL,
            expires_on date,
            mime_type varchar(24),
            size_bytes integer NOT NULL DEFAULT 0,
            sha256 varchar(64),
            data bytea,
            uploaded_by integer REFERENCES users(id),
            by_driver boolean NOT NULL DEFAULT false,
            created_at timestamp with time zone NOT NULL DEFAULT now(),
            updated_at timestamp with time zone NOT NULL DEFAULT now(),
            CONSTRAINT fleet_documents_one_subject CHECK ((vehicle_id IS NULL) <> (driver_id IS NULL)),
            CONSTRAINT fleet_documents_kind_check CHECK (
                (vehicle_id IS NOT NULL AND kind IN ('mvpi','insurance','registration'))
                OR (driver_id IS NOT NULL AND kind IN ('licence','iqama'))))""")
    op.execute("CREATE UNIQUE INDEX uq_fleet_documents_vehicle_kind ON fleet_documents (vehicle_id, kind) WHERE vehicle_id IS NOT NULL")
    op.execute("CREATE UNIQUE INDEX uq_fleet_documents_driver_kind ON fleet_documents (driver_id, kind) WHERE driver_id IS NOT NULL")
    op.execute("CREATE INDEX ix_fleet_documents_company_expiry ON fleet_documents (company_id, expires_on)")
    op.execute("""
        CREATE TABLE vehicle_cleaning (
            id bigserial PRIMARY KEY,
            company_id integer NOT NULL REFERENCES companies(id),
            vehicle_id integer NOT NULL REFERENCES vehicles(id),
            driver_id integer NOT NULL REFERENCES drivers(id),
            day date NOT NULL,
            photo_count integer NOT NULL DEFAULT 0,
            created_at timestamp with time zone NOT NULL DEFAULT now(),
            CONSTRAINT uq_vehicle_cleaning_driver_day UNIQUE (driver_id, day))""")
    op.execute("CREATE INDEX ix_vehicle_cleaning_company_day ON vehicle_cleaning (company_id, day DESC)")
    op.execute("""
        CREATE TABLE vehicle_cleaning_photos (
            id bigserial PRIMARY KEY,
            cleaning_id bigint NOT NULL REFERENCES vehicle_cleaning(id) ON DELETE CASCADE,
            company_id integer NOT NULL REFERENCES companies(id),
            mime_type varchar(24) NOT NULL,
            size_bytes integer NOT NULL,
            data bytea NOT NULL,
            created_at timestamp with time zone NOT NULL DEFAULT now())""")
    op.execute("CREATE INDEX ix_vehicle_cleaning_photos_cleaning ON vehicle_cleaning_photos (cleaning_id)")
    op.execute("CREATE INDEX ix_vehicle_cleaning_photos_created ON vehicle_cleaning_photos (created_at)")


def downgrade():
    op.execute("DROP TABLE vehicle_cleaning_photos")
    op.execute("DROP TABLE vehicle_cleaning")
    op.execute("DROP TABLE fleet_documents")
