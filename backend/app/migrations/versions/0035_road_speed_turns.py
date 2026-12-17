"""Turns (17 December 2026, the owner: a ramp from one road to another, a half turn, 60; a ramp that turns right round, down from a
bridge to the road below, 40): categories 8 and 9 in road_segments (ops/roads/road_data_logic.py; app/road_speed_logic.py).
"""
from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE road_segments DROP CONSTRAINT road_segments_category_check")
    op.execute("ALTER TABLE road_segments ADD CONSTRAINT road_segments_category_check CHECK (category IN (1, 2, 3, 4, 5, 6, 7, 8, 9))")


def downgrade():
    op.execute("DELETE FROM road_segments WHERE category IN (8, 9)")
    op.execute("ALTER TABLE road_segments DROP CONSTRAINT road_segments_category_check")
    op.execute("ALTER TABLE road_segments ADD CONSTRAINT road_segments_category_check CHECK (category IN (1, 2, 3, 4, 5, 6, 7))")
