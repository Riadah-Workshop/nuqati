"""Vehicle service records: battery and tyre invoices with warranty, and the history of other services.

Two new tables, nothing else is touched.

    vehicle_service_records       one row per service done on a vehicle: the kind (engine oil, spark plugs, gearbox oil, tyres,
                                  battery), the odometer reading, the date, an optional warranty (months and the last day) and a
                                  short plain-text detail. `driver_id` is the driver the vehicle was linked to / who recorded it
                                  (empty when a manager recorded it alone). A wrong record is voided with a reason, never deleted.
    vehicle_service_attachments   the invoice, warranty card or other file of a record (JPEG, PNG or PDF, at most 950 KB each),
                                  stored in the database like the handover photos, with its SHA-256.

Both are removed with their company or vehicle (ON DELETE CASCADE); the API refuses to delete a vehicle that has records.
"""
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE vehicle_service_records (
            id serial NOT NULL,
            company_id integer NOT NULL,
            vehicle_id integer NOT NULL,
            driver_id integer,
            recorded_by integer,
            recorded_by_role character varying(32) NOT NULL,
            kind character varying(24) NOT NULL,
            odometer_km numeric(12,1) NOT NULL,
            serviced_on date NOT NULL,
            warranty_months integer,
            warranty_until date,
            detail character varying(240) DEFAULT '' NOT NULL,
            voided_at timestamp with time zone,
            voided_by integer,
            void_reason character varying(300),
            created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
            CONSTRAINT vehicle_service_records_pkey PRIMARY KEY (id),
            CONSTRAINT vehicle_service_records_company_id_fkey FOREIGN KEY (company_id) REFERENCES companies (id) ON DELETE CASCADE,
            CONSTRAINT vehicle_service_records_vehicle_id_fkey FOREIGN KEY (vehicle_id) REFERENCES vehicles (id) ON DELETE CASCADE,
            CONSTRAINT vehicle_service_records_driver_id_fkey FOREIGN KEY (driver_id) REFERENCES drivers (id) ON DELETE SET NULL,
            CONSTRAINT vehicle_service_records_recorded_by_fkey FOREIGN KEY (recorded_by) REFERENCES users (id) ON DELETE SET NULL,
            CONSTRAINT vehicle_service_records_voided_by_fkey FOREIGN KEY (voided_by) REFERENCES users (id) ON DELETE SET NULL,
            CONSTRAINT vehicle_service_records_kind_check CHECK (kind IN ('ENGINE_OIL', 'SPARK_PLUGS', 'TRANSMISSION_OIL', 'TYRES', 'BATTERY')),
            CONSTRAINT vehicle_service_records_odometer_check CHECK (odometer_km >= 0),
            CONSTRAINT vehicle_service_records_warranty_check CHECK (warranty_months IS NULL OR (warranty_months >= 0 AND warranty_months <= 120))
        )""")
    op.execute("CREATE INDEX ix_vehicle_service_records_vehicle ON vehicle_service_records (vehicle_id, serviced_on DESC, id DESC)")
    op.execute("CREATE INDEX ix_vehicle_service_records_company ON vehicle_service_records (company_id)")
    op.execute("""
        CREATE TABLE vehicle_service_attachments (
            id serial NOT NULL,
            record_id integer NOT NULL,
            company_id integer NOT NULL,
            category character varying(16) NOT NULL,
            mime_type character varying(24) NOT NULL,
            size_bytes integer NOT NULL,
            sha256 character varying(64) NOT NULL,
            data bytea NOT NULL,
            uploaded_by integer,
            created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
            CONSTRAINT vehicle_service_attachments_pkey PRIMARY KEY (id),
            CONSTRAINT vehicle_service_attachments_record_id_fkey FOREIGN KEY (record_id) REFERENCES vehicle_service_records (id) ON DELETE CASCADE,
            CONSTRAINT vehicle_service_attachments_company_id_fkey FOREIGN KEY (company_id) REFERENCES companies (id) ON DELETE CASCADE,
            CONSTRAINT vehicle_service_attachments_uploaded_by_fkey FOREIGN KEY (uploaded_by) REFERENCES users (id) ON DELETE SET NULL,
            CONSTRAINT vehicle_service_attachments_category_check CHECK (category IN ('invoice', 'warranty', 'other')),
            CONSTRAINT vehicle_service_attachments_mime_check CHECK (mime_type IN ('image/jpeg', 'image/png', 'application/pdf')),
            CONSTRAINT vehicle_service_attachments_size_check CHECK (size_bytes > 0 AND size_bytes <= 950000)
        )""")
    op.execute("CREATE INDEX ix_vehicle_service_attachments_record ON vehicle_service_attachments (record_id)")


def downgrade():
    op.execute("DROP TABLE vehicle_service_attachments")
    op.execute("DROP TABLE vehicle_service_records")
