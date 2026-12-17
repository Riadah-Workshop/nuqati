// Offline road maps (the owner, 16 December 2026): the phone keeps the road pieces it has loaded, and downloads the driver's own region
// on Wi-Fi (backend/app/road_speed_logic.py region_cells), so the road's limit and its warning work without internet. Only the cells
// round the driver are ever in memory (NuqatiRoadLimits keeps at most 60); the rest stays in this small database.
import 'dart:convert';

import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:path/path.dart' as p;
import 'package:sqflite/sqflite.dart';

/// The cells still to download: the region's cells that are not kept for this version.
List<String> nuqatiRoadCellsToFetch(List<String> region, Set<String> kept) => [for (final c in region) if (!kept.contains(c)) c];

/// Whether to ask the server for the region again: never done, a new road data version, or a week since.
bool nuqatiRoadRegionDue({required int? syncedVersion, required int? knownVersion, required DateTime? syncedAt, required DateTime now}) {
  if (syncedVersion == null || syncedAt == null) return true;
  if (knownVersion != null && knownVersion != syncedVersion) return true;
  return now.difference(syncedAt) >= const Duration(days: 7);
}

/// The server's answer, without its cells: kept so the cells read back offline carry the company's numbers.
Map<String, dynamic> nuqatiRoadAnswerMeta(Map<String, dynamic> answer) => {for (final e in answer.entries) if (e.key != 'cells') e.key: e.value};

class NuqatiRoadStore {
  Database? _db;

  Future<Database> _open() async {
    final existing = _db;
    if (existing != null) return existing;
    final db = await openDatabase(p.join(await getDatabasesPath(), 'nuqati_roads.db'), version: 1, onCreate: (db, _) async {
      await db.execute('CREATE TABLE cells (cell TEXT PRIMARY KEY, version INTEGER NOT NULL, pieces TEXT NOT NULL)');
      await db.execute('CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT NOT NULL)');
    });
    _db = db;
    return db;
  }

  Future<String?> _meta(String key) async {
    final rows = await (await _open()).query('meta', where: 'k = ?', whereArgs: [key], limit: 1);
    return rows.isEmpty ? null : rows.first['v'] as String?;
  }

  Future<void> _setMeta(String key, String value) async =>
      (await _open()).insert('meta', {'k': key, 'v': value}, conflictAlgorithm: ConflictAlgorithm.replace);

  /// Keeps an answer of /api/v1/mobile/road-speed/cells: its numbers and its cells.
  Future<void> save(Map<String, dynamic> answer) async {
    if (answer['enabled'] != true) return;
    final version = (answer['version'] as num?)?.toInt() ?? 0;
    final db = await _open();
    await _setMeta('answer', jsonEncode(nuqatiRoadAnswerMeta(answer)));
    final cells = answer['cells'];
    if (cells is! Map) return;
    final batch = db.batch();
    cells.forEach((key, pieces) => batch.insert('cells', {'cell': key.toString(), 'version': version, 'pieces': jsonEncode(pieces)},
        conflictAlgorithm: ConflictAlgorithm.replace));
    await batch.commit(noResult: true);
  }

  /// The kept cells among `keys`, as an answer NuqatiRoadLimits.apply takes; null when none is kept.
  Future<Map<String, dynamic>?> load(List<String> keys) async {
    final metaText = await _meta('answer');
    if (metaText == null || keys.isEmpty) return null;
    final meta = Map<String, dynamic>.from(jsonDecode(metaText) as Map);
    final version = (meta['version'] as num?)?.toInt() ?? 0;
    final rows = await (await _open()).query('cells',
        where: 'version = ? AND cell IN (${List.filled(keys.length, '?').join(',')})', whereArgs: [version, ...keys]);
    if (rows.isEmpty) return null;
    return {...meta, 'cells': {for (final r in rows) r['cell'] as String: jsonDecode(r['pieces'] as String)}};
  }

  /// Downloads the driver's region on Wi-Fi when it is due. `call` is the app's own API call (GET, or POST with a body).
  Future<int> syncRegion(Future<Map<String, dynamic>> Function(String path, {String method, Object? body}) call, {DateTime? now}) async {
    final when = now ?? DateTime.now();
    final results = await Connectivity().checkConnectivity();
    if (!results.contains(ConnectivityResult.wifi) && !results.contains(ConnectivityResult.ethernet)) return 0;
    final syncedVersion = int.tryParse(await _meta('region_version') ?? '');
    final syncedAt = DateTime.tryParse(await _meta('region_at') ?? '');
    final known = await _meta('answer');
    final knownVersion = known == null ? null : ((jsonDecode(known) as Map)['version'] as num?)?.toInt();
    if (!nuqatiRoadRegionDue(syncedVersion: syncedVersion, knownVersion: knownVersion, syncedAt: syncedAt, now: when)) return 0;
    final checked = DateTime.tryParse(await _meta('region_checked_at') ?? '');
    if (checked != null && when.difference(checked) < const Duration(hours: 6) && syncedVersion != null) return 0;   // a new version: at most every 6 h
    await _setMeta('region_checked_at', when.toIso8601String());
    final region = await call('/api/v1/mobile/road-speed/region');
    if (region['enabled'] != true) return 0;
    final version = (region['version'] as num).toInt();
    final size = ((region['batch'] as num?)?.toInt() ?? 100).clamp(1, 200);
    final db = await _open();
    final kept = {for (final r in await db.query('cells', columns: ['cell'], where: 'version = ?', whereArgs: [version])) r['cell'] as String};
    final todo = nuqatiRoadCellsToFetch([for (final c in (region['cells'] as List? ?? const [])) c.toString()], kept);
    var fetched = 0;
    for (var i = 0; i < todo.length; i += size) {
      final answer = await call('/api/v1/mobile/road-speed/cells', method: 'POST', body: {'categories': 2, 'cells': todo.sublist(i, (i + size).clamp(0, todo.length))});
      if (answer['enabled'] != true) return fetched;
      await save(answer);
      fetched += (answer['cells'] as Map?)?.length ?? 0;
    }
    await db.delete('cells', where: 'version != ?', whereArgs: [version]);     // an older road data version: no longer used
    await _setMeta('region_version', '$version');
    await _setMeta('region_at', when.toIso8601String());
    return fetched;
  }
}
