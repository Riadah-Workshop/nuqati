"""Driver app, December 2026 iPhone fixes: the pull-down shortcuts, the Low Power Mode banner and prompt, the layout on every iPhone, the
iPhone-only project, and the workshop request that finds the position by itself (Android and iPhone).

Flutter is not available to this test: it reads the sources and the workflows. What the code does is proven in CI by
driver_app/test/driver_help_test.dart (job "Driver app analyze" in ci-flutter.yml) and by the iOS simulator job (ci-ios.yml), which compiles
the Swift recorder and starts both apps.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "driver_app"
MAIN = (APP / "main.dart").read_text(encoding="utf-8")
HELP = (APP / "nuqati_driver_help.dart").read_text(encoding="utf-8")
TEST = (APP / "test" / "driver_help_test.dart").read_text(encoding="utf-8")
SWIFT = (APP / "ios_native_tracking" / "NuqatiIOSNativeTracking.swift").read_text(encoding="utf-8")
WORKFLOWS = ROOT / ".github" / "workflows"
BUILDS = [WORKFLOWS / "build-android.yml", WORKFLOWS / "build-driver-release.yml"]


def _line(source, start):
    """The whole line of `source` that contains `start` (main.dart keeps most of a method on one line)."""
    i = source.index(start)
    return source[source.rfind("\n", 0, i) + 1:source.find("\n", i)]


# ---- the new library is part of every driver build ----------------------------------------------------------------------------------

def test_the_new_library_is_copied_and_analysed_by_every_build_and_tested_in_ci():
    assert "import 'nuqati_driver_help.dart';" in MAIN
    for path in BUILDS:
        text = path.read_text(encoding="utf-8")
        assert "cp nuqati_driver_help.dart lib/nuqati_driver_help.dart" in text, path.name
        assert "test -s nuqati_driver_help.dart" in text, path.name
        assert "flutter analyze --no-pub --no-fatal-infos --no-fatal-warnings lib/nuqati_driver_help.dart" in text, path.name
    ios = (ROOT / ".github" / "actions" / "ios-project" / "action.yml").read_text(encoding="utf-8")
    assert "driver_inbox.dart driver_awards.dart nuqati_driver_help.dart" in ios
    ci = (WORKFLOWS / "ci-flutter.yml").read_text(encoding="utf-8")
    assert "nuqati_driver_help.dart driver_push.dart nuqati_home_test.dart; do" in ci
    assert "flutter test --no-pub test/driver_help_test.dart" in ci
    assert "lib/nuqati_driver_help.dart test/driver_help_test.dart" in ci
    # Generating the project creates test/widget_test.dart, which must be removed before any test runs.
    assert ci.index("rm -f test/widget_test.dart") < ci.index("flutter test --no-pub test/driver_help_test.dart")


# ---- 3: messages, vehicle handover and my awards are hidden on the iPhone until the driver pulls down -------------------------------

def test_the_home_hides_messages_vehicle_and_awards_behind_the_pull_down_panel_on_iphone_and_android():
    home = MAIN[MAIN.index(" Widget homeTab()"):MAIN.index(" Widget homeTab()") + 3000]
    assert "  NuqatiShortcutsPanel(open:shortcutsOpen,language:language,unread:inboxUnread," in home
    assert "children:[messagesAction(),awardsAction(),vehicleActions()]" in home
    # Since December 2026 Android has the same panel (test_driver_android_matches_ios_contract.py); no platform test is left around it.
    assert "if(Platform.isIOS)NuqatiShortcutsPanel(" not in home and "else ...[messagesAction()" not in home
    # They are not also shown outside the panel.
    assert home.count("messagesAction()") == 1 and home.count("awardsAction()") == 1 and home.count("vehicleActions()") == 1
    # The number of unread messages stays visible on the handle.
    assert "unread:inboxUnread" in home


def test_the_list_listens_for_the_pull_down_on_the_home_tab_and_the_settings_tab_of_both_phones():
    body = _line(MAIN, "NuqatiPullRevealHost(reveal:pullReveal")
    # the home screen's panel and the Settings tab's own panel (the two vehicle buttons) are on both phones
    # (test_driver_settings_layout_contract.py, test_driver_android_matches_ios_contract.py)
    assert "enabled:token.isNotEmpty&&!isPassenger&&(tab==0||tab==2)," in body
    assert "onChanged:(v)=>setState(()=>shortcutsOpen=v)" in body
    assert "reveal:pullReveal,open:shortcutsOpen" in body


def test_choosing_a_shortcut_closes_the_panel_so_the_home_is_clean_on_return():
    for name in ("openInbox", "openAwards", "openVehicleHandover", "openVehicleMaintenance"):
        assert f"openAndCollapse({name})" in MAIN, name
    assert "void collapseShortcuts(){if(shortcutsOpen)setState(()=>shortcutsOpen=false);}" in MAIN


def test_the_pull_down_rules_are_finger_drags_only_and_have_both_scroll_kinds():
    # A fling that ends at the top has no drag details and must not open it; the bounce below the top counts for the iPhone, overscroll for others.
    assert HELP.count("dragDetails == null") == 2
    assert "notification is OverscrollNotification" in HELP and "notification is ScrollUpdateNotification" in HELP
    assert "_pulled = math.max(_pulled, -pixels)" in HELP
    assert "notification.depth != 0" in HELP and "Axis.vertical" in HELP, "nested or sideways scrolling must be ignored"
    assert "unread > 99 ? '99+'" in HELP
    for needed in ("a fling", "small touch", "clamping list", "bouncing list"):
        assert needed in TEST


# ---- 4: Low Power Mode ---------------------------------------------------------------------------------------------------------------

def test_low_power_mode_is_watched_shown_on_every_screen_and_asked_about_but_never_while_driving():
    assert "startPowerSaveWatch();if(!Platform.isIOS){await checkBatterySaverWarning();}" in MAIN, "Android keeps its own one-time dialog and gets the banner"
    refresh = MAIN[MAIN.index(" Future<void> refreshPowerSave()"):MAIN.index(" Future<void> openPowerSaveSettings()")]
    assert "invokeMethod<bool>('isPowerSaveMode')" in refresh
    assert "tripId==null" in refresh, "no dialog while the driver is on a trip"
    assert "const Duration(minutes:10)" in refresh, "the prompt returns while the mode stays on"
    assert "if(Platform.isIOS&&token.isNotEmpty&&tripId==null" in refresh, "only the iPhone is asked again and again; Android gets the banner"
    assert "Duration(seconds:8)" in MAIN
    assert "if(token.isNotEmpty&&powerSaveOn)powerSaveBanner()" in MAIN, "the banner is on top of every screen once signed in"
    assert "powerSaveTimer?.cancel();timer?.cancel();" in MAIN, "stopped in dispose"
    # The prompt cannot be closed by touching outside it; the banner has no dismiss.
    assert "barrierDismissible: false" in HELP and "Dismissible(" not in HELP


def test_ios_has_no_way_to_turn_low_power_mode_off_so_the_app_asks_and_opens_settings():
    assert "Geolocator.openAppSettings()" in MAIN[MAIN.index(" Future<void> openPowerSaveSettings()"):][:400]
    assert "Settings > Battery > Low Power Mode" in HELP
    assert "Set Low Power Mode: Off" in HELP, "the Shortcuts automation tip"
    for language in ("لو پاور موڈ", "وضع الطاقة المنخفضة"):
        assert language in HELP


def test_the_native_recorder_warns_when_low_power_mode_is_turned_on_with_the_app_closed():
    assert "name: .NSProcessInfoPowerStateDidChange" in SWIFT
    assert "#selector(powerStateChanged)" in SWIFT
    body = SWIFT[SWIFT.index("@objc private func powerStateChanged()"):][:1800]
    assert "ProcessInfo.processInfo.isLowPowerModeEnabled" in body
    assert 'identifier: "nuqati-low-power-mode"' in body, "a fixed identifier: a second notice replaces the first"
    for language in ('"en"', '"ar"', '"ur"'):
        assert language in body
    # Signed in and not in Privacy Mode only: a signed-out phone is not told anything.
    assert "driverId > 0, !privacy" in body


# ---- 2: every iPhone screen ----------------------------------------------------------------------------------------------------------

def test_the_layout_follows_the_iphone_safe_area_and_page_width():
    assert "SafeArea(top:false,child:LayoutBuilder(builder:(context,box)=>NuqatiPullRevealHost(" in MAIN
    # the side padding still comes from nuqatiPageSidePadding (one readable column on a wide screen); the top and bottom gaps and the
    # minimum side padding now also follow the screen class (NuqatiScreen, see test_driver_adaptive_layout_contract.py)
    assert ("EdgeInsets.fromLTRB(nuqatiPageSidePadding(box.maxWidth,minPadding:NuqatiScreen.of(context).tight?14:18),NuqatiScreen.of(context).fit(18),"
            "nuqatiPageSidePadding(box.maxWidth,minPadding:NuqatiScreen.of(context).tight?14:18),NuqatiScreen.of(context).fit(18))") in MAIN
    assert "padding:const EdgeInsets.all(18),children:[const SizedBox(height:10)" not in MAIN, "the old fixed page padding must not return"


def test_the_screen_size_matrix_covers_the_iphones_in_both_directions_and_the_font_sizes():
    widths = {int(w) for w in re.findall(r"Size\((\d+), \d+\)", TEST)}
    assert {320, 375, 390, 393, 402, 428, 430, 440} <= widths, "portrait: SE and Display Zoom up to the Pro Max"
    assert {667, 844, 932, 956} <= widths, "sideways"
    assert "const fontScales = <double>[0.85, 1.0, 1.35, 2.0]" in TEST
    assert "const languages = <String>['en', 'ar', 'ur']" in TEST
    assert "control: without the page width" in TEST, "the control that proves the width check can fail"


def test_the_driver_project_is_iphone_only_and_the_manager_is_not_touched():
    script = (ROOT / "ops" / "ios" / "prepare_ios_project.py").read_text(encoding="utf-8")
    assert "TARGETED_DEVICE_FAMILY = 1;" in script
    assert 'if app == "driver":\n        patched = patch_device_family(patched)' in script


# ---- 5: the workshop request finds the position by itself (Android and iPhone share this code) ------------------------------------------

def test_the_workshop_request_no_longer_asks_to_share_the_location():
    submit = MAIN[MAIN.index(" Future<void> submitAssistance("):MAIN.index(" Future<void> showAssistance()")]
    assert "showDialog" not in submit, "no question before sending"
    assert "Share current location?" not in submit and "TextButton" not in submit
    assert "final place=await assistancePlace();" in submit
    assert "'latitude':lat,'longitude':lon,'location_accuracy_m':acc" in submit
    # The request is never held back by the position: a failure to find one still sends it.
    assert "nuqatiAssistancePlace(" in MAIN and "return null;" in HELP[HELP.index("Future<NuqatiPlace?> nuqatiAssistancePlace"):]
    # Nothing here starts tracking or touches Privacy Mode.
    assert "privacyOff" not in submit and "setPrivacy" not in submit and "startBackgroundTrip" not in submit


def test_the_driver_is_told_that_the_location_is_sent_and_afterwards_whether_it_was():
    show = MAIN[MAIN.index(" Future<void> showAssistance()"):MAIN.index(" Widget coachingCard()=>")]
    # December 2026: the two paragraphs under the form were removed on request; the send button itself says what goes with it
    assert "say('Send with my location','إرسال مع موقعي','میرے مقام کے ساتھ بھیجیں')" in show
    assert "Your location is sent with the request so the workshop can find you." not in show and "For urgent danger" not in show
    submit = MAIN[MAIN.index(" Future<void> submitAssistance("):MAIN.index(" Future<void> showAssistance()")]
    assert "your location was sent" in submit and "no location (turn on Location for Nuqati)" in submit


def test_the_position_is_a_fresh_fix_then_a_recent_known_one_then_none():
    lookup = MAIN[MAIN.index(" Future<NuqatiPlace?> assistancePlace()"):MAIN.index(" Future<void> submitAssistance(")]
    assert "Geolocator.getCurrentPosition(" in lookup and "Geolocator.getLastKnownPosition()" in lookup
    assert "Duration wait = const Duration(seconds: 10)" in HELP and "Duration maxAge = const Duration(minutes: 10)" in HELP
    assert "known" in HELP and "!at.isAfter(now().add(const Duration(minutes: 1)))" in HELP, "a position stamped in the future is not trusted"
    assert "permission" not in lookup.lower(), "no permission dialog is opened from here"
