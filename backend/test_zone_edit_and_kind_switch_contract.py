"""December 2026: a geofence can be changed after it is made; a manager (not only the Super Admin) switches a person between driver
and passenger; and the dashboard's side of "sign in as this user". Read from the source; the rules of signing in as a user are in
test_impersonation.py."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ZONES = (ROOT / "app" / "features" / "geofence_zones.py").read_text(encoding="utf-8")
RECORDS = (ROOT / "app" / "features" / "admin_records.py").read_text(encoding="utf-8")
DASHBOARD = (ROOT.parent / "web" / "src" / "App.tsx").read_text(encoding="utf-8")


def test_a_geofence_is_changed_in_place_and_keeps_its_id():
    body = ZONES[ZONES.index("def update_phase4_zone("):ZONES.index("@app.put('/api/v1/fleet/phase4/zones/{zone_id}/vehicles')")]
    assert "data:GeoZoneIn" in body, "the same checks as a new zone: shape, corners, limits"
    assert "allow(user,'super_admin','company_admin')" in body and "cid=_company_for_policy(db,user,company_id)" in body
    assert "zones[index]={'id':zone_id,**data.model_dump()}" in body, "the id stays, so recorded crossings stay with the zone"
    assert "raise HTTPException(404,'Geofence not found')" in body and "Select valid company vehicles" in body
    assert "audit(db,'geofence.zone_update'" in body
    assert ZONES.index("@app.put('/api/v1/fleet/phase4/zones/{zone_id}')") < ZONES.index("@app.put('/api/v1/fleet/phase4/zones/{zone_id}/vehicles')")


def test_the_dashboard_edits_a_zone_in_the_form_that_creates_one():
    assert "const [editingZoneId,setEditingZoneId]=useState<string|null>(null);" in DASHBOARD
    assert "`/api/v1/fleet/phase4/zones/${editingZoneId}?company_id=${phase4Cid}`,{method:'PUT'" in DASHBOARD
    assert "JSON.stringify({...body,vehicle_ids:vehicleIds})" in DASHBOARD, "the vehicles of the zone are kept"
    assert "shape==='rectangle'&&stored.length===4?[stored[0],stored[2]]" in DASHBOARD, "a stored rectangle is drawn again from two opposite corners"
    assert "{id:'edit',label:lang==='en'?'Edit zone':'تعديل المنطقة',onSelect:()=>beginZoneEdit(zone)}" in DASHBOARD
    assert "onClick={cancelZoneEdit}>{lang==='en'?'Cancel editing':'إلغاء التعديل'}" in DASHBOARD


def test_a_manager_switches_driver_and_passenger_and_a_passenger_loses_the_vehicle():
    body = RECORDS[RECORDS.index("def set_driver_kind("):RECORDS.index("@app.delete('/api/v1/drivers/{driver_id}')")]
    assert "allow(user,'super_admin','company_admin','fleet_manager')" in body and "scope(user,row.company_id)" in body
    assert "Finish the active trip before changing this driver to a passenger" in body
    assert "enforce_managed_link(db,driver_id=driver_id,vehicle_id=None)" in body, "a documented handover is not bypassed"
    assert body.index("enforce_managed_link(") < body.index("v.assigned_driver_id=None") < body.index("row.kind=kind")
    assert "audit(db,'driver.kind_change'" in body
    assert "const canSwitchKind=me?['super_admin','company_admin','fleet_manager'].includes(me.role):false;" in DASHBOARD
    assert "`/api/v1/drivers/${d.id}/kind`,{method:'PUT',body:JSON.stringify({kind:to})}" in DASHBOARD
    assert "(lang==='en'?'Make driver':'تحويل إلى سائق'):(lang==='en'?'Make passenger':'تحويل إلى راكب')" in DASHBOARD


def test_sign_in_as_a_user_is_offered_to_the_super_admin_only_and_always_shown():
    users = (ROOT.parent / "web" / "src" / "UsersAccess.tsx").read_text(encoding="utf-8")   # the list's own page since December 2026
    assert "p.isSuperAdmin && u.id !== p.me.id && u.is_active && u.role !== 'super_admin' && u.role !== 'driver' &&\n        { id: 'sign-in-as'" in users
    assert "isSuperAdmin={me.role==='super_admin'}" in DASHBOARD and "onSignInAs={u=>{void signInAsUser(u);}}" in DASHBOARD
    start = DASHBOARD[DASHBOARD.index("async function signInAsUser("):DASHBOARD.index("async function returnToOwnAccount(")]
    assert "window.prompt(" in start and "if(reason===null)return;" in start, "a reason is asked for, and Cancel means no"
    assert "request('/api/v1/admin/impersonate',{method:'POST',body:JSON.stringify({user_id:u.id,reason})})" in start
    assert "sessionStorage.setItem('nuqati_admin_token',token)" in start and "window.location.reload();" in start, \
        "the page is loaded again: nothing of one account stays on screen for the other"
    assert "localStorage" not in start, "the token of the other account never outlives the tab"
    back = DASHBOARD[DASHBOARD.index("async function returnToOwnAccount("):DASHBOARD.index("function logout()")]
    assert "/api/v1/admin/impersonate/stop" in back and "sessionStorage.removeItem('nuqati_admin_token');" in back
    assert "{me.impersonated_by&&<section className=\"nq-as-banner\" role=\"status\">" in DASHBOARD
    assert "function logout(){const t=sessionStorage.getItem('nuqati_admin_token')||token;signOut();" in DASHBOARD, \
        "signing out ends the Super Admin's own session, and with it the other one"
