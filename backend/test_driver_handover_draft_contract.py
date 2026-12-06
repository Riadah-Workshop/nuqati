"""An unfinished vehicle receipt or return is kept on the phone (driver_app/vehicle_handover.dart): photos and answers survive a
lost connection, a failed send and a closed app, and come back when the driver opens Vehicle handover again. Source checks; the
widget test (driver_app/test/vehicle_handover_test.dart) checks that a dropped connection keeps the photos."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = (ROOT / 'driver_app' / 'vehicle_handover.dart').read_text(encoding='utf-8')
MAIN = (ROOT / 'driver_app' / 'main.dart').read_text(encoding='utf-8')


def part(start, end):
    i = PAGE.index(start)
    return PAGE[i:PAGE.index(end, i)]


def test_nothing_is_thrown_away_when_the_connection_drops():
    take = part('  Future<void> takePhoto(String category) async {', '  void clearForm() {')
    refresh = part('  Future<void> refresh() async {', '  Future<void> verifyOnline() async {')
    submit = part('  Future<void> submit() async {', '  // ---- layout')
    for where in (take, refresh, submit):
        assert 'photos.clear()' not in where
    assert submit.count('await saveDraft();') == 2, 'no internet and timeout both keep the draft'


def test_every_change_is_saved():
    assert 'field.addListener(scheduleDraftSave);' in PAGE
    for change in ("photos[category] = taken;\n        message = '';\n      });\n      scheduleDraftSave();",
                   'setState(() => damage.add(added));\n    scheduleDraftSave();',
                   'setState(() => engine = _engineValues[i]); scheduleDraftSave();',
                   'setState(() => interior = _interiorValues[i]); scheduleDraftSave();'):
        assert change in PAGE, change[:60]


def test_the_draft_is_written_safely_and_only_photos_that_changed():
    write = part('  Future<void> writeDraft(', '  Future<void> clearDraft() async {')
    assert "await temporary.rename('${dir.path}/draft.json');" in write
    assert 'if (identical(savedPhotos[entry.key], entry.value)) continue;' in write
    assert 'writeDraft(draftSnapshot())' in PAGE, 'closing the page saves a copy taken before the form is emptied'


def test_it_comes_back_only_when_it_still_fits():
    restore = part('  Future<void> restoreDraft() async {', '  Future<void> confirmStartOver() async {')
    for rule in ("saved['mode'] == draftMode", '!pending', "saved['assignment_id'] == assignment?['id']",
                 'const Duration(days: 7)', "vehicles.any((v) => v['id'] == vehicleId)"):
        assert rule in restore, rule
    assert 'Continuing where you stopped' in restore and 'متابعة من حيث توقفت' in restore
    assert 'await restoreDraft();' in part('  Future<void> refresh() async {', '  Future<void> verifyOnline() async {')


def test_it_is_deleted_after_sending_or_on_start_over():
    assert 'unawaited(clearDraft());' in part('  void clearForm() {', '  }')
    assert "key: const Key('draft-start-over')" in PAGE and 'Future<void> confirmStartOver() async {' in PAGE


def test_one_private_folder_per_driver():
    assert "Directory(path.join(await getDatabasesPath(),'handover_drafts','${owner['company_id']}_${owner['driver_id']}'))" in MAIN
