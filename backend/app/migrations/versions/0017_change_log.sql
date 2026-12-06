-- Change log: what changed in the database, and who changed it (docs/CHANGE_LOG.md).
--
-- One row per added, changed or removed row of every table that holds data people enter or decide. Written by a trigger, so it also
-- covers changes made with plain SQL, by a background job or directly in the database, not only those made through the API.
-- "Who" is the signed-in account (the API states it for each transaction, app/change_log.py); when there is none (a background job,
-- a person in psql) the database role is recorded instead.

CREATE TABLE change_log (
    id bigserial PRIMARY KEY,
    changed_at timestamp with time zone NOT NULL DEFAULT clock_timestamp(),
    table_name varchar(64) NOT NULL,
    row_id varchar(160),
    action varchar(6) NOT NULL CHECK (action IN ('INSERT', 'UPDATE', 'DELETE')),
    company_id integer,              -- no foreign key: the log must outlive the company it describes
    actor_user_id integer,           -- no foreign key: the log must outlive the account
    actor_label varchar(200),        -- name and role at the time of the change
    db_role varchar(64) NOT NULL,    -- the database role that ran the statement
    changes jsonb NOT NULL           -- UPDATE: {"column": [before, after]}; INSERT / DELETE: {"column": value}
);
CREATE INDEX ix_change_log_company_time ON change_log (company_id, changed_at DESC);
CREATE INDEX ix_change_log_table_row ON change_log (table_name, row_id, changed_at DESC);
CREATE INDEX ix_change_log_actor_time ON change_log (actor_user_id, changed_at DESC);
CREATE INDEX ix_change_log_time ON change_log (changed_at DESC);

-- What is written for one value. Secrets and coordinates are never copied; long values (photos, long documents) are replaced by
-- their length. The fact that the column changed is still recorded.
CREATE FUNCTION nuqati_change_log_value(col text, v jsonb) RETURNS jsonb LANGUAGE sql IMMUTABLE AS $$
    SELECT CASE
        WHEN v IS NULL OR jsonb_typeof(v) = 'null' THEN 'null'::jsonb
        WHEN col ~* '(password|secret|token|hash|recovery|otp|latitude|longitude)' OR lower(col) IN ('lat', 'lng', 'lon') THEN '"[hidden]"'::jsonb
        WHEN jsonb_typeof(v) = 'string' AND length(v #>> '{}') > 2000 THEN to_jsonb('[' || length(v #>> '{}') || ' characters]')
        WHEN jsonb_typeof(v) IN ('object', 'array') AND length(v::text) > 4000 THEN to_jsonb('[' || length(v::text) || ' characters]')
        ELSE v
    END
$$;

-- The trigger. Arguments: [0] the primary-key columns, comma separated; [1] optional: a pattern of `key` values not to log
-- (app_settings holds machine counters next to real settings); [2] optional: a pattern of `key` values that end in a company id
-- ("driving_event_policy:12"), so a company's settings are filed under that company.
CREATE FUNCTION nuqati_change_log_row() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    old_row jsonb;
    new_row jsonb;
    ref jsonb;
    body jsonb := '{}'::jsonb;
    k text;
    rid text;
    cid integer;
BEGIN
    -- Only the erasure procedures switch the log off, for their own transaction: a permanently deleted company must not live on
    -- in the log of its deletion (app/change_log.py, erase_company).
    IF current_setting('nuqati.change_log_off', true) = 'on' THEN
        RETURN NULL;
    END IF;
    IF TG_OP <> 'INSERT' THEN old_row := to_jsonb(OLD); END IF;
    IF TG_OP <> 'DELETE' THEN new_row := to_jsonb(NEW); END IF;
    ref := COALESCE(new_row, old_row);
    IF TG_NARGS > 1 AND TG_ARGV[1] <> '' AND (ref ->> 'key') ~ TG_ARGV[1] THEN
        RETURN NULL;
    END IF;
    IF TG_OP = 'UPDATE' THEN
        FOR k IN SELECT jsonb_object_keys(new_row) LOOP
            IF (old_row -> k) IS DISTINCT FROM (new_row -> k) THEN
                body := body || jsonb_build_object(k, jsonb_build_array(nuqati_change_log_value(k, old_row -> k), nuqati_change_log_value(k, new_row -> k)));
            END IF;
        END LOOP;
        -- An UPDATE that changed nothing is not a change; nor is one that only moved the row's own bookkeeping (the sign-out counter
        -- of an account, which the security audit records, or a "last updated" time).
        IF body - 'auth_version' - 'updated_at' = '{}'::jsonb THEN
            RETURN NULL;
        END IF;
    ELSE
        FOR k IN SELECT jsonb_object_keys(ref) LOOP
            IF jsonb_typeof(ref -> k) <> 'null' THEN
                body := body || jsonb_build_object(k, nuqati_change_log_value(k, ref -> k));
            END IF;
        END LOOP;
    END IF;
    IF TG_NARGS > 0 AND TG_ARGV[0] <> '' THEN
        SELECT string_agg(ref ->> col, ',' ORDER BY ord) INTO rid
        FROM unnest(string_to_array(TG_ARGV[0], ',')) WITH ORDINALITY AS t(col, ord);
    END IF;
    cid := CASE
        WHEN TG_TABLE_NAME = 'companies' THEN (ref ->> 'id')::integer
        WHEN jsonb_typeof(ref -> 'company_id') = 'number' THEN (ref ->> 'company_id')::integer
        WHEN TG_NARGS > 2 AND TG_ARGV[2] <> '' AND (ref ->> 'key') ~ TG_ARGV[2] THEN substring(ref ->> 'key' from ':([0-9]{1,9})$')::integer
    END;
    INSERT INTO change_log (table_name, row_id, action, company_id, actor_user_id, actor_label, db_role, changes)
    VALUES (TG_TABLE_NAME, left(rid, 160), TG_OP, cid,
            NULLIF(current_setting('nuqati.actor_id', true), '')::integer,
            left(NULLIF(current_setting('nuqati.actor_label', true), ''), 200),
            session_user, body);
    RETURN NULL;
EXCEPTION WHEN OTHERS THEN
    -- Writing the log must never undo or block the change it describes.
    RAISE WARNING 'change log: % on % was not recorded: %', TG_OP, TG_TABLE_NAME, SQLERRM;
    RETURN NULL;
END
$$;

-- Tables that are NOT logged, and why (the same list is in docs/CHANGE_LOG.md and is checked by a test):
--   machine data sent by phones and trackers, many rows a minute, nobody "changes" them;
--   the audit trails themselves; one-time tokens and sign-in secrets (the security audit records those events).
CREATE FUNCTION nuqati_change_log_excluded() RETURNS text[] LANGUAGE sql IMMUTABLE AS $$
    SELECT ARRAY[
        'change_log', 'alembic_version',
        'driver_locations', 'telematics_points', 'trips', 'driving_events', 'geofence_visits', 'driver_connection_alerts',
        'mobile_gps_sample_receipts', 'mobile_safety_event_receipts', 'mobile_safety_observation', 'mobile_tracking_heartbeat',
        'mobile_trip_client_ids', 'mobile_trip_numbers', 'deleted_mobile_trip_clients', 'mobile_diagnostics', 'push_devices',
        'announcement_recipients',
        'security_audit', 'admin_trip_deletion_audit', 'admin_trip_end_audit', 'company_delete_audit', 'handover_audit',
        'mobile_lifecycle_audit', 'mobile_notification_audit', 'mobile_privacy_audit',
        'auth_attempt_buckets', 'dashboard_account_tokens', 'driver_device_sessions', 'user_mfa', 'user_mfa_recovery_codes'
    ]::text[]
$$;

-- Puts the trigger on every table of the public schema that is not excluded and does not have it yet. Run after every migration
-- (app/migrate.py), so a table added later is logged without anyone remembering to. Returns the tables it attached to.
CREATE FUNCTION nuqati_change_log_attach() RETURNS text[] LANGUAGE plpgsql AS $$
DECLARE
    t record;
    keys text;
    skip text;
    owner text;
    done text[] := ARRAY[]::text[];
BEGIN
    FOR t IN
        SELECT c.oid, c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public' AND c.relkind = 'r' AND c.relname <> ALL (nuqati_change_log_excluded())
          AND NOT EXISTS (SELECT 1 FROM pg_trigger g WHERE g.tgrelid = c.oid AND g.tgname = 'nuqati_change_log')
        ORDER BY c.relname
    LOOP
        SELECT COALESCE(string_agg(a.attname, ',' ORDER BY array_position(i.indkey::int2[], a.attnum)), '') INTO keys
        FROM pg_index i JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY (i.indkey)
        WHERE i.indrelid = t.oid AND i.indisprimary;
        skip := CASE WHEN t.relname = 'app_settings'
            THEN '^(live_request|last_live_fix|gps_event_ops|driver_login_ack|driving_policy_ack|live_share|live_active_event_kinds):' ELSE '' END;
        owner := CASE WHEN t.relname = 'app_settings'
            THEN '^(phase4_zones|phase4_settings|severity_policy|safety_score_policy|flexible_rag_policy|driving_event_policy|company_driver_logo):[0-9]{1,9}$' ELSE '' END;
        EXECUTE format('CREATE TRIGGER nuqati_change_log AFTER INSERT OR UPDATE OR DELETE ON public.%I FOR EACH ROW EXECUTE FUNCTION nuqati_change_log_row(%L, %L, %L)',
                       t.relname, keys, skip, owner);
        done := done || t.relname::text;
    END LOOP;
    RETURN done;
END
$$;

-- The log is append-only: a row is never changed, and removed only by the retention job, which says so first
-- (SET LOCAL nuqati.change_log_prune = 'on'; see docs/CHANGE_LOG.md).
CREATE FUNCTION nuqati_change_log_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' AND current_setting('nuqati.change_log_prune', true) = 'on' THEN
        RETURN OLD;
    END IF;
    RAISE EXCEPTION 'change_log is append-only';
END
$$;
CREATE TRIGGER nuqati_change_log_guard BEFORE UPDATE OR DELETE ON change_log FOR EACH ROW EXECUTE FUNCTION nuqati_change_log_guard();
CREATE TRIGGER nuqati_change_log_guard_truncate BEFORE TRUNCATE ON change_log FOR EACH STATEMENT EXECUTE FUNCTION nuqati_change_log_guard();

SELECT nuqati_change_log_attach();
