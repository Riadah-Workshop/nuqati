"""Truck ban times (20 December 2026, the owner): the hours trucks may not enter a city or use a road (app/truck_bans_logic.py).

* truck_ban_rules        national rules (company_id NULL, kept by the Super Admin) and each company's own
* truck_ban_opt_outs     a company that turned a national rule off for itself
* truck_ban_violations   a truck that entered a banned area during its ban (what the manager sees)
* vehicles.truck_role    normal / service (service trucks) / exempt (tankers, compactors, permit holders)
* companies.truck_ban_scores  whether such an entry counts in the driver's score (off unless turned on)

The national rules start with Muroor's published tables for Riyadh and Jeddah and the Ramadan 1448 tables (dates from the Umm
al-Qura calendar); the two Riyadh roads banned all day are drawn approximately and start off until checked on the map.
"""
import json
from datetime import timedelta

from alembic import op
from hijridate import Hijri
from sqlalchemy import text

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE truck_ban_rules (
                      id bigserial PRIMARY KEY,
                      company_id integer REFERENCES companies(id) ON DELETE CASCADE,
                      rule jsonb NOT NULL,
                      updated_by integer REFERENCES users(id) ON DELETE SET NULL,
                      updated_at timestamp with time zone NOT NULL DEFAULT now())""")
    op.execute("CREATE INDEX truck_ban_rules_company ON truck_ban_rules (company_id)")
    op.execute("""CREATE TABLE truck_ban_opt_outs (
                      company_id integer NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
                      rule_id bigint NOT NULL REFERENCES truck_ban_rules(id) ON DELETE CASCADE,
                      PRIMARY KEY (company_id, rule_id))""")
    op.execute("""CREATE TABLE truck_ban_violations (
                      id bigserial PRIMARY KEY,
                      company_id integer NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
                      vehicle_id integer REFERENCES vehicles(id) ON DELETE SET NULL,
                      driver_id integer REFERENCES drivers(id) ON DELETE SET NULL,
                      rule_id bigint REFERENCES truck_ban_rules(id) ON DELETE SET NULL,
                      rule_name text NOT NULL,
                      entered_at timestamp with time zone NOT NULL,
                      lat double precision NOT NULL,
                      lon double precision NOT NULL,
                      created_at timestamp with time zone NOT NULL DEFAULT now())""")
    op.execute("CREATE INDEX truck_ban_violations_company_time ON truck_ban_violations (company_id, entered_at DESC)")
    op.execute("CREATE INDEX truck_ban_violations_driver_time ON truck_ban_violations (driver_id, entered_at)")
    op.execute("ALTER TABLE vehicles ADD COLUMN truck_role varchar(10) NOT NULL DEFAULT 'normal'")
    op.execute("ALTER TABLE vehicles ADD CONSTRAINT vehicles_truck_role_check CHECK (truck_role IN ('normal','service','exempt'))")
    op.execute("ALTER TABLE companies ADD COLUMN truck_ban_scores boolean NOT NULL DEFAULT false")
    from app.truck_bans_logic import national_rules
    ramadan = (Hijri(1448, 9, 1).to_gregorian().isoformat(), (Hijri(1448, 10, 1).to_gregorian() - timedelta(days=1)).isoformat())
    riyadh_second = (Hijri(1448, 9, 19).to_gregorian().isoformat(), Hijri(1448, 10, 5).to_gregorian().isoformat())
    connection = op.get_bind()
    for rule in national_rules(ramadan, riyadh_second):
        connection.execute(text("INSERT INTO truck_ban_rules (company_id, rule) VALUES (NULL, CAST(:r AS jsonb))"), {'r': json.dumps(rule, ensure_ascii=False)})


def downgrade():
    op.execute("ALTER TABLE companies DROP COLUMN truck_ban_scores")
    op.execute("ALTER TABLE vehicles DROP CONSTRAINT vehicles_truck_role_check")
    op.execute("ALTER TABLE vehicles DROP COLUMN truck_role")
    op.execute("DROP TABLE truck_ban_violations")
    op.execute("DROP TABLE truck_ban_opt_outs")
    op.execute("DROP TABLE truck_ban_rules")
