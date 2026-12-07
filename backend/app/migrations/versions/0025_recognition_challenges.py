"""Driver challenges (app/recognition_challenges_logic.py).

    recognition_challenges           a contest a manager sets: a name, a rule, the first and last day, the reward in words
    recognition_challenge_results    the frozen result of a closed challenge: one line per driver that took part
"""
from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE recognition_challenges (
            id serial PRIMARY KEY,
            company_id integer NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
            name varchar(120) NOT NULL,
            rule varchar(24) NOT NULL,
            starts_on date NOT NULL,
            ends_on date NOT NULL,
            reward varchar(300) NOT NULL DEFAULT '',
            min_distance_km numeric(8,1) NOT NULL DEFAULT 100,
            score_model varchar(20) NOT NULL DEFAULT '',
            created_by integer REFERENCES users(id) ON DELETE SET NULL,
            created_at timestamp with time zone NOT NULL DEFAULT now(),
            cancelled_at timestamp with time zone,
            closed_at timestamp with time zone,
            CONSTRAINT recognition_challenges_days_check CHECK (ends_on >= starts_on))""")
    op.execute("CREATE INDEX ix_recognition_challenges_company ON recognition_challenges (company_id, ends_on DESC)")
    op.execute("""
        CREATE TABLE recognition_challenge_results (
            challenge_id integer NOT NULL REFERENCES recognition_challenges(id) ON DELETE CASCADE,
            company_id integer NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
            driver_id integer NOT NULL REFERENCES drivers(id) ON DELETE CASCADE,
            rank integer,
            value numeric(12,3),
            distance_km numeric(12,2) NOT NULL DEFAULT 0,
            reason varchar(16),
            CONSTRAINT recognition_challenge_results_pkey PRIMARY KEY (challenge_id, driver_id))""")
    op.execute("CREATE INDEX ix_recognition_challenge_results_driver ON recognition_challenge_results (driver_id, rank)")


def downgrade():
    op.execute("DROP TABLE recognition_challenge_results")
    op.execute("DROP TABLE recognition_challenges")
