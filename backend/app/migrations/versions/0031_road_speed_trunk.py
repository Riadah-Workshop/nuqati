"""Speeding by the road's own limit, sorted by the map's colours (15 December 2026): trunk roads get their own category 5 in
road_segments (ops/roads/road_data_logic.py; app/road_speed_logic.py). Until the next road data build the old pieces keep 1 to 4.
"""
from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE road_segments DROP CONSTRAINT road_segments_category_check")
    op.execute("ALTER TABLE road_segments ADD CONSTRAINT road_segments_category_check CHECK (category IN (1, 2, 3, 4, 5))")


def downgrade():
    op.execute("DELETE FROM road_segments WHERE category = 5")
    op.execute("ALTER TABLE road_segments DROP CONSTRAINT road_segments_category_check")
    op.execute("ALTER TABLE road_segments ADD CONSTRAINT road_segments_category_check CHECK (category IN (1, 2, 3, 4))")
