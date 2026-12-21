"""December 2026, the driver's side: Settings > My documents, and the daily cleaning photos button. Read from the source; the pieces
are tested on screens in driver_app/test/driving_board_test.dart and the server in test_fleet_documents_logic.py."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = (ROOT / "driver_app" / "main.dart").read_text(encoding="utf-8")
ADAPTIVE = (ROOT / "driver_app" / "nuqati_adaptive.dart").read_text(encoding="utf-8")


def piece(start: str, end: str) -> str:
    return MAIN[MAIN.index(start):MAIN.index(end, MAIN.index(start) + len(start))]


def test_cleaning_photos_come_from_the_camera_only_never_from_saved_photos():
    cleaning = piece(" Future<void> startCleaning() async {", "\n // ---- Passenger accounts (December 2026)")
    assert "ImagePicker().pickImage(source:ImageSource.camera," in cleaning
    assert "ImageSource.gallery" not in cleaning and "pickMultiImage" not in cleaning, "a saved or studio photo cannot be chosen"
    assert "if(taken.length<4)" in cleaning, "at most four"
    assert "onPressed:taken.isEmpty?null:()=>Navigator.pop(ctx,true)," in cleaning, "at least one"
    assert "'/api/v1/mobile/cleaning/photo'" in cleaning
    assert "if(cleaningBusy||cleaningDone)return;" in cleaning, "once a day"
    assert "File(file.path).delete()" in cleaning, "the camera's temporary file is not left on the phone"


def test_the_cleaning_button_is_under_the_workshop_button_and_blue():
    assert ("action(tr('Request workshop help','طلب مساعدة الورشة'),showAssistance),\n"
            "  // Daily cleaning photos: under the workshop button, the same shape, in blue (nuqati_adaptive.dart, NuqatiCleaningButton).\n"
            "  if(featureOn('vehicle_cleaning'))Padding(key:const Key('cleaning-button'),") in MAIN, "drawn while the company has it on"
    button = ADAPTIVE[ADAPTIVE.index("class NuqatiCleaningButton"):ADAPTIVE.index("class NuqatiMarkPainter")]
    assert "static const Color blue = Color(0xff0ea5e9);" in button
    assert "constraints: const BoxConstraints(minWidth: double.infinity, minHeight: 50)," in button and "BorderRadius.circular(12)" in button
    assert "onPressed: done || busy ? null : onPressed," in button
    home = piece(" Widget passengerHome(BoxConstraints box){", "\n }\n")
    assert "NuqatiCleaningButton" not in home, "a passenger account has no vehicle to clean"
    assert "if(token.isEmpty||isPassenger)return;" in piece(" Future<void> refreshCleaning() async {", "\n }\n")


def test_my_documents_is_in_settings_and_is_scan_only():
    """The owner, 18 December 2026: no typed expiry date and no kept photo; the card is photographed or chosen, then read."""
    settings = MAIN[MAIN.index(" Widget settingsTab(){"):]
    assert "NuqatiActionTile(key:const Key('my-documents')," in settings and "onTap:()=>unawaited(openDocuments())" in settings
    assert "docPickPhoto" not in MAIN and "docPickDate" not in MAIN and "docView" not in MAIN and "docSave" not in MAIN
    scan = piece(" Future<void> docScan(", "\n }\n")
    assert "if(!item.canScan)return;" in scan
    assert "ImageSource.camera" in scan and "ImageSource.gallery" in scan, "a card may be photographed now or chosen"
    assert "if(bytes.length>940000)" in scan and "It is not kept." in scan
    assert "showDatePicker(" not in MAIN[MAIN.index(" // ---- My documents and vehicle cleaning"):MAIN.index(" Future<void> refreshCleaning()")]
    tile = ADAPTIVE[ADAPTIVE.index("class NuqatiDocumentTile"):ADAPTIVE.index("class NuqatiDocumentsPage")]
    assert "onPhoto" not in tile and "onDate" not in tile and "onView" not in tile
    assert "final scan = item.canScan && onScan != null;" in tile and "From your manager" in tile
    # the owner, 21 December 2026: shorter. The sentence that was on every card is a mark, and the rule is said once on the page.
    assert "Scanned. You can scan it again" not in ADAPTIVE and "'Scanned'" in tile
    page = ADAPTIVE[ADAPTIVE.index("class NuqatiDocumentsPage"):ADAPTIVE.index("class NuqatiCleaningButton")]
    assert page.count("A scan opens again when a document is about to expire, or when your manager asks.") == 1
    assert "NuqatiDocsSummary(items: all, language: language)" in page
    assert "String nuqatiDocsTitle(String language) => _pick(language, 'My digital documents', 'وثائقي الرقمية', 'میری ڈیجیٹل دستاویزات');" in ADAPTIVE
    assert "title:nuqatiDocsTitle(language)" in settings and "title: FittedBox(fit: BoxFit.scaleDown, child: Text(nuqatiDocsTitle(language)" in page


def test_the_page_says_that_vehicle_documents_stay_with_the_vehicle():
    page = ADAPTIVE[ADAPTIVE.index("class NuqatiDocumentsPage"):ADAPTIVE.index("class NuqatiCleaningButton")]
    assert "These stay with the vehicle: the next driver sees them too." in page
    assert "No vehicle is linked to you." in page


def test_the_iphone_permission_texts_name_the_new_uses():
    plist = (ROOT / "ops" / "ios" / "prepare_ios_project.py").read_text(encoding="utf-8")
    assert "vehicle cleaning and your documents" in plist and "photos of your documents" in plist
