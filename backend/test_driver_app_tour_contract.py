"""The driver app tour (driver_app/nuqati_tour.dart): shown once per driver after signing in, never over the Face ID lock, replayed
from Settings, in English, Arabic and Urdu. Source-level checks (CI compiles the app)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = (ROOT / 'driver_app' / 'main.dart').read_text(encoding='utf-8')
TOUR = (ROOT / 'driver_app' / 'nuqati_tour.dart').read_text(encoding='utf-8')


def test_every_step_has_three_languages():
    steps = TOUR[TOUR.index('const List<NuqatiTourStep> nuqatiTourSteps = ['):TOUR.index('];')]
    assert steps.count('NuqatiTourStep(') == 6
    for chunk in steps.split('NuqatiTourStep(')[1:]:
        assert chunk.count("[") == 2 and len(re.findall(r"'[^']+'", chunk)) == 6, chunk[:80]   # title and body, 3 languages each


def test_shown_once_per_driver_and_never_over_the_lock_screen():
    assert "String nuqatiTourSeenKey(int driverId) => 'nuqati_tour_seen_$driverId';" in TOUR
    show = MAIN[MAIN.index(' Future<void> showTourIfNew() async {'):]
    show = show[:show.index('\n }\n')]
    assert 'biometricLocked' in show and 'nuqatiShowTourOnce(context,nuqatiSecureStorage,' in show
    assert 'unawaited(offerBiometric(signedInIqama,signedInPassword).then((_)=>showTourIfNew()));' in MAIN, 'after the Face ID offer, not on top of it'
    assert "setState(()=>biometricLocked=false);unawaited(showTourIfNew());" in MAIN


def test_replayed_from_settings_and_built_everywhere():
    assert "title:say('App tour','جولة في التطبيق','ایپ کا تعارف'),onTap:()=>unawaited(nuqatiShowTour(context,language))" in MAIN
    for workflow in ('.github/workflows/ci-flutter.yml', '.github/workflows/build-android.yml',
                     '.github/workflows/build-driver-release.yml', '.github/actions/ios-project/action.yml'):
        assert 'nuqati_tour.dart' in (ROOT / workflow).read_text(encoding='utf-8'), workflow


def test_arabic_and_urdu_read_right_to_left_and_skip_is_always_there():
    assert "textDirection: language == 'en' ? TextDirection.ltr : TextDirection.rtl" in TOUR
    assert "['Skip', 'تخطي', 'چھوڑیں']" in TOUR and "barrierDismissible: false" in TOUR
