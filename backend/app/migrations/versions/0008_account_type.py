"""Account type: a company or an individual.

One new column, nothing else is touched.

    companies.account_type   'company' (a business: sites / departments, several managers) or 'individual' (a person with their own
                             vehicles and drivers; no site / department to fill in), never empty. Every company that exists today
                             stays 'company'; only a super administrator creates an account and chooses the type.
"""
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE companies ADD COLUMN account_type character varying(12) DEFAULT 'company' NOT NULL")
    op.execute("ALTER TABLE companies ADD CONSTRAINT companies_account_type_check CHECK (account_type IN ('company','individual'))")


def downgrade():
    op.execute("ALTER TABLE companies DROP CONSTRAINT companies_account_type_check")
    op.execute("ALTER TABLE companies DROP COLUMN account_type")
