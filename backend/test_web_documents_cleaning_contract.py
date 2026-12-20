"""December 2026: documents inside the vehicle's and the driver's own form, cleaning photos under Vehicle Handover, and the Passengers
page. Read from the source; what they show is tested in web/tests/documents.test.ts and the server in test_fleet_documents_logic.py.

First there was a Documents page and a Vehicle Cleaning page in the menu. The owner asked for no extra page: the documents are
fields of the vehicle and of the driver, and cleaning is a view of Vehicle Handover."""
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "web" / "src"
APP = (SRC / "App.tsx").read_text(encoding="utf-8")
DOCS = (SRC / "SubjectDocuments.tsx").read_text(encoding="utf-8")
CLEAN = (SRC / "VehicleCleaning.tsx").read_text(encoding="utf-8")
IMAGE = (SRC / "SecureImage.tsx").read_text(encoding="utf-8")
VEHICLE_FORM = (SRC / "VehicleEditPage.tsx").read_text(encoding="utf-8")
DRIVER_FORM = (SRC / "DriverEditPage.tsx").read_text(encoding="utf-8")


def test_there_is_no_documents_page_and_no_cleaning_page_in_the_menu():
    assert "{id:'passengers',emoji:'🧑‍🤝‍🧑',label:label('passengers','Passengers','الركاب')" in APP
    assert "{id:'documents'" not in APP and "{id:'vehicle-cleaning'" not in APP and "FleetDocuments" not in APP
    assert not (SRC / "FleetDocuments.tsx").exists()
    # someone whose browser remembers one of the old pages lands where its content went
    assert "if(tab==='documents')setTab('vehicles');" in APP and "if(tab==='vehicle-cleaning'){setHandoverView('cleaning');setTab('handover');}" in APP


def test_documents_are_a_section_of_the_vehicle_form_and_of_the_driver_form():
    assert '<section id="nq-vehicle-documents"' in VEHICLE_FORM
    assert '<SubjectDocuments subject="vehicle" subjectId={vehicle.id} companyId={vehicle.company_id}' in VEHICLE_FORM
    assert 'id="nq-driver-documents"' in DRIVER_FORM
    assert '<SubjectDocuments subject="driver" subjectId={driver.id} companyId={companyId}' in DRIVER_FORM
    for form in (VEHICLE_FORM, DRIVER_FORM):
        assert "Save" in form and "to add" in form, "a record that does not exist yet says to save first"
    # inside a form, a document's buttons must not submit the form (Ask again and Delete are in the ⋮ menu, whose buttons are type="button")
    assert DOCS.count('<button type="button"') == DOCS.count("<button ") == 2 and "<RowMenu " in DOCS


def test_cleaning_is_a_view_of_vehicle_handover():
    assert "const [handoverView,setHandoverView]=useState<'handover'|'cleaning'|'checks'>('handover');" in APP
    assert "{tab==='handover'&&handoverView==='handover'&&<VehicleHandover" in APP
    assert "{tab==='handover'&&handoverView==='cleaning'&&<VehicleCleaning" in APP
    assert "'Vehicle cleaning'" in APP and "'Handover & condition'" in APP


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
    assert "path={`/api/v1/fleet/documents/${subject}/${subjectId}/${item.kind}`}" in DOCS
    assert "{method:'PUT',body:JSON.stringify(body)}" in DOCS and "{method:'DELETE'}" in DOCS
    assert "window.confirm(" in DOCS[DOCS.index("const remove = async"):], "a delete is asked first"
    # scan only (18 December 2026): a manager sets the number and the date, keeps no photo, and may ask the driver to scan again
    assert '<input type="date"' in DOCS and 'type="file"' not in DOCS and "data_base64" not in DOCS
    assert "`${path}/rescan`,{method:'POST'}" in DOCS and "item.driver_scans!==false&&!item.can_scan?" in DOCS
    assert "'/api/v1/fleet/document-settings',{method:'PUT'" in DOCS and 'min={1} max={60}' in DOCS
    assert "Authorization:`Bearer ${token}`" in DOCS


def test_cleaning_shows_the_rate_and_lets_a_manager_delete_a_line():
    assert "`/api/v1/fleet/cleaning?${q}`" in CLEAN and "`/api/v1/fleet/cleaning/${line.id}`,{method:'DELETE'}" in CLEAN
    assert "{canDelete&&<RowMenu" in CLEAN and "window.confirm(" in CLEAN
    assert "rateText(d.rate,lang)" in CLEAN
    assert "canDelete={['super_admin','company_admin','fleet_manager'].includes(me.role)}" in APP
