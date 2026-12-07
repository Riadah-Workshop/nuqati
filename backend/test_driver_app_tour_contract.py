"""The driver app tour (driver_app/nuqati_tour.dart): shown once per driver after signing in, never over the Face ID lock, replayed
from Settings, in English, Arabic and Urdu. Source-level checks (CI compiles the app)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = (ROOT / 'driver_app' / 'main.dart').read_text(encoding='utf-8')
TOUR = (ROOT / 'driver_app' / 'nuqati_tour.dart').read_text(encoding='utf-8')


def test_every_step_has_three_languages():
    start = TOUR.index('const List<NuqatiTourStep> nuqatiTourSteps = [')
    steps = TOUR[start:TOUR.index('\n];', start)]
    assert steps.count('NuqatiTourStep(') == 9
    for chunk in steps.split('NuqatiTourStep(')[1:]:
        # title and body, 3 languages each (a body may hold an escaped apostrophe)
        assert chunk.count("[") == 2 and len(re.findall(r"'(?:[^'\\]|\\.)+'", chunk)) == 6, chunk[:80]


def test_the_tour_takes_the_driver_around_the_app():
    # December 2026: each step names its page and the app opens it behind the card; before, the cards stayed in one place
    assert "enum NuqatiTourPage { home, shortcuts, driving, settings }" in TOUR
    start = TOUR.index('const List<NuqatiTourStep> nuqatiTourSteps = [')
    steps = TOUR[start:TOUR.index('\n];', start)]
    pages = re.findall(r"NuqatiTourStep\(Icons\.\w+, NuqatiTourPage\.(\w+),", steps)
    assert pages[0] == 'home' and pages[-1] == 'home' and set(pages) == {'home', 'shortcuts', 'driving', 'settings'}, pages
    assert "widget.onPage?.call(widget.steps[next].page);" in TOUR and "onPage?.call(NuqatiTourPage.home);" in TOUR, "and back to Home at the end"
    assert "alignment: Alignment.bottomCenter" in TOUR and "barrierColor: Colors.black38" in TOUR, "the page is seen above the card"
    go = MAIN[MAIN.index(' void tourGoTo(NuqatiTourPage page){'):MAIN.index(' Future<void> showTourIfNew() async {')]
    assert "tab=page==NuqatiTourPage.driving?1:page==NuqatiTourPage.settings?2:0;shortcutsOpen=page==NuqatiTourPage.shortcuts;" in go
    assert "if(!mounted||token.isEmpty||isPassenger)return;" in go


def test_a_passenger_account_has_its_own_tour_of_its_one_page():
    start = TOUR.index('const List<NuqatiTourStep> nuqatiPassengerTourSteps = [')
    steps = TOUR[start:TOUR.index('\n];', start)]
    assert steps.count('NuqatiTourStep(') == 4 and set(re.findall(r"NuqatiTourPage\.(\w+),", steps)) == {'home'}
    assert "onPage:tourGoTo,passenger:isPassenger" in MAIN


def test_shown_once_per_driver_after_signing_in_or_opening():
    # "tour2": the new tour is shown once also to drivers who saw the first one
    assert "String nuqatiTourSeenKey(int driverId) => 'nuqati_tour2_seen_$driverId';" in TOUR
    show = MAIN[MAIN.index(' Future<void> showTourIfNew() async {'):]
    show = show[:show.index('\n }\n')]
    assert 'nuqatiShowTourOnce(context,nuqatiSecureStorage,' in show
    assert 'unawaited(offerBiometric(signedInIqama,signedInPassword).then((_)=>showTourIfNew()));' in MAIN, 'after the Face ID offer, not on top of it'
    assert "unawaited(showTourIfNew());   // signed in: the app opens straight away" in MAIN


def test_replayed_from_settings_and_built_everywhere():
    assert "title:say('App tour','جولة في التطبيق','ایپ کا تعارف'),onTap:()=>unawaited(nuqatiShowTour(context,language,onPage:tourGoTo,passenger:isPassenger))" in MAIN
    for workflow in ('.github/workflows/ci-flutter.yml', '.github/workflows/build-android.yml',
                     '.github/workflows/build-driver-release.yml', '.github/actions/ios-project/action.yml'):
        assert 'nuqati_tour.dart' in (ROOT / workflow).read_text(encoding='utf-8'), workflow


def test_arabic_and_urdu_read_right_to_left_and_skip_is_always_there():
    assert "textDirection: language == 'en' ? TextDirection.ltr : TextDirection.rtl" in TOUR
    assert "['Skip', 'تخطي', 'چھوڑیں']" in TOUR and "barrierDismissible: false" in TOUR


def test_the_buttons_of_the_tour_never_scroll_out_of_view():
    # found by the widget test on the first run of CI: with long text the whole card scrolled and Next went below the edge
    card = TOUR[TOUR.index("  Widget build(BuildContext context) {"):]
    text, buttons = card.index("child: SingleChildScrollView("), card.index("_pick(const ['Next', 'التالي', 'اگلا'], lang)")
    assert card.index("Flexible(") < text < buttons
    assert card.count("SingleChildScrollView(") == 1 and "key: const Key('tour-text')" in card
    scrolled = card[text:card.index("const SizedBox(height: 12),", text)]
    assert "FilledButton" not in scrolled and "['Skip'" not in scrolled, "only the text scrolls"
