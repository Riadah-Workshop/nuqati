"""Driver app card redesign (December 2026): periodic maintenance, vehicle handover, My awards and Messages share one compact card
style with drawn pictures (no image files). Source checks; the Dart is compiled and the widgets are tested by CI."""
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "driver_app"
ADAPTIVE = (APP / "nuqati_adaptive.dart").read_text(encoding="utf-8")
MAINTENANCE = (APP / "vehicle_maintenance.dart").read_text(encoding="utf-8")
HANDOVER = (APP / "vehicle_handover.dart").read_text(encoding="utf-8")
AWARDS = (APP / "driver_awards.dart").read_text(encoding="utf-8")
INBOX = (APP / "driver_inbox.dart").read_text(encoding="utf-8")

NEW_SHARED = ["NuqatiCard", "NuqatiIconBadge", "NuqatiSectionTitle", "NuqatiStepStrip", "NuqatiCarPainter"]


def test_the_new_shared_pieces_sit_above_the_icon_painter():
    marker = ADAPTIVE.index("class NuqatiMarkPainter")
    for name in NEW_SHARED:
        found = re.search(rf"^class {name}\b", ADAPTIVE, re.M)
        assert found and found.start() < marker, name
    assert "BoxDecoration nuqatiCardDecoration(" in ADAPTIVE


def test_maintenance_and_handover_use_the_shared_card():
    assert "NuqatiCard(" in MAINTENANCE and "NuqatiIconBadge(" in MAINTENANCE and "NuqatiSectionTitle(" in MAINTENANCE
    assert "NuqatiCard(" in HANDOVER and "NuqatiStepStrip(" in HANDOVER
    assert "progressHeader(left, selectionLocked)," in HANDOVER and "Key('handover-progress')" in HANDOVER
    # the header's words differ from the button's ("استلام المركبة" / "تسليم المركبة"), so each is found once
    assert "'خطوات استلام المركبة'" in HANDOVER and "'خطوات تسليم المركبة'" in HANDOVER
    # the old cards built their own blue box
    assert "color: _blue, borderRadius: BorderRadius.circular(15)" not in MAINTENANCE
    assert "decoration: BoxDecoration(color: blue, borderRadius: BorderRadius.circular(16)" not in HANDOVER


def test_the_handover_no_longer_says_photos_are_never_kept():
    # Since the handover draft (PR #110) the photos are kept on the phone when the connection drops.
    assert "never stored as offline drafts" not in HANDOVER
    assert "If the connection drops, they stay on this phone." in HANDOVER


def test_the_vehicle_card_shows_the_emblem_of_the_make_and_a_number_plate():
    card = ADAPTIVE[ADAPTIVE.index("class NuqatiVehicleCard"):ADAPTIVE.index("class NuqatiReminderRow")]
    # December 2026: the drawn car became the make's initial in a ring (our own emblem; a maker's badge is its trademark and is not drawn)
    assert "NuqatiMakeEmblem(model: model," in card and "NuqatiCarPainter(" not in card
    assert "IgnorePointer(" in card, "the pictures never take a tap"
    assert "textDirection: TextDirection.ltr" in card and "FittedBox(" in card, "the plate stays left to right and shrinks instead of overflowing"


def test_awards_are_drawn_medals_and_a_trophy_without_image_files():
    for name in ("class AwardsMedal", "class _RibbonPainter", "class AwardsTrophyPainter", "Widget trophyHeader("):
        assert name in AWARDS, name
    assert "AwardsMedal(tone: tone" in AWARDS and "trophyHeader(data)," in AWARDS
    assert "Image.asset" not in AWARDS and "Image.network" not in AWARDS
    # "My awards" stays the title and the one heading
    assert AWARDS.count("t('My awards', 'جوائزي', 'میرے اعزازات')") == 2


def test_every_message_category_has_a_picture_and_a_colour():
    for function in ("IconData inboxCategoryIcon(", "Color inboxCategoryColor("):
        body = INBOX[INBOX.index(function):]
        body = body[:body.index("\n}\n")]
        for category in ("announcement", "advertising", "meeting", "recognition"):
            assert f"case '{category}':" in body, (function, category)
    assert "inboxCategoryIcon(category)" in INBOX and "inboxCategoryColor(category)" in INBOX
    assert "Widget unreadStrip()" in INBOX and "if (unread > 0) unreadStrip()," in INBOX
    # messages are still plain text
    assert "Text('${item['title'] ?? ''}'" in INBOX and "Text('${item['body'] ?? ''}'" in INBOX


def test_the_keys_the_tests_and_tour_use_are_kept():
    for key in ("add-battery", "add-tyres", "toggle-history", "retry", "summary"):
        assert f"Key('{key}')" in MAINTENANCE, key
    for key in ("submit", "todo", "confirm-box", "add-damage", "odometer-field", "draft-start-over", "previous-report"):
        assert f"Key('{key}')" in HANDOVER, key
    assert "Key('awards-refresh')" in AWARDS
    assert "awards-hide-name" not in AWARDS, "the hide-my-name switch was removed in December 2026"
    assert "Key('award-$month-$kind')" in AWARDS and "Key('roll-$index')" in AWARDS and "Key('month-$month')" in AWARDS
    assert "Key('message-$id')" in INBOX and "Key('inbox-read-all')" in INBOX


def test_the_new_pieces_have_widget_tests():
    handover = (APP / "test" / "vehicle_handover_test.dart").read_text(encoding="utf-8")
    assert "NuqatiStepStrip(" in handover and "NuqatiMakeEmblem" in handover and "NuqatiCard(" in handover
    assert "awards-trophy" in (APP / "test" / "driver_awards_test.dart").read_text(encoding="utf-8")
    assert "inboxCategoryIcon(" in (APP / "test" / "driver_inbox_test.dart").read_text(encoding="utf-8")
