"""Vehicle status by itself (20 December 2026, the owner): Active when a driver is linked, Parked when not; In workshop and Accident are
chosen by the company admin and stay until he puts the vehicle back in service; Inactive is removed (app/vehicle_status_logic.py).

* every vehicle that is not In workshop or Accident (Inactive included) becomes Active or Parked by its driver link; each change is kept
  in vehicle_status_events
* trigger vehicles_auto_status keeps Active and Parked right wherever the driver link changes (dashboard, assignment board, handover in
  the app, driver form), and records each change
* vehicles_status_check no longer allows 'inactive'
"""
from alembic import op

revision = "0045"
down_revision = "0044"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""INSERT INTO vehicle_status_events (company_id, vehicle_id, kind, from_status, to_status, note, driver_id)
                  SELECT company_id, id, 'change', status, CASE WHEN assigned_driver_id IS NULL THEN 'parked' ELSE 'active' END,
                         'Automatic status: Active with a driver, Parked without', assigned_driver_id
                    FROM vehicles
                   WHERE status NOT IN ('in_workshop', 'accident')
                     AND status <> CASE WHEN assigned_driver_id IS NULL THEN 'parked' ELSE 'active' END""")
    op.execute("""UPDATE vehicles SET status = CASE WHEN assigned_driver_id IS NULL THEN 'parked' ELSE 'active' END, status_changed_at = now()
                   WHERE status NOT IN ('in_workshop', 'accident')
                     AND status <> CASE WHEN assigned_driver_id IS NULL THEN 'parked' ELSE 'active' END""")
    op.execute("ALTER TABLE vehicles DROP CONSTRAINT vehicles_status_check")
    op.execute("ALTER TABLE vehicles ADD CONSTRAINT vehicles_status_check CHECK (status IN ('active','parked','in_workshop','accident'))")
    op.execute("""CREATE FUNCTION nuqati_vehicle_auto_status() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE wanted varchar(20);
        BEGIN
            IF NEW.status IN ('in_workshop', 'accident') THEN
                RETURN NEW;
            END IF;
            wanted := CASE WHEN NEW.assigned_driver_id IS NULL THEN 'parked' ELSE 'active' END;
            IF TG_OP = 'INSERT' THEN
                NEW.status := wanted;
                RETURN NEW;
            END IF;
            IF NEW.status IS DISTINCT FROM wanted THEN
                -- a change the server did not write itself (it writes its own, with who made it): kept as an automatic one
                IF OLD.status IS DISTINCT FROM wanted THEN
                    INSERT INTO vehicle_status_events (company_id, vehicle_id, kind, from_status, to_status, note, driver_id)
                    VALUES (NEW.company_id, NEW.id, 'change', OLD.status, wanted,
                            CASE WHEN wanted = 'active' THEN 'Automatic: a driver was linked' ELSE 'Automatic: no driver linked' END,
                            COALESCE(NEW.assigned_driver_id, OLD.assigned_driver_id));
                END IF;
                NEW.status := wanted;
                NEW.status_changed_at := now();
            END IF;
            RETURN NEW;
        END $$""")
    op.execute("""CREATE TRIGGER vehicles_auto_status BEFORE INSERT OR UPDATE OF assigned_driver_id, status ON vehicles
                  FOR EACH ROW EXECUTE FUNCTION nuqati_vehicle_auto_status()""")


def downgrade():
    op.execute("DROP TRIGGER vehicles_auto_status ON vehicles")
    op.execute("DROP FUNCTION nuqati_vehicle_auto_status()")
    op.execute("ALTER TABLE vehicles DROP CONSTRAINT vehicles_status_check")
    op.execute("ALTER TABLE vehicles ADD CONSTRAINT vehicles_status_check CHECK (status IN ('active','parked','in_workshop','accident','inactive'))")
