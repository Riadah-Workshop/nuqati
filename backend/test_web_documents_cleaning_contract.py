"""December 2026: the dashboard's Documents, Vehicle Cleaning and Passengers pages. Read from the source; what they show is tested in
web/tests/documents.test.ts and the server in test_fleet_documents_logic.py."""
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "web" / "src"
APP = (SRC / "App.tsx").read_text(encoding="utf-8")
DOCS = (SRC / "FleetDocuments.tsx").read_text(encoding="utf-8")
CLEAN = (SRC / "VehicleCleaning.tsx").read_text(encoding="utf-8")
IMAGE = (SRC / "SecureImage.tsx").read_text(encoding="utf-8")


def test_the_three_pages_are_in_the_menu_and_mounted():
    for item in ("{id:'passengers',emoji:'🧑‍🤝‍🧑',label:label('passengers','Passengers','الركاب')",
                 "{id:'documents',emoji:'📄',label:label('documents','Documents','المستندات')",
                 "{id:'vehicle-cleaning',emoji:'🧽',label:label('vehicle-cleaning','Vehicle Cleaning','تنظيف المركبات')"):
        assert item in APP, item
    assert "{tab==='documents'&&<FleetDocuments" in APP and "{tab==='vehicle-cleaning'&&<VehicleCleaning" in APP
    assert APP.index("'handover','vehicle-cleaning',") > 0, "cleaning sits beside Vehicle Handover in the menu"


def test_drivers_and_passengers_are_two_pages_over_one_list():
    assert "((d.kind==='passenger')===(tab==='passengers'))&&" in APP, "each page lists its own kind only"
    assert "initialKind={tab==='passengers'?'passenger':'driver'}" in APP, "adding from the Passengers page starts as a passenger"
    assert "setTab(d.kind==='passenger'?'passengers':'drivers')" in APP, "editing keeps the person on his own page"
    assert "(lang==='en'?'Add a passenger':'إضافة راكب')" in APP


def test_photos_are_fetched_with_the_token_and_never_by_a_public_link():
    assert "headers:{Authorization:`Bearer ${token}`},cache:'no-store'" in IMAGE and "URL.revokeObjectURL(made)" in IMAGE
    for page in (DOCS, CLEAN):
        assert "<SecureImage" in page and "<img " not in page and "localStorage" not in page and "dangerouslySetInnerHTML" not in page


def test_a_manager_adds_changes_and_deletes_a_document():
    assert "`/api/v1/fleet/documents/${o.subject}/${o.id}/${o.item.kind}`" in DOCS
    assert "{method:'PUT',body:JSON.stringify(body)}" in DOCS and "{method:'DELETE'}" in DOCS
    assert "window.confirm(" in DOCS[DOCS.index("const remove = async"):], "a delete is asked first"
    assert "fitSize(bitmap.width,bitmap.height,1600)" in DOCS, "a phone photo is made smaller before it is sent"
    assert '<input type="date"' in DOCS and 'accept="image/jpeg,image/png,application/pdf"' in DOCS


def test_cleaning_shows_the_rate_and_lets_a_manager_delete_a_line():
    assert "`/api/v1/fleet/cleaning?${q}`" in CLEAN and "`/api/v1/fleet/cleaning/${line.id}`,{method:'DELETE'}" in CLEAN
    assert "{canDelete&&<button" in CLEAN and "window.confirm(" in CLEAN
    assert "rateText(d.rate,lang)" in CLEAN
    assert "canDelete={['super_admin','company_admin','fleet_manager'].includes(me.role)}" in APP
