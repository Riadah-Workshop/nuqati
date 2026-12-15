"""Divided streets (15 December 2026, the owner: a white one-way street with another going the other way beside it is 60, one alone
40, both ways 30): category 6 in road_segments (ops/roads/road_data_logic.py pair_divided; app/road_speed_logic.py).
"""
from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE road_segments DROP CONSTRAINT road_segments_category_check")
    op.execute("ALTER TABLE road_segments ADD CONSTRAINT road_segments_category_check CHECK (category IN (1, 2, 3, 4, 5, 6))")


def downgrade():
    op.execute("DELETE FROM road_segments WHERE category = 6")
    op.execute("ALTER TABLE road_segments DROP CONSTRAINT road_segments_category_check")
    op.execute("ALTER TABLE road_segments ADD CONSTRAINT road_segments_category_check CHECK (category IN (1, 2, 3, 4, 5))")
