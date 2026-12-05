"""The root account: users.is_root (app/root_account.py).

One Super Admin, the platform owner, is marked root; only it manages the other Super Admins. Set on the server with
`python -m app.make_root <email>`. A partial unique index allows at most one root. Every existing account gets false, so nothing
changes until the owner runs the command (until then Super Admins keep their present powers).
"""
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE users ADD COLUMN is_root boolean NOT NULL DEFAULT false")
    op.execute("CREATE UNIQUE INDEX uq_users_single_root ON users (is_root) WHERE is_root")


def downgrade():
    op.execute("DROP INDEX IF EXISTS uq_users_single_root")
    op.execute("ALTER TABLE users DROP COLUMN is_root")
