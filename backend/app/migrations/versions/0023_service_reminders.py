"""Service reminders by distance or time, for any service, and service programs (app/service_reminders_logic.py).

    maintenance_schedules    gains: interval_months, last_service_on, warning_before_days, custom_name, program_id.
                             Every row that exists keeps working as it did (by distance only): the new columns start empty.
    service_programs         a named list of services with their intervals, for all vehicles, a class, or a group of vehicles
    service_program_items    the services of a program
"""
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE service_programs (
            id bigserial PRIMARY KEY,
            company_id integer NOT NULL REFERENCES companies(id),
            name varchar(60) NOT NULL,
            target_kind varchar(8) NOT NULL DEFAULT 'all',
            target_class varchar(2),
            group_id bigint REFERENCES vehicle_groups(id) ON DELETE SET NULL,
            created_by integer REFERENCES users(id),
            created_at timestamp with time zone NOT NULL DEFAULT now(),
            updated_at timestamp with time zone NOT NULL DEFAULT now(),
            applied_at timestamp with time zone,
            CONSTRAINT uq_service_programs_name UNIQUE (company_id, name),
            CONSTRAINT service_programs_target CHECK (target_kind IN ('all', 'class', 'group')))""")
    op.execute("""
        CREATE TABLE service_program_items (
            id bigserial PRIMARY KEY,
            program_id bigint NOT NULL REFERENCES service_programs(id) ON DELETE CASCADE,
            service_type varchar(32) NOT NULL,
            custom_name varchar(60) NOT NULL DEFAULT '',
            interval_km double precision,
            interval_months integer,
            warning_before_km double precision NOT NULL DEFAULT 500,
            warning_before_days integer NOT NULL DEFAULT 14,
            CONSTRAINT uq_service_program_items UNIQUE (program_id, service_type, custom_name),
            CONSTRAINT service_program_items_interval CHECK (interval_km IS NOT NULL OR interval_months IS NOT NULL))""")
    op.execute("ALTER TABLE maintenance_schedules ADD COLUMN interval_months integer")
    op.execute("ALTER TABLE maintenance_schedules ADD COLUMN last_service_on date")
    op.execute("ALTER TABLE maintenance_schedules ADD COLUMN warning_before_days integer NOT NULL DEFAULT 14")
    op.execute("ALTER TABLE maintenance_schedules ADD COLUMN custom_name varchar(60) NOT NULL DEFAULT ''")
    # SET NULL: deleting a program leaves the reminders it made on each vehicle
    op.execute("ALTER TABLE maintenance_schedules ADD COLUMN program_id bigint REFERENCES service_programs(id) ON DELETE SET NULL")


def downgrade():
    op.execute("ALTER TABLE maintenance_schedules DROP COLUMN program_id")
    op.execute("ALTER TABLE maintenance_schedules DROP COLUMN custom_name")
    op.execute("ALTER TABLE maintenance_schedules DROP COLUMN warning_before_days")
    op.execute("ALTER TABLE maintenance_schedules DROP COLUMN last_service_on")
    op.execute("ALTER TABLE maintenance_schedules DROP COLUMN interval_months")
    op.execute("DROP TABLE service_program_items")
    op.execute("DROP TABLE service_programs")
