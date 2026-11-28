"""Monthly driver recognition: published results, awards with certificate numbers, exclusions and name privacy.

Four new tables, nothing else is touched.

    recognition_periods        one row per company and month, created when a manager publishes the result. Keeps the
                               rules that were applied (`rules`, JSON text) and the score model, so the result can be
                               explained later even if the company changes its scoring or the rules.
    recognition_awards         the frozen result: one row per driver on the honour roll (kind 'rank', rank 1 to 10, ties
                               share a rank) and per "most improved" winner. Only ranks 1 to 3 and most-improved awards
                               carry a certificate number. An award can be revoked (kept, hidden, with a reason).
    recognition_exclusions     drivers a manager removed from a month's ranking before publishing, with the reason.
    driver_recognition_prefs   a driver's choice to hide their name from the other drivers' honour roll.

All of them are removed with their company or driver (ON DELETE CASCADE).
"""
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE recognition_periods (
            id serial NOT NULL,
            company_id integer NOT NULL,
            month date NOT NULL,
            score_model character varying(20) NOT NULL,
            rules text DEFAULT '{}' NOT NULL,
            published_by integer,
            published_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
            announced_at timestamp with time zone,
            CONSTRAINT recognition_periods_pkey PRIMARY KEY (id),
            CONSTRAINT recognition_periods_company_month_key UNIQUE (company_id, month),
            CONSTRAINT recognition_periods_company_id_fkey FOREIGN KEY (company_id) REFERENCES companies (id) ON DELETE CASCADE,
            CONSTRAINT recognition_periods_published_by_fkey FOREIGN KEY (published_by) REFERENCES users (id) ON DELETE SET NULL,
            CONSTRAINT recognition_periods_month_check CHECK (EXTRACT(day FROM month) = 1)
        )""")
    op.execute("""
        CREATE TABLE recognition_awards (
            id serial NOT NULL,
            period_id integer NOT NULL,
            company_id integer NOT NULL,
            driver_id integer NOT NULL,
            kind character varying(20) NOT NULL,
            rank integer,
            score numeric(10,3) NOT NULL,
            distance_km numeric(12,2) NOT NULL,
            active_days integer NOT NULL,
            trip_count integer NOT NULL,
            certificate_no character varying(24),
            revoked_at timestamp with time zone,
            revoked_by integer,
            revoke_reason character varying(300),
            created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
            CONSTRAINT recognition_awards_pkey PRIMARY KEY (id),
            CONSTRAINT recognition_awards_period_driver_kind_key UNIQUE (period_id, driver_id, kind),
            CONSTRAINT recognition_awards_certificate_no_key UNIQUE (certificate_no),
            CONSTRAINT recognition_awards_period_id_fkey FOREIGN KEY (period_id) REFERENCES recognition_periods (id) ON DELETE CASCADE,
            CONSTRAINT recognition_awards_company_id_fkey FOREIGN KEY (company_id) REFERENCES companies (id) ON DELETE CASCADE,
            CONSTRAINT recognition_awards_driver_id_fkey FOREIGN KEY (driver_id) REFERENCES drivers (id) ON DELETE CASCADE,
            CONSTRAINT recognition_awards_revoked_by_fkey FOREIGN KEY (revoked_by) REFERENCES users (id) ON DELETE SET NULL,
            CONSTRAINT recognition_awards_kind_check CHECK (kind IN ('rank', 'most_improved')),
            CONSTRAINT recognition_awards_rank_check CHECK ((kind = 'rank' AND rank >= 1) OR (kind = 'most_improved' AND rank IS NULL))
        )""")
    op.execute("CREATE INDEX idx_recognition_awards_driver ON recognition_awards (driver_id, period_id DESC)")
    op.execute("CREATE INDEX idx_recognition_awards_period ON recognition_awards (period_id, kind, rank)")
    op.execute("""
        CREATE TABLE recognition_exclusions (
            company_id integer NOT NULL,
            month date NOT NULL,
            driver_id integer NOT NULL,
            reason character varying(300) NOT NULL,
            excluded_by integer,
            created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
            CONSTRAINT recognition_exclusions_pkey PRIMARY KEY (company_id, month, driver_id),
            CONSTRAINT recognition_exclusions_company_id_fkey FOREIGN KEY (company_id) REFERENCES companies (id) ON DELETE CASCADE,
            CONSTRAINT recognition_exclusions_driver_id_fkey FOREIGN KEY (driver_id) REFERENCES drivers (id) ON DELETE CASCADE,
            CONSTRAINT recognition_exclusions_excluded_by_fkey FOREIGN KEY (excluded_by) REFERENCES users (id) ON DELETE SET NULL
        )""")
    op.execute("""
        CREATE TABLE driver_recognition_prefs (
            driver_id integer NOT NULL,
            hide_name boolean DEFAULT false NOT NULL,
            updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
            CONSTRAINT driver_recognition_prefs_pkey PRIMARY KEY (driver_id),
            CONSTRAINT driver_recognition_prefs_driver_id_fkey FOREIGN KEY (driver_id) REFERENCES drivers (id) ON DELETE CASCADE
        )""")


def downgrade():
    # Published results, certificate numbers and name preferences are lost; nothing else depends on these tables.
    op.execute("DROP TABLE driver_recognition_prefs")
    op.execute("DROP TABLE recognition_exclusions")
    op.execute("DROP TABLE recognition_awards")
    op.execute("DROP TABLE recognition_periods")
