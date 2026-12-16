import 'package:flutter_test/flutter_test.dart';
import 'package:nuqati_driver/nuqati_road_store.dart';

void main() {
  test('offline road maps: what to download and when (16 December 2026)', () {
    expect(nuqatiRoadCellsToFetch(['1:1', '1:2', '1:3'], {'1:2'}), ['1:1', '1:3']);
    final now = DateTime(2026, 12, 16, 20);
    expect(nuqatiRoadRegionDue(syncedVersion: null, knownVersion: 3, syncedAt: null, now: now), isTrue, reason: 'never downloaded');
    expect(nuqatiRoadRegionDue(syncedVersion: 3, knownVersion: 3, syncedAt: now.subtract(const Duration(days: 2)), now: now), isFalse);
    expect(nuqatiRoadRegionDue(syncedVersion: 3, knownVersion: 4, syncedAt: now.subtract(const Duration(hours: 1)), now: now), isTrue, reason: 'new road data');
    expect(nuqatiRoadRegionDue(syncedVersion: 3, knownVersion: 3, syncedAt: now.subtract(const Duration(days: 7)), now: now), isTrue, reason: 'a week');
    expect(nuqatiRoadAnswerMeta({'enabled': true, 'version': 3, 'cells': {'1:1': []}, 'rules': {}}), {'enabled': true, 'version': 3, 'rules': {}});
  });
}
