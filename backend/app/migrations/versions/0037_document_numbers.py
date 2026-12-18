"""Document numbers (18 December 2026, the owner: scan the licence, the Iqama and the registration to fill the number and the expiry
day): fleet_documents.doc_number keeps the ID number on a licence or an Iqama, or the registration's serial.
"""
from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE fleet_documents ADD COLUMN doc_number varchar(32)")


def downgrade():
    op.execute("ALTER TABLE fleet_documents DROP COLUMN doc_number")
