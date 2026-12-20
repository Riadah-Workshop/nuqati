"""Countries and sites (20 December 2026, the owner): to sell outside Saudi Arabia, and to show each company only the truck bans of the
cities where it works (app/places_logic.py).

* companies.country      ISO country code; every company so far is in Saudi Arabia
* company_sites          a company's sites (depots, branches): name, country, city, time zone. A driver belongs to the site whose name
                         is his "Site / Branch" (driver_metadata.site_name, kept as it is for the reports that already use it)
* vehicles.site_id       a vehicle's home site
* truck ban rules get a country (SA) and the cities they cover

The sites start from the site names the drivers already have; a Saudi city is recognised in the name where it can be ("Riyadh depot").
"""
import json

from alembic import op
from sqlalchemy import text

from app import places_logic as places

revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE companies ADD COLUMN country varchar(2) NOT NULL DEFAULT 'SA'")
    op.execute("""CREATE TABLE company_sites (
                      id bigserial PRIMARY KEY,
                      company_id integer NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
                      name varchar(160) NOT NULL,
                      country varchar(2) NOT NULL,
                      city varchar(40),
                      timezone varchar(64) NOT NULL,
                      created_at timestamptz NOT NULL DEFAULT now())""")
    op.execute("CREATE UNIQUE INDEX company_sites_name ON company_sites (company_id, lower(name))")
    op.execute("ALTER TABLE vehicles ADD COLUMN site_id bigint REFERENCES company_sites(id) ON DELETE SET NULL")

    bind = op.get_bind()
    rows = bind.execute(text('''SELECT DISTINCT d.company_id, btrim(m.site_name) FROM driver_metadata m JOIN drivers d ON d.id = m.driver_id
                                WHERE btrim(coalesce(m.site_name, '')) <> \'\'''')).all()
    seen = set()
    for company_id, name in rows:
        key = (company_id, name.lower())
        if key in seen:
            continue
        seen.add(key)
        bind.execute(text('''INSERT INTO company_sites (company_id, name, country, city, timezone) VALUES (:c, :n, 'SA', :city, 'Asia/Riyadh')'''),
                     {'c': company_id, 'n': name[:160], 'city': places.guess_city(name)})

    for rule_id, rule in bind.execute(text('SELECT id, rule FROM truck_ban_rules')).all():
        rule = rule if isinstance(rule, dict) else json.loads(rule)
        rule.setdefault('country', 'SA')
        rule.setdefault('cities', places.rule_cities(rule))
        bind.execute(text('UPDATE truck_ban_rules SET rule = CAST(:r AS jsonb) WHERE id = :i'), {'r': json.dumps(rule, ensure_ascii=False), 'i': rule_id})


def downgrade():
    op.execute("ALTER TABLE vehicles DROP COLUMN site_id")
    op.execute("DROP TABLE company_sites")
    op.execute("ALTER TABLE companies DROP COLUMN country")
