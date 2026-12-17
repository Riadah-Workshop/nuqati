"""Shared location links, the pages (the owner, 17 December 2026): the link's page, the manager's dialog and the driver's line."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / 'web' / 'src'


def test_the_link_page_stands_alone_and_keeps_the_visitor_s_place_in_the_browser():
    main = (WEB / 'main.tsx').read_text(encoding='utf-8')
    page = (WEB / 'SharedLocation.tsx').read_text(encoding='utf-8')
    assert '{shareSecret ? <SharedLocation secret={shareSecret} /> : <App />}' in main
    assert '/api/v1/public/location-shares/' in page and 'sandbox="allow-scripts"' in page
    assert 'navigator.geolocation.watchPosition' in page and "fetch(`${API}/api/v1/public/location-shares/" in page
    assert page.count('fetch(') == 1, 'the visitor\'s position is never sent anywhere'
    assert 'mapAppLinks(' in page and 'Copy coordinates (Hudhud…)' in page


def test_the_manager_shares_from_live_tracking_and_the_driver_is_told():
    panel = (WEB / 'LiveVehiclePanel.tsx').read_text(encoding='utf-8')
    app = (WEB / 'App.tsx').read_text(encoding='utf-8')
    assert "{canShare&&call&&<button type=\"button\" onClick={()=>setSharing(true)}>{en?'Share location':'مشاركة الموقع'}</button>}" in panel
    assert "canShare={['super_admin','company_admin','fleet_manager'].includes(me.role)} call={request}" in app
    help_ = (ROOT / 'driver_app' / 'nuqati_driver_help.dart').read_text(encoding='utf-8')
    main = (ROOT / 'driver_app' / 'main.dart').read_text(encoding='utf-8')
    assert "me['location_shared_until']" in help_ and 'nuqatiLocationShareNotice(vehicleNoticeSource,language)' in main
