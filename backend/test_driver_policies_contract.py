"""December 2026: the points rule left the home page for Settings > Usage policy; Data policy and Privacy policy were added; the
sentence under the score ring stands clear of it. Read from the source; the pages are tested on screens in
driver_app/test/driving_board_test.dart."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = (ROOT / "driver_app" / "main.dart").read_text(encoding="utf-8")
ADAPTIVE = (ROOT / "driver_app" / "nuqati_adaptive.dart").read_text(encoding="utf-8")
POLICY = ADAPTIVE[ADAPTIVE.index("enum NuqatiPolicyKind { usage, data, privacy }"):ADAPTIVE.index("class NuqatiMarkPainter extends CustomPainter {")]


def test_the_table_says_what_the_phone_really_takes():
    assert "int nuqatiLocalPenalty(String kind)=>kind.endsWith('_session')?0:(kind.startsWith('excessive_')?3:2);" in MAIN
    assert "const int nuqatiPointsPerEvent = 2;" in POLICY and "const int nuqatiPointsPerExcessiveEvent = 3;" in POLICY
    assert "Each event takes 2 points. Each excessive event takes 3 points." in POLICY
    # the colours are the ones the ring uses for trip points
    assert "(score>=90?'GREEN':score>=60?'AMBER':'RED')" in MAIN
    assert "Green: 90 to 100. Amber: 60 to 89. Red: below 60." in POLICY
    # an excessive form exists exactly for the kinds the recorder has one for
    rows = dict(re.findall(r"NuqatiPointsRow\('([^']+)', .*?hasExcessive: (true|false)\)", POLICY))
    assert rows == {"Speeding": "true", "Harsh braking": "true", "Harsh acceleration": "true", "Harsh cornering": "false",
                    "Phone use while driving": "false"}
    for kind in ("excessive_speeding", "excessive_harsh_braking", "excessive_harsh_acceleration"):
        assert f"'{kind}'" in MAIN, kind
    assert "'excessive_harsh_cornering'" not in MAIN and "'excessive_phone_use'" not in MAIN


def test_the_rule_left_the_home_page_and_the_three_policies_are_in_settings():
    home = MAIN[MAIN.index("NuqatiScoreRing("):MAIN.index(" Widget settingsTab(){")]
    assert "2 pts per event" not in home
    settings = MAIN[MAIN.index(" Widget settingsTab(){"):]
    assert "for(final kind in NuqatiPolicyKind.values)...[" in settings and "NuqatiPolicyPage(kind:kind,language:language)" in settings
    for title in ("'Usage policy', 'سياسة الاستخدام'", "'Data policy', 'سياسة البيانات'", "'Privacy policy', 'سياسة الخصوصية'"):
        assert title in POLICY, title


def test_the_policies_promise_only_what_is_true_today():
    # no retention period is in force (docs/compliance/RETENTION_SCHEDULE.md is a proposal): none is promised
    assert not re.search(r"\b(12|24|90) (months|days)\b", POLICY)
    assert "Your company decides how long records are kept." in POLICY
    inventory = (ROOT / "docs" / "compliance" / "DATA_INVENTORY.md").read_text(encoding="utf-8")
    assert "Not stored: plain-text passwords" in inventory and "audio, video, contacts, SMS" in inventory
    assert "No audio, no video, no contacts, no messages, no payment cards." in POLICY
    assert "normally within 30 days" in POLICY
    assert not re.search(r"[\w.]+@[\w-]+\.\w+", POLICY) and "http" not in POLICY, "no address is invented: the driver is sent to his manager"


def test_the_sentence_under_the_ring_stands_clear_and_the_workshop_button_has_room_below():
    assert "Padding(key:const Key('score-sentence'),padding:const EdgeInsets.only(top:14),child:Text(alert," in MAIN
    assert "action(tr('Request workshop help','طلب مساعدة الورشة'),showAssistance),\n  SizedBox(height:NuqatiScreen.of(context).fit(14)),\n  coachingCard()," in MAIN
