"""A copy of one's own data, "Download my data" (December 2026). The rules are in app/account_export_logic.py.

* `GET /api/v1/account/export`   any signed-in account (driver, passenger, dashboard): a JSON file (PDPL right of access)

Throttled and recorded in the security audit (`account.data_exported`). `/api/v1/account/...` is refused while a Super Admin is
signed in as someone (app/impersonation.py), so nobody takes a copy in another person's name.

There is no self-service account deletion: accounts are created and managed by the company, and driver trips and safety records are
company records kept for safety and audit. A Company Admin deactivates an account; erasure requests go to the company
(docs/compliance/DATA_SUBJECT_REQUESTS.md).
"""
import json
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Request, Response
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .. import account_export_logic as rules
from ..api_app import app
from ..audit import audit
from ..auth import current_user
from ..auth_limits import enforce_auth_limit
from ..db import get_db
from ..models import Company, Driver, DriverAccount, DriverMetadata, User


@app.get('/api/v1/account/export')
def export_my_data(request: Request, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """A copy of one's own data as a JSON file. Throttled (it reads a year of trips) and recorded."""
    enforce_auth_limit(db, request, 'account-export', f'user:{user.id}')
    now = datetime.now(timezone.utc)
    company = db.get(Company, user.company_id) if user.company_id else None
    account = {'id': user.id, 'full_name': user.full_name, 'role': user.role, 'company': company.name if company else None,
               'email': '' if user.email.endswith('@login.nuqati.invalid') else user.email, 'active': user.is_active}
    driver_view, trips = None, []
    link = db.scalar(select(DriverAccount).where(DriverAccount.user_id == user.id))
    driver = db.get(Driver, link.driver_id) if link else None
    if driver:
        meta = db.get(DriverMetadata, driver.id)
        driver_view = {'id': driver.id, 'full_name': driver.full_name, 'phone': driver.phone, 'status': driver.status,
                       'kind': getattr(driver, 'kind', 'driver'), 'iqama_or_id': meta.id_number if meta else None,
                       'site': meta.site_name if meta else None}
        rows = db.execute(text("""SELECT t.id, t.started_at, t.ended_at, t.distance_km, t.status, v.plate_number,
                (SELECT count(*) FROM driving_events e WHERE e.trip_id = t.id) AS events
            FROM trips t LEFT JOIN vehicles v ON v.id = t.vehicle_id
            WHERE t.driver_id = :d AND t.started_at > :since ORDER BY t.started_at DESC LIMIT 5000"""),
            {'d': driver.id, 'since': now - timedelta(days=rules.EXPORT_TRIP_DAYS)}).mappings().all()
        trips = [{'id': r['id'], 'started_at': r['started_at'].isoformat() if r['started_at'] else None,
                  'ended_at': r['ended_at'].isoformat() if r['ended_at'] else None, 'distance_km': round(float(r['distance_km'] or 0), 2),
                  'status': r['status'], 'vehicle': r['plate_number'], 'safety_events': int(r['events'])} for r in rows]
    sign_ins = [{'at': r['created_at'].isoformat(), 'action': r['action'], 'outcome': r['outcome'], 'ip': r['ip']}
                for r in db.execute(text("""SELECT created_at, action, outcome, ip FROM security_audit
                    WHERE actor_user_id = :u AND action IN ('auth.login', 'auth.driver_login', 'auth.logout', 'auth.driver_logout')
                    AND created_at > :since ORDER BY created_at DESC LIMIT 1000"""),
                    {'u': user.id, 'since': now - timedelta(days=rules.EXPORT_SIGN_IN_DAYS)}).mappings().all()]
    audit(db, 'account.data_exported', actor=user, request=request, detail={'trips': len(trips)})
    db.commit()
    document = rules.export_document(generated_at=now.isoformat(), account=account, driver=driver_view, trips=trips,
                                     sign_ins=sign_ins)
    return Response(json.dumps(document, ensure_ascii=False, indent=2), media_type='application/json',
                    headers={'Content-Disposition': f'attachment; filename="nuqati-my-data-{now:%Y%m%d}.json"',
                             'Cache-Control': 'no-store'})
