"""Workshop requests as tickets (app/workshop_tickets_logic.py).

    workshop_assistance_requests   gains: title, priority, assignee, due_on, cost, source, opened_by, reminder_id, resolved_at.
                                   Every request that exists becomes a ticket of medium priority with no due day; nothing else changes.
    workshop_ticket_events         the timeline of a ticket: the opening, every change and every note, with who and when
"""
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE workshop_assistance_requests ADD COLUMN title varchar(160) NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE workshop_assistance_requests ADD COLUMN priority varchar(8) NOT NULL DEFAULT 'medium'")
    op.execute("ALTER TABLE workshop_assistance_requests ADD COLUMN assignee varchar(120) NOT NULL DEFAULT ''")
    op.execute("ALTER TABLE workshop_assistance_requests ADD COLUMN due_on date")
    op.execute("ALTER TABLE workshop_assistance_requests ADD COLUMN cost numeric(12,2)")
    op.execute("ALTER TABLE workshop_assistance_requests ADD COLUMN source varchar(16) NOT NULL DEFAULT 'driver'")
    op.execute("ALTER TABLE workshop_assistance_requests ADD COLUMN opened_by integer REFERENCES users(id) ON DELETE SET NULL")
    op.execute("ALTER TABLE workshop_assistance_requests ADD COLUMN reminder_id integer")
    op.execute("ALTER TABLE workshop_assistance_requests ADD COLUMN resolved_at timestamp with time zone")
    op.execute("""
        CREATE TABLE workshop_ticket_events (
            id bigserial PRIMARY KEY,
            request_id bigint NOT NULL REFERENCES workshop_assistance_requests(id) ON DELETE CASCADE,
            company_id integer NOT NULL REFERENCES companies(id),
            actor_id integer REFERENCES users(id) ON DELETE SET NULL,
            actor_name varchar(160) NOT NULL DEFAULT '',
            kind varchar(16) NOT NULL,
            from_value varchar(200) NOT NULL DEFAULT '',
            to_value varchar(200) NOT NULL DEFAULT '',
            note text NOT NULL DEFAULT '',
            created_at timestamp with time zone NOT NULL DEFAULT now())""")
    op.execute("CREATE INDEX ix_workshop_ticket_events_request ON workshop_ticket_events (request_id, id)")


def downgrade():
    op.execute("DROP TABLE workshop_ticket_events")
    op.execute("ALTER TABLE workshop_assistance_requests DROP COLUMN resolved_at")
    op.execute("ALTER TABLE workshop_assistance_requests DROP COLUMN reminder_id")
    op.execute("ALTER TABLE workshop_assistance_requests DROP COLUMN opened_by")
    op.execute("ALTER TABLE workshop_assistance_requests DROP COLUMN source")
    op.execute("ALTER TABLE workshop_assistance_requests DROP COLUMN cost")
    op.execute("ALTER TABLE workshop_assistance_requests DROP COLUMN due_on")
    op.execute("ALTER TABLE workshop_assistance_requests DROP COLUMN assignee")
    op.execute("ALTER TABLE workshop_assistance_requests DROP COLUMN priority")
    op.execute("ALTER TABLE workshop_assistance_requests DROP COLUMN title")
