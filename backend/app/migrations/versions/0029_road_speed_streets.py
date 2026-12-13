"""Road speed: streets in the road data, and their own kilometres (app/road_speed_logic.py).

    road_segments.category      also 1 (residential streets, inside neighbourhoods) and 4 (other streets: tertiary, unclassified)
    road_speed_trips            km_residential: kilometres on residential streets
    road_speed_findings         source and category are up to 12 characters ('residential')

Going back removes the street pieces (they would break the old rule) and the residential kilometres.
"""
from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE road_segments DROP CONSTRAINT road_segments_category_check")
    op.execute("ALTER TABLE road_segments ADD CONSTRAINT road_segments_category_check CHECK (category IN (1, 2, 3, 4))")
    op.execute("ALTER TABLE road_speed_trips ADD COLUMN km_residential real NOT NULL DEFAULT 0")
    op.execute("ALTER TABLE road_speed_findings ALTER COLUMN source TYPE varchar(12)")
    op.execute("ALTER TABLE road_speed_findings ALTER COLUMN category TYPE varchar(12)")


def downgrade():
    op.execute("DELETE FROM road_segments WHERE category IN (1, 4)")
    op.execute("ALTER TABLE road_segments DROP CONSTRAINT road_segments_category_check")
    op.execute("ALTER TABLE road_segments ADD CONSTRAINT road_segments_category_check CHECK (category IN (2, 3))")
    op.execute("ALTER TABLE road_speed_trips DROP COLUMN km_residential")
    op.execute("UPDATE road_speed_findings SET source = 'street' WHERE length(source) > 8")
    op.execute("UPDATE road_speed_findings SET category = 'street' WHERE length(category) > 8")
    op.execute("ALTER TABLE road_speed_findings ALTER COLUMN source TYPE varchar(8)")
    op.execute("ALTER TABLE road_speed_findings ALTER COLUMN category TYPE varchar(8)")
