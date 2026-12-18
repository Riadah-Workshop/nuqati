"""Driver app: layouts that follow the phone (driver_app/nuqati_adaptive.dart, driver_app/main.dart).

No Flutter needed: these read the source and the workflows. The layouts themselves are tested by Flutter in CI:
driver_app/test/adaptive_layout_test.dart renders the score ring and the tiles on 7 screen sizes x 6 system font sizes in English, Arabic
and Urdu (job "Driver app analyze" in ci-flutter.yml). What these tests pin is the wiring around it: that main.dart really uses the
adaptive pieces, that no fixed size has come back, and that every workflow that builds the driver app copies every Dart file main.dart
imports (a missing copy only shows up as a compile error after merge).
"""
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "driver_app"
MAIN = (APP / "main.dart").read_text(encoding="utf-8")
ADAPTIVE = (APP / "nuqati_adaptive.dart").read_text(encoding="utf-8")
LAYOUT_TEST = (APP / "test" / "adaptive_layout_test.dart").read_text(encoding="utf-8")
WORKFLOWS = ROOT / ".github" / "workflows"
# Everything that generates the driver project and copies main.dart's libraries into lib/. (The iOS workflows do it in the shared
# composite action, which is therefore the file to check for them.)
DRIVER_BUILDS = [
    WORKFLOWS / "build-android.yml",
    WORKFLOWS / "build-driver-release.yml",
    WORKFLOWS / "ci-flutter.yml",
    ROOT / ".github" / "actions" / "ios-project" / "action.yml",
]


def _local_imports():
    return sorted(set(re.findall(r"^import '([a-z_]+\.dart)';", MAIN, re.M)))


def test_every_workflow_copies_every_local_library_main_imports():
    imports = _local_imports()
    assert {"nuqati_network.dart", "nuqati_adaptive.dart", "vehicle_handover.dart", "vehicle_maintenance.dart", "driver_inbox.dart"} <= set(imports), imports
    for path in DRIVER_BUILDS:
        name = path.relative_to(ROOT)
        text = path.read_text(encoding="utf-8")
        # Only real copy commands count (a file name in a comment must not satisfy this).
        copies = "\n".join(line for line in text.splitlines() if re.match(r"\s*(cp |for f in |sources=)", line))
        for library in imports:
            assert library in copies, f"{name} does not copy driver_app/{library} into lib/"


def test_main_uses_the_adaptive_pieces():
    assert "import 'nuqati_adaptive.dart';" in MAIN
    assert "builder:nuqatiAppShell" in MAIN, "the app must clamp the system font scale and follow the language direction at the root"
    adaptive = (Path(__file__).resolve().parent.parent / "driver_app" / "nuqati_adaptive.dart").read_text(encoding="utf-8")
    assert "Directionality(textDirection: nuqatiDirectionOf(language), child: nuqatiClampTextScale(context, child))" in adaptive
    assert "nuqatiAppLanguage.value=next;" in MAIN, "the direction changes the moment the language does"
    assert "NuqatiScoreRing(" in MAIN
    assert MAIN.count("NuqatiEqualGrid(") >= 2, "live metrics and completed-trip metrics share the equal-height grid"
    assert "NuqatiMetricTile(" in MAIN


def test_no_fixed_pixel_sizes_have_come_back():
    forbidden = {
        "SizedBox(width:154,height:154": "score ring with a fixed size",
        "fontSize:59": "score number with a fixed font size",
        "height:124": "event card with a fixed height",
        "SizedBox(width:94,child:compactMetric": "live metric with a fixed width",
        "SizedBox(width:125,child:compactMetric": "completed-trip metric with a fixed width",
    }
    for needle, why in forbidden.items():
        assert needle not in MAIN, f"main.dart: {why}"
    action = re.search(r"Widget action\(.*", MAIN).group(0)
    assert "minHeight:50" in action and "height:50," not in action.replace("minHeight:50", ""), "buttons grow with their text"


def test_app_bar_title_scales_down_instead_of_overflowing():
    assert "title:FittedBox(fit:BoxFit.scaleDown,alignment:AlignmentDirectional.centerStart,child:Column(" in MAIN


def test_ring_text_is_fitted_to_the_circle_and_independent_of_the_system_font():
    ring = ADAPTIVE[ADAPTIVE.index("class NuqatiScoreRing"): ADAPTIVE.index("class NuqatiMetricTile")]
    assert "FittedBox(" in ring and "BoxFit.scaleDown" in ring
    assert ring.count("TextScaler.noScaling") == 2, "number and word follow the ring, not the system font"
    assert "nuqatiRingDiameter(available, screenHeight: MediaQuery.sizeOf(context).height)" in ring, "the ring follows the height of the screen too"
    # The text box must stay inside the free circle: (w)^2 + (h)^2 < 1 for the fractions of its diameter.
    width, height = (float(x) for x in re.search(r"boxWidth = inner \* ([\d.]+);\s*final boxHeight = inner \* ([\d.]+);", ring).groups())
    assert width ** 2 + height ** 2 < 1.0, (width, height)


def test_tiles_have_no_fixed_height_and_rows_share_a_height():
    tile = ADAPTIVE[ADAPTIVE.index("class NuqatiMetricTile"): ADAPTIVE.index("class NuqatiEqualGrid")]
    assert "minHeight" in tile and not re.search(r"(?<!min)[hH]eight: *\d", tile.replace("SizedBox(height:", "")), "tiles only have a minimum height"
    grid = ADAPTIVE[ADAPTIVE.index("class NuqatiEqualGrid"):]
    assert "IntrinsicHeight(" in grid and "CrossAxisAlignment.stretch" in grid


def test_text_scale_limits():
    assert re.search(r"const double nuqatiMaxTextScale = 1\.35;", ADAPTIVE)
    assert re.search(r"const double nuqatiMinTextScale = 0\.85;", ADAPTIVE)
    assert "media.textScaler.clamp(minScaleFactor: nuqatiMinTextScale, maxScaleFactor: nuqatiMaxTextScale)" in ADAPTIVE


def test_layout_test_covers_small_phones_big_fonts_three_languages_and_has_a_control():
    widths = [int(w) for w in re.findall(r"Size\((\d+), \d+\)", LAYOUT_TEST.split("const fontScales")[0])]
    assert min(widths) <= 280 and max(widths) >= 600, widths
    scales = [float(x) for x in re.search(r"const fontScales = <double>\[([^\]]+)\]", LAYOUT_TEST).group(1).split(",")]
    assert min(scales) <= 0.85 and max(scales) >= 2.0, scales
    for language in ("'en':", "'ar':", "'ur':", "'long':"):
        assert language in LAYOUT_TEST
    assert "the old fixed-height tile overflows at font 2.0" in LAYOUT_TEST, "the control must stay: it proves the checks can fail"
    assert "tiles of one row have different heights" in LAYOUT_TEST
    assert "leaves the free circle" in LAYOUT_TEST


def test_ci_runs_the_layout_test():
    ci = (WORKFLOWS / "ci-flutter.yml").read_text(encoding="utf-8")
    assert "flutter test --no-pub test/adaptive_layout_test.dart" in ci
    assert "lib/nuqati_adaptive.dart test/adaptive_layout_test.dart" in ci
    # Generating the Flutter project creates test/widget_test.dart (it refers to MyApp); it must be removed before the tests run.
    assert ci.index("rm -f test/widget_test.dart") < ci.index("flutter test --no-pub")


# ---------------------------------------------------------------------------------------------------------------------------------
# December 2026: the home screen follows the phone's width AND height, and says less (iPhone and Android: one code base).

def _home_tab():
    start = MAIN.index(" Widget homeTab()=>")
    return MAIN[start: MAIN.index(" Future<void> getAssistanceContacts()", start)]


def test_page_gaps_bars_and_big_numbers_follow_the_screen_class():
    assert "class NuqatiScreen" in ADAPTIVE and "bool get tight => height < 700 || width < 350;" in ADAPTIVE
    assert "double get navHeight => tight ? 56 : 64;" in ADAPTIVE
    # panels, the page padding, the bottom bar and the big speed number all ask the screen
    assert "padding:EdgeInsets.all(NuqatiScreen.of(context).fit(18))" in MAIN
    assert "NuqatiScreen.of(context).fit(18),nuqatiPageSidePadding(box.maxWidth,minPadding:NuqatiScreen.of(context).tight?14:18)" in MAIN
    assert "BoxConstraints(minHeight: NuqatiScreen.of(context).navHeight)" in MAIN
    # (the big speed number used to be fit(76) on the Driving tab; it is now the gauge's number, sized from the gauge: see the board tests below)
    assert "fontSize: diameter * 0.40" in ADAPTIVE
    assert "minHeight: large ? NuqatiScreen.of(context).fit(112) : 0" in ADAPTIVE
    assert "minHeight: 74" not in MAIN and "fontSize:76" not in MAIN


def test_home_driver_card_uses_icons_instead_of_labelled_lines():
    home = _home_tab()
    assert "NuqatiDriverCard(" in home and home.count("NuqatiFact(") == 5
    for old in ("'${tr('Company','الشركة')}: $company'", "tr('Door number','رقم الباب')}: ", "(${tr('live estimate'"):
        assert old not in home, old
    assert "tripId!=null?'≈ ':''" in home, "a running trip is marked with ≈ in front of the odometer, not with words"
    # what a screen reader says for each icon is still the old word
    for word in ("tr('Company','الشركة')", "tr('Vehicle','المركبة')", "tr('Model','الطراز')", "tr('Door number','رقم الباب')", "tr('Odometer','عداد المركبة')"):
        assert word in home, word


def test_home_says_less():
    home = _home_tab()
    assert "MY SAFE TRIP" not in home, "the trip row above the ring already says which trip it is"
    assert "LIVE POINTS" not in MAIN and "2 pts per event · 3 severe" not in home, "December 2026: the rule moved to Settings > Usage policy"
    assert "tr('Trip in progress'" not in MAIN
    # the one-word state of the trip row: "In trip" while a trip is recorded (it was "Live"), "Waiting for trip" before one (it was "No trip")
    # ("Ended" shows only for a few seconds after a trip ends: test_driver_trip_end_session_contract.py)
    assert "tripId!=null?tr('In trip','في رحلة'):tripJustEnded?tr('Ended','انتهت'):tr('Waiting for trip','بانتظار رحلة')" in MAIN
    assert "tr('Live'" not in MAIN and "tr('No trip'" not in MAIN
    assert "tr('Trip ending in'" not in MAIN and "tr('Ends in','تنتهي خلال')" in MAIN
    bar = re.search(r"appBar:AppBar\(.*?actions:", MAIN, re.S).group(0)
    assert "By Al-Riadah Workshop" not in bar, "the attribution stays on the sign-in screen (brand()), not on every page"
    assert "By Al-Riadah Workshop" in re.search(r"Widget brand\(\).*", MAIN).group(0)
    footer = "GPS records during trips and uploads when online. Scores are pilot indicators, not certified ratings."
    assert f"tr('{footer}'" in MAIN
    assert "GPS is recorded by a foreground location service" not in MAIN
    help_source = (APP / "nuqati_driver_help.dart").read_text(encoding="utf-8")
    assert "Text(hint," not in help_source, "the 'pull down' hint is for the screen reader, not written on the screen"
    assert "label: '$label. $hint'" in help_source


def test_every_new_english_text_has_its_urdu_words():
    # tr() finds the Urdu text through the English one (urduLabels); an English text without an entry would show Arabic to an Urdu reader.
    block = MAIN[MAIN.index("static const Map<String,String> urduLabels={"): MAIN.index("String tr(String en,String ar)")]
    for key in ("Ends in", "Trip", "In trip", "Ended", "Waiting for trip", "2 pts per event · 3 severe",
                "GPS records during trips and uploads when online. Scores are pilot indicators, not certified ratings."):
        assert f"'{key}':'" in block, f"no Urdu text for {key!r}"


def test_live_counters_are_narrow_tiles_in_even_rows():
    assert "NuqatiEqualGrid(spacing:7,minTileWidth:72,children:[" in _home_tab()
    columns = ADAPTIVE[ADAPTIVE.index("int nuqatiGridColumns("): ADAPTIVE.index("class NuqatiScoreRing")]
    assert "final rows = (count + columns - 1) ~/ columns;" in columns and "return (count + rows - 1) ~/ rows;" in columns


def test_layout_test_covers_a_small_iphone_a_phone_held_sideways_the_screen_classes_and_the_driver_card():
    sizes = {(int(w), int(h)) for w, h in re.findall(r"Size\((\d+), (\d+)\)", LAYOUT_TEST.split("const fontScales")[0])}
    assert (375, 667) in sizes and (852, 393) in sizes and (393, 852) in sizes, sizes
    for needle in ("group('driver card'", "screen classes:", "the ring also follows the height of the screen", "NuqatiScreen.of reads the real size of the screen"):
        assert needle in LAYOUT_TEST, needle


# ---------------------------------------------------------------------------------------------------------------------------------
# December 2026: the Driving tab is one page without scrolling (NuqatiDrivingBoard), sized from the real height of the phone.

DRIVING_TEST = (APP / "test" / "driving_board_test.dart").read_text(encoding="utf-8")


def _driving_page():
    start = MAIN.index(" Widget drivingPage(BoxConstraints box){")
    return MAIN[start: MAIN.index(" Future<bool> handoverPreflight() async {", start)]


def _board():
    return ADAPTIVE[ADAPTIVE.index("class NuqatiDrivingBoard"): ADAPTIVE.index("class _GaugePainter")]


def test_driving_tab_is_the_one_page_board_and_not_a_scrolling_list():
    page = _driving_page()
    assert "NuqatiDrivingBoard(" in page and "Expanded(child:NuqatiDrivingBoard(" in page, "the board fills the height between the bars"
    assert "metricsTab" not in MAIN and "Widget stat(" not in MAIN, "the old scrolling Driving tab is gone"
    # the tab is shown by the board; the other tabs keep the list
    assert "child:(token.isNotEmpty&&isPassenger)?passengerHome(box):(token.isNotEmpty&&tab==1)?drivingPage(box):ListView(" in MAIN
    assert "if(tab==0)homeTab(),if(tab==2)settingsTab()" in MAIN and "if(tab==1)" not in MAIN.split("child:(token.isNotEmpty&&isPassenger)?passengerHome(box):(token.isNotEmpty&&tab==1)?drivingPage(box):ListView(")[1][:2000]
    # all four counters, the speed and the limit from the company, the acceleration and the severe count are on it
    for needle in ("count:speedingCount", "count:brakingCount", "count:accelerationCount", "count:corneringCount", "speedKmh:speedKmh,limitKmh:roadSpeedOn&&roadLimitKmh!=null?roadLimitKmh!.toDouble():speedLimit,",
                   "severeCount:severeCount", "accelerationText:'${accelerationKmhS.toStringAsFixed(1)} km/h/s'", "status:status"):
        assert needle in page, needle
    assert "GPS records during trips and uploads when online. Scores are pilot indicators, not certified ratings." in page
    assert "if(powerSaveOn)" in page and "powerSaveBanner()" in page, "the battery-saver notice still shows, above the board"
    # the old mixed-direction line ("Company speed threshold . <company name> : 100 km/h") is not on this page any more
    assert "Company speed threshold" not in page


def test_board_takes_its_sizes_from_the_space_it_is_given_and_scrolls_only_as_a_fallback():
    board = _board()
    assert "LayoutBuilder(" in board and "box.maxHeight" in board and "box.maxWidth" in board
    assert "NuqatiScreen.of(context)" in board
    # the notes get exactly the room their text needs (measured with the real font and the system font scale); the rest is shared
    assert "TextPainter(" in board and "MediaQuery.textScalerOf(context)" in board
    assert "NeverScrollableScrollPhysics()" in board and "ClampingScrollPhysics()" in board
    assert "_minSpeedPanel" in board and "_minTiles" in board, "below a readable minimum the page scrolls instead of squeezing further"
    # a phone held sideways has its own arrangement
    assert "_landscape(" in board and "Row(" in board
    # the number in the gauge follows the gauge, not the system font
    assert board.count("TextScaler.noScaling") >= 3
    assert "FittedBox(" in board and "BoxFit.scaleDown" in board


def test_gauge_turns_amber_near_the_limit_and_red_above_it_and_marks_the_limit():
    board = _board()
    assert "ratio > 1.0 ? Colors.redAccent : (ratio >= 0.9 ? Colors.amber : accent)" in board
    gauge = ADAPTIVE[ADAPTIVE.index("class _GaugePainter"):]
    assert "limitFraction" in gauge and "canvas.drawLine(" in gauge, "a tick shows where the company's limit is"
    assert "shouldRepaint" in gauge
    # no limit (0 or not a number) falls back to the usual 100
    assert "limitKmh.isFinite && limitKmh > 0 ? limitKmh : 100.0" in board


def test_speed_limit_text_is_translated():
    block = MAIN[MAIN.index("static const Map<String,String> urduLabels={"): MAIN.index("String tr(String en,String ar)")]
    assert "'Speed limit':'" in block, "no Urdu text for 'Speed limit'"
    assert "tr('Speed limit','حد السرعة')" in MAIN


def test_driving_page_test_covers_phones_fonts_languages_and_the_scroll_fallback():
    sizes = {(int(w), int(h)) for w, h in re.findall(r"Size\((\d+), (\d+)\)", DRIVING_TEST.split("const fontScales")[0])}
    assert {(280, 500), (320, 568), (375, 667), (390, 844), (393, 852), (430, 932), (852, 393), (820, 1180)} <= sizes, sizes
    scales = [float(x) for x in re.search(r"const fontScales = <double>\[([^\]]+)\]", DRIVING_TEST).group(1).split(",")]
    assert min(scales) <= 0.85 and max(scales) >= 2.0, scales
    for language in ("'en':", "'ar':", "'ur':"):
        assert language in DRIVING_TEST
    for needle in ("the page needs no scrolling", "the notes can be reached", "puts the gauge on the left", "still draws"):
        assert needle in DRIVING_TEST, needle


def test_ci_runs_the_driving_page_test_after_analyzing_it():
    ci = (WORKFLOWS / "ci-flutter.yml").read_text(encoding="utf-8")
    assert "flutter test --no-pub test/driving_board_test.dart" in ci
    assert "test/driving_board_test.dart\n" in ci.split("Analyze")[1].split("Layout tests")[0] + "\n" or "test/nuqati_mark_test.dart test/driving_board_test.dart" in ci
    assert ci.index("rm -f test/widget_test.dart") < ci.index("flutter test --no-pub test/driving_board_test.dart")
