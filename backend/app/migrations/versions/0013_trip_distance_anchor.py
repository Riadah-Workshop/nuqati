"""Trip distance measured from an anchor point: trips.distance_anchor_id.

The server now counts a trip's kilometres from the last GPS point it counted (the anchor) instead of from the sample just before
(backend/app/trip_distance.py). This column keeps that point's driver_locations id between samples.

Nullable, no foreign key and no default: every existing trip keeps NULL, and a trip without an anchor (one that was running when
this release started, or whose anchor row was removed) simply starts from its latest sample, which is what the old rule did.
Nothing is rewritten; distances already counted do not change.
"""
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE trips ADD COLUMN distance_anchor_id integer")


def downgrade():
    op.execute("ALTER TABLE trips DROP COLUMN distance_anchor_id")
