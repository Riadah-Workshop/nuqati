"""Subscriptions: a master switch, a trial, a price per vehicle, and invoices that a super administrator marks as paid.

Three new tables, nothing else is touched. Everything stays OFF until a super administrator switches billing on.

    billing_config         ONE row (id = 1): the switch, the currency, the trial in days, the price of one vehicle for one month, the
                           discount for paying three or twelve months at once, the tax percentage, the grace days and how many days
                           before a period starts its invoice is issued. `enabled_since` is the first time it was switched on: no
                           trial of an existing company ever starts before it.
    company_subscriptions  one row per company (made the first time it is needed): the billing period it chose (monthly, quarterly or
                           yearly), when its trial ends, "ends at the end of the paid period", a price that replaces the general one
                           for this company, "free of charge" (exempt) and a note.
    billing_invoices       one row per invoice: the period, how many vehicles, the price of one, the discount, the amounts, the status
                           (open, paid or void) and, once paid, how and when (and a reference such as a bank transfer number or, later,
                           a card payment). A paid or void invoice is never changed, a wrong one is voided.

No card number or bank detail is ever stored: `paid_reference` is only a short reference text. An invoice goes with its company (ON DELETE
CASCADE, like every other record of a company); the owner keeps the exported invoices for the accounts.
"""
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE billing_config (
            id integer NOT NULL,
            enabled boolean DEFAULT false NOT NULL,
            enabled_since timestamp with time zone,
            currency character varying(3) DEFAULT 'SAR' NOT NULL,
            trial_days integer DEFAULT 14 NOT NULL,
            price_per_vehicle_month numeric(12,2) DEFAULT 0 NOT NULL,
            discount_quarterly_pct numeric(5,2) DEFAULT 0 NOT NULL,
            discount_yearly_pct numeric(5,2) DEFAULT 0 NOT NULL,
            tax_pct numeric(5,2) DEFAULT 0 NOT NULL,
            grace_days integer DEFAULT 7 NOT NULL,
            invoice_lead_days integer DEFAULT 7 NOT NULL,
            updated_by integer,
            updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
            CONSTRAINT billing_config_pkey PRIMARY KEY (id),
            CONSTRAINT billing_config_single_row CHECK (id = 1),
            CONSTRAINT billing_config_updated_by_fkey FOREIGN KEY (updated_by) REFERENCES users (id) ON DELETE SET NULL,
            CONSTRAINT billing_config_currency_check CHECK (currency ~ '^[A-Z]{3}$'),
            CONSTRAINT billing_config_trial_check CHECK (trial_days BETWEEN 0 AND 365),
            CONSTRAINT billing_config_price_check CHECK (price_per_vehicle_month BETWEEN 0 AND 100000),
            CONSTRAINT billing_config_discounts_check CHECK (discount_quarterly_pct BETWEEN 0 AND 90 AND discount_yearly_pct BETWEEN 0 AND 90),
            CONSTRAINT billing_config_tax_check CHECK (tax_pct BETWEEN 0 AND 50),
            CONSTRAINT billing_config_grace_check CHECK (grace_days BETWEEN 0 AND 90),
            CONSTRAINT billing_config_lead_check CHECK (invoice_lead_days BETWEEN 0 AND 60)
        )""")
    op.execute("INSERT INTO billing_config (id) VALUES (1)")
    op.execute("""
        CREATE TABLE company_subscriptions (
            company_id integer NOT NULL,
            billing_period character varying(10) DEFAULT 'monthly' NOT NULL,
            trial_ends_at timestamp with time zone NOT NULL,
            cancel_at_period_end boolean DEFAULT false NOT NULL,
            canceled_at timestamp with time zone,
            exempt boolean DEFAULT false NOT NULL,
            price_per_vehicle_month numeric(12,2),
            note character varying(300) DEFAULT '' NOT NULL,
            created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
            updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
            updated_by integer,
            CONSTRAINT company_subscriptions_pkey PRIMARY KEY (company_id),
            CONSTRAINT company_subscriptions_company_id_fkey FOREIGN KEY (company_id) REFERENCES companies (id) ON DELETE CASCADE,
            CONSTRAINT company_subscriptions_updated_by_fkey FOREIGN KEY (updated_by) REFERENCES users (id) ON DELETE SET NULL,
            CONSTRAINT company_subscriptions_period_check CHECK (billing_period IN ('monthly', 'quarterly', 'yearly')),
            CONSTRAINT company_subscriptions_price_check CHECK (price_per_vehicle_month IS NULL OR price_per_vehicle_month BETWEEN 0 AND 100000)
        )""")
    op.execute("""
        CREATE TABLE billing_invoices (
            id serial NOT NULL,
            company_id integer NOT NULL,
            number character varying(32) NOT NULL,
            period_start timestamp with time zone NOT NULL,
            period_end timestamp with time zone NOT NULL,
            billing_period character varying(10) NOT NULL,
            vehicles integer NOT NULL,
            unit_price numeric(12,2) NOT NULL,
            months integer NOT NULL,
            discount_pct numeric(5,2) NOT NULL,
            subtotal numeric(12,2) NOT NULL,
            tax_pct numeric(5,2) NOT NULL,
            tax numeric(12,2) NOT NULL,
            total numeric(12,2) NOT NULL,
            currency character varying(3) NOT NULL,
            status character varying(8) DEFAULT 'open' NOT NULL,
            issued_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
            due_at timestamp with time zone NOT NULL,
            paid_at timestamp with time zone,
            paid_method character varying(24),
            paid_reference character varying(120),
            void_reason character varying(200),
            updated_by integer,
            CONSTRAINT billing_invoices_pkey PRIMARY KEY (id),
            CONSTRAINT billing_invoices_number_key UNIQUE (number),
            CONSTRAINT billing_invoices_company_id_fkey FOREIGN KEY (company_id) REFERENCES companies (id) ON DELETE CASCADE,
            CONSTRAINT billing_invoices_updated_by_fkey FOREIGN KEY (updated_by) REFERENCES users (id) ON DELETE SET NULL,
            CONSTRAINT billing_invoices_status_check CHECK (status IN ('open', 'paid', 'void')),
            CONSTRAINT billing_invoices_period_check CHECK (billing_period IN ('monthly', 'quarterly', 'yearly') AND period_end > period_start),
            CONSTRAINT billing_invoices_amounts_check CHECK (vehicles >= 0 AND months > 0 AND unit_price >= 0 AND subtotal >= 0 AND tax >= 0 AND total >= 0),
            CONSTRAINT billing_invoices_paid_check CHECK ((status = 'paid') = (paid_at IS NOT NULL AND paid_method IS NOT NULL)),
            CONSTRAINT billing_invoices_void_check CHECK ((status = 'void') = (void_reason IS NOT NULL))
        )""")
    op.execute("CREATE INDEX billing_invoices_company_idx ON billing_invoices (company_id, period_start)")
    # one live (open or paid) invoice for a period of a company: a voided one can be issued again
    op.execute("CREATE UNIQUE INDEX billing_invoices_one_live_per_period ON billing_invoices (company_id, period_start) WHERE status <> 'void'")


def downgrade():
    op.execute("DROP TABLE billing_invoices")
    op.execute("DROP TABLE company_subscriptions")
    op.execute("DROP TABLE billing_config")
