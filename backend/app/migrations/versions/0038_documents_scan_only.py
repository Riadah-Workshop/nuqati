"""Documents are scanned, not typed (18 December 2026, the owner):

* fleet_documents.rescan_requested: a manager asked the driver to scan this document again (the driver scans each once otherwise).
* companies.document_reminder_days: how many days before a document's last day the driver and the managers are reminded, and from
  when the driver may scan the renewed one (10 unless changed, 1 to 60).
* document_admin_reminders: the day the company's managers were last sent the reminder e-mail (one a day at most).
* The photos already kept of documents that have an expiry day are removed: a photo is kept only while a manager still has to read
  its day from it.
"""
from alembic import op

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE fleet_documents ADD COLUMN rescan_requested boolean NOT NULL DEFAULT false")
    op.execute("ALTER TABLE companies ADD COLUMN document_reminder_days integer NOT NULL DEFAULT 10")
    op.execute("ALTER TABLE companies ADD CONSTRAINT companies_document_reminder_days_check CHECK (document_reminder_days BETWEEN 1 AND 60)")
    op.execute("""CREATE TABLE document_admin_reminders (
                      company_id integer NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
                      sent_on date NOT NULL,
                      PRIMARY KEY (company_id, sent_on))""")
    op.execute("UPDATE fleet_documents SET data = NULL, mime_type = NULL, size_bytes = 0, sha256 = NULL "
               "WHERE expires_on IS NOT NULL AND data IS NOT NULL")


def downgrade():
    op.execute("DROP TABLE document_admin_reminders")
    op.execute("ALTER TABLE companies DROP CONSTRAINT companies_document_reminder_days_check")
    op.execute("ALTER TABLE companies DROP COLUMN document_reminder_days")
    op.execute("ALTER TABLE fleet_documents DROP COLUMN rescan_requested")
