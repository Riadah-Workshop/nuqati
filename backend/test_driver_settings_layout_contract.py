"""Driver app, December 2026: the Settings tab redesigned (iPhone and Android: one code base).

Asked for after a screenshot of the Settings tab: (3) a more professional layout, the explanation of "Driving safety notifications" and
"Camera activity safety warning" hidden and shown only when the driver wants it, then hidden again, and the two vehicle buttons at the top
(handover, periodic maintenance) hidden until the list is pulled down, then back to hidden; (5) a language choice that looks professional
and whose words fit ("English" was broken into "Englis / h"); (6) a more professional driver profile.

No Flutter needed: these read the source. The pieces themselves are rendered by Flutter in CI: driver_app/test/settings_widgets_test.dart.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "driver_app"
MAIN = (APP / "main.dart").read_text(encoding="utf-8")
ADAPTIVE = (APP / "nuqati_adaptive.dart").read_text(encoding="utf-8")
HELP = (APP / "nuqati_driver_help.dart").read_text(encoding="utf-8")
WIDGET_TEST = (APP / "test" / "settings_widgets_test.dart").read_text(encoding="utf-8")
WORKFLOWS = ROOT / ".github" / "workflows"


def _settings():
    start = MAIN.index(" Widget settingsTab(){")
    return MAIN[start: MAIN.index("\n Widget ", start + 20)]


def _class(name, next_name):
    return ADAPTIVE[ADAPTIVE.index(f"class {name}"): ADAPTIVE.index(f"class {next_name}")]


# ---- (3) explanations hidden, vehicle buttons hidden -------------------------------------------------------------------------------------

def test_the_two_notification_switches_hide_their_explanation_behind_an_i():
    settings = _settings()
    assert settings.count("NuqatiSwitchRow(") == 3   # notifications, Privacy Mode (replaced the camera warning, always on now), Face ID / fingerprint
    assert "SwitchListTile" not in settings and "subtitle:" not in settings, "no long grey paragraph under the title any more"
    # the words are still there (shown on request), in three languages
    assert "Mute driving warnings only. Trips, scores and GPS continue." in settings
    assert "Pauses GPS recording while you are off duty." in settings
    assert "value:notificationsEnabled,onChanged:(value)=>setNotificationPreference(value)" in settings
    assert "value:privacyMode,onChanged:(_)=>unawaited(privacySwitchTapped())" in settings
    assert "cameraActivityMonitoring" not in settings, 'the camera warning has no switch any more'
    assert "localizedAlert(language,'Show details','عرض التفاصيل','تفصیل دکھائیں')" in settings
    assert "localizedAlert(language,'Hide details','إخفاء التفاصيل','تفصیل چھپائیں')" in settings


def test_the_explanation_is_closed_at_first_and_closes_itself_again():
    row = ADAPTIVE[ADAPTIVE.index("class NuqatiSwitchRow"): ADAPTIVE.index("class NuqatiActionTile")]
    assert "bool _open = false;" in row
    assert "this.autoHide = const Duration(seconds: 8)" in row
    assert "_timer = Timer(widget.autoHide," in row and "_timer?.cancel();" in row
    assert row.count("_timer?.cancel();") >= 2, "pressing again, and leaving the screen, stop the timer"
    assert "Switch.adaptive(value: widget.value, onChanged: widget.onChanged" in row
    assert "tooltip: _open ? widget.hideLabel : widget.showLabel" in row, "the i is announced by a screen reader"
    assert "import 'dart:async';" in ADAPTIVE


def test_the_vehicle_buttons_are_in_the_pull_down_panel_and_come_back_hidden():
    settings = _settings()
    assert "NuqatiShortcutsPanel(open:shortcutsOpen" in settings and "children:[vehicleActions()]" in settings
    assert "handleLabel:localizedAlert(language,'My vehicle','مركبتي','میری گاڑی')" in settings
    assert "Vehicle handover & inspection" not in MAIN, "the two full-width buttons at the top are gone"
    # the list reacts to a pull on the home and the Settings tab on both phones
    assert "enabled:token.isNotEmpty&&!isPassenger&&(tab==0||tab==2)," in MAIN
    # a list shorter than the screen can still be pulled
    assert "ListView(physics:const AlwaysScrollableScrollPhysics(),padding:" in MAIN
    # leaving the tab puts the panel back to hidden ("returned as default")
    assert "onTap: () => setState(() { tab = index; shortcutsOpen = false; })," in MAIN
    # the panel keeps its home-screen words unless a label is given
    assert "this.handleLabel," in HELP and "final label = handleLabel ?? nuqatiPick(language, 'Messages · My vehicle · My awards'" in HELP


# ---- (5) the language bar ---------------------------------------------------------------------------------------------------------------------

def test_the_language_is_one_segmented_bar_whose_words_never_wrap():
    settings = _settings()
    assert "NuqatiSegmented(labels:const['English','العربية','اردو']" in settings
    assert "selected:language=='ar'?1:(language=='ur'?2:0)" in settings
    assert "changeLanguage(const['en','ar','ur'][index])" in settings
    assert "action('English'" not in MAIN and "Expanded(child:action('العربية'" not in MAIN, "the three buttons that broke the word are gone"
    # the sign-in screen had the same three buttons and the same broken word: it uses the same bar
    assert MAIN.count("NuqatiSegmented(labels:const['English','العربية','اردو']") == 2
    assert "Text(tr('Select language','اختر اللغة')" in MAIN
    bar = _class("NuqatiSegmented", "NuqatiSwitchRow")
    assert "FittedBox(" in bar and "BoxFit.scaleDown" in bar and "maxLines: 1" in bar, "the word shrinks to its segment, never wraps"
    assert "textDirection: TextDirection.ltr" in bar, "English first from the left in every language"
    assert "Expanded(child: _segment(i))" in bar, "equal segments"


# ---- (6) the profile --------------------------------------------------------------------------------------------------------------------------

def test_the_driver_profile_is_a_card_with_an_avatar_and_one_line_per_fact():
    settings = _settings()
    assert "NuqatiProfileCard(name:name" in settings
    for needle in ("Icons.badge_outlined", "Icons.phone_outlined", "Icons.business", "'••••$lastDigits'", "tr('Iqama / Saudi ID','الإقامة / الهوية')",
                   "tr('Phone','الهاتف')", "tr('Company','الشركة')", "tr('Not provided','غير متوفر')"):
        assert needle in settings, needle
    # the identity number and the phone are always read left to right, also in an Arabic screen
    assert re.search(r"value:'••••\$lastDigits',ltr:true", settings) and "ltr:phone.isNotEmpty" in settings
    card = _class("NuqatiProfileCard", "NuqatiSegmented")
    assert "static String initialOf(String name)" in card and "maxLines: 2, overflow: TextOverflow.ellipsis" in card
    assert "box.maxWidth * 0.46" in card, "a long word beside a value wraps instead of overflowing"
    # the old plain lines ("Name: …", "Company: …") are gone
    assert "'${tr('Name','الاسم')}: $name'" not in MAIN and "'${tr('Company','الشركة')}: $company'" not in MAIN


def test_the_other_settings_stay_and_are_grouped():
    settings = _settings()
    assert "NuqatiActionTile(icon:Icons.verified_user_outlined,title:tr('Check tracking permissions','فحص صلاحيات التتبع'),onTap:checkTrackingRequirements)" in settings
    assert "changePasswordExpanded" in settings and "action(tr('Update password','تحديث كلمة المرور'),changePassword)" in settings
    assert "field(oldPassword," in settings and "field(newPassword," in settings
    assert "OutlinedButton.icon(onPressed:logout," in settings and "tr('LOG OUT','تسجيل الخروج')" in settings
    assert "'Language'" not in settings.replace("tr('Language','اللغة')", "")


def test_new_texts_have_their_urdu_words_in_the_call():
    # localizedAlert takes the Urdu text itself, so none of the new words needs an urduLabels entry
    settings = _settings()
    for en in ("Driver", "My vehicle", "Show details", "Hide details"):
        assert re.search(rf"localizedAlert\(language,'{en}','[^']+','[^']+'\)", settings), en


# ---- the pieces are tested by Flutter in CI -----------------------------------------------------------------------------------------------------

def test_the_widget_test_covers_phones_fonts_languages_and_the_behaviour():
    sizes = {(int(w), int(h)) for w, h in re.findall(r"Size\((\d+), (\d+)\)", WIDGET_TEST.split("const fontScales")[0])}
    assert {(280, 500), (320, 568), (375, 667), (393, 852), (852, 393), (820, 1180)} <= sizes, sizes
    scales = [float(x) for x in re.search(r"const fontScales = <double>\[([^\]]+)\]", WIDGET_TEST).group(1).split(",")]
    assert min(scales) <= 0.85 and max(scales) >= 2.0, scales
    for language in ("'en':", "'ar':", "'ur':"):
        assert language in WIDGET_TEST
    for needle in ("each word on one line inside its segment", "hidden by default", "gone by itself after 8 seconds", "the i became a cross",
                   "the two buttons are not on the screen", "even though the list is shorter than the screen", "the first letter of the name"):
        assert needle in WIDGET_TEST, needle


def test_ci_analyzes_and_runs_the_settings_test():
    ci = (WORKFLOWS / "ci-flutter.yml").read_text(encoding="utf-8")
    assert "test/settings_widgets_test.dart" in ci.split("Analyze")[1].split("Layout tests")[0]
    assert "flutter test --no-pub test/settings_widgets_test.dart" in ci
    assert ci.index("rm -f test/widget_test.dart") < ci.index("flutter test --no-pub test/settings_widgets_test.dart")
