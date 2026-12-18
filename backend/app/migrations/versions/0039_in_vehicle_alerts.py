"""In-vehicle alerts (19 December 2026, the owner): a buzzer or a spoken warning on the driver's phone, chosen per event at the
company, a group of vehicles or one vehicle (app/in_vehicle_alerts_logic.py). One row per level; nothing sounds until a row is made."""
from alembic import op

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE in_vehicle_alerts (
                      id bigserial PRIMARY KEY,
                      company_id integer NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
                      group_id bigint REFERENCES vehicle_groups(id) ON DELETE CASCADE,
                      vehicle_id integer REFERENCES vehicles(id) ON DELETE CASCADE,
                      settings jsonb NOT NULL,
                      updated_by integer REFERENCES users(id) ON DELETE SET NULL,
                      updated_at timestamp with time zone NOT NULL DEFAULT now(),
                      CONSTRAINT in_vehicle_alerts_one_level CHECK (group_id IS NULL OR vehicle_id IS NULL))""")
    op.execute("CREATE UNIQUE INDEX in_vehicle_alerts_company ON in_vehicle_alerts (company_id) WHERE group_id IS NULL AND vehicle_id IS NULL")
    op.execute("CREATE UNIQUE INDEX in_vehicle_alerts_group ON in_vehicle_alerts (group_id) WHERE group_id IS NOT NULL")
    op.execute("CREATE UNIQUE INDEX in_vehicle_alerts_vehicle ON in_vehicle_alerts (vehicle_id) WHERE vehicle_id IS NOT NULL")


def downgrade():
    op.execute("DROP TABLE in_vehicle_alerts")
