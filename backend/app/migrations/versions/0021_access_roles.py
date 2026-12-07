"""Custom roles (app/access_control.py): a company admin decides, page by page, what one of his users may see and change.

    company_roles           a role of one company: its name and a level ('none', 'view', 'manage') for each dashboard page
    users.custom_role_id    the role a user holds; empty for everyone today (nothing changes for anyone until a role is given)
"""
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE company_roles (
            id bigserial PRIMARY KEY,
            company_id integer NOT NULL REFERENCES companies(id),
            name varchar(60) NOT NULL,
            permissions jsonb NOT NULL DEFAULT '{}'::jsonb,
            created_by integer REFERENCES users(id),
            created_at timestamp with time zone NOT NULL DEFAULT now(),
            updated_at timestamp with time zone NOT NULL DEFAULT now(),
            CONSTRAINT uq_company_roles_name UNIQUE (company_id, name))""")
    # RESTRICT on purpose: deleting a role that someone holds would silently give him back everything his account type allows
    op.execute("ALTER TABLE users ADD COLUMN custom_role_id bigint REFERENCES company_roles(id) ON DELETE RESTRICT")
    op.execute("CREATE INDEX ix_users_custom_role ON users (custom_role_id) WHERE custom_role_id IS NOT NULL")


def downgrade():
    op.execute("DROP INDEX ix_users_custom_role")
    op.execute("ALTER TABLE users DROP COLUMN custom_role_id")
    op.execute("DROP TABLE company_roles")
