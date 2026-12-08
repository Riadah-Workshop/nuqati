"""Errors the two apps report (app/app_errors_logic.py).

    app_error_reports    one line per error and account: what went wrong (cleaned of numbers, addresses and tokens on the phone and
                         again on the server), where in the code, how often, the reference shown to the person, and whether support
                         has resolved it. The company is kept as `account_company` so the line is support's own (a platform row in
                         the change log), not part of a company's records.
"""
from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE app_error_reports (
            id bigserial PRIMARY KEY,
            account_company integer REFERENCES companies(id) ON DELETE CASCADE,
            user_id integer REFERENCES users(id) ON DELETE SET NULL,
            app varchar(12) NOT NULL,
            platform varchar(12) NOT NULL DEFAULT '',
            app_version varchar(32) NOT NULL DEFAULT '',
            os_version varchar(48) NOT NULL DEFAULT '',
            kind varchar(16) NOT NULL,
            message varchar(400) NOT NULL,
            stack text NOT NULL DEFAULT '',
            screen varchar(80) NOT NULL DEFAULT '',
            reference varchar(12) NOT NULL,
            fingerprint varchar(40) NOT NULL,
            occurrences integer NOT NULL DEFAULT 1,
            first_seen timestamp with time zone NOT NULL DEFAULT now(),
            last_seen timestamp with time zone NOT NULL DEFAULT now(),
            resolved_at timestamp with time zone,
            resolved_by integer REFERENCES users(id) ON DELETE SET NULL,
            resolution_note varchar(300) NOT NULL DEFAULT '')""")
    op.execute("CREATE INDEX ix_app_error_reports_last_seen ON app_error_reports (last_seen DESC)")
    op.execute("CREATE INDEX ix_app_error_reports_fingerprint ON app_error_reports (fingerprint, user_id)")
    op.execute("CREATE INDEX ix_app_error_reports_reference ON app_error_reports (reference)")


def downgrade():
    op.execute("DROP TABLE app_error_reports")
