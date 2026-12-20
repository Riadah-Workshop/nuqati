"""Event rules by vehicle class (20 December 2026, the owner): inside each class (motorcycle, light vehicle, medium truck, heavy
truck, bus) the manager sets its sensitivity, its events on or off, its in-vehicle alerts and, for trucks, its own ban times.

* company_class_switches         a class's own switches for the driving events (a switch it does not carry follows the company)
* in_vehicle_alerts.vehicle_class  a class's own in-vehicle alert list (the order: vehicle, group, class, company)
* truck ban rules get a vehicle_class (HV or MT): each truck class has its own list. Every rule saved so far applied to both, so it
  is split into an HV rule (the same id) and an MT copy, and a company that had turned a national rule off has both copies off.
"""
import json

from alembic import op
from sqlalchemy import text

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE company_class_switches (
                      company_id integer NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
                      vehicle_class varchar(2) NOT NULL CHECK (vehicle_class IN ('MC','LV','MT','HV','BU')),
                      enabled jsonb NOT NULL,
                      updated_by integer REFERENCES users(id) ON DELETE SET NULL,
                      updated_at timestamptz NOT NULL DEFAULT now(),
                      PRIMARY KEY (company_id, vehicle_class))""")
    op.execute("ALTER TABLE in_vehicle_alerts ADD COLUMN vehicle_class varchar(2) CHECK (vehicle_class IN ('MC','LV','MT','HV','BU'))")
    op.execute("ALTER TABLE in_vehicle_alerts DROP CONSTRAINT in_vehicle_alerts_one_level")
    op.execute("ALTER TABLE in_vehicle_alerts ADD CONSTRAINT in_vehicle_alerts_one_level CHECK (num_nonnulls(group_id, vehicle_id, vehicle_class) <= 1)")
    op.execute("DROP INDEX in_vehicle_alerts_company")
    op.execute("""CREATE UNIQUE INDEX in_vehicle_alerts_company ON in_vehicle_alerts (company_id)
                  WHERE group_id IS NULL AND vehicle_id IS NULL AND vehicle_class IS NULL""")
    op.execute("CREATE UNIQUE INDEX in_vehicle_alerts_class ON in_vehicle_alerts (company_id, vehicle_class) WHERE vehicle_class IS NOT NULL")

    bind = op.get_bind()
    for rule_id, company_id, rule, updated_by in bind.execute(text('SELECT id, company_id, rule, updated_by FROM truck_ban_rules ORDER BY id')).all():
        rule = rule if isinstance(rule, dict) else json.loads(rule)
        if rule.get('vehicle_class') in ('HV', 'MT'):
            continue
        bind.execute(text('UPDATE truck_ban_rules SET rule = CAST(:r AS jsonb) WHERE id = :i'),
                     {'r': json.dumps({**rule, 'vehicle_class': 'HV'}, ensure_ascii=False), 'i': rule_id})
        copy = bind.execute(text('INSERT INTO truck_ban_rules (company_id, rule, updated_by) VALUES (:c, CAST(:r AS jsonb), :u) RETURNING id'),
                            {'c': company_id, 'r': json.dumps({**rule, 'vehicle_class': 'MT'}, ensure_ascii=False), 'u': updated_by}).scalar_one()
        bind.execute(text('INSERT INTO truck_ban_opt_outs (company_id, rule_id) SELECT company_id, :n FROM truck_ban_opt_outs WHERE rule_id = :o'),
                     {'n': copy, 'o': rule_id})


def downgrade():
    op.execute("DELETE FROM in_vehicle_alerts WHERE vehicle_class IS NOT NULL")
    op.execute("DROP INDEX in_vehicle_alerts_class")
    op.execute("DROP INDEX in_vehicle_alerts_company")
    op.execute("CREATE UNIQUE INDEX in_vehicle_alerts_company ON in_vehicle_alerts (company_id) WHERE group_id IS NULL AND vehicle_id IS NULL")
    op.execute("ALTER TABLE in_vehicle_alerts DROP CONSTRAINT in_vehicle_alerts_one_level")
    op.execute("ALTER TABLE in_vehicle_alerts ADD CONSTRAINT in_vehicle_alerts_one_level CHECK (group_id IS NULL OR vehicle_id IS NULL)")
    op.execute("ALTER TABLE in_vehicle_alerts DROP COLUMN vehicle_class")
    op.execute("DROP TABLE company_class_switches")
