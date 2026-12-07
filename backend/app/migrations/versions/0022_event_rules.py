"""Event rules at three levels (app/event_rules_logic.py): the company's default, a group of vehicles, one vehicle.

    vehicle_groups          a group of vehicles the company made ("Buses", "Tankers"); a vehicle is in one group or in none
    vehicles.group_id       the group a vehicle is in; empty for every vehicle today (nothing changes until a group is made)
    event_rule_overrides    the rule of one group or of one vehicle: the five event values, and its own switches for driving events
                            (empty switches = the company's). A group or vehicle without a row follows the level above it.

The class values of 0007 (LV light, HV heavy) stay as they are: they apply to a vehicle with no exception and no group rule.
"""
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE vehicle_groups (
            id bigserial PRIMARY KEY,
            company_id integer NOT NULL REFERENCES companies(id),
            name varchar(60) NOT NULL,
            created_by integer REFERENCES users(id),
            created_at timestamp with time zone NOT NULL DEFAULT now(),
            CONSTRAINT uq_vehicle_groups_name UNIQUE (company_id, name))""")
    # SET NULL: deleting a group puts its vehicles back on their class or the company's default
    op.execute("ALTER TABLE vehicles ADD COLUMN group_id bigint REFERENCES vehicle_groups(id) ON DELETE SET NULL")
    op.execute("CREATE INDEX ix_vehicles_group ON vehicles (group_id) WHERE group_id IS NOT NULL")
    op.execute("""
        CREATE TABLE event_rule_overrides (
            id bigserial PRIMARY KEY,
            company_id integer NOT NULL REFERENCES companies(id),
            group_id bigint REFERENCES vehicle_groups(id) ON DELETE CASCADE,
            vehicle_id integer REFERENCES vehicles(id) ON DELETE CASCADE,
            speeding_kmh double precision NOT NULL,
            harsh_accel_ms2 double precision NOT NULL,
            harsh_brake_ms2 double precision NOT NULL,
            aggressive_accel_ms2 double precision NOT NULL,
            aggressive_brake_ms2 double precision NOT NULL,
            enabled jsonb,
            updated_by integer REFERENCES users(id),
            updated_at timestamp with time zone NOT NULL DEFAULT now(),
            CONSTRAINT event_rule_overrides_one_subject CHECK ((group_id IS NULL) <> (vehicle_id IS NULL)))""")
    op.execute("CREATE UNIQUE INDEX uq_event_rule_overrides_group ON event_rule_overrides (group_id) WHERE group_id IS NOT NULL")
    op.execute("CREATE UNIQUE INDEX uq_event_rule_overrides_vehicle ON event_rule_overrides (vehicle_id) WHERE vehicle_id IS NOT NULL")


def downgrade():
    op.execute("DROP TABLE event_rule_overrides")
    op.execute("DROP INDEX ix_vehicles_group")
    op.execute("ALTER TABLE vehicles DROP COLUMN group_id")
    op.execute("DROP TABLE vehicle_groups")
