"""Between cities (17 December 2026, the owner: the road speed between cities, which the company can change, from leaving a city to
entering the next): category 7 in road_segments (ops/roads/road_data_logic.py mark_intercity; app/road_speed_logic.py).
"""
from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE road_segments DROP CONSTRAINT road_segments_category_check")
    op.execute("ALTER TABLE road_segments ADD CONSTRAINT road_segments_category_check CHECK (category IN (1, 2, 3, 4, 5, 6, 7))")


def downgrade():
    op.execute("DELETE FROM road_segments WHERE category = 7")
    op.execute("ALTER TABLE road_segments DROP CONSTRAINT road_segments_category_check")
    op.execute("ALTER TABLE road_segments ADD CONSTRAINT road_segments_category_check CHECK (category IN (1, 2, 3, 4, 5, 6))")
