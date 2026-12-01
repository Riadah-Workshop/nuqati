"""Driver photos and vehicle photos: one picture each, added from the dashboard.

Two new tables, nothing else is touched.

    driver_photos    the photo of a driver (one row per driver, replaced when a new one is added): the picture itself, its type
                     (JPEG or PNG), its size in pixels and bytes, the SHA-256, who changed it last and when.
    vehicle_photos   the same for a vehicle.

The picture is stored in the database like the handover photos and the service invoices, and is only served to the managers who may
see that driver or vehicle. There is no company column on purpose: the company is always the driver's or the vehicle's own, so a driver
who moves to another company can never leave a photo behind in the old one.

A photo goes away with its driver or vehicle (ON DELETE CASCADE); the person who changed it is only remembered while that user exists.
"""
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE driver_photos (
            driver_id integer NOT NULL,
            mime_type character varying(12) NOT NULL,
            width integer NOT NULL,
            height integer NOT NULL,
            size_bytes integer NOT NULL,
            sha256 character varying(64) NOT NULL,
            data bytea NOT NULL,
            updated_by integer,
            updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
            CONSTRAINT driver_photos_pkey PRIMARY KEY (driver_id),
            CONSTRAINT driver_photos_driver_id_fkey FOREIGN KEY (driver_id) REFERENCES drivers (id) ON DELETE CASCADE,
            CONSTRAINT driver_photos_updated_by_fkey FOREIGN KEY (updated_by) REFERENCES users (id) ON DELETE SET NULL,
            CONSTRAINT driver_photos_mime_type_check CHECK (mime_type IN ('image/jpeg', 'image/png')),
            CONSTRAINT driver_photos_size_check CHECK (width > 0 AND height > 0 AND size_bytes > 0)
        )""")
    op.execute("""
        CREATE TABLE vehicle_photos (
            vehicle_id integer NOT NULL,
            mime_type character varying(12) NOT NULL,
            width integer NOT NULL,
            height integer NOT NULL,
            size_bytes integer NOT NULL,
            sha256 character varying(64) NOT NULL,
            data bytea NOT NULL,
            updated_by integer,
            updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
            CONSTRAINT vehicle_photos_pkey PRIMARY KEY (vehicle_id),
            CONSTRAINT vehicle_photos_vehicle_id_fkey FOREIGN KEY (vehicle_id) REFERENCES vehicles (id) ON DELETE CASCADE,
            CONSTRAINT vehicle_photos_updated_by_fkey FOREIGN KEY (updated_by) REFERENCES users (id) ON DELETE SET NULL,
            CONSTRAINT vehicle_photos_mime_type_check CHECK (mime_type IN ('image/jpeg', 'image/png')),
            CONSTRAINT vehicle_photos_size_check CHECK (width > 0 AND height > 0 AND size_bytes > 0)
        )""")


def downgrade():
    op.execute("DROP TABLE vehicle_photos")
    op.execute("DROP TABLE driver_photos")
