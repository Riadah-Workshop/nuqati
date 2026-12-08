"""Driver app Home: the driving coach comes before the three buttons, and the Low Power Mode notice is a small strip (December 2026).

Source-level checks; the Dart is compiled and tested by Flutter in CI (driver_app/test/driver_help_test.dart)."""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
MAIN = (ROOT / "driver_app" / "main.dart").read_text(encoding="utf-8")
HELP = (ROOT / "driver_app" / "nuqati_driver_help.dart").read_text(encoding="utf-8")


def test_the_coach_is_above_passenger_workshop_and_cleaning():
    home = MAIN[MAIN.index("  // December 2026: \"Your driving coach\" comes first"):MAIN.index(" Future<void> getAssistanceContacts() async {")]
    order = [home.index(part) for part in ("coachingCard(),", "Key('passenger-plain')", "action(tr('Request workshop help'", "Key('cleaning-button')")]
    assert order == sorted(order), "coach, then Passenger Mode, Request workshop help, Vehicle cleaning photos"
    assert home.count("coachingCard(),") == 1, "it is shown once"


def test_the_low_power_notice_is_a_small_strip_with_the_long_text_left_to_the_dialog():
    banner = HELP[HELP.index("class NuqatiPowerSaveBanner"):HELP.index("Future<void> showNuqatiPowerSavePrompt(")]
    assert "Text(words.short, key: const ValueKey('nuqati-power-save-short')" in banner and "words.message" not in banner
    assert "minimumSize: const Size(0, 30)" in banner and "padding: const EdgeInsets.fromLTRB(10, 8, 10, 6)" in banner
    assert "Dismissible" not in banner, "it stays until the mode is off"
    assert HELP.count("    short: nuqatiPick(language, 'Nuqati can miss trips. Please turn it off.'") + HELP.count("      short: nuqatiPick(language, 'Nuqati can miss trips. Please turn it off.'") >= 2, "iPhone and Android"
    assert "Text(words.message)" in HELP, "the whole explanation is still in the dialog"
