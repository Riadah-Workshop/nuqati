"""A driver's city instead of sites (20 December 2026, the owner): the company has only a country (set by the Super Admin), and each
driver has a city of that country (set by the company admin), with no tie to a site: one city can hold several sites.

* drivers.city    a city code of app/places_logic.py, or none; taken from the driver's site where it had a city, else recognised in
                  his "Site / Branch" ("Riyadh depot")
* company_sites and vehicles.site_id (0042) are removed
"""
from alembic import op
from sqlalchemy import text

from app import places_logic as places

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE drivers ADD COLUMN city varchar(40)")
    op.execute("""UPDATE drivers d SET city = s.city FROM driver_metadata m, company_sites s
                  WHERE m.driver_id = d.id AND s.company_id = d.company_id AND s.city IS NOT NULL
                    AND lower(btrim(m.site_name)) = lower(s.name)""")
    bind = op.get_bind()
    rows = bind.execute(text('''SELECT d.id, m.site_name FROM drivers d JOIN driver_metadata m ON m.driver_id = d.id JOIN companies c ON c.id = d.company_id
                                WHERE d.city IS NULL AND c.country = 'SA' ''')).all()
    for driver_id, site_name in rows:
        city = places.guess_city(site_name or '')
        if city:
            bind.execute(text('UPDATE drivers SET city = :k WHERE id = :d'), {'k': city, 'd': driver_id})
    op.execute("ALTER TABLE vehicles DROP COLUMN site_id")
    op.execute("DROP TABLE company_sites")


def downgrade():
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
    op.execute("ALTER TABLE drivers DROP COLUMN city")
