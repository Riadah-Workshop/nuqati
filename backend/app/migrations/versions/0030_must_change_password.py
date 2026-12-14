"""A temporary password must be changed: users.must_change_password (app/auth.py, features/auth_accounts.py).

Set when an administrator chooses the password for someone else (a new dashboard account, a driver's first password or a reset);
cleared when the person chooses their own (My account, the driver app, an invitation or a reset link). While it is set a dashboard
account can only change its password, see itself and sign out; the driver app asks for a new password right after sign-in.

Every existing account gets false, so nobody is asked until an administrator sets a password again.
"""
from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE users ADD COLUMN must_change_password boolean NOT NULL DEFAULT false")


def downgrade():
    op.execute("ALTER TABLE users DROP COLUMN must_change_password")
