import 'vehicle_handover.dart';
import 'vehicle_maintenance.dart';
import 'driver_inbox.dart';
import 'driver_awards.dart';
import 'nuqati_network.dart';
import 'nuqati_adaptive.dart';
import 'nuqati_road_store.dart';
import 'nuqati_driver_help.dart';
import 'nuqati_biometric.dart';
import 'nuqati_tour.dart';
import 'driver_push.dart';
import 'package:geolocator_android/geolocator_android.dart';
import 'dart:async';
import 'dart:math' as math;
import 'dart:convert';
import 'package:crypto/crypto.dart';
import 'dart:typed_data';
import 'dart:ui';
import 'dart:io';
import 'package:flutter/services.dart';
import 'package:permission_handler/permission_handler.dart' as ph;
import 'package:flutter_background_service/flutter_background_service.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:sqflite/sqflite.dart';
import 'package:path/path.dart' as path;
import 'package:flutter/material.dart';
import 'package:geolocator/geolocator.dart';
import 'package:http/http.dart' as http;
import 'package:url_launcher/url_launcher.dart';
import 'package:in_app_update/in_app_update.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:mobile_scanner/mobile_scanner.dart';
import 'package:webview_flutter/webview_flutter.dart';
import 'package:image_picker/image_picker.dart';

// Native Android is the single GPS/event producer. Flutter imports its durable
// records into the existing, acknowledged backend queue only while the UI runs.
const nuqatiNative = MethodChannel('nuqati/native_tracking');
// The owner, 16 December 2026: driving alerts leave the notifications two hours after they came (Android: timeoutAfter; iPhone: the
// recorder removes them, NuqatiIOSNativeTracking.clearOldAlerts). Company messages and maintenance reminders stay.
const nuqatiAlertLifetimeMs = 2 * 60 * 60 * 1000;
const nuqatiNativeIdOffset = 1000000000000;
// Where the app keeps its sign-in token, the driver and vehicle it records for, and its switches.
// On iPhone the keychain default is "readable only while the phone is unlocked". The upload service and the heartbeat run while the screen is
// locked (the recorder keeps the app alive in the background), and every read failed there: no token, no recording owner, so nothing was sent
// until the driver unlocked the phone. "After first unlock" keeps the entries readable from then on, which is what background work needs. The
// option does nothing on Android.
const nuqatiSecureStorage=FlutterSecureStorage(iOptions:IOSOptions(accessibility:KeychainAccessibility.first_unlock));
const nuqatiKeychainMovedFlag='nuqati_keychain_first_unlock';
// Entries saved by earlier builds still carry the old setting and are invisible to the new storage. Moved once, while the phone is unlocked and
// the app is in front: take each one out, save it again under the new setting, check it reads back, and put it back the old way if anything
// fails (the driver would only have to sign in again). Only key names are logged, never values.
Future<void> nuqatiMoveKeychainToFirstUnlock() async {
 if(!Platform.isIOS)return;
 const legacy=FlutterSecureStorage();
 try{
  if(await nuqatiSecureStorage.read(key:nuqatiKeychainMovedFlag)=='1')return;
  final old=await legacy.readAll();
  var moved=0,failed=0;
  for(final entry in old.entries){
   final key=entry.key,value=entry.value;
   if(key==nuqatiKeychainMovedFlag)continue;
   try{
    await legacy.delete(key:key);
    await nuqatiSecureStorage.write(key:key,value:value);
    if(await nuqatiSecureStorage.read(key:key)!=value)throw StateError('read back differs');
    moved++;
   }catch(e){
    failed++;
    await nuqatiLog('KEYCHAIN_MOVE_FAILED key=$key',e);
    try{await legacy.write(key:key,value:value);}catch(_){}
   }
  }
  if(failed==0)await nuqatiSecureStorage.write(key:nuqatiKeychainMovedFlag,value:'1');
  await nuqatiLog('KEYCHAIN_MOVE entries=$moved failed=$failed');
 }catch(e){await nuqatiLog('KEYCHAIN_MOVE_ABORTED',e);}
}
// A random installation identifier, never a hardware ID. Generated once and
// stored in encrypted device storage; both Android and iOS use the same API.
Future<String> nuqatiDeviceId() async {
 const secure=nuqatiSecureStorage;
 final existing=await secure.read(key:'nuqati_device_id_v1');
 if(existing!=null && existing.length>=20)return existing;
 final random=math.Random.secure();
 final bytes=List<int>.generate(32,(_)=>random.nextInt(256));
 final generated=base64Url.encode(bytes).replaceAll('=','');
 await secure.write(key:'nuqati_device_id_v1',value:generated);
 return generated;
}

// Only a transport failure indicates a broken VPN/DNS/server route. A local
// SQLite or native tracking error must not be mislabelled as a network outage.
bool nuqatiIsTransportFailure(Object error) =>
  error is SocketException || error is TimeoutException ||
  error is HandshakeException || error is HttpException ||
  error is http.ClientException;

class NuqatiApiException implements Exception {
 final int statusCode;
 final String detail;
 NuqatiApiException(this.statusCode,this.detail);
 @override String toString()=>detail;
}
Future<Map<String,dynamic>> nuqatiNativeStatus() async {
 final raw=await nuqatiNative.invokeMapMethod<String,dynamic>('status');
 return Map<String,dynamic>.from(raw??{});
}
bool _nuqatiNativeStartInProgress=false;
bool _nuqatiNativeStartedThisProcess=false;
Future<void> nuqatiStartNative() async {
 if(_nuqatiNativeStartInProgress || _nuqatiNativeStartedThisProcess)return;
 _nuqatiNativeStartInProgress=true;
 try {
  if(!await trackingPermissionsReady())throw StateError('Location permission required');
  final policy=await nuqatiSecureStorage.read(key:'nuqati_driving_policy');
  if(policy!=null&&policy.isNotEmpty){await nuqatiNative.invokeMethod('setPolicy',{'policy':policy});}
  // Apply the driver's alert preference before native background tracking starts.
  final savedAlerts=await nuqatiSecureStorage.read(key:'nuqati_alerts_enabled');
  await nuqatiNative.invokeMethod('setAlertsEnabled',{'enabled':savedAlerts!='0'});
  await nuqatiNative.invokeMethod('start');
  await nuqatiSecureStorage.write(key:'nuqati_native_primary',value:'1');
  _nuqatiNativeStartedThisProcess=true;
  await nuqatiLog('NATIVE_TRACKING_STARTED');
 }finally{_nuqatiNativeStartInProgress=false;}
}
bool _nuqatiImportBusy = false;
// The server refuses a GPS point or an event whose id is shorter than 4 characters (and the first iPhone builds, against a server that wanted 8,
// never got a single point through: "ios_1" ... "ios_999" were answered with 422 and the first point was retried for ever). The id of an iPhone
// record is now the number padded to 4 digits: ios_0001 ... ios_0999, and from 1000 on exactly what it always was (ios_1000), so an id the server
// already holds never changes (a changed id would store the point twice).
String nuqatiIOSRecordId(int nativeId)=>'ios_${nativeId.toString().padLeft(4,'0')}';
// iPhone points sent to the server (nuqatiImportIOSRecords): one every 2 s, plus every point with at least this acceleration or
// braking (the lowest threshold a company can set is 1 m/s2) and the point just before it.
const int nuqatiIOSKeepEveryMs=1900;
const double nuqatiIOSNotableAccelMs2=1.0;
final Map<int,Map<String,Object?>> nuqatiIOSHeldFix={};
// A 422 that comes from the request check itself (FastAPI lists what is wrong under "detail" with "loc" and "msg") says that this exact point can
// never be accepted. Sending it again changes nothing, so it is set aside like the other refusals instead of stopping every point behind it.
// No connection at all (no network, DNS, refused, cut, TLS failure): what shows the "No internet" banner.
bool nuqatiIsNetworkFailure(Object e)=>e is SocketException||e is http.ClientException||e is HandshakeException;
bool nuqatiIsValidationRefusal(int status,String body)=>status==422&&body.contains('"loc"')&&body.contains('"msg"');
// GPS backlog in batches (POST /mobile/trips/{id}/samples, up to 200 per request). The server answers one result per sample with
// the status and body the one-sample endpoint would have given, so each is handled exactly like before. A server without the
// batch endpoint (404 "Not Found" / 405) switches this phone back to one sample per request until the app restarts.
const int nuqatiBulkSamplesMax=200;
bool nuqatiBulkSamplesSupported=true;
Future<List<http.Response>?> nuqatiUploadSampleBatch(String api,Map<String,String> headers,int remoteId,List<Map<String,Object?>> rows,int localId) async {
 final body='{"samples":[${rows.map((row)=>row['payload'] as String).join(',')}]}';
 final r=await nuqatiHttpPost(Uri.parse('$api/api/v1/mobile/trips/$remoteId/samples'),headers:headers,body:body,timeout:const Duration(seconds:60));
 if(r.statusCode==405||(r.statusCode==404&&r.body.contains('"Not Found"'))){
  nuqatiBulkSamplesSupported=false;
  await nuqatiLog('SYNC_GPS_BATCH_UNSUPPORTED status=${r.statusCode}; one sample per request until restart');
  return null;
 }
 if(r.statusCode==422){
  await nuqatiLog('SYNC_GPS_BATCH_REFUSED local_trip=$localId; this batch goes one sample at a time');
  return null;
 }
 if(r.statusCode<200||r.statusCode>=300)return [r];  // a trip-level answer (404 trip, 401, 429, 5xx): handled as the first sample's
 try{
  final results=(jsonDecode(r.body) as Map)['results'] as List;
  if(results.length!=rows.length)throw const FormatException('result count');
  await nuqatiLog('SYNC_GPS_BATCH local_trip=$localId remote_trip=$remoteId samples=${rows.length} accepted=${results.where((x)=>(x as Map)['status']==200).length}');
  return [for(final x in results) http.Response(jsonEncode((x as Map)['body']),(x['status'] as num).toInt(),headers:const {'content-type':'application/json; charset=utf-8'})];
 }catch(e){
  await nuqatiLog('SYNC_GPS_BATCH_UNREADABLE local_trip=$localId; this batch goes one sample at a time',e);
  return null;
 }
}
bool _nuqatiShortIOSIdsRepaired=false;
// Points and events that an earlier build already put in the queue still carry the short ids. None of them reached the server (that was the
// fault), so renaming them is safe. Runs once per start of the app, before anything is imported or sent.
Future<void> nuqatiRepairShortIOSIds(Database db) async {
 if(_nuqatiShortIOSIdsRepaired||!Platform.isIOS)return;
 try{
  final points=await db.rawQuery("SELECT sample_id,payload FROM gps_queue WHERE substr(sample_id,1,4)='ios_' AND length(sample_id)<8");
  for(final row in points){
   final old=row['sample_id'] as String;
   final number=int.tryParse(old.substring(4));
   if(number==null)continue;
   final fresh=nuqatiIOSRecordId(number);
   final payload=Map<String,dynamic>.from(jsonDecode(row['payload'] as String) as Map);
   payload['sample_id']=fresh;
   await db.update('gps_queue',{'sample_id':fresh,'payload':jsonEncode(payload)},where:'sample_id = ?',whereArgs:[old]);
  }
  await db.execute('CREATE TABLE IF NOT EXISTS safety_event_gps_replay_attempts (event_id TEXT PRIMARY KEY)');
  final events=await db.rawQuery("SELECT event_id FROM safety_live_events WHERE substr(event_id,1,4)='ios_' AND length(event_id)<8");
  for(final row in events){
   final old=row['event_id'] as String;
   final number=int.tryParse(old.substring(4));
   if(number==null)continue;
   final fresh=nuqatiIOSRecordId(number);
   await db.transaction((txn)async{
    for(final table in const ['safety_live_events','safety_event_receipts','safety_event_sync_errors','safety_event_gps_replay_attempts']){
     await txn.update(table,{'event_id':fresh},where:'event_id = ?',whereArgs:[old]);
    }
   });
  }
  _nuqatiShortIOSIdsRepaired=true;
  if(points.isNotEmpty||events.isNotEmpty)await nuqatiLog('IOS_SHORT_IDS_RENAMED points=${points.length} events=${events.length}');
 }catch(e){await nuqatiLog('IOS_SHORT_IDS_REPAIR_FAILED',e);}
}
// iOS has its own CoreLocation + SQLite recorder. Flutter only imports copies
// from its append-only native store. Cursors advance in the SAME transaction
// as each persisted item, so a process kill cannot lose unsent GPS evidence.
Future<void> nuqatiImportIOSRecords() async {
 if(!Platform.isIOS)return;
 final db=await openTrackingDatabase();
 await db.execute('CREATE TABLE IF NOT EXISTS native_import_cursor (name TEXT PRIMARY KEY, last_id INTEGER NOT NULL)');
 Future<int> cursor(String name) async {
  final rows=await db.query('native_import_cursor',where:'name=?',whereArgs:[name],limit:1);
  return rows.isEmpty?0:(rows.first['last_id'] as num).toInt();
 }
 await nuqatiRepairShortIOSIds(db);
 final response=await nuqatiNative.invokeMapMethod<String,dynamic>('getRecords',{
  'after_fix_id':await cursor('ios_fixes'),
  'after_event_id':await cursor('ios_events'),
 });
 if(response==null)return;
 await db.execute('CREATE TABLE IF NOT EXISTS ios_fix_thinning (trip_id INTEGER PRIMARY KEY, last_kept_ms INTEGER NOT NULL)');
 await db.execute('DELETE FROM ios_fix_thinning WHERE trip_id NOT IN (SELECT local_id FROM local_trips)');  // uploaded trips
 final keptAt=<int,int?>{};
 for(final item in (response['trips'] as List? ?? const [])){
  final trip=Map<String,dynamic>.from(item as Map);
  final nativeId=(trip['id'] as num).toInt();
  final id=nuqatiNativeIdOffset+nativeId;
  final start=DateTime.fromMillisecondsSinceEpoch((trip['started_ms'] as num).toInt(),isUtc:true).toIso8601String();
  final endedMs=(trip['ended_ms'] as num?)?.toInt();
  final end=endedMs==null?null:DateTime.fromMillisecondsSinceEpoch(endedMs,isUtc:true).toIso8601String();
  await db.transaction((txn)async{
   if((await txn.query('completed_trip_uploads',where:'local_id=?',whereArgs:[id],limit:1)).isNotEmpty)return;
   await txn.insert('local_trips',{'local_id':id,'started_at':start,'ended_at':end,
     'driver_id':trip['driver_id'],'company_id':trip['company_id'],
     'vehicle_id':trip['vehicle_id']},conflictAlgorithm:ConflictAlgorithm.ignore);
   if(end!=null)await txn.rawUpdate('UPDATE local_trips SET ended_at=? WHERE local_id=? AND ended_at IS NULL',[end,id]);
  });
 }
 for(final item in (response['fixes'] as List? ?? const [])){
  final fix=Map<String,dynamic>.from(item as Map);
  final nativeId=(fix['id'] as num).toInt();
  final tripId=nuqatiNativeIdOffset+(fix['trip_id'] as num).toInt();
  final captured=DateTime.fromMillisecondsSinceEpoch((fix['at_ms'] as num).toInt(),isUtc:true).toIso8601String();
  final sampleId=nuqatiIOSRecordId(nativeId);
  final payload=jsonEncode({'sample_id':sampleId,'captured_at':captured,
   'latitude':fix['lat'],'longitude':fix['lon'],'accuracy_m':fix['accuracy'],
   'speed_kmh':(fix['speed_ms'] as num).toDouble()*3.6,
   'acceleration_ms2':fix['acceleration_ms2'],'gps_age_seconds':fix['gps_age_seconds']});
  // Lighter upload: the iPhone records about one point a second, Android one every two. The server's distance no longer depends
  // on the rate, so one point every two seconds goes up, like Android: half the server work per driving iPhone. A point with
  // notable acceleration or braking always goes up, with the point just before it, because the server confirms a harsh event
  // by comparing the two. Every point stays in the phone's own record.
  final atMs=(fix['at_ms'] as num).toInt();
  final notable=((fix['acceleration_ms2'] as num?)?.toDouble()??0.0).abs()>=nuqatiIOSNotableAccelMs2;
  if(!keptAt.containsKey(tripId)){
   final row=await db.query('ios_fix_thinning',where:'trip_id=?',whereArgs:[tripId],limit:1);
   keptAt[tripId]=row.isEmpty?null:(row.first['last_kept_ms'] as num).toInt();
  }
  final lastKept=keptAt[tripId];
  final keep=lastKept==null||atMs-lastKept>=nuqatiIOSKeepEveryMs||notable||atMs<lastKept;
  final held=keep&&notable?nuqatiIOSHeldFix.remove(tripId):null;
  await db.transaction((txn)async{
   if(keep){
    if(held!=null)await txn.insert('gps_queue',{...held,'trip_id':tripId},conflictAlgorithm:ConflictAlgorithm.ignore);
    await txn.insert('gps_queue',{'sample_id':sampleId,'trip_id':tripId,
      'captured_at':captured,'payload':payload},conflictAlgorithm:ConflictAlgorithm.ignore);
    await txn.insert('ios_fix_thinning',{'trip_id':tripId,'last_kept_ms':atMs},conflictAlgorithm:ConflictAlgorithm.replace);
   }
   await txn.insert('native_import_cursor',{'name':'ios_fixes','last_id':nativeId},conflictAlgorithm:ConflictAlgorithm.replace);
  });
  if(keep){keptAt[tripId]=atMs;if(!notable)nuqatiIOSHeldFix.remove(tripId);}
  else{nuqatiIOSHeldFix[tripId]={'sample_id':sampleId,'captured_at':captured,'payload':payload};}
 }
 for(final item in (response['events'] as List? ?? const [])){
  final event=Map<String,dynamic>.from(item as Map);
  final nativeId=(event['id'] as num).toInt();
  final tripId=nuqatiNativeIdOffset+(event['trip_id'] as num).toInt();
  final captured=DateTime.fromMillisecondsSinceEpoch((event['at_ms'] as num).toInt(),isUtc:true).toIso8601String();
  await db.transaction((txn)async{
   await txn.insert('safety_live_events',{'event_id':nuqatiIOSRecordId(nativeId),'trip_id':tripId,
     'event_type':event['kind'],'recorded_at':captured,'value':event['value']},conflictAlgorithm:ConflictAlgorithm.ignore);
   await txn.insert('native_import_cursor',{'name':'ios_events','last_id':nativeId},conflictAlgorithm:ConflictAlgorithm.replace);
  });
 }
}

Future<void> nuqatiImportNativeRecords() async {
 if (_nuqatiImportBusy) return;
 _nuqatiImportBusy = true;
 try {
 if(Platform.isIOS){await nuqatiImportIOSRecords();await nuqatiCloseLeftoverIOSTrips();return;}
 if(!Platform.isAndroid)return;
 final nativePath=path.join(await getDatabasesPath(),'nuqati_native_tracking.db');
 if(!await File(nativePath).exists())return;
 final source=await openDatabase(nativePath,readOnly:true,singleInstance:false);
 final target=await openTrackingDatabase();
 await target.execute('CREATE TABLE IF NOT EXISTS native_import_cursor (name TEXT PRIMARY KEY, last_id INTEGER NOT NULL)');
 Future<int> cursor(String name) async {final r=await target.query('native_import_cursor',where:'name=?',whereArgs:[name]);return r.isEmpty?0:(r.first['last_id'] as num).toInt();}
 try {
  final nativeCols=await source.rawQuery('PRAGMA table_info(trips)');
  final fixCols=await source.rawQuery('PRAGMA table_info(fixes)');
  final hasNativeAcceleration=fixCols.any((c)=>c['name']=='acceleration_ms2');
  final hasNativeAccelerationQuality=fixCols.any((c)=>c['name']=='acceleration_valid');
  final hasNativeGpsAge=fixCols.any((c)=>c['name']=='gps_age_seconds');
  final hasNativeOwner=nativeCols.any((c)=>c['name']=='driver_id');
  final trips=await source.query('trips',orderBy:'id ASC');
  for(final trip in trips){
   final nid=(trip['id'] as num).toInt();final id=nuqatiNativeIdOffset+nid;
   final started=DateTime.fromMillisecondsSinceEpoch((trip['started_ms'] as num).toInt(),isUtc:true).toIso8601String();
   final endedMs=(trip['ended_ms'] as num?)?.toInt();
   final ended=endedMs==null?null:DateTime.fromMillisecondsSinceEpoch(endedMs,isUtc:true).toIso8601String();
   final alreadyUploaded=await target.transaction((txn) async {
    final receipt=await txn.query('completed_trip_uploads',where:'local_id=?',whereArgs:[id],limit:1);
    if(receipt.isNotEmpty)return true;
    await txn.insert('local_trips',{'local_id':id,'started_at':started,'ended_at':ended,'driver_id':hasNativeOwner?trip['driver_id']:null,'company_id':hasNativeOwner?trip['company_id']:null,'vehicle_id':hasNativeOwner?trip['vehicle_id']:null},conflictAlgorithm:ConflictAlgorithm.ignore);
    return false;
   });
   if(alreadyUploaded)continue;
   if(ended!=null)await target.rawUpdate('UPDATE local_trips SET ended_at=? WHERE local_id=? AND ended_at IS NULL',[ended,id]);
   final fixes=await source.query('fixes',where:'trip_id=? AND id>?',whereArgs:[nid,await cursor('fixes_$nid')],orderBy:'id ASC');
   for(final fix in fixes){
    final sampleId='native_${fix['id']}';
    final captured=DateTime.fromMillisecondsSinceEpoch((fix['at_ms'] as num).toInt(),isUtc:true).toIso8601String();
    final payload=jsonEncode({'sample_id':sampleId,'captured_at':captured,'latitude':fix['lat'],
      'longitude':fix['lon'],'accuracy_m':fix['accuracy'],'speed_kmh':(fix['speed_ms'] as num).toDouble()*3.6,
      // Version-4 native fixes have no acceleration column; keep them at zero.
      // Version-5 fixes carry the SAME quality-gated acceleration as local events.
      'acceleration_ms2':hasNativeAcceleration &&
          (!hasNativeAccelerationQuality || fix['acceleration_valid']==1)
          ? ((fix['acceleration_ms2'] as num?)?.toDouble()??0.0) : 0.0,
      // Never claim that an old fix had zero age when this was not measured.
      'gps_age_seconds':hasNativeGpsAge?(fix['gps_age_seconds'] as num?)?.toDouble():null});
    await target.transaction((txn) async {await txn.insert('gps_queue',{'sample_id':sampleId,'trip_id':id,'captured_at':captured,'payload':payload},conflictAlgorithm:ConflictAlgorithm.ignore);await txn.insert('native_import_cursor',{'name':'fixes_$nid','last_id':fix['id']},conflictAlgorithm:ConflictAlgorithm.replace);});
   }
   final events=await source.query('events',where:'trip_id=? AND id>?',whereArgs:[nid,await cursor('events_$nid')],orderBy:'id ASC');
   for(final event in events){
    final recorded=DateTime.fromMillisecondsSinceEpoch((event['at_ms'] as num).toInt(),isUtc:true).toIso8601String();
    await target.transaction((txn) async {await txn.insert('safety_live_events',{'event_id':'native_${event['id']}','trip_id':id,
     'event_type':event['kind'],'recorded_at':recorded,'value':event['value']},conflictAlgorithm:ConflictAlgorithm.ignore);await txn.insert('native_import_cursor',{'name':'events_$nid','last_id':event['id']},conflictAlgorithm:ConflictAlgorithm.replace);});
   }
  }
 }finally{await source.close();}
 } finally { _nuqatiImportBusy = false; }
}

// Shared across the UI and foreground tracking isolate. Do not erase queued trips on auth errors.
Future<String?> nuqatiValidDriverToken(String api) async {
 const store=nuqatiSecureStorage;
 final access=await store.read(key:'nuqati_driver_access_token');
 if(access==null||access.isEmpty)return null;
 try {
  final parts=access.split('.');
  if(parts.length==2){
   final payload=jsonDecode(utf8.decode(base64Url.decode(base64Url.normalize(parts.first)))) as Map;
   final exp=(payload['exp'] as num?)?.toInt();
   if(exp!=null && exp>DateTime.now().millisecondsSinceEpoch~/1000+300)return access;
  }
  final refresh=await store.read(key:'nuqati_driver_refresh_token');
  if(refresh==null||refresh.isEmpty){await nuqatiLog('SESSION_REAUTH_REQUIRED missing_refresh_token');return access;}
  final response=await nuqatiHttpPost(Uri.parse('$api/api/v1/auth/driver-refresh'),
   headers:{'Content-Type':'application/json'},body:jsonEncode({'refresh_token':refresh}),timeout:const Duration(seconds:12));
  if(response.statusCode!=200){await nuqatiLog('SESSION_REAUTH_REQUIRED refresh_status=${response.statusCode}');return access;}
  final data=jsonDecode(response.body) as Map;
  final next=data['access_token']?.toString();
  if(next==null||next.isEmpty)return access;
  await store.write(key:'nuqati_driver_access_token',value:next);
  final nextRefresh=data['refresh_token']?.toString();
  if(nextRefresh!=null&&nextRefresh.isNotEmpty)await store.write(key:'nuqati_driver_refresh_token',value:nextRefresh);
  await nuqatiLog('SESSION_REFRESHED');
  return next;
 }catch(e){await nuqatiLog('SESSION_REFRESH_DEFERRED',e);return access;}
}

// Phase 1B diagnostics: local-only, bounded log. No credentials or GPS coordinates.
Future<File> nuqatiDiagnosticFile() async => File(path.join(await getDatabasesPath(), 'nuqati_diagnostics.txt'));
Future<void> nuqatiLog(String event, [Object? error, StackTrace? stack]) => nuqatiLogAt(DateTime.now().toUtc(), event, error, stack);
// Same line, written with the time the thing really happened (used for records copied in from the native recorder).
Future<void> nuqatiLogAt(DateTime at, String event, [Object? error, StackTrace? stack]) async {
 try {
  final f=await nuqatiDiagnosticFile();
  if(await f.exists() && await f.length()>180000) {
   final content=await f.readAsString();
   await f.writeAsString(content.substring(content.length-90000));
  }
  final safeError=(error?.toString()??'').replaceAll(RegExp(r'Bearer\s+[^\s]+',caseSensitive:false),'Bearer [REDACTED]');
  final trace=stack?.toString().split('\n').take(8).join(' | ')??'';
  await f.writeAsString('${at.toUtc().toIso8601String()} $event $safeError $trace\n',mode:FileMode.append,flush:true);
 }catch(_){ }
}
Future<String> nuqatiReadDiagnostics() async {
 try {final f=await nuqatiDiagnosticFile();return await f.exists()?await f.readAsString():'No diagnostic events recorded yet.';}
 catch(e){return 'Unable to read diagnostics: $e';}
}


// ---- In-app updates (Google Play In-App Updates API) ------------------------------------------------------------------------
// A new build normally downloads in the background and waits behind a banner on the Home tab ("Restart to update"). Play's blocking
// full-screen flow is used only for an urgent build (priority 4 or 5, which can only be set through the Play Developer API) or one
// this phone has known about for a week, so nobody stays on an old build for long. Nothing is ever offered during a trip.
const int nuqatiImmediateUpdatePriority=4;
const int nuqatiImmediateAfterStaleDays=7;
const Duration nuqatiUpdateCheckEvery=Duration(hours:6);
const Duration nuqatiUpdateAskAgainAfterDenial=Duration(hours:24);
/// 'none', 'flexible' (background download, one tap to restart) or 'immediate' (blocking, full screen).
String nuqatiUpdateChoice({required bool available,required bool immediateAllowed,required bool flexibleAllowed,required int priority,required int? staleDays}){
 if(!available)return 'none';
 final urgent=priority>=nuqatiImmediateUpdatePriority||(staleDays!=null&&staleDays>=nuqatiImmediateAfterStaleDays);
 if(urgent&&immediateAllowed)return 'immediate';
 return flexibleAllowed?'flexible':'none';
}

// ---- Native GPS-silence records -> App Diagnostics ------------------------------------------------------------------------
// The native recorder keeps its own timeline (table gps_gaps in nuqati_native_tracking.db): when GPS went silent, when the phone
// suspended the app, when the service was recreated, when the screen went on or off. That timeline stayed on the phone, so from the
// platform a hole in a trip could not be told apart from a phone that put the app to sleep. These records are copied into the
// diagnostics log with the time they really happened. Only numbers, true/false and a few fixed words are taken from the native
// text: never a position, a zone number, an account or an exception message (see the rule in nuqatiUploadDiagnostics).
const int nuqatiGapImportBatch=60; // the upload sends the last 100 lines a minute: leave room for the app's own lines
String? _nuqatiNativeFlag(String event,String name)=>RegExp('(?:^|_)$name=(true|false)').firstMatch(event)?.group(1);
int? _nuqatiNativeNumber(String event,String name){
 final m=RegExp('(?:^|_)$name=(-?\\d+)').firstMatch(event);
 return m==null?null:int.tryParse(m.group(1)!);
}
String _nuqatiNativeFlags(String event){
 final parts=<String>[];
 for(final key in const ['fine','gps','wake','interactive','power_save']){
  final value=_nuqatiNativeFlag(event,key);
  if(value!=null)parts.add('$key=$value');
 }
 return parts.join(' ');
}
int _nuqatiSeconds(int? ms)=>ms==null||ms<0?-1:(ms/1000).round();
/// [code, detail] for a native record worth uploading, or null for the rest (the noisy heartbeat lines, zone ids, messages).
List<String>? nuqatiNativeGapLine(String event,int durationMs){
 String detail(List<String> parts){
  final flags=_nuqatiNativeFlags(event);
  return [...parts,if(flags.isNotEmpty)flags].join(' ');
 }
 if(event.startsWith('watchdog_tick_delayed_ms=')){
  return ['GPS_NATIVE_SUSPENDED',detail(['delayed_s=${_nuqatiSeconds(_nuqatiNativeNumber(event,'delayed_ms')??durationMs)}'])];
 }
 if(event.startsWith('gps_gap_started_age_ms=')){
  return ['GPS_NATIVE_GAP_STARTED',detail(['silent_s=${_nuqatiSeconds(_nuqatiNativeNumber(event,'age_ms'))}'])];
 }
 if(event.startsWith('gps_gap_ended_callback_provider=')){
  final provider=RegExp(r'provider=([a-z]{1,12})').firstMatch(event)?.group(1)??'unknown';
  return ['GPS_NATIVE_GAP_ENDED',detail(['gap_s=${_nuqatiSeconds(durationMs)}','provider=$provider'])];
 }
 if(event.startsWith('fused_silent_starting_gps_fallback_age_ms=')){
  return ['GPS_NATIVE_FALLBACK',detail(['silent_s=${_nuqatiSeconds(_nuqatiNativeNumber(event,'age_ms'))}'])];
 }
 if(event.startsWith('gps_listener_recovery_age_ms=')){
  return ['GPS_NATIVE_RESTARTED',detail(['silent_s=${_nuqatiSeconds(_nuqatiNativeNumber(event,'age_ms'))}'])];
 }
 if(event.startsWith('fused_location_availability=')){
  return ['GPS_NATIVE_AVAILABILITY',detail(['available=${event.startsWith('fused_location_availability=true')}'])];
 }
 if(event.startsWith('location_start_')){
  return ['GPS_NATIVE_START',detail([])];
 }
 if(event.startsWith('screen_off_tracking=')){
  return ['GPS_NATIVE_SCREEN_OFF',detail(['tracking=${_nuqatiNativeFlag(event,'tracking')??'unknown'}'])];
 }
 if(event.startsWith('screen_on_tracking=')){
  return ['GPS_NATIVE_SCREEN_ON',detail(['tracking=${_nuqatiNativeFlag(event,'tracking')??'unknown'}',
    'screen_off_s=${_nuqatiSeconds(durationMs)}','last_fix_s=${_nuqatiSeconds(_nuqatiNativeNumber(event,'age_ms'))}'])];
 }
 if(event.startsWith('service_created_')){return ['GPS_NATIVE_SERVICE_CREATED',detail([])];}
 if(event.startsWith('service_destroyed_')){return ['GPS_NATIVE_SERVICE_DESTROYED',detail([])];}
 if(event.startsWith('service_command=')){
  // Only whether Android itself restarted the service after killing it; the action name is not copied.
  return ['GPS_NATIVE_SERVICE_COMMAND',detail(['restart_by_system=${event.contains('null_restart')}'])];
 }
 if(event.startsWith('fused_failed:')||event.startsWith('fused_exception:')){return ['GPS_NATIVE_START_FAILED',''];}
 if(event=='trip_start_blocked_unverified_owner'){return ['TRIP_NATIVE_START_BLOCKED','owner_not_verified'];}
 if(event=='trip_end_confirmed_stationary_then_gps_gap'){return ['TRIP_NATIVE_ENDED_AFTER_GAP',''];}
 return null;
}
bool _nuqatiGapImportBusy=false;
Future<void> nuqatiImportNativeGapEvents() async {
 if(_nuqatiGapImportBusy||!Platform.isAndroid)return;
 _nuqatiGapImportBusy=true;
 Database? source;
 try {
  final nativePath=path.join(await getDatabasesPath(),'nuqati_native_tracking.db');
  if(!await File(nativePath).exists())return;
  final native=await openDatabase(nativePath,readOnly:true,singleInstance:false);
  source=native;
  final target=await openTrackingDatabase();
  await target.execute('CREATE TABLE IF NOT EXISTS native_import_cursor (name TEXT PRIMARY KEY, last_id INTEGER NOT NULL)');
  final saved=await target.query('native_import_cursor',where:'name=?',whereArgs:['gps_gaps']);
  var last=saved.isEmpty?-1:(saved.first['last_id'] as num).toInt();
  if(last<0){
   // First run on this phone: begin three days back (all the table usually holds), not at its very first row.
   final since=DateTime.now().toUtc().subtract(const Duration(days:3)).millisecondsSinceEpoch;
   final older=await native.rawQuery('SELECT COALESCE(MAX(id),0) AS id FROM gps_gaps WHERE at_ms<?',[since]);
   last=(older.first['id'] as num).toInt();
  }
  final rows=await native.query('gps_gaps',where:'id>?',whereArgs:[last],orderBy:'id ASC',limit:2000);
  if(rows.isEmpty)return;
  var written=0;
  for(final row in rows){
   final line=nuqatiNativeGapLine((row['event'] as String?)??'',(row['duration_ms'] as num?)?.toInt()??0);
   if(line!=null){
    final at=DateTime.fromMillisecondsSinceEpoch((row['at_ms'] as num).toInt(),isUtc:true);
    await nuqatiLogAt(at,line[1].isEmpty?line[0]:'${line[0]} ${line[1]}');
    written++;
   }
   last=(row['id'] as num).toInt();
   if(written>=nuqatiGapImportBatch)break;
  }
  // Lines first, cursor second: a crash in between repeats lines, and the server drops repeats (the id is a hash of the line).
  await target.insert('native_import_cursor',{'name':'gps_gaps','last_id':last},conflictAlgorithm:ConflictAlgorithm.replace);
 } catch(_) {
  // Diagnostics are best effort: a failure here must never disturb tracking or the upload that follows.
 } finally {
  await source?.close();
  _nuqatiGapImportBusy=false;
 }
}

// Periodically transmit a bounded, location-free diagnostic tail. IDs deduplicate retries.
Future<void> nuqatiUploadDiagnostics() async {
 try {
  final token=await nuqatiValidDriverToken(api);
  if(token==null||token.isEmpty)return;
  await nuqatiImportNativeGapEvents();
  final f=await nuqatiDiagnosticFile();if(!await f.exists())return;
  final lines=(await f.readAsLines()).where((l)=>l.length>25).toList();
  final events=<Map<String,dynamic>>[];
  for(final line in lines.length>100?lines.sublist(lines.length-100):lines){
   final space=line.indexOf(' ');if(space<1)continue;
   final at=DateTime.tryParse(line.substring(0,space));if(at==null)continue;
   final raw=line.substring(space+1);
   final code=RegExp(r'^[A-Z][A-Z0-9_]*').firstMatch(raw)?.group(0)??'APP_LOG';
   final severity=code.contains('CRASH')||code.contains('UNHANDLED')?'CRASH':
     code.contains('FAILED')||code.contains('ERROR')?'ERROR':
     code.contains('BLOCKED')||code.contains('REJECT')||code.contains('DEFERRED')||
       code.contains('GAP_STARTED')||code.contains('SUSPENDED')||code.contains('DESTROYED')?'WARNING':'INFO';
   final category=code.contains('GPS')||code.contains('MONITOR')?'GPS':
     code.contains('TRIP')||code.contains('AUTO_START')||code.contains('MOTION')?'TRIP':
     code.contains('PERMISSION')?'PERMISSION':code.contains('SYNC')||code.contains('UPLOAD')?'SYNC':'APP';
   // Upload only known structured codes. Never upload arbitrary exception strings,
   // location coordinates, identifiers, authentication data, or stack traces.
   final structured=raw.substring(code.length).trim();
   // GPS_NATIVE_* and TRIP_NATIVE_* are written only by nuqatiNativeGapLine, and APP_UPDATE_* only by checkForAppUpdate; both build the
   // detail from numbers, a sanitised error code and fixed words.
   final detail=(code=='MOTION_GATE'||code=='SYNC_DEFERRED'||code=='GPS_WATCHDOG_STALE_FIX'||
       code.startsWith('GPS_NATIVE_')||code.startsWith('TRIP_NATIVE_')||code.startsWith('APP_UPDATE_'))
      ?structured.substring(0,math.min(200,structured.length)):'';
   events.add({'event_id':sha256.convert(utf8.encode(line)).toString(),
    'occurred_at':at.toUtc().toIso8601String(),'severity':severity,
    'category':category,'code':code,'detail':detail});
  }
  if(events.isEmpty)return;
  await nuqatiHttpPost(Uri.parse('$api/api/v1/mobile/diagnostics'),
   headers:{'Authorization':'Bearer $token','Content-Type':'application/json'},
   body:jsonEncode({'events':events}),timeout:const Duration(seconds:15));
 }catch(_){/* Offline diagnostics remain locally available for retry. */}
}

const api = String.fromEnvironment('NUQATI_API', defaultValue:'https://nuqati.al-riadah.sa');
const navy=Color(0xff0b1c30), lime=Color(0xffa8d941), blue=Color(0xff17334d);
// One sentence at the bottom of the screen for an error nobody caught, at most once in 30 seconds. English and Arabic together: the
// driver's language is not known outside the app's own screens.
final GlobalKey<ScaffoldMessengerState> nuqatiMessengerKey=GlobalKey<ScaffoldMessengerState>();
DateTime? _nuqatiLastPoliteNotice;
void nuqatiShowPoliteNotice(String? reference){
 if(reference==null)return;
 final now=DateTime.now();
 final last=_nuqatiLastPoliteNotice;
 if(last!=null&&now.difference(last)<const Duration(seconds:30))return;
 _nuqatiLastPoliteNotice=now;
 try{nuqatiMessengerKey.currentState?.showSnackBar(SnackBar(duration:const Duration(seconds:7),content:Text('${nuqatiPoliteErrorText('en',null)}\n${nuqatiPoliteErrorText('ar',reference)}')));}catch(_){/* no screen to show it on: the report is sent all the same */}
}
Future<void> main() async {
 WidgetsFlutterBinding.ensureInitialized();
 // Errors (December 2026): each is written to the local log as before, reported to the server for support with a short reference
 // (nuqati_network.dart), and said politely to the driver: a calm box in place of a part of a screen that failed to draw, and one
 // sentence at the bottom of the screen for an error nobody caught. Network failures are ordinary and are not reported.
 nuqatiErrors.configure(app:'driver',api:api,accessToken:()=>nuqatiValidDriverToken(api),version:const String.fromEnvironment('NUQATI_BUILD'));
 FlutterError.onError=(details){FlutterError.presentError(details);nuqatiLog('FLUTTER_ERROR',details.exception,details.stack);nuqatiErrors.capture(details.exception,details.stack,kind:'flutter');};
 PlatformDispatcher.instance.onError=(error,stack){nuqatiLog('UNHANDLED_PLATFORM_ERROR',error,stack);nuqatiShowPoliteNotice(nuqatiErrors.capture(error,stack,kind:'unhandled'));return true;};
 ErrorWidget.builder=(details)=>NuqatiPoliteErrorBox(reference:nuqatiErrors.capture(details.exception,details.stack,kind:'flutter'));
 await nuqatiMoveKeychainToFirstUnlock();
 await nuqatiForgetSignInAfterReinstall();
 try {
  final db=await openTrackingDatabase();
  await nuqatiLog('TRACKING_DB_SCHEMA_READY');
  // Do not close/delete the database; the foreground service shares it via sqflite.
  await configureTrackingService();
  await initializeViolationAlerts();
  await nuqatiLog('UI service configured');
 }
 catch(e,s){await nuqatiLog('SERVICE_CONFIG_FAILED',e,s);}
 runApp(MaterialApp(debugShowCheckedModeBanner:false,scaffoldMessengerKey:nuqatiMessengerKey,builder:nuqatiAppShell,home:const DriverApp()));
}

// Shape-aware geofence lookup (polygon points are [latitude,longitude]).
bool nuqatiZoneContains(Map<String,dynamic> zone,double lat,double lon){
 if((zone['shape']??'circle')=='circle'){
  final a=(zone['latitude'] as num?)?.toDouble(),b=(zone['longitude'] as num?)?.toDouble(),r=(zone['radius_m'] as num?)?.toDouble();
  return a!=null&&b!=null&&r!=null&&Geolocator.distanceBetween(lat,lon,a,b)<=r;
 }
 final vertices=zone['polygon_points'];
 if(vertices is! List||vertices.length<3)return false;
 bool inside=false;
 for(var i=0,j=vertices.length-1;i<vertices.length;j=i++){
  final a=vertices[i],b=vertices[j];
  if(a is! List||b is! List||a.length<2||b.length<2)return false;
  final y1=(a[0] as num).toDouble(),x1=(a[1] as num).toDouble();
  final y2=(b[0] as num).toDouble(),x2=(b[1] as num).toDouble();
  if((y1>lat)!=(y2>lat)&&lon<x1+(lat-y1)*(x2-x1)/(y2-y1))inside=!inside;
 }
 return inside;
}

// Phase 1B: the Android foreground service owns GPS capture and durable delivery.
// Samples are written to SQLite BEFORE attempting HTTP upload.
// Immutable recording ownership. Unknown legacy records remain quarantined.
// Upload passes: kept after a driver signs out with trips still to upload (POST /auth/driver-logout keep_uploading). Each one
// lets the uploader send that driver's earlier trips, and nothing else, until they are all sent or it expires (14 days).
const String nuqatiUploadPassesKey='nuqati_upload_passes';
Future<List<Map<String,dynamic>>> nuqatiUploadPasses() async {
 try{
  final raw=await nuqatiSecureStorage.read(key:nuqatiUploadPassesKey);
  if(raw==null||raw.isEmpty)return [];
  final now=DateTime.now().millisecondsSinceEpoch;
  return [for(final x in jsonDecode(raw) as List) if(x is Map&&(x['expires_ms'] as num? ?? 0)>now) Map<String,dynamic>.from(x)];
 }catch(e){await nuqatiLog('UPLOAD_PASSES_UNREADABLE',e);return [];}
}
Future<void> nuqatiSaveUploadPass(int driverId,int companyId,String token,int seconds) async {
 final passes=(await nuqatiUploadPasses()).where((x)=>!(x['driver_id']==driverId&&x['company_id']==companyId)).toList();
 passes.add({'driver_id':driverId,'company_id':companyId,'token':token,'expires_ms':DateTime.now().add(Duration(seconds:seconds)).millisecondsSinceEpoch});
 await nuqatiSecureStorage.write(key:nuqatiUploadPassesKey,value:jsonEncode(passes));
}
Future<void> nuqatiDropUploadPass(int driverId,int companyId) async {
 final passes=(await nuqatiUploadPasses()).where((x)=>!(x['driver_id']==driverId&&x['company_id']==companyId)).toList();
 await nuqatiSecureStorage.write(key:nuqatiUploadPassesKey,value:jsonEncode(passes));
}
Future<Map<String,int>?> recordingOwner() async {
 final secure=nuqatiSecureStorage;
 final d=int.tryParse(await secure.read(key:'nuqati_driver_id')??'');
 final c=int.tryParse(await secure.read(key:'nuqati_driver_company_id')??'');
 final v=int.tryParse(await secure.read(key:'nuqati_driver_vehicle_id')??'');
 if(d==null||c==null||v==null)return null;
 return {'driver_id':d,'company_id':c,'vehicle_id':v};
}
// ---- Passenger mode: what the button changes and what a trip is uploaded as (the rule is nuqatiPassengerResolve) ----------
// Two small tables in the queue database, made when first needed: what the driver chose for one trip, and the presses made while no
// trip was running. A trip that is already on the server and gone from the phone is remembered under minus its server number.
Future<void> nuqatiPassengerTables(Database db) async {
 await db.execute('CREATE TABLE IF NOT EXISTS trip_passenger (local_id INTEGER PRIMARY KEY, passenger INTEGER NOT NULL, changed_at TEXT NOT NULL)');
 await db.execute('CREATE TABLE IF NOT EXISTS passenger_presses (at TEXT NOT NULL, passenger INTEGER NOT NULL)');
}
DateTime? nuqatiPassengerTime(Object? value)=>value is String?DateTime.tryParse(value)?.toUtc():null;
Future<List<NuqatiPassengerPress>> nuqatiPassengerPresses(Database db) async {
 final presses=<NuqatiPassengerPress>[];
 for(final row in await db.query('passenger_presses',orderBy:'at DESC',limit:20)){
  final at=nuqatiPassengerTime(row['at']);
  if(at!=null)presses.add(NuqatiPassengerPress(at,row['passenger']==1));
 }
 return presses;
}
// When every other trip on this phone began and ended: a press made before a trip holds for one trip only.
Future<List<DateTime>> nuqatiPassengerOtherTrips(Database db,int? exceptLocalId) async {
 final times=<DateTime>[];
 for(final row in await db.query('local_trips',columns:['local_id','started_at','ended_at'])){
  if(row['local_id']==exceptLocalId)continue;
  for(final key in ['started_at','ended_at']){final at=nuqatiPassengerTime(row[key]);if(at!=null)times.add(at);}
 }
 try{
  for(final row in await db.query('completed_trip_uploads',columns:['ended_at'],orderBy:'ended_at DESC',limit:20)){
   final at=nuqatiPassengerTime(row['ended_at']);if(at!=null)times.add(at);
  }
 }catch(_){/* a phone that has never finished an upload has no such table yet */}
 return times;
}
// Is this trip, still on the phone, a passenger trip? Sent with its start and its finish.
Future<bool> nuqatiPassengerForTrip(Database db,int localId) async {
 try{
  await nuqatiPassengerTables(db);
  final rows=await db.query('local_trips',where:'local_id=?',whereArgs:[localId],limit:1);
  if(rows.isEmpty)return false;
  final started=nuqatiPassengerTime(rows.first['started_at']);
  if(started==null)return false;
  final chosen=await db.query('trip_passenger',where:'local_id=?',whereArgs:[localId],limit:1);
  return nuqatiPassengerResolve(startedAt:started,endedAt:nuqatiPassengerTime(rows.first['ended_at']),explicit:chosen.isEmpty?null:chosen.first['passenger']==1,
   presses:await nuqatiPassengerPresses(db),otherTripTimes:await nuqatiPassengerOtherTrips(db,localId));
 }catch(e){await nuqatiLog('PASSENGER_READ_FAILED local_trip=$localId',e);return false;}
}
// The trip a press changes now: the one running, otherwise the one that ended up to 30 seconds ago. null = none: the next trip.
Future<Map<String,Object?>?> nuqatiPassengerTarget(Database db) async {
 final owner=await recordingOwner();
 if(owner==null)return null;
 final now=DateTime.now().toUtc();
 final mine=await db.query('local_trips',where:'driver_id=? AND company_id=?',whereArgs:[owner['driver_id'],owner['company_id']],orderBy:'started_at DESC',limit:5);
 for(final row in mine){if(row['ended_at']==null)return {'local_id':row['local_id'],'remote_id':row['remote_id'],'scope':'trip'};}
 for(final row in mine){
  final ended=nuqatiPassengerTime(row['ended_at']);
  if(ended!=null&&now.difference(ended)<=nuqatiPassengerAfterEnd)return {'local_id':row['local_id'],'remote_id':row['remote_id'],'scope':'ended'};
 }
 try{
  for(final row in await db.query('completed_trip_uploads',orderBy:'ended_at DESC',limit:3)){
   final ended=nuqatiPassengerTime(row['ended_at']);
   if(ended!=null&&!now.isBefore(ended)&&now.difference(ended)<=nuqatiPassengerAfterEnd)return {'local_id':null,'remote_id':row['remote_id'],'scope':'ended'};
  }
 }catch(_){/* no finished upload yet */}
 return null;
}
// What the button shows now.
Future<NuqatiPassengerView> nuqatiPassengerViewNow(Database db) async {
 await nuqatiPassengerTables(db);
 final target=await nuqatiPassengerTarget(db);
 if(target!=null){
  final local=target['local_id'] as int?;
  if(local!=null)return NuqatiPassengerView(passenger:await nuqatiPassengerForTrip(db,local),scope:target['scope'] as String);
  final kept=await db.query('trip_passenger',where:'local_id=?',whereArgs:[-((target['remote_id'] as int?)??0)],limit:1);
  return NuqatiPassengerView(passenger:kept.isNotEmpty&&kept.first['passenger']==1,scope:'ended');
 }
 // No trip: was "Passenger" pressed for the next one?
 final armed=nuqatiPassengerResolve(startedAt:DateTime.now().toUtc(),presses:await nuqatiPassengerPresses(db),otherTripTimes:await nuqatiPassengerOtherTrips(db,null));
 return NuqatiPassengerView(passenger:armed,scope:'next');
}
// The button was pressed. Returns the server number of the trip to tell at once, when the server already knows the trip.
Future<int?> nuqatiPassengerPressed(Database db,bool passenger) async {
 await nuqatiPassengerTables(db);
 final now=DateTime.now().toUtc().toIso8601String();
 final target=await nuqatiPassengerTarget(db);
 if(target==null){
  await db.insert('passenger_presses',{'at':now,'passenger':passenger?1:0});
  await db.rawDelete('DELETE FROM passenger_presses WHERE at NOT IN (SELECT at FROM passenger_presses ORDER BY at DESC LIMIT 20)');
  return null;
 }
 final local=target['local_id'] as int?;
 final remote=target['remote_id'] as int?;
 if(local==null&&remote==null)return null;
 await db.insert('trip_passenger',{'local_id':local??-remote!,'passenger':passenger?1:0,'changed_at':now},conflictAlgorithm:ConflictAlgorithm.replace);
 return remote;
}
// The trip is finished on the server: remember how it went up (the button still works for 30 seconds), and close a "Passenger"
// press made before it, so it does not reach the trip after.
Future<void> nuqatiPassengerTripUploaded(Database db,int localId,int remoteId,bool passenger) async {
 try{
  final now=DateTime.now().toUtc().toIso8601String();
  await db.insert('trip_passenger',{'local_id':-remoteId,'passenger':passenger?1:0,'changed_at':now},conflictAlgorithm:ConflictAlgorithm.replace);
  await db.delete('trip_passenger',where:'local_id=?',whereArgs:[localId]);
  if(passenger)await db.insert('passenger_presses',{'at':now,'passenger':0});
  await db.rawDelete('DELETE FROM trip_passenger WHERE local_id<0 AND local_id NOT IN (SELECT local_id FROM trip_passenger WHERE local_id<0 ORDER BY changed_at DESC LIMIT 10)');
 }catch(e){await nuqatiLog('PASSENGER_NOTE_FAILED local_trip=$localId',e);}
}
Future<void> bindTripOwner(Database db,int id) async {
 final owner=await recordingOwner();
 if(owner==null)throw StateError('Verified driver, company and vehicle required to record a trip');
 final existing=await db.query('local_trips',where:'local_id=?',whereArgs:[id],limit:1);
 if(existing.isEmpty)throw StateError('Trip not found');
 final previous=existing.first;
 if(previous['driver_id']!=null && (previous['driver_id']!=owner['driver_id'] || previous['company_id']!=owner['company_id'] || previous['vehicle_id']!=owner['vehicle_id']))throw StateError('Trip belongs to another driver');
 // Only bind new trips; never guess the owner of pre-upgrade historical records.
 if(previous['driver_id']==null)throw StateError('Unowned historical trip quarantined');
}
Future<void> persistRecordingOwner(Map<String,dynamic> me) async {
 final d=(me['driver_id'] as num?)?.toInt();
 final c=(me['company_id'] as num?)?.toInt();
 final v=(me['vehicle'] is Map ? (me['vehicle']['id'] as num?)?.toInt() : null);
 if(d==null||c==null)throw StateError('Missing verified driver identity');
 final secure=nuqatiSecureStorage;
 if(Platform.isAndroid || Platform.isIOS){
  if(v==null){
   // A verified online return has no active plate. Native tracking must not
   // retain the returned vehicle or attempt to start a new trip with it.
   await nuqatiNative.invokeMethod('clearRecordingOwner');
  }else{
   await nuqatiNative.invokeMethod('setRecordingOwner',{'driver_id':d,'company_id':c,'vehicle_id':v});
  }
 }
 // 'driver' or 'passenger' (the server's drivers.kind). A passenger rides the buses: this phone records nothing for him.
 final kind=(me['kind']??'driver').toString()=='passenger'?'passenger':'driver';
 await secure.write(key:'nuqati_account_kind',value:kind);
 if(kind=='passenger' && (Platform.isAndroid || Platform.isIOS)){try{await nuqatiNative.invokeMethod('stop');}catch(_){ }}
 await secure.write(key:'nuqati_driver_id',value:'$d');
 await secure.write(key:'nuqati_driver_company_id',value:'$c');
 if(v!=null)await secure.write(key:'nuqati_driver_vehicle_id',value:'$v');else await secure.delete(key:'nuqati_driver_vehicle_id');
}
Future<Map<String,dynamic>> newTripOwnership() async {
 final owner=await recordingOwner();
 if(owner==null)throw StateError('Verified identity and assigned vehicle required');
 return owner.map((key,value)=>MapEntry(key,value));
}
// An iPhone keeps the Keychain when the app is deleted, so a reinstalled app used to come back signed in with a sign-in the
// server had already ended, and could not even sign out. The app's own database is deleted with the app: when it is missing,
// this is a fresh install, and any sign-in left in the Keychain is forgotten. An app update keeps its database, so nobody is
// signed out by an update.
Future<void> nuqatiForgetSignInAfterReinstall() async {
 try{
  final dbPath=path.join(await getDatabasesPath(),'nuqati_gps_queue_v1.db');
  if(await File(dbPath).exists())return;
  const keys=['nuqati_driver_access_token','nuqati_driver_refresh_token','nuqati_remember_me','nuqati_offline_profile',
   'nuqati_driver_company_id','nuqati_driver_id','nuqati_driver_vehicle_id','nuqati_app_features','nuqati_company_country','nuqati_driving_policy','nuqati_vehicle_care_cache',
   'nuqati_pending_odometer_floor','nuqati_pending_odometer_floor_at','nuqati_privacy_disable_pending',nuqatiUploadPassesKey,'nuqati_last_iqama',
   NuqatiBiometric.enabledKey,NuqatiBiometric.askedKey,NuqatiBiometric.iqamaKey,NuqatiBiometric.passwordKey];
  var had=false;
  for(final key in keys){if(await nuqatiSecureStorage.read(key:key)!=null){had=true;await nuqatiSecureStorage.delete(key:key);}}
  if(had)await nuqatiLog('FRESH_INSTALL_OLD_SIGN_IN_FORGOTTEN');
 }catch(e){await nuqatiLog('FRESH_INSTALL_CHECK_FAILED',e);}
}
Future<Database> openTrackingDatabase() async {
 final dbPath=path.join(await getDatabasesPath(),'nuqati_gps_queue_v1.db');
 return openDatabase(dbPath,version:7,onCreate:(db,_)async {
   await db.execute('CREATE TABLE gps_queue (sample_id TEXT PRIMARY KEY, trip_id INTEGER NOT NULL, captured_at TEXT NOT NULL, payload TEXT NOT NULL)');
   await db.execute('CREATE TABLE local_trips (local_id INTEGER PRIMARY KEY, remote_id INTEGER, trip_number INTEGER, started_at TEXT NOT NULL, ended_at TEXT, driver_id INTEGER, company_id INTEGER, vehicle_id INTEGER)');
   await db.execute('CREATE TABLE maintenance_notices (notice_key TEXT PRIMARY KEY, created_at TEXT NOT NULL)');
   await db.execute('CREATE TABLE privacy_evidence_queue (event_id TEXT PRIMARY KEY, privacy_enabled INTEGER NOT NULL, selected_at TEXT NOT NULL)');
   await db.execute('CREATE TABLE notification_evidence_queue (event_id TEXT PRIMARY KEY, notifications_enabled INTEGER NOT NULL, selected_at TEXT NOT NULL)');
   await db.execute('CREATE TABLE safety_live_events (event_id TEXT PRIMARY KEY, trip_id INTEGER NOT NULL, event_type TEXT NOT NULL, recorded_at TEXT NOT NULL)');
   await db.execute('CREATE TABLE IF NOT EXISTS local_score_history (trip_id INTEGER PRIMARY KEY, ended_at TEXT NOT NULL, points INTEGER NOT NULL, event_count INTEGER NOT NULL)');
   await db.execute('CREATE TABLE IF NOT EXISTS local_daily_score_notices (local_day TEXT PRIMARY KEY, sent_at TEXT NOT NULL)');
 },onUpgrade:(db,oldVersion,newVersion)async {
   if(oldVersion<2)await db.execute('CREATE TABLE IF NOT EXISTS local_trips (local_id INTEGER PRIMARY KEY, remote_id INTEGER, started_at TEXT NOT NULL, ended_at TEXT, driver_id INTEGER, company_id INTEGER, vehicle_id INTEGER)');
   if(oldVersion<3)await db.execute('CREATE TABLE IF NOT EXISTS maintenance_notices (notice_key TEXT PRIMARY KEY, created_at TEXT NOT NULL)');
   if(oldVersion<4)await db.execute('CREATE TABLE IF NOT EXISTS privacy_evidence_queue (event_id TEXT PRIMARY KEY, privacy_enabled INTEGER NOT NULL, selected_at TEXT NOT NULL)');
   if(oldVersion<5)await db.execute('CREATE TABLE IF NOT EXISTS notification_evidence_queue (event_id TEXT PRIMARY KEY, notifications_enabled INTEGER NOT NULL, selected_at TEXT NOT NULL)');
   if(oldVersion<7){
    final cols=await db.rawQuery('PRAGMA table_info(local_trips)');
    for(final col in ['driver_id','company_id','vehicle_id']){if(!cols.any((c)=>c['name']==col))await db.execute('ALTER TABLE local_trips ADD COLUMN $col INTEGER');}
   }
   if(oldVersion<6)await db.execute('CREATE TABLE IF NOT EXISTS safety_live_events (event_id TEXT PRIMARY KEY, trip_id INTEGER NOT NULL, event_type TEXT NOT NULL, recorded_at TEXT NOT NULL)');
 },onOpen:(db)async {
   // Repair partially initialized databases without deleting trips or GPS samples.
   // SQLite database user_version can already be current even when a table is missing.
   await db.transaction((txn)async {
     await txn.execute('CREATE TABLE IF NOT EXISTS gps_queue (sample_id TEXT PRIMARY KEY, trip_id INTEGER NOT NULL, captured_at TEXT NOT NULL, payload TEXT NOT NULL)');
     await txn.execute('CREATE TABLE IF NOT EXISTS local_trips (local_id INTEGER PRIMARY KEY, remote_id INTEGER, started_at TEXT NOT NULL, ended_at TEXT, driver_id INTEGER, company_id INTEGER, vehicle_id INTEGER)');
     await txn.execute('CREATE TABLE IF NOT EXISTS maintenance_notices (notice_key TEXT PRIMARY KEY, created_at TEXT NOT NULL)');
     await txn.execute('CREATE TABLE IF NOT EXISTS privacy_evidence_queue (event_id TEXT PRIMARY KEY, privacy_enabled INTEGER NOT NULL, selected_at TEXT NOT NULL)');
     await txn.execute('CREATE TABLE IF NOT EXISTS notification_evidence_queue (event_id TEXT PRIMARY KEY, notifications_enabled INTEGER NOT NULL, selected_at TEXT NOT NULL)');
     await txn.execute('CREATE TABLE IF NOT EXISTS safety_live_events (event_id TEXT PRIMARY KEY, trip_id INTEGER NOT NULL, event_type TEXT NOT NULL, recorded_at TEXT NOT NULL)');
     await txn.execute('CREATE TABLE IF NOT EXISTS safety_event_receipts (event_id TEXT PRIMARY KEY)');
     await txn.execute('CREATE TABLE IF NOT EXISTS safety_event_sync_errors (event_id TEXT PRIMARY KEY, status INTEGER NOT NULL, reason TEXT NOT NULL, recorded_at TEXT NOT NULL)');
     final tripCols=await txn.rawQuery('PRAGMA table_info(local_trips)');
     for(final col in ['driver_id','company_id','vehicle_id','trip_number']){if(!tripCols.any((c)=>c['name']==col))await txn.execute('ALTER TABLE local_trips ADD COLUMN $col INTEGER');}
     final cols=await txn.rawQuery('PRAGMA table_info(safety_live_events)');
     if(!cols.any((c)=>c['name']=='value'))await txn.execute('ALTER TABLE safety_live_events ADD COLUMN value REAL');
     await txn.execute('CREATE TABLE IF NOT EXISTS local_score_history (trip_id INTEGER PRIMARY KEY, ended_at TEXT NOT NULL, points INTEGER NOT NULL, event_count INTEGER NOT NULL)');
     await txn.execute('CREATE TABLE IF NOT EXISTS local_daily_score_notices (local_day TEXT PRIMARY KEY, sent_at TEXT NOT NULL)');
     // Preserve historical client IDs for already queued trips; do not remap their server receipts.
     await txn.execute('CREATE TABLE IF NOT EXISTS completed_trip_uploads (local_id INTEGER PRIMARY KEY, remote_id INTEGER NOT NULL, client_trip_id TEXT NOT NULL, ended_at TEXT NOT NULL)');
     await txn.execute('CREATE TABLE IF NOT EXISTS trip_client_identity (local_id INTEGER PRIMARY KEY, client_trip_id TEXT NOT NULL UNIQUE)');
     await txn.execute('CREATE TABLE IF NOT EXISTS trip_identity_migration (migration_id INTEGER PRIMARY KEY)');
     final migration=await txn.query('trip_identity_migration',where:'migration_id = 1',limit:1);
     if(migration.isEmpty){
      await txn.execute("INSERT OR IGNORE INTO trip_client_identity (local_id,client_trip_id) SELECT local_id,'trip_' || local_id FROM local_trips");
      await txn.insert('trip_identity_migration',{'migration_id':1});
     };
   });
 });
}

// Best-effort local housekeeping. Never delete unsent GPS, trips or audit evidence.
// Confirmed backend data remains authoritative; only old, unlinked coaching records expire.
Future<void> pruneAcknowledgedLocalMetadata(Database db) async {
 try {
  final safetyCutoff=DateTime.now().toUtc().subtract(const Duration(days:14)).toIso8601String();
  final noticeCutoff=DateTime.now().toUtc().subtract(const Duration(days:90)).toIso8601String();
  await db.transaction((txn) async {
   await txn.rawDelete("""DELETE FROM safety_live_events
     WHERE recorded_at < ? AND NOT EXISTS
     (SELECT 1 FROM local_trips WHERE local_trips.local_id = safety_live_events.trip_id)""",[safetyCutoff]);
   await txn.delete('maintenance_notices',where:'created_at < ?',whereArgs:[noticeCutoff]);
   final historyCutoff=DateTime.now().toUtc().subtract(const Duration(days:120)).toIso8601String();
   await txn.rawDelete('DELETE FROM local_score_history WHERE ended_at < ? AND trip_id NOT IN (SELECT trip_id FROM local_score_history ORDER BY ended_at DESC LIMIT 1)',[historyCutoff]);
   await txn.rawDelete('DELETE FROM local_daily_score_notices WHERE sent_at < ?',[historyCutoff]);
   // The uploader deletes an acknowledged trip only after the finish receipt.
   // Keep the two most recent days of local scoring; remove older imported
   // events only when their trip has already disappeared from local_trips.
   final ackCutoff=DateTime.now().toUtc().subtract(const Duration(days:2)).toIso8601String();
   await txn.rawDelete('DELETE FROM safety_live_events WHERE recorded_at < ? AND trip_id NOT IN (SELECT local_id FROM local_trips)',[ackCutoff]);
   await txn.rawDelete('DELETE FROM trip_client_identity WHERE local_id NOT IN (SELECT local_id FROM local_trips) AND local_id NOT IN (SELECT trip_id FROM safety_live_events) AND local_id NOT IN (SELECT local_id FROM completed_trip_uploads)');
  });
 }catch(e){await nuqatiLog('LOCAL_METADATA_PRUNE_FAILED',e);}
}

// Local driver-coaching scores do not use or modify backend RAG.
// Normal warnings cost 2 points, excessive warnings cost 3 points.
int nuqatiLocalPenalty(String kind)=>kind.endsWith('_session')?0:(kind.startsWith('excessive_')?3:2);
// Phone use while driving costs points too (the owner, 2026-12-08: "from the points 100, two points"): each phone call, phone text
// or camera observation takes 2 points off the trip's 100, like any other warning. They are kept in a table of their own, because
// safety_live_events is what is uploaded as driving events and the server knows phone use by another route.
const String nuqatiPhoneUsePointsKey='phone_use';
const String _nuqatiPhoneUseTable='CREATE TABLE IF NOT EXISTS phone_use_events (event_id TEXT PRIMARY KEY, trip_id INTEGER NOT NULL, kind TEXT NOT NULL, recorded_at TEXT NOT NULL)';
Future<void> nuqatiRecordPhoneUsePoints(Database db,int tripId,String kind,DateTime at) async {
 await db.execute(_nuqatiPhoneUseTable);
 final stamp=at.toUtc();
 await db.insert('phone_use_events',{'event_id':'pu_${tripId}_${stamp.microsecondsSinceEpoch}','trip_id':tripId,'kind':kind,'recorded_at':stamp.toIso8601String()},conflictAlgorithm:ConflictAlgorithm.ignore);
 // old trips' rows are not needed once their points are final
 await db.delete('phone_use_events',where:'recorded_at < ?',whereArgs:[stamp.subtract(const Duration(days:30)).toIso8601String()]);
}
Future<int> nuqatiCountPhoneUse(Database db,int tripId) async {
 await db.execute(_nuqatiPhoneUseTable);
 final rows=await db.rawQuery("SELECT COUNT(*) AS n FROM phone_use_events WHERE trip_id = ? AND kind NOT LIKE 'road_speeding%'",[tripId]);
 return rows.isEmpty?0:((rows.first['n'] as num?)?.toInt()??0);
}
// Speeding by the road's own limit (December 2026) is kept in the same table, kind 'road_speeding' when the company's setting is On
// (2 points off, like any speeding) and 'road_speeding_trial' on Trial (counted and shown, no points). It used to be kept only in
// memory, so the Speeding count on Home and the trip's points did not follow the Driving page (the owner, 2026-12-15: "two
// speeding on the Driving page, the counter does not change").
const String nuqatiRoadSpeedingKey='road_speeding';
Future<({int on,int trial})> nuqatiCountRoadSpeeding(Database db,int tripId) async {
 await db.execute(_nuqatiPhoneUseTable);
 final rows=await db.rawQuery("SELECT kind, COUNT(*) AS n FROM phone_use_events WHERE trip_id = ? AND kind LIKE 'road_speeding%' GROUP BY kind",[tripId]);
 var on=0,trial=0;
 for(final r in rows){final n=(r['n'] as num?)?.toInt()??0;if(r['kind']==nuqatiRoadSpeedingKey){on+=n;}else{trial+=n;}}
 return (on:on,trial:trial);
}
// Cleaning photos wait here when there is no internet (the owner, 2026-12-09: "the driver can take photo and submit even no
// internet and once the internet available then will push to the dashboard"). Every photo is written here first and removed once the
// server has it, so closing the app or losing the signal half way loses nothing. Each row belongs to the driver who took it.
const String _nuqatiCleaningOutboxTable='CREATE TABLE IF NOT EXISTS cleaning_photo_outbox (photo_id TEXT PRIMARY KEY, driver_id INTEGER NOT NULL, taken_at TEXT NOT NULL, data BLOB NOT NULL)';
Future<void> nuqatiSaveCleaningPhoto(Database db,int driverId,Uint8List bytes,DateTime takenAt) async {
 await db.execute(_nuqatiCleaningOutboxTable);
 final stamp=takenAt.toUtc();
 await db.insert('cleaning_photo_outbox',{'photo_id':'cl_${driverId}_${stamp.microsecondsSinceEpoch}','driver_id':driverId,'taken_at':stamp.toIso8601String(),'data':bytes},conflictAlgorithm:ConflictAlgorithm.ignore);
}
// The waiting photos of one driver, oldest first, without the pictures themselves (each is read alone when it is sent). Photos too old
// to be kept by the server (72 hours) are removed here, whoever took them.
Future<List<Map<String,Object?>>> nuqatiWaitingCleaningPhotos(Database db,int driverId,DateTime now) async {
 await db.execute(_nuqatiCleaningOutboxTable);
 await db.delete('cleaning_photo_outbox',where:'taken_at < ?',whereArgs:[now.toUtc().subtract(nuqatiCleaningKeepFor).toIso8601String()]);
 return db.query('cleaning_photo_outbox',columns:['photo_id','taken_at'],where:'driver_id = ?',whereArgs:[driverId],orderBy:'taken_at ASC');
}
Future<Map<String,int>> nuqatiCountLocalEvents(Database db,int tripId) async {
 final rows=await db.rawQuery('SELECT event_type, COUNT(*) AS n FROM safety_live_events WHERE trip_id = ? GROUP BY event_type',[tripId]);
 final counts={for(final row in rows) (row['event_type'] as String):((row['n'] as num?)?.toInt()??0)};
 final phone=await nuqatiCountPhoneUse(db,tripId);
 if(phone>0)counts[nuqatiPhoneUsePointsKey]=phone;   // 2 points each (nuqatiLocalPenalty)
 final road=await nuqatiCountRoadSpeeding(db,tripId);
 if(road.on>0)counts[nuqatiRoadSpeedingKey]=road.on;   // 2 points each, only when the company's setting is On
 return counts;
}
int nuqatiPointsFromCounts(Map<String,int> counts)=>
 (100-counts.entries.fold<int>(0,(sum,e)=>sum+e.value*nuqatiLocalPenalty(e.key))).clamp(0,100).toInt();
Future<Map<String,dynamic>> nuqatiFinalizeLocalPoints(Database db,int id,DateTime ended) async {
 final counts=await nuqatiCountLocalEvents(db,id);
 final points=nuqatiPointsFromCounts(counts);
 final previous=await db.query('local_score_history',where:'trip_id != ?',whereArgs:[id],orderBy:'ended_at DESC',limit:1);
 final previousPoints=previous.isEmpty?null:(previous.first['points'] as num).toInt();
 await db.insert('local_score_history',{'trip_id':id,'ended_at':ended.toUtc().toIso8601String(),
  'points':points,'event_count':counts.entries.fold<int>(0,(sum,e)=>sum+(nuqatiLocalPenalty(e.key)>0?e.value:0))},conflictAlgorithm:ConflictAlgorithm.replace);
 return {'points':points,'previous':previousPoints,'events':counts.entries.fold<int>(0,(sum,e)=>sum+(nuqatiLocalPenalty(e.key)>0?e.value:0))};
}
String nuqatiLocalProgressMessage(int points,int? previous,String lang){
 if(previous==null)return localizedAlert(lang,'Trip complete: $points/100 points. Keep driving safely.','انتهت الرحلة: $points من 100 نقطة. واصل القيادة الآمنة.','ٹرپ مکمل: $points/100 پوائنٹس۔ محفوظ ڈرائیونگ جاری رکھیں۔');
 final diff=points-previous;
 if(diff>0)return localizedAlert(lang,'Trip: $points/100. Improved by $diff points!','الرحلة: $points من 100. تحسنت بمقدار $diff نقطة!','ٹرپ: $points/100۔ $diff پوائنٹس کی بہتری!');
 if(diff<0)return localizedAlert(lang,'Trip: $points/100. Down by ${-diff} points; keep practising.','الرحلة: $points من 100. تراجعت ${-diff} نقطة؛ واصل التحسن.','ٹرپ: $points/100۔ ${-diff} پوائنٹس کم، مزید مشق کریں۔');
 return localizedAlert(lang,'Trip: $points/100. Consistent driving, keep it up!','الرحلة: $points من 100. أداء ثابت، واصل!','ٹرپ: $points/100۔ مستقل ڈرائیونگ، اسی طرح جاری رکھیں!');
}
Future<void> createNuqatiTrackingChannel() async {
 if(!Platform.isAndroid)return;
 const channel = AndroidNotificationChannel(
  'nuqati_active_trip',
  'Nuqati active trip tracking',
  description: 'Shows when Nuqati is recording an active driving trip',
  importance: Importance.low,
  playSound: false,
  enableVibration: false,
 );
 final notifications = FlutterLocalNotificationsPlugin();
 await notifications.resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>()
     ?.createNotificationChannel(channel);
}

// Persist language so background notifications use the driver's selection.
const nuqatiLanguageKey='nuqati_language';
Future<String> nuqatiLanguage() async => (await nuqatiSecureStorage.read(key:nuqatiLanguageKey))??'en';
String localizedAlert(String lang,String en,String ar,String ur)=>lang=='ar'?ar:lang=='ur'?ur:en;
// The words of a driving warning: the same as the iPhone recorder's notification (ios_native_tracking/NuqatiIOSNativeTracking.swift, emit()).
String nuqatiViolationText(String lang,String kind){
 switch(kind){
  case 'speeding':return localizedAlert(lang,'Speeding detected','تم رصد تجاوز السرعة','رفتار زیادہ ہے');
  case 'excessive_speeding':return localizedAlert(lang,'Excessive speeding','تجاوز شديد للسرعة','بہت زیادہ رفتار');
  case 'harsh_braking':return localizedAlert(lang,'Harsh braking','فرملة حادة','اچانک بریک');
  case 'excessive_harsh_braking':return localizedAlert(lang,'Severe harsh braking','فرملة حادة شديدة','شدید اچانک بریک');
  case 'harsh_acceleration':return localizedAlert(lang,'Harsh acceleration','تسارع حاد','تیز ایکسلریشن');
  case 'excessive_harsh_acceleration':return localizedAlert(lang,'Severe harsh acceleration','تسارع حاد شديد','شدید تیز ایکسلریشن');
  case 'harsh_cornering':return localizedAlert(lang,'Harsh cornering','انعطاف حاد','تیز موڑ');
  default:return localizedAlert(lang,'Driving warning','تنبيه قيادة','ڈرائیونگ انتباہ');
 }
}
// The words of a geofence crossing: the same as the iPhone recorder's notification (NuqatiIOSNativeTracking.swift, zoneText) and the Android
// recorder's. limitKmh above 0: entering a zone faster than its own speed limit.
String nuqatiGeofenceTitle(String lang)=>localizedAlert(lang,'Nuqati geofence','نقاطي - المنطقة الجغرافية','نقاطی - جغرافیائی علاقہ');
String nuqatiGeofenceText(String lang,String name,bool inside,double limitKmh){
 if(limitKmh>0){
  final limit=limitKmh.round();
  return localizedAlert(lang,'Entering $name. Speed limit $limit km/h. Reduce your speed.','دخول منطقة $name. الحد $limit كم/س. يرجى تخفيف السرعة.','$name میں داخل ہو رہے ہیں۔ رفتار کی حد $limit کلومیٹر فی گھنٹہ ہے۔ رفتار کم کریں۔');
 }
 return inside
  ?localizedAlert(lang,'Entered: $name','دخول منطقة: $name','علاقے میں داخل: $name')
  :localizedAlert(lang,'Exited: $name','خروج من منطقة: $name','علاقے سے باہر: $name');
}
Future<bool> trackingPermissionsReady() async {
 if(!await Geolocator.isLocationServiceEnabled())return false;
 final p=await Geolocator.checkPermission();
 // While-in-use permission can support an already-running foreground location
 // service. Background permission is requested separately in the UI.
 return p==LocationPermission.always||p==LocationPermission.whileInUse;
}
final FlutterLocalNotificationsPlugin nuqatiAlerts=FlutterLocalNotificationsPlugin();
Future<void> initializeViolationAlerts({bool requestPermission=true}) async {
 // iOS: initialize() must not open the system notification dialog by itself. main() awaits it before runApp, so the first launch showed a
 // blank screen until the driver answered, and a test or a driver who never answers kept the app from starting. The dialog is requested
 // with the other permissions in checkTrackingRequirements().
 const settings=InitializationSettings(android:AndroidInitializationSettings('ic_bg_service_small'),iOS:DarwinInitializationSettings(requestAlertPermission:false,requestBadgePermission:false,requestSoundPermission:false));
 await nuqatiAlerts.initialize(settings);
 const channel=AndroidNotificationChannel('nuqati_violations_v1','Driving safety warnings',description:'Speeding, braking, acceleration and cornering alerts',importance:Importance.high,playSound:true,enableVibration:true);
 final android=nuqatiAlerts.resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>();
 await android?.createNotificationChannel(channel);
 // The notification the server sends through Google while the app is closed names this channel (backend/app/fcm_logic.py CHANNEL_ID): it must exist before the first one arrives, or Android puts it in a quiet default channel.
 try{await android?.createNotificationChannel(const AndroidNotificationChannel('nuqati_messages_v1','Messages from your company',description:'Announcements, meetings and offers sent by your fleet manager',importance:Importance.high));}catch(e){await nuqatiLog('MESSAGES_CHANNEL_INIT_FAILED',e);}
 if(requestPermission)await android?.requestNotificationsPermission();
}
Future<void> showViolationAlert(String message,int notificationId,{String? title}) async {
 if((await nuqatiSecureStorage.read(key:'nuqati_alerts_enabled'))=='0'){await nuqatiLog('VIOLATION_NOTIFICATION_MUTED');return;}
 await nuqatiLog('VIOLATION_NOTIFICATION_ATTEMPT');
 try {
  final lang=await nuqatiLanguage();
  await nuqatiAlerts.show(notificationId,title??localizedAlert(lang,'Nuqati safety alert','تنبيه سلامة من نقاطي','نقاطی حفاظتی انتباہ'),message,
    const NotificationDetails(android:AndroidNotificationDetails('nuqati_violations_v1','Driving safety warnings',timeoutAfter:nuqatiAlertLifetimeMs,visibility:NotificationVisibility.public,channelDescription:'Speeding, harsh braking and acceleration alerts',importance:Importance.high,priority:Priority.high,playSound:true,enableVibration:true),iOS:DarwinNotificationDetails(presentAlert:true,presentSound:true,interruptionLevel:InterruptionLevel.timeSensitive)));
 }catch(e,s){await nuqatiLog('VIOLATION_NOTIFICATION_FAILED',e,s);}
}
// Messages from the fleet manager. The newest message already announced on this phone is remembered per driver (a second driver on the
// same phone must not inherit the first one's position). The same function runs from the screen (every minute) and from the tracking
// service (every two minutes), so an Android phone shows a notice even when the app is closed, as long as the service is alive (Android has
// no push service behind it yet). An iPhone is told by the server through Apple instead, and an Android phone through Google once the build has
// the Firebase file (driver_push.dart, backend/app/features/push.py, docs/OPERATIONS.md section 16).
// Returns the number of unread messages, or null when the check could not be made.
// Android with push (driver_push.dart): the server's notice "You have a new message" appears at once while the app is closed, under the tag
// 'nuqati-message' (backend/app/fcm_logic.py TAGS). When this check announces the messages themselves, that generic notice is removed.
Future<void> nuqatiClearGenericMessageNotice() async {
 if(!Platform.isAndroid)return;
 try{await nuqatiAlerts.cancel(0,tag:'nuqati-message');}catch(_){}
}
Future<int?> nuqatiCheckInbox(String api) async {
 try {
  final access=await nuqatiValidDriverToken(api);
  if(access==null||access.isEmpty)return null;
  const store=nuqatiSecureStorage;
  final lang=await nuqatiLanguage();
  final cursorKey='nuqati_inbox_notified_id:${await store.read(key:'nuqati_driver_id')??'0'}';
  const channel=AndroidNotificationDetails('nuqati_messages_v1','Messages from your company',channelDescription:'Announcements, meetings and offers sent by your fleet manager',importance:Importance.high,priority:Priority.high);
  return await checkDriverInbox(
   api:HttpDriverInboxApi(api:api,accessToken:()async=>access),
   readCursor:()async=>int.tryParse(await store.read(key:cursorKey)??'')??0,
   writeCursor:(id)=>store.write(key:cursorKey,value:'$id'),
   show:(id,title,body)async{await nuqatiClearGenericMessageNotice();await nuqatiAlerts.show(4000+id%5000,title,body,const NotificationDetails(android:channel));},
   showSummary:(count)async{await nuqatiClearGenericMessageNotice();await nuqatiAlerts.show(3999,localizedAlert(lang,'Nuqati messages','رسائل نقاطي','نقاطی کے پیغامات'),
    localizedAlert(lang,'$count new messages','$count رسائل جديدة','$count نئے پیغامات'),const NotificationDetails(android:channel));},
   now:DateTime.now().toUtc());
 }catch(e,s){await nuqatiLog('INBOX_CHECK_FAILED',e,s);return null;}
}
/// iPhone only. The native recorder owns trips there (startBackgroundTrip does nothing on iOS), so a row of this phone's own table
/// that is still open while the recorder has no trip is a leftover: its end was never copied, or it was made to mirror a trip that
/// the server has since ended. Left alone it blocks sign-out, privacy mode and app updates with "Trip in progress" while the home
/// page says "Waiting for trip". Such a row is closed at its last recorded position (or at its start when it has none), so it goes
/// through the normal upload as a finished trip. Nothing is deleted. Returns how many rows were closed.
Future<int> nuqatiCloseLeftoverIOSTrips() async {
 if(!Platform.isIOS)return 0;
 try{
  final db=await openTrackingDatabase();
  final open=await db.query('local_trips',columns:['local_id','started_at'],where:'ended_at IS NULL');
  if(open.isEmpty)return 0;
  // asked after the rows were read: a trip the recorder starts now is seen here and nothing is touched
  final native=await nuqatiNative.invokeMapMethod<dynamic,dynamic>('status');
  if(native==null||native['active_trip_id']!=null)return 0;
  var closed=0;
  for(final row in open){
   final id=row['local_id'] as int;
   final last=await db.rawQuery('SELECT MAX(captured_at) AS t FROM gps_queue WHERE trip_id=?',[id]);
   final end=(last.isEmpty?null:last.first['t'] as String?)??(row['started_at'] as String?)??DateTime.now().toUtc().toIso8601String();
   final changed=await db.update('local_trips',{'ended_at':end},where:'local_id=? AND ended_at IS NULL',whereArgs:[id]);
   if(changed>0){closed+=changed;await nuqatiLog('IOS_LEFTOVER_TRIP_CLOSED local_id=$id ended_at=$end');}
  }
  return closed;
 }catch(e){await nuqatiLog('IOS_LEFTOVER_TRIP_CHECK_FAILED',e);return 0;}
}
Future<int?> locallyActiveTrip() async {
 final db=await openTrackingDatabase();
 final rows=await db.query('local_trips',where:'ended_at IS NULL AND driver_id=? AND company_id=?',whereArgs:[(await recordingOwner())?['driver_id']??-1,(await recordingOwner())?['company_id']??-1],orderBy:'started_at DESC',limit:1);
 return rows.isEmpty?null:rows.first['local_id'] as int;
}
Future<void> configureTrackingService() async {
 await createNuqatiTrackingChannel();
 final service=FlutterBackgroundService();
 await service.configure(
  androidConfiguration:AndroidConfiguration(
    onStart:nuqatiTrackingEntry,autoStart:false,autoStartOnBoot:true,isForegroundMode:true,
    notificationChannelId:'nuqati_active_trip',initialNotificationTitle:'Nuqati movement monitoring',
    initialNotificationContent:'GPS tracking is active',foregroundServiceNotificationId:2301,
  ),
  iosConfiguration:IosConfiguration(autoStart:false,onForeground:nuqatiTrackingEntry,onBackground:nuqatiIosBackground),
 );
}

// iOS grants a short background-fetch interval, not an indefinitely running
// Dart isolate. CoreLocation records while the UI is suspended.
@pragma('vm:entry-point')
Future<bool> nuqatiIosBackground(ServiceInstance service) async {
 DartPluginRegistrant.ensureInitialized();
 return true;
}

@pragma('vm:entry-point')
void nuqatiTrackingEntry(ServiceInstance service) async {
 DartPluginRegistrant.ensureInitialized();
 await nuqatiLog('SERVICE_ENTRY');
 final Database db;
 try {db=await openTrackingDatabase();await nuqatiLog('SERVICE_DB_OPEN_OK');unawaited(pruneAcknowledgedLocalMetadata(db));}
 catch(e,s){await nuqatiLog('SERVICE_DB_OPEN_FAILED',e,s);rethrow;}
 const secure=nuqatiSecureStorage;
 int? activeTrip;
 StreamSubscription<Position>? locationSub;
 Timer? flushTimer;
 int syncFailureCount=0;
 DateTime? nextSyncAttempt;
 bool serverReachable=true;
 bool connectionProbeBusy=false;


 DateTime? lastSaved;
 DateTime? lastCaptureFixReceivedAt;
 DateTime? lastMonitorFixReceivedAt;
 bool captureRestarting=false;
 bool monitorRestarting=false;
 // Event eligibility requires stable movement; altitude is not a reliable floor detector.
 DateTime? stableDrivingSince;
 DateTime? lastReliableMovementAt;
 Position? stableMovementAnchor;
 Position? previous;
 double? lastHeading;DateTime? lastHeadingAt;
 final Map<String, DateTime> lastCoachingEventAt = <String, DateTime>{};
 // Keep a short sequence of valid GPS *speed* readings for motion detection.
 // Unlike location/odometer sampling, do not reset this on a single poor fix.
 double? previousAlertSpeed;
 DateTime? previousAlertTime;
 DateTime? lastSafetyDiagnosticAt;
 double alertSpeedLimit=100, alertHarshAccel=3, alertHarshBrake=3;
 double alertCorneringMs2=3.5, aggressiveBrakeMs2=4.5, aggressiveAccelMs2=4.5;
 double excessiveSpeedMarginKmh=20; // App coaching only; independent of backend RAG.
 Map<String,dynamic> alertEnabled={'speeding':true,'harsh_acceleration':true,'harsh_braking':true,'harsh_cornering':true};
 List<Map<String,dynamic>> speedZones=[];
 final Set<String> zoneInside=<String>{};
 final Set<String> zoneKnown=<String>{};

 bool flushing=false;
 bool privacy=false;
 StreamSubscription<Position>? monitorSub;
 DateTime? movingSince, stationarySince;
 // Indoor GPS drift guard: only auto-start after sustained, spatially consistent travel.
 // All state stays inside the background location service; no home coordinates are stored.
 final List<Position> candidateMovement=<Position>[];
 const double autoStartMaxAccuracyM=35.0; // Auto-start monitoring; event validation remains <=20 m.
 const double autoStartMinSpeedKmh=10.0;
 const int autoStartMinimumSeconds=5;
 DateTime? lastMotionGateLog;
 Future<void> logMotionGate(String reason, Position p) async {
  final now=DateTime.now().toUtc();
  if(lastMotionGateLog!=null&&now.difference(lastMotionGateLog!).inSeconds<20)return;
  lastMotionGateLog=now;
  await nuqatiLog('MOTION_GATE reason=$reason speed_kmh=${(p.speed*3.6).toStringAsFixed(1)} accuracy_m=${p.accuracy.toStringAsFixed(1)} fix_age_s=${now.difference(p.timestamp.toUtc()).inSeconds} samples=${candidateMovement.length}');
 }

 const double autoStartMinDisplacementM=12.0;
 void resetMovementCandidate(){candidateMovement.clear();movingSince=null;}
 bool confirmsRealTravel(Position p){
  final speedKmh=p.speed.isFinite?p.speed*3.6:0.0;
  final time=p.timestamp.toUtc();
  if(!p.latitude.isFinite||!p.longitude.isFinite||
      !p.accuracy.isFinite||p.accuracy<=0||p.accuracy>15||
      !p.speed.isFinite||speedKmh<=autoStartMinSpeedKmh||speedKmh>180||
      DateTime.now().toUtc().difference(time).inSeconds.abs()>10){
   resetMovementCandidate();unawaited(logMotionGate('INVALID_FIX_OR_SPEED',p));return false;
  }
  if(candidateMovement.isNotEmpty){
   final previous=candidateMovement.last;
   final gap=time.difference(previous.timestamp.toUtc()).inMilliseconds/1000;
   if(gap<=0||gap>8){resetMovementCandidate();}
  }
  candidateMovement.add(p);
  // Limit the amount of GPS data retained in memory to the confirmation window.
  while(candidateMovement.length>2 &&
    time.difference(candidateMovement.first.timestamp.toUtc()).inSeconds>30){
   candidateMovement.removeAt(0);
  }
  if(candidateMovement.length<3){unawaited(logMotionGate('WAITING_FOR_FIXES',p));return false;}
  final start=candidateMovement.first;
  final elapsed=time.difference(start.timestamp.toUtc()).inMilliseconds/1000;
  if(elapsed<autoStartMinimumSeconds){unawaited(logMotionGate('CONFIRMING_DURATION',p));return false;}
  final net=Geolocator.distanceBetween(start.latitude,start.longitude,p.latitude,p.longitude);
  if(net<autoStartMinDisplacementM){unawaited(logMotionGate('INSUFFICIENT_DISPLACEMENT',p));return false;}
  double path=0;int movingSegments=0;
  for(var i=1;i<candidateMovement.length;i++){
   final a=candidateMovement[i-1],b=candidateMovement[i];
   final step=Geolocator.distanceBetween(a.latitude,a.longitude,b.latitude,b.longitude);
   final dt=b.timestamp.toUtc().difference(a.timestamp.toUtc()).inMilliseconds/1000;
   if(dt<=0)return false;
   // Reject GPS teleporting that is inconsistent with reported driving speed.
   final plausibleMeters=((a.speed+b.speed)/2).clamp(0.0,50.0)*dt+15;
   if(step>plausibleMeters){resetMovementCandidate();return false;}
   path+=step;
   // With 1 Hz GPS, 7 m between successive fixes would reject normal
   // 7–25 km/h movement. Use a time-scaled displacement threshold while
   // retaining net travel, duration, speed, accuracy and jump protection.
   if(step>= (1.4*dt).clamp(1.5,7.0))movingSegments++;
  }
  // Indoor GPS drift usually wanders around the same spot, not along a path.
  if(movingSegments<2||path>net*1.8+12){unawaited(logMotionGate('INCONSISTENT_PATH',p));return false;}
  unawaited(nuqatiLog('MOTION_CONFIRMED'));return true;
 }
 bool autoBusy=false;
 Future<void> checkMaintenance() async {
  if(privacy)return;
  try {
   final access=await nuqatiValidDriverToken(api);
   if(access==null||access.isEmpty)return;
   final response=await nuqatiHttpGet(Uri.parse('$api/api/v1/mobile/maintenance-reminders'),headers:{'Authorization':'Bearer $access'});
   if(response.statusCode!=200)return;
   final data=jsonDecode(response.body) as Map;
   for(final item in (data['reminders'] as List? ?? [])){
    final reminder=Map<String,dynamic>.from(item as Map);
    final key='${reminder['cycle_key']}:${reminder['stage']}';
    final seen=await db.query('maintenance_notices',where:'notice_key = ?',whereArgs:[key],limit:1);
    if(seen.isNotEmpty)continue;
    final serviceName={'ENGINE_OIL':'Engine oil','SPARK_PLUGS':'Spark plugs','TRANSMISSION_OIL':'Gear oil','TYRES':'Tyres'}[reminder['service_type']]??'Maintenance';
    final stage=reminder['stage'] as String;
    final distance=(reminder['remaining_km'] as num).abs().round();
    final detail=stage=='DUE'?'Service due now':stage=='1000_OVERDUE'?'Overdue by $distance km':'$distance km remaining';
    final lang=await nuqatiLanguage();
    final localizedService=reminder['service_type']=='TYRES'?localizedAlert(lang,'Tyres','الإطارات','ٹائر'):serviceName;
    final localizedDetail=stage=='DUE'?localizedAlert(lang,'Service due now','الصيانة مستحقة الآن','سروس کا وقت ہو گیا ہے'):stage=='1000_OVERDUE'?localizedAlert(lang,'Service overdue','تأخرت الصيانة','سروس کی مدت گزر گئی'):localizedAlert(lang,'Maintenance reminder','تذكير بالصيانة','سروس کی یاد دہانی');
    await nuqatiAlerts.show(2500+(reminder['schedule_id'] as int)%1000,'$localizedService · ${reminder['plate_number']}','$localizedDetail · $detail',
      const NotificationDetails(android:AndroidNotificationDetails('nuqati_maintenance_v1','Vehicle maintenance reminders',importance:Importance.high,priority:Priority.high)));
    await db.insert('maintenance_notices',{'notice_key':key,'created_at':DateTime.now().toUtc().toIso8601String()},conflictAlgorithm:ConflictAlgorithm.ignore);
   }
  }catch(e,s){await nuqatiLog('MAINTENANCE_CHECK_FAILED',e,s);}
 }
 Future<void> showTripCompleted() async {
  try {
   final lang=await nuqatiLanguage();
   await nuqatiAlerts.show(2304,localizedAlert(lang,'Nuqati trip completed','اكتملت رحلة نقاطي','نقاطی کا سفر مکمل ہوا'),localizedAlert(lang,'Open Nuqati to review your driving score.','افتح نقاطي لمراجعة نتيجة قيادتك.','اپنا ڈرائیونگ اسکور دیکھنے کے لیے نقاطی کھولیں۔'),
    const NotificationDetails(android:AndroidNotificationDetails('nuqati_trip_updates_v1','Trip updates',timeoutAfter:nuqatiAlertLifetimeMs,importance:Importance.high,priority:Priority.high)));
  }catch(e,s){await nuqatiLog('TRIP_COMPLETED_ALERT_FAILED',e,s);}
 }
 Future<String> stableClientTripId(int localId) async {
  final existing=await db.query('trip_client_identity',columns:['client_trip_id'],where:'local_id = ?',whereArgs:[localId],limit:1);
  if(existing.isNotEmpty)return existing.first['client_trip_id'] as String;
  final random=math.Random.secure();
  final bytes=List<int>.generate(16,(_)=>random.nextInt(256));
  bytes[6]=(bytes[6]&0x0f)|0x40;bytes[8]=(bytes[8]&0x3f)|0x80;
  final hex=bytes.map((b)=>b.toRadixString(16).padLeft(2,'0')).join();
  final uuid='${hex.substring(0,8)}-${hex.substring(8,12)}-${hex.substring(12,16)}-${hex.substring(16,20)}-${hex.substring(20)}';
  await db.insert('trip_client_identity',{'local_id':localId,'client_trip_id':'nuqati_$uuid'},conflictAlgorithm:ConflictAlgorithm.ignore);
  final saved=await db.query('trip_client_identity',columns:['client_trip_id'],where:'local_id = ?',whereArgs:[localId],limit:1);
  if(saved.isEmpty)throw StateError('Unable to persist client trip identity');
  return saved.first['client_trip_id'] as String;
 }
 Future<void> flush() async {
  if(flushing || (nextSyncAttempt!=null && DateTime.now().isBefore(nextSyncAttempt!)))return;
  flushing=true;
  try {
   // Whose trips go up: the signed-in driver's (their session), then each earlier driver of this phone who signed out with trips
   // still to upload (their upload pass, which the server accepts only for those earlier trips).
   final access=await nuqatiValidDriverToken(api);
   final signedIn=(access==null||access.isEmpty)?null:await recordingOwner();
   final uploaders=<Map<String,Object>>[];
   if(signedIn!=null)uploaders.add({'driver_id':signedIn['driver_id']!,'company_id':signedIn['company_id']!,'token':access!,'pass':false});
   for(final pass in await nuqatiUploadPasses()){
    if(signedIn!=null&&pass['driver_id']==signedIn['driver_id']&&pass['company_id']==signedIn['company_id'])continue;  // their session covers it
    uploaders.add({'driver_id':pass['driver_id'] as int,'company_id':pass['company_id'] as int,'token':pass['token'] as String,'pass':true});
   }
   if(uploaders.isEmpty){if(access!=null&&access.isNotEmpty)await nuqatiLog('SYNC_BLOCKED_NO_VERIFIED_OWNER');return;}
   await db.execute('CREATE TABLE IF NOT EXISTS safety_event_sync_errors (event_id TEXT PRIMARY KEY, status INTEGER NOT NULL, reason TEXT NOT NULL, recorded_at TEXT NOT NULL)');
   await db.execute('CREATE TABLE IF NOT EXISTS gps_sample_sync_errors (sample_id TEXT PRIMARY KEY, trip_id INTEGER NOT NULL, captured_at TEXT NOT NULL, payload TEXT NOT NULL, status INTEGER NOT NULL, reason TEXT NOT NULL, recorded_at TEXT NOT NULL)');
   await db.execute('CREATE TABLE IF NOT EXISTS admin_deleted_trip_sync_block (local_id INTEGER PRIMARY KEY, blocked_at TEXT NOT NULL)');
   for(final uploader in uploaders){
   final usingPass=uploader['pass']==true;
   final headers={'Content-Type':'application/json','Authorization':'Bearer ${uploader['token']}'};
   final owner={'driver_id':uploader['driver_id'] as int,'company_id':uploader['company_id'] as int};
   final trips=await db.query('local_trips',where:'driver_id=? AND company_id=? AND vehicle_id IS NOT NULL',whereArgs:[owner['driver_id'],owner['company_id']],orderBy:'started_at ASC');
   if(usingPass&&trips.isEmpty){
    await nuqatiDropUploadPass(owner['driver_id']!,owner['company_id']!);
    await nuqatiLog('UPLOAD_PASS_DONE driver=${owner['driver_id']}');
    continue;
   }
   for(final trip in trips){
    final localId=trip['local_id'] as int;
    if((await db.query('admin_deleted_trip_sync_block',where:'local_id=?',whereArgs:[localId],limit:1)).isNotEmpty)continue;
    // A trip recorded on a car the driver has since handed back is uploaded too: the server checks the handover records.
    if(!usingPass){
     final current=await recordingOwner();
     if(current==null||current['driver_id']!=owner['driver_id']||current['company_id']!=owner['company_id'])return;
    }
    final clientTripId=await stableClientTripId(localId);
    int? remoteId=trip['remote_id'] as int?;
    if(remoteId==null){
     final r=await nuqatiHttpPost(Uri.parse('$api/api/v1/mobile/trips/start'),headers:headers,body:jsonEncode({'client_trip_id':clientTripId,'started_at':trip['started_at'],'recorded_driver_id':trip['driver_id'],'recorded_company_id':trip['company_id'],'recorded_vehicle_id':trip['vehicle_id'],'passenger':await nuqatiPassengerForTrip(db,localId)}));
     if(r.statusCode==410){
      await db.insert('admin_deleted_trip_sync_block',{'local_id':localId,'blocked_at':DateTime.now().toUtc().toIso8601String()},conflictAlgorithm:ConflictAlgorithm.replace);
      await nuqatiLog('TRIP_ADMIN_DELETED_UPLOAD_BLOCKED local_trip=$localId');
      continue; // Preserve local history; stop all retry uploads for this deleted trip.
     }
     if(usingPass&&r.statusCode==401){
      // The pass expired or was revoked (account disabled or its sign-in reset): the trips stay on the phone.
      await nuqatiDropUploadPass(owner['driver_id']!,owner['company_id']!);
      await nuqatiLog('UPLOAD_PASS_REFUSED driver=${owner['driver_id']}; trips kept on the phone');
      break;
     }
     if(r.statusCode==403||r.statusCode==409){
      // Manual review (no handover record for the car it was recorded on) or outside the pass: keep it, go on with the others.
      await nuqatiLog('SYNC_TRIP_START_NEEDS_REVIEW local_trip=$localId status=${r.statusCode} response=${r.body.length>200?r.body.substring(0,200):r.body}');
      continue;
     }
     if(r.statusCode<200||r.statusCode>=300){await nuqatiLog('SYNC_HTTP_ERROR stage=trip_start status=${r.statusCode}');return;}
     final data=jsonDecode(r.body) as Map;
     remoteId=(data['trip_id'] as num).toInt();
     final allocated=(data['trip_number'] as num?)?.toInt();
     await db.update('local_trips',{'remote_id':remoteId,'trip_number':allocated},where:'local_id = ?',whereArgs:[localId]);
     await nuqatiLog('SYNC_TRIP_ALLOCATED local_trip=$localId remote_trip=$remoteId trip_number=$allocated');
     if(trip['ended_at']!=null){
      // Tell the server at once that it ended, so it does not hold the car while its points upload.
      try{await nuqatiHttpPost(Uri.parse('$api/api/v1/mobile/trips/$remoteId/ended'),headers:headers,body:jsonEncode({'ended_at':trip['ended_at']}));}
      catch(e){await nuqatiLog('SYNC_TRIP_ENDED_NOT_REPORTED local_trip=$localId',e);}
     }
    }
    bool failed=false;
    // The whole GPS backlog now, batch after batch (up to two minutes per sync), instead of 100 samples per sync: an offline trip
    // is finished, and the odometer moves, soon after the phone reconnects. Oldest first, as the server requires.
    final gpsUntil=DateTime.now().add(const Duration(seconds:120));
    while(!failed){
    final rows=await db.query('gps_queue',where:'trip_id = ?',whereArgs:[localId],orderBy:'captured_at ASC, sample_id ASC',limit:nuqatiBulkSamplesSupported?nuqatiBulkSamplesMax:100);
    if(rows.isEmpty)break;
    final answers=nuqatiBulkSamplesSupported?await nuqatiUploadSampleBatch(api,headers,remoteId!,rows,localId):null;
    for(var index=0;index<rows.length;index++){
     final row=rows[index];
     if(answers!=null&&index>=answers.length)break;  // a trip-level answer covers the first sample only; the rest stay queued
     final r=answers!=null?answers[index]:await nuqatiHttpPost(Uri.parse('$api/api/v1/mobile/trips/$remoteId/sample'),headers:headers,body:row['payload'] as String);
     if(r.statusCode<200||r.statusCode>=300){
      final responseDetail=r.body.length>350?r.body.substring(0,350):r.body;
      await nuqatiLog('SYNC_HTTP_ERROR stage=gps_sample status=${r.statusCode} local_trip=$localId remote_trip=$remoteId sample_id=${row['sample_id']} response=$responseDetail');
      final knownNonRetryableGpsSample =
          nuqatiIsValidationRefusal(r.statusCode,r.body) ||
          (r.statusCode==422 && (
            r.body.contains('GPS capture time outside accepted range') ||
            r.body.contains('GPS capture time outside completed trip interval') ||
            r.body.contains('GPS sample older than latest accepted sample'))) ||
          (r.statusCode==429 && r.body.contains('Sample interval must be at least 0.7 seconds'));
      if(knownNonRetryableGpsSample){
       await db.transaction((txn) async {
        await txn.insert('gps_sample_sync_errors',{'sample_id':row['sample_id'],'trip_id':localId,'captured_at':row['captured_at'],'payload':row['payload'],'status':r.statusCode,'reason':responseDetail,'recorded_at':DateTime.now().toUtc().toIso8601String()},conflictAlgorithm:ConflictAlgorithm.replace);
        await txn.delete('gps_queue',where:'sample_id = ?',whereArgs:[row['sample_id']]);
       });
       await nuqatiLog('SYNC_GPS_QUARANTINED status=${r.statusCode} local_trip=$localId remote_trip=$remoteId sample_id=${row['sample_id']} captured_at=${row['captured_at']} reason=$responseDetail');
       continue;
      }
      if(r.statusCode==404){
       // Never discard GPS points or invent a new trip when a server trip is missing/closed.
       // Re-query the idempotent client-trip mapping to detect stale local remote IDs.
       try{
        final verify=await nuqatiHttpPost(Uri.parse('$api/api/v1/mobile/trips/start'),headers:headers,
         body:jsonEncode({'client_trip_id':clientTripId,'started_at':trip['started_at'],'recorded_driver_id':trip['driver_id'],'recorded_company_id':trip['company_id'],'recorded_vehicle_id':trip['vehicle_id']}));
        if(verify.statusCode>=200&&verify.statusCode<300){
         final mapped=jsonDecode(verify.body);
         final mappedId=(mapped is Map?mapped['trip_id']:null);
         if(mappedId is num && mappedId.toInt()!=remoteId){
          // Mapping is server-authoritative. Keep all queued records and replay by stable sample_id.
          await db.update('local_trips',{'remote_id':mappedId.toInt(),'trip_number':(mapped is Map && mapped['trip_number'] is num)?(mapped['trip_number'] as num).toInt():null},where:'local_id = ?',whereArgs:[localId]);
          await nuqatiLog('SYNC_TRIP_MAPPING_REPAIRED local_trip=$localId old_remote=$remoteId new_remote=${mappedId.toInt()}');
         }else{
          await nuqatiLog('SYNC_TRIP_MAPPING_UNCHANGED local_trip=$localId remote_trip=$remoteId; verify backend trip status (may be completed)');
         }
        }else if(verify.statusCode==410){
         await db.insert('admin_deleted_trip_sync_block',{'local_id':localId,'blocked_at':DateTime.now().toUtc().toIso8601String()},conflictAlgorithm:ConflictAlgorithm.replace);
         await nuqatiLog('TRIP_ADMIN_DELETED_UPLOAD_BLOCKED local_trip=$localId');
        }else{
         final detail=verify.body.length>250?verify.body.substring(0,250):verify.body;
         await nuqatiLog('SYNC_TRIP_MAPPING_VERIFY_FAILED local_trip=$localId status=${verify.statusCode} response=$detail');
        }
       }catch(e){await nuqatiLog('SYNC_TRIP_MAPPING_VERIFY_UNAVAILABLE local_trip=$localId',e);}
      }
      // Back off on 404 to avoid retry storms while preserving every unsent point.
      if(r.statusCode==404){
       syncFailureCount=math.min(syncFailureCount+1,8);
       nextSyncAttempt=DateTime.now().add(Duration(seconds:math.min(300,15*(1<<math.min(syncFailureCount-1,5)))));
      }
      failed=true;break;
     }
     final data=jsonDecode(r.body);
     if(data is Map && data['accepted']==false && data['reason']=='GPS accuracy worse than 50m'){
      await db.transaction((txn) async {
       await txn.insert('gps_sample_sync_errors',{'sample_id':row['sample_id'],'trip_id':localId,'captured_at':row['captured_at'],'payload':row['payload'],'status':r.statusCode,'reason':data['reason'],'recorded_at':DateTime.now().toUtc().toIso8601String()},conflictAlgorithm:ConflictAlgorithm.replace);
       await txn.delete('gps_queue',where:'sample_id = ?',whereArgs:[row['sample_id']]);
      });
      await nuqatiLog('SYNC_GPS_QUARANTINED_ACCURACY local_trip=$localId sample_id=${row['sample_id']}');
      continue;
     }
     if(data is! Map||data['accepted']!=true){failed=true;break;}
     if(data['filtered_short_interval']==true){
      await nuqatiLog('SYNC_GPS_SHORT_INTERVAL_FILTERED local_trip=$localId remote_trip=$remoteId sample_id=${row['sample_id']}');
     }
     if(data['historical']==true){
      await nuqatiLog('SYNC_HISTORICAL_GPS_ACCEPTED local_trip=$localId remote_trip=$remoteId sample_id=${row['sample_id']}');
     }
     await db.delete('gps_queue',where:'sample_id = ?',whereArgs:[row['sample_id']]);
    }
    if(answers!=null&&answers.length<rows.length&&!failed)failed=true;  // defensive: never loop on a partial answer
    if(failed||DateTime.now().isAfter(gpsUntil))break;
    }
    if(failed)break;
    final outstandingGps=Sqflite.firstIntValue(await db.rawQuery('SELECT COUNT(*) FROM gps_queue WHERE trip_id=?',[localId]))??0;
    if(outstandingGps>0){
     // Offline backlog: another flush will upload the next GPS batch first.
     // Otherwise events ahead of their GPS anchors are rejected with 422 and quarantined.
     await nuqatiLog('SYNC_EVENTS_WAIT_FOR_GPS local_trip=$localId remaining_samples=$outstandingGps');
     continue;
    }
    // All available GPS anchors are committed; now upload local safety events.
    // Previously quarantined 'anchor missing' and wrong-nearest-fix incidents
    // deserve a single replay after the GPS backlog is fully on the server.
    // A retry marker prevents endless upload loops if the GPS fix was genuinely lost.
    await db.execute('CREATE TABLE IF NOT EXISTS safety_event_gps_replay_attempts (event_id TEXT PRIMARY KEY)');
    final replayable=await db.rawQuery('''SELECT x.event_id FROM safety_event_sync_errors x
     JOIN safety_live_events e ON e.event_id=x.event_id
     LEFT JOIN safety_event_gps_replay_attempts a ON a.event_id=x.event_id
     WHERE e.trip_id=? AND x.status=422 AND a.event_id IS NULL
       AND (x.reason LIKE '%GPS_ANCHOR_MISSING%' OR x.reason LIKE '%Cornering below minimum speed%')''',[localId]);
    for(final old in replayable){
     final eventId=old['event_id'] as String;
     await db.transaction((txn) async {
      await txn.insert('safety_event_gps_replay_attempts',{'event_id':eventId},conflictAlgorithm:ConflictAlgorithm.ignore);
      await txn.delete('safety_event_sync_errors',where:'event_id=?',whereArgs:[eventId]);
     });
     await nuqatiLog('SAFETY_EVENT_GPS_REPLAY_ONCE local_trip=$localId event_id=$eventId');
    }
    // Keep each row until the server acknowledges its stable event_id.
    await db.execute('CREATE TABLE IF NOT EXISTS safety_event_receipts (event_id TEXT PRIMARY KEY)');
    final pendingEvents=await db.rawQuery('SELECT e.* FROM safety_live_events e LEFT JOIN safety_event_receipts r ON r.event_id=e.event_id LEFT JOIN safety_event_sync_errors x ON x.event_id=e.event_id WHERE e.trip_id=? AND r.event_id IS NULL AND x.event_id IS NULL ORDER BY e.recorded_at ASC LIMIT 500',[localId]);
    for(final event in pendingEvents){
     final r=await nuqatiHttpPost(Uri.parse('$api/api/v1/mobile/trips/$remoteId/safety-event'),headers:headers,
       body:jsonEncode({'event_id':event['event_id'],'event_type':event['event_type'],
        'recorded_at':event['recorded_at'],'value':event['value']}));
     if(r.statusCode<200||r.statusCode>=300){
      final reason=r.body.length>350?r.body.substring(0,350):r.body;
      await nuqatiLog('SAFETY_EVENT_SYNC_REJECTED status=${r.statusCode} type=${event['event_type']} event_id=${event['event_id']} reason=$reason');
      if(r.statusCode==400||r.statusCode==404||r.statusCode==409||r.statusCode==422){
       // A permanent validation error must not repeatedly block the queue.
       // Retain the original event locally for audit and later repair.
       await db.insert('safety_event_sync_errors',{'event_id':event['event_id'],'status':r.statusCode,'reason':reason,'recorded_at':DateTime.now().toUtc().toIso8601String()},conflictAlgorithm:ConflictAlgorithm.replace);
       continue;
      }
      failed=true;break;
     }
     final ack=jsonDecode(r.body);
     if(ack is! Map||ack['accepted']!=true){failed=true;break;}
     // Preserve on-device counts, but mark uploaded records to avoid repeated sends.
     await db.insert('safety_event_receipts',{'event_id':event['event_id']},conflictAlgorithm:ConflictAlgorithm.ignore);
    }
    if(failed)break;
    final unacked=Sqflite.firstIntValue(await db.rawQuery('SELECT COUNT(*) FROM safety_live_events e LEFT JOIN safety_event_receipts r ON r.event_id=e.event_id LEFT JOIN safety_event_sync_errors x ON x.event_id=e.event_id WHERE e.trip_id=? AND r.event_id IS NULL AND x.event_id IS NULL',[localId]))??0;
    if(unacked>0)break;
    final remaining=Sqflite.firstIntValue(await db.rawQuery('SELECT COUNT(*) FROM gps_queue WHERE trip_id = ?',[localId]))??0;
    if(remaining>0)break;
    if(trip['ended_at']!=null){
     // "passenger" is how the trip ended up on this phone: the driver may have pressed the button at any time during it.
     final asPassenger=await nuqatiPassengerForTrip(db,localId);
     final r=await nuqatiHttpPost(Uri.parse('$api/api/v1/mobile/trips/$remoteId/finish'),headers:headers,body:jsonEncode({'ended_at':trip['ended_at'],'passenger':asPassenger}));
     if(r.statusCode<200||r.statusCode>=300){await nuqatiLog('SYNC_HTTP_ERROR stage=trip_finish status=${r.statusCode}');return;}
     await nuqatiPassengerTripUploaded(db,localId,remoteId,asPassenger);
     // Persist the receipt before removing the queue row; native history remains on disk.
     // Import and completion use transactions so a concurrent importer cannot resurrect it.
     await db.transaction((txn) async {
      await txn.insert('completed_trip_uploads',{'local_id':localId,'remote_id':remoteId,'client_trip_id':clientTripId,'ended_at':trip['ended_at']},conflictAlgorithm:ConflictAlgorithm.replace);
      await txn.delete('local_trips',where:'local_id = ?',whereArgs:[localId]);
     });await secure.delete(key:'nuqati_live_distance_$localId');service.invoke('officialTripSynced',{'trip_id':remoteId});
     // Keep recent live-coaching history briefly for UI; older acknowledged trips are pruned.
     unawaited(pruneAcknowledgedLocalMetadata(db));
    }
   }
   }
   syncFailureCount=0;nextSyncAttempt=null;
  }catch(e,s){
   syncFailureCount=math.min(syncFailureCount+1,8);
   final delay=math.min(300,15*(1<<math.min(syncFailureCount-1,5))+math.Random().nextInt(8));
   nextSyncAttempt=DateTime.now().add(Duration(seconds:delay));
   await nuqatiLog('SYNC_DEFERRED retry_in_s=$delay failure_count=$syncFailureCount',e,s);
  }
  finally{flushing=false;}
 }
 double capturedTripKm=0; Position? distanceFix; DateTime? distanceFixAt;
 DateTime? lastDistancePersistedAt,lastDistancePublishedAt;
 void publishLiveDistance(){if(activeTrip!=null){lastDistancePublishedAt=DateTime.now().toUtc();service.invoke('liveDistance',{'trip_id':activeTrip,'km':capturedTripKm});}}
 service.on('liveDistanceRequest').listen((_)=>publishLiveDistance());
 Future<void> stopCapture() async {
  await locationSub?.cancel();locationSub=null;lastCaptureFixReceivedAt=null;stableDrivingSince=null;lastReliableMovementAt=null;stableMovementAnchor=null;
  // Commit the last distance estimate before clearing capture state.
  if(activeTrip!=null){try{await secure.write(key:'nuqati_live_distance_$activeTrip',value:capturedTripKm.toString());}catch(e){await nuqatiLog('DISTANCE_CACHE_SAVE_FAILED',e);}}
  flushTimer?.cancel();flushTimer=null;
  activeTrip=null;capturedTripKm=0;distanceFix=null;distanceFixAt=null;lastDistancePersistedAt=null;lastDistancePublishedAt=null;lastSaved=null;previous=null;lastHeading=null;lastHeadingAt=null;previousAlertSpeed=null;previousAlertTime=null;lastCoachingEventAt.clear();
 }
 Future<void> startCapture(int id) async {
  if(await secure.read(key:'nuqati_native_primary')=='1')return;
  if(activeTrip==id && locationSub!=null)return;
  await nuqatiLog('START_CAPTURE trip=$id');
  await stopCapture();zoneInside.clear();zoneKnown.clear();activeTrip=id;try{capturedTripKm=double.tryParse(await secure.read(key:'nuqati_live_distance_$id')??'')??0;}catch(_){capturedTripKm=0;}lastDistancePersistedAt=DateTime.now().toUtc();publishLiveDistance();
  try {
   final raw=await secure.read(key:'nuqati_driving_policy');
   if(raw!=null){
    final policy=Map<String,dynamic>.from(jsonDecode(raw) as Map);
    final ownCompany=await secure.read(key:'nuqati_driver_company_id');
    if(ownCompany==null||policy['company_id']?.toString()!=ownCompany)throw StateError('Company policy identity does not match');
    alertSpeedLimit=(policy['speeding_kmh'] as num?)?.toDouble()??100;
    alertHarshAccel=(policy['harsh_accel_ms2'] as num?)?.toDouble()??3;
    alertHarshBrake=(policy['harsh_brake_ms2'] as num?)?.toDouble()??3;
    excessiveSpeedMarginKmh=(policy['excessive_speed_margin_kmh'] as num?)?.toDouble()??20;
    alertCorneringMs2=((policy['phase4'] as Map?)?['cornering_ms2'] as num?)?.toDouble()??3.5;
    aggressiveBrakeMs2=(policy['aggressive_brake_ms2'] as num?)?.toDouble()??alertHarshBrake*1.5;
    aggressiveAccelMs2=(policy['aggressive_accel_ms2'] as num?)?.toDouble()??alertHarshAccel*1.5;
    if(policy['enabled'] is Map)alertEnabled=Map<String,dynamic>.from(policy['enabled'] as Map);
    final rawZones=policy['geofence_speed_zones'];
    speedZones=rawZones is List?rawZones.whereType<Map>().map((z)=>Map<String,dynamic>.from(z)).toList():[];
    final version=policy['policy_version']?.toString();
    if(version!=null)service.invoke('policyApplied',{'version':version,'applied':true});
    await nuqatiLog('COMPANY_POLICY_APPLIED version=$version');
   }
  }catch(e,s){await nuqatiLog('ALERT_POLICY_LOAD_FAILED',e,s);}
  if(!await trackingPermissionsReady()){await nuqatiLog('CAPTURE_BLOCKED_LOCATION_PERMISSION trip=$id');activeTrip=null;service.invoke('trackingError',{'reason':'location_permission'});return;}
  try{await initializeViolationAlerts(requestPermission:false);}catch(e){await nuqatiLog('NOTIFICATION_INIT_FAILED_TRACKING_CONTINUES',e);}
  if(service is AndroidServiceInstance){
   try{service.setAsForegroundService();service.setForegroundNotificationInfo(title:'Nuqati trip #$id',content:'Recording GPS and syncing offline samples');}
   catch(e){await nuqatiLog('TRACKING_NOTIFICATION_FAILED_GPS_CONTINUES',e);}
  }
  locationSub=Geolocator.getPositionStream(locationSettings:AndroidSettings(
    accuracy:LocationAccuracy.bestForNavigation,distanceFilter:0,
    intervalDuration:Duration(seconds:2),
  )).listen((fix) async {
    if(activeTrip!=id)return;
    lastCaptureFixReceivedAt=DateTime.now().toUtc();
    if(!fix.accuracy.isFinite||fix.accuracy<=0||fix.accuracy>50)return;
    final at=fix.timestamp.toUtc();
    if(lastSaved!=null && at.difference(lastSaved!).inMilliseconds<700)return;
    if(DateTime.now().toUtc().difference(at).inSeconds>15)return;
    double accel=0;
    if(previous!=null&&lastSaved!=null){
      final dt=at.difference(lastSaved!).inMilliseconds/1000;
      if(dt>0)accel=((fix.speed-previous!.speed)/dt).clamp(-30.0,30.0).toDouble();
    }
    // Live display distance only: never commit mileage to vehicle DB here.
    // Require trustworthy GPS, plausible speed, and continuous timestamp sequence.
    if(fix.accuracy.isFinite&&fix.accuracy<=20&&fix.speed.isFinite&&fix.speed>=0){
     if(distanceFix!=null&&distanceFixAt!=null){
      final seconds=at.difference(distanceFixAt!).inMilliseconds/1000;
      if(seconds>0&&seconds<=90){
       final metres=Geolocator.distanceBetween(distanceFix!.latitude,distanceFix!.longitude,fix.latitude,fix.longitude);
       final plausible=(fix.speed+distanceFix!.speed).clamp(0.0,100.0)/2*seconds+15;
       if(fix.speed>=2.0&&distanceFix!.speed>=2.0&&metres>=5&&metres<=plausible&&metres<=seconds*50){
        capturedTripKm+=metres/1000;
        // Keystore writes are expensive. Limit to ~once/10s; always save on trip stop.
        if(lastDistancePersistedAt==null||at.difference(lastDistancePersistedAt!).inSeconds>=10){
         lastDistancePersistedAt=at;
         unawaited(secure.write(key:'nuqati_live_distance_$id',value:capturedTripKm.toString()).catchError((Object e){nuqatiLog('DISTANCE_CACHE_SAVE_FAILED',e);}));
        }
        if(lastDistancePublishedAt==null||at.difference(lastDistancePublishedAt!).inSeconds>=3)publishLiveDistance();
       }
      }
     }
     distanceFix=fix;distanceFixAt=at;
    }else{distanceFix=null;distanceFixAt=null;}
    final sampleId='${id}_${at.microsecondsSinceEpoch}';
    final payload=jsonEncode({
      'sample_id':sampleId,'captured_at':at.toIso8601String(),
      'latitude':fix.latitude,'longitude':fix.longitude,'accuracy_m':fix.accuracy,
      'speed_kmh':(fix.speed.isFinite&&fix.speed>0?fix.speed*3.6:0.0).clamp(0.0,350.0),
      'acceleration_ms2':accel,'gps_age_seconds':0.0,
    });
    try{
      await db.insert('gps_queue',{'sample_id':sampleId,'trip_id':id,
        'captured_at':at.toIso8601String(),'payload':payload},
        conflictAlgorithm:ConflictAlgorithm.ignore);
      lastSaved=at;previous=fix;
      final speed=fix.speed.isFinite&&fix.speed>0?fix.speed*3.6:0.0;
      // Reject stationary indoor GPS jumps before evaluating ANY safety event.
      // Altitude alone cannot identify a first/second floor or ground elevation.
      final reliableFix=fix.accuracy<=15 && fix.speedAccuracy.isFinite &&
          fix.speedAccuracy>=0 && fix.speedAccuracy<=2.5 && speed<=180;
      if(!reliableFix){
        stableDrivingSince=null;stableMovementAnchor=null;
      }else if(speed>=7){
        stableDrivingSince??=at;
        stableMovementAnchor??=fix;
        final travelled=Geolocator.distanceBetween(stableMovementAnchor!.latitude,
            stableMovementAnchor!.longitude,fix.latitude,fix.longitude);
        if(travelled>=30)lastReliableMovementAt=at;
      }else if(lastReliableMovementAt==null ||
          at.difference(lastReliableMovementAt!).inSeconds>20){
        stableDrivingSince=null;stableMovementAnchor=null;
      }
      final confirmedDriving=reliableFix && stableDrivingSince!=null &&
          at.difference(stableDrivingSince!).inSeconds>=15 &&
          lastReliableMovementAt!=null &&
          at.difference(lastReliableMovementAt!).inSeconds<=20;
      // Compare consecutive captured GPS speeds using the original 1–12 second window.
      final dt=previousAlertTime==null?0.0:
          at.difference(previousAlertTime!).inMilliseconds/1000;
      final validMotionPair=dt>=1&&dt<=12&&previousAlertSpeed!=null;
      final accelKmhS=validMotionPair?(speed-previousAlertSpeed!)/dt:0.0;
      previousAlertSpeed=speed;
      previousAlertTime=at;
      // Periodic, location-free diagnostics distinguish GPS quality, thresholds and no detections.
      if(lastSafetyDiagnosticAt==null||at.difference(lastSafetyDiagnosticAt!).inSeconds>=15){
        lastSafetyDiagnosticAt=at;
        unawaited(nuqatiLog('SAFETY_MONITOR speed_kmh=${speed.toStringAsFixed(1)} gps_accuracy_m=${fix.accuracy.toStringAsFixed(1)} gps_speed_accuracy_ms=${fix.speedAccuracy.toStringAsFixed(1)} motion_pair=$validMotionPair window_s=${dt.toStringAsFixed(2)} accel_kmh_s=${accelKmhS.toStringAsFixed(2)} brake_threshold_kmh_s=${(alertHarshBrake*3.6).toStringAsFixed(2)} acceleration_threshold_kmh_s=${(alertHarshAccel*3.6).toStringAsFixed(2)} enabled_brake=${alertEnabled['harsh_braking']} enabled_accel=${alertEnabled['harsh_acceleration']}'));
      }
      // GPS heading is noisy at low speed; require >=20 km/h, accurate fix,
      // 1-5 seconds between fixes, and >=18 degrees/second heading change.
      bool cornering=false;
      double lateralCornering=0;
      if(speed>=20&&fix.heading.isFinite&&fix.heading>=0&&fix.accuracy<=20){
       if(lastHeading!=null&&lastHeadingAt!=null){
        final seconds=at.difference(lastHeadingAt!).inMilliseconds/1000;
        final diff=((fix.heading-lastHeading!+540)%360)-180;
        lateralCornering=(speed/3.6)*(diff.abs()*math.pi/180)/seconds.clamp(0.001,1000);
        cornering=seconds>=0.7&&seconds<=5&&lateralCornering>=alertCorneringMs2;
       }
       lastHeading=fix.heading;lastHeadingAt=at;
      }else{lastHeading=null;lastHeadingAt=null;}
      // Zone-entry speed advisory, independently of normal violation scoring.
      // Two accurate consecutive fixes are required before interpreting a boundary crossing.
      if(fix.accuracy.isFinite && fix.accuracy>0 && fix.accuracy<=20 &&
         fix.speed.isFinite && fix.speed>=0 && speed<=200){
        for(final zone in speedZones){
          try{
            final zoneId=zone['id']?.toString()??'';
            final limit=(zone['speed_limit_kmh'] as num?)?.toDouble();
            if(limit==null)continue;
            final inside=nuqatiZoneContains(zone,fix.latitude,fix.longitude);
            if(zoneKnown.contains(zoneId) && !zoneInside.contains(zoneId) && inside && speed>limit){
              final lang=await nuqatiLanguage();
              final name=zone['name']?.toString()??'Geofence';
              final message=localizedAlert(lang,
                'Entering $name. Speed limit ${limit.round()} km/h. Reduce your speed.',
                'دخول منطقة $name. الحد ${limit.round()} كم/س. يرجى تخفيف السرعة.',
                '$name میں داخل ہو رہے ہیں۔ رفتار کی حد ${limit.round()} کلومیٹر فی گھنٹہ ہے۔ رفتار کم کریں۔');
              await showViolationAlert(message,2404);
              await nuqatiLog('GEOFENCE_SPEED_ENTRY_ALERT zone=$zoneId speed=$speed limit=$limit');
            }
            zoneKnown.add(zoneId);
            if(inside){zoneInside.add(zoneId);}else{zoneInside.remove(zoneId);}
          }catch(e){await nuqatiLog('GEOFENCE_ZONE_EVALUATION_FAILED',e);}
        }
      }
      // Evaluate each event type independently; speeding must not suppress braking.
      // The company's thresholds remain authoritative for on-device coaching.
      final brakeCandidate=confirmedDriving&&validMotionPair&&accelKmhS<0&&-accelKmhS+1e-9>=alertHarshBrake*3.6;
      final accelCandidate=confirmedDriving&&validMotionPair&&accelKmhS>0&&accelKmhS+1e-9>=alertHarshAccel*3.6;
      final speedCandidate=confirmedDriving&&fix.accuracy.isFinite&&fix.accuracy>0&&fix.accuracy<=25&&speed>alertSpeedLimit;
      // Severe event is classified INSTEAD of its normal type to avoid two deductions.
      final brakeKind=brakeCandidate?(accelKmhS < -aggressiveBrakeMs2*3.6?'excessive_harsh_braking':'harsh_braking'):null;
      final accelKind=accelCandidate?(accelKmhS > aggressiveAccelMs2*3.6?'excessive_harsh_acceleration':'harsh_acceleration'):null;
      final speedKind=speedCandidate?(speed>alertSpeedLimit+excessiveSpeedMarginKmh?'excessive_speeding':'speeding'):null;
      final List<String> candidates=<String>[
        if(alertEnabled['harsh_braking']!=false&&brakeKind!=null)brakeKind,
        if(alertEnabled['harsh_acceleration']!=false&&accelKind!=null)accelKind,
        if(confirmedDriving&&alertEnabled['harsh_cornering']!=false&&cornering)'harsh_cornering',
        if(alertEnabled['speeding']!=false&&speedKind!=null)speedKind,
      ];
      final qualifying=<String>[];
      for(final candidate in candidates){
        final cooldownKey=candidate.replaceFirst('excessive_','');
        final last=lastCoachingEventAt[cooldownKey];
        if(last==null||at.difference(last).inMilliseconds>=12000){
          qualifying.add(candidate);
        }
      }
      for(final kind in qualifying){
        final lang=await nuqatiLanguage();
        final message=switch(kind){
          'excessive_harsh_braking'=>localizedAlert(lang,'Excessive harsh braking!','فرملة شديدة جداً!','انتہائی سخت بریک!'),
          'excessive_harsh_acceleration'=>localizedAlert(lang,'Excessive harsh acceleration!','تسارع شديد جداً!','انتہائی تیز ایکسلریشن!'),
          'excessive_speeding'=>localizedAlert(lang,'Excessive speeding! Slow down.','تجاوز سرعة شديد! خفف سرعتك.','بہت زیادہ رفتار! رفتار کم کریں۔'),
          'harsh_braking'=>localizedAlert(lang,'Harsh braking detected. Drive safely.','تم رصد فرملة حادة. قُد بحذر.','اچانک بریک لگائی گئی۔ احتیاط سے چلائیں۔'),
          'harsh_acceleration'=>localizedAlert(lang,'Harsh acceleration detected.','تم رصد تسارع حاد.','تیز ایکسلریشن کا پتہ چلا۔'),
          'harsh_cornering'=>localizedAlert(lang,'Harsh cornering detected. Slow down.','تم رصد انعطاف حاد. خفف السرعة.','تیز موڑ کا پتہ چلا۔ رفتار کم کریں۔'),
          _=>localizedAlert(lang,'Speeding! Reduce your speed.','تجاوز السرعة! خفف سرعتك.','رفتار زیادہ ہے! رفتار کم کریں۔'),
        };
        final eventId='${id}_${at.microsecondsSinceEpoch}_$kind';
        // Count only if the local event is durably stored. Official backend
        // Flexible RAG scoring is intentionally unaffected.
        try {
          await db.insert('safety_live_events',{'event_id':eventId,'trip_id':id,'event_type':kind,'recorded_at':at.toIso8601String(),
            'value':kind.contains('braking')?-accelKmhS/3.6:kind.contains('acceleration')?accelKmhS/3.6:kind=='harsh_cornering'?lateralCornering:speed},conflictAlgorithm:ConflictAlgorithm.ignore);
          lastCoachingEventAt[kind.replaceFirst('excessive_','')]=at;
          service.invoke('driverSafetyEvent',{'trip_id':id,'type':kind,'event_id':eventId,'at':at.toIso8601String()});
          // Separate notification IDs prevent a subsequent speeding alert from
          // replacing a braking/acceleration notification in Android's tray.
          final notificationId=switch(kind){
            'harsh_braking'||'excessive_harsh_braking'=>2305,
            'harsh_acceleration'||'excessive_harsh_acceleration'=>2306,
            'harsh_cornering'=>2307,
            _=>2302,
          };
          unawaited(showViolationAlert(message,notificationId));
          await nuqatiLog('LIVE_COACHING_EVENT_SAVED type=$kind trip=$id');
        }catch(e,s){await nuqatiLog('LOCAL_SAFETY_EVENT_SAVE_FAILED',e,s);}
      }
      if(lastSafetyDiagnosticAt!=null&&at==lastSafetyDiagnosticAt){
        // This line deliberately never logs coordinates or account credentials.
        unawaited(nuqatiLog('SAFETY_DECISION motion_pair=$validMotionPair braking=$brakeCandidate acceleration=$accelCandidate speed=$speedCandidate candidates=${candidates.join(',')} qualifying=${qualifying.join(',')}')); 
      }
    }catch(e,s){await nuqatiLog('GPS_DB_INSERT_FAILED',e,s);}
  },onError:(Object e,StackTrace st) async {
    await nuqatiLog('LOCATION_STREAM_ERROR',e,st);
    // Never close the trip or discard its offline queue on a provider error.
    await locationSub?.cancel();locationSub=null;lastCaptureFixReceivedAt=null;
    service.invoke('trackingError',{'reason':'location_stream_recovering'});
  });
  // One 30-second upload cycle per active trip; individual GPS points are still durable at 1 Hz.
  flushTimer=Timer.periodic(const Duration(seconds:30),(_) => flush());
  unawaited(flush());
 }
 Future<void> notifyLocalTripPoints(int id) async {
  try {
   final row=await db.query('local_score_history',where:'trip_id = ?',whereArgs:[id],limit:1);
   if(row.isEmpty)return;
   final points=(row.first['points'] as num).toInt();
   final older=await db.query('local_score_history',where:'trip_id != ? AND ended_at < ?',whereArgs:[id,row.first['ended_at']],orderBy:'ended_at DESC',limit:1);
   final currentEnd=DateTime.tryParse(row.first['ended_at'] as String)?.toLocal();
   final priorEnd=older.isEmpty?null:DateTime.tryParse(older.first['ended_at'] as String)?.toLocal();
   final sameDay=currentEnd!=null&&priorEnd!=null&&currentEnd.year==priorEnd.year&&currentEnd.month==priorEnd.month&&currentEnd.day==priorEnd.day;
   final previous=sameDay?(older.first['points'] as num).toInt():null;
   final lang=await nuqatiLanguage();
   await nuqatiAlerts.show(2310,localizedAlert(lang,'Nuqati trip points','نقاط رحلة نقاطي','نقاطی ٹرپ پوائنٹس'),nuqatiLocalProgressMessage(points,previous,lang),const NotificationDetails(android:AndroidNotificationDetails('nuqati_trip_updates_v1','Trip updates',timeoutAfter:nuqatiAlertLifetimeMs,importance:Importance.high,priority:Priority.high)));
  }catch(e){await nuqatiLog('LOCAL_TRIP_NOTIFICATION_FAILED',e);}
 }
 Future<void> finishAutomatically() async {
  if(autoBusy||activeTrip==null||privacy)return;
  autoBusy=true;
  try {
   final id=activeTrip!;
   await db.update('local_trips',{'ended_at':DateTime.now().toUtc().toIso8601String()},where:'local_id = ? AND ended_at IS NULL',whereArgs:[id]);
   await stopCapture();
   final localSummary=await nuqatiFinalizeLocalPoints(db,id,DateTime.now());
   service.invoke('localTripEnded',{'trip_id':id,...localSummary});
   unawaited(notifyLocalTripPoints(id));
   service.invoke('tripState',{'trip_id':null});
   await showTripCompleted();
   unawaited(flush());
  }catch(e,s){await nuqatiLog('AUTO_FINISH_FAILED',e,s);}
  finally{autoBusy=false;stationarySince=null;resetMovementCandidate();}
 }
 Future<void> beginAutomatically() async {
  if(autoBusy||activeTrip!=null||privacy)return;
  if(!await trackingPermissionsReady()){await nuqatiLog('AUTO_START_BLOCKED_PERMISSION');return;}
  autoBusy=true;
  try {
   final owner=await recordingOwner();
   final existing=await db.query('local_trips',where:'ended_at IS NULL AND driver_id=? AND company_id=?',whereArgs:[owner?['driver_id']??-1,owner?['company_id']??-1],limit:1);
   final id=existing.isNotEmpty?existing.first['local_id'] as int:DateTime.now().microsecondsSinceEpoch;
   if(existing.isEmpty)await db.insert('local_trips',{'local_id':id,'remote_id':null,'started_at':DateTime.now().toUtc().toIso8601String(),'ended_at':null,...await newTripOwnership()});
   await nuqatiLog('AUTO_TRIP_START_CONFIRMED');
   await startCapture(id);
   service.invoke('tripState',{'trip_id':id});
  }catch(e,s){await nuqatiLog('AUTO_START_FAILED',e,s);}
  finally{autoBusy=false;resetMovementCandidate();stationarySince=null;}
 }
 Future<void> beginMonitoring() async {
  if(await secure.read(key:'nuqati_native_primary')=='1')return;
  if(privacy||monitorSub!=null)return;
  if(!await trackingPermissionsReady()){await nuqatiLog('MONITOR_BLOCKED_LOCATION_PERMISSION');service.invoke('trackingError',{'reason':'location_permission'});return;}
  try{await initializeViolationAlerts(requestPermission:false);}catch(e){await nuqatiLog('NOTIFICATION_INIT_FAILED_MONITOR_CONTINUES',e);}
  final android=nuqatiAlerts.resolvePlatformSpecificImplementation<AndroidFlutterLocalNotificationsPlugin>();
  try{await android?.createNotificationChannel(const AndroidNotificationChannel('nuqati_trip_updates_v1','Trip updates',importance:Importance.high));}catch(e){await nuqatiLog('TRIP_CHANNEL_INIT_FAILED',e);}
  try{await android?.createNotificationChannel(const AndroidNotificationChannel('nuqati_maintenance_v1','Vehicle maintenance reminders',importance:Importance.high));}catch(e){await nuqatiLog('MAINTENANCE_CHANNEL_INIT_FAILED',e);}
  if(service is AndroidServiceInstance){try{service.setAsForegroundService();service.setForegroundNotificationInfo(title:'Nuqati movement monitoring',content:'Automatic trips enabled · Privacy Mode OFF');}catch(e){await nuqatiLog('MONITOR_NOTIFICATION_FAILED_GPS_CONTINUES',e);}}
  await nuqatiLog('MONITOR_STREAM_STARTING');
  lastMonitorFixReceivedAt=DateTime.now().toUtc();
  monitorSub=Geolocator.getPositionStream(locationSettings:AndroidSettings(
    accuracy:LocationAccuracy.bestForNavigation,distanceFilter:0,
    // Legacy fallback uses the same two-second sampling as the native service.
    intervalDuration:const Duration(seconds:2),
  )).listen((fix) {
   lastMonitorFixReceivedAt=DateTime.now().toUtc();
   if(privacy||autoBusy)return;
   final now=DateTime.now().toUtc();
   if(activeTrip==null){
    stationarySince=null;
    if(confirmsRealTravel(fix)){
     resetMovementCandidate();
     unawaited(beginAutomatically());
    }
   }else{
    resetMovementCandidate();
    if(!fix.accuracy.isFinite||fix.accuracy>35||
       now.difference(fix.timestamp.toUtc()).inSeconds.abs()>15)return;
    final speed=fix.speed.isFinite?fix.speed*3.6:0.0;
    if(speed<5){
     stationarySince??=now;
     final elapsed=now.difference(stationarySince!).inSeconds;
     service.invoke('tripCountdown',{'remaining':(240-elapsed).clamp(0,240)});
     if(elapsed>=240)unawaited(finishAutomatically());
    }else{stationarySince=null;service.invoke('tripCountdown',{'remaining':null});}
   }
  },onError:(Object e,StackTrace st) async {
   await nuqatiLog('MONITOR_ERROR',e,st);await monitorSub?.cancel();monitorSub=null;lastMonitorFixReceivedAt=null;
   service.invoke('trackingError',{'reason':'location_stream'});
   // Recover transient provider failures without requiring the driver to reopen UI.
   await Future<void>.delayed(const Duration(seconds:15));
   if(!privacy && monitorSub==null)await beginMonitoring();
  });
 }
 Future<void> enterPrivacy() async {
  if(activeTrip!=null || await locallyActiveTrip()!=null){
   await nuqatiLog('PRIVACY_BLOCKED_ACTIVE_TRIP_BACKGROUND');
   service.invoke('privacyBlocked',{'reason':'active_trip'});
   return;
  }
  privacy=true;
  await monitorSub?.cancel();monitorSub=null;
  resetMovementCandidate();stationarySince=null;
  service.invoke('tripState',{'trip_id':null});
  unawaited(flush());
  service.stopSelf();
 }
 service.on('privacyOn').listen((_) => enterPrivacy());
 service.on('monitorOn').listen((_) async {if(!privacy)await beginMonitoring();});
 service.on('startTrip').listen((event) async {
  final id=(event?['trip_id'] as num?)?.toInt();
  if(id!=null)await startCapture(id);
 });
 service.on('stopTrip').listen((_) async {
  final endedTrip=activeTrip;
  await stopCapture();
  if(endedTrip!=null){
   try{final summary=await nuqatiFinalizeLocalPoints(db,endedTrip,DateTime.now());service.invoke('localTripEnded',{'trip_id':endedTrip,...summary});unawaited(notifyLocalTripPoints(endedTrip));}catch(e){await nuqatiLog('LOCAL_TRIP_SCORE_FINALIZE_FAILED',e);}
  }
  unawaited(flush());await beginMonitoring();
 });
 service.on('policyApply').listen((payload) async {
  try{
   final version=payload?['version']?.toString();
   final raw=await secure.read(key:'nuqati_driving_policy');
   if(raw==null)throw StateError('Policy not stored');
   final policy=Map<String,dynamic>.from(jsonDecode(raw) as Map);
   final ownCompany=await secure.read(key:'nuqati_driver_company_id');
   if(ownCompany==null||policy['company_id']?.toString()!=ownCompany)throw StateError('Company policy mismatch');
   if(version==null||policy['policy_version']!=version)throw StateError('Policy version mismatch');
   alertSpeedLimit=(policy['speeding_kmh'] as num?)?.toDouble()??100;
   alertHarshAccel=(policy['harsh_accel_ms2'] as num?)?.toDouble()??3;
   alertHarshBrake=(policy['harsh_brake_ms2'] as num?)?.toDouble()??3;
   excessiveSpeedMarginKmh=(policy['excessive_speed_margin_kmh'] as num?)?.toDouble()??20;
    alertCorneringMs2=((policy['phase4'] as Map?)?['cornering_ms2'] as num?)?.toDouble()??3.5;
    aggressiveBrakeMs2=(policy['aggressive_brake_ms2'] as num?)?.toDouble()??alertHarshBrake*1.5;
    aggressiveAccelMs2=(policy['aggressive_accel_ms2'] as num?)?.toDouble()??alertHarshAccel*1.5;
   if(policy['enabled'] is Map)alertEnabled=Map<String,dynamic>.from(policy['enabled'] as Map);
   final zones=policy['geofence_speed_zones'];
   speedZones=zones is List?zones.whereType<Map>().map((z)=>Map<String,dynamic>.from(z)).toList():[];
   zoneInside.clear();zoneKnown.clear();
   service.invoke('policyApplied',{'version':version,'applied':true});
   await nuqatiLog('COMPANY_POLICY_APPLIED version=$version');
  }catch(e){await nuqatiLog('COMPANY_POLICY_APPLY_FAILED',e);service.invoke('policyApplied',{'applied':false});}
 });
 service.on('syncNow').listen((_) async {await nuqatiImportNativeRecords();await flush();});
 // Keep the offline queue moving after connectivity returns, even after Stop.
 Future<void> localDailyPointsAtTen() async {
  try {
   final now=DateTime.now();if(now.hour<22)return;
   final today='${now.year.toString().padLeft(4,'0')}-${now.month.toString().padLeft(2,'0')}-${now.day.toString().padLeft(2,'0')}';
   final sent=await db.query('local_daily_score_notices',where:'local_day = ?',whereArgs:[today],limit:1);
   if(sent.isNotEmpty)return;
   final records=await db.query('local_score_history');
   final scores=records.where((r){final ended=DateTime.tryParse(r['ended_at'] as String)?.toLocal();return ended!=null&&ended.year==now.year&&ended.month==now.month&&ended.day==now.day;}).toList();
   if(scores.isEmpty)return;
   final average=scores.fold<double>(0,(sum,r)=>sum+(r['points'] as num).toDouble())/scores.length;
   // Compare the previous calendar day only, not the last trip or rolling 24 hours.
   final yesterday=DateTime(now.year,now.month,now.day).subtract(const Duration(days:1));
   final prior=records.where((r){final d=DateTime.tryParse(r['ended_at'] as String)?.toLocal();
     return d!=null&&d.year==yesterday.year&&d.month==yesterday.month&&d.day==yesterday.day;}).toList();
   final priorAverage=prior.isEmpty?null:prior.fold<double>(0,(sum,r)=>sum+(r['points'] as num).toDouble())/prior.length;
   final diff=priorAverage==null?null:average-priorAverage;
   final english=diff==null?'No trips yesterday for comparison.':diff>0.05?'Up ${diff.toStringAsFixed(1)} points from yesterday. Great progress!':diff< -0.05?'Down ${(-diff).toStringAsFixed(1)} points from yesterday. Tomorrow is another chance!':'Same as yesterday. Keep it up!';
   final arabic=diff==null?'لا توجد رحلات بالأمس للمقارنة.':diff>0.05?'تحسن بمقدار ${diff.toStringAsFixed(1)} نقطة عن الأمس!':diff< -0.05?'أقل بمقدار ${(-diff).toStringAsFixed(1)} نقطة عن الأمس. يمكنك التحسن غداً!':'نفس نتيجة الأمس. واصل!';
   final urdu=diff==null?'موازنے کے لیے کل کوئی سفر نہیں تھا۔':diff>0.05?'کل سے ${diff.toStringAsFixed(1)} پوائنٹس بہتر!':diff< -0.05?'کل سے ${(-diff).toStringAsFixed(1)} پوائنٹس کم۔ کل پھر موقع ہے!':'کل جیسا اسکور۔ اسی طرح جاری رکھیں!';
   final lang=await nuqatiLanguage();
   final message=localizedAlert(lang,'Today: ${scores.length} trips · Average ${average.toStringAsFixed(1)}/100. $english','اليوم: ${scores.length} رحلة · المتوسط ${average.toStringAsFixed(1)}/100. $arabic','آج: ${scores.length} ٹرپس · اوسط ${average.toStringAsFixed(1)}/100۔ $urdu');
   await nuqatiAlerts.show(2311,localizedAlert(lang,'Nuqati daily driving points','نقاط القيادة اليومية','نقاطی روزانہ پوائنٹس'),message,const NotificationDetails(android:AndroidNotificationDetails('nuqati_trip_updates_v1','Trip updates',timeoutAfter:nuqatiAlertLifetimeMs,importance:Importance.high)));
   await db.insert('local_daily_score_notices',{'local_day':today,'sent_at':now.toUtc().toIso8601String()},conflictAlgorithm:ConflictAlgorithm.ignore);
  }catch(e){await nuqatiLog('DAILY_LOCAL_POINTS_FAILED',e);}
 }
 Timer.periodic(const Duration(minutes:1),(_){if(!privacy)unawaited(localDailyPointsAtTen());});
 Timer.periodic(const Duration(seconds:60),(_) async {if(!privacy){await nuqatiImportNativeRecords();await flush();await syncLifecycleEvents();}});
 Timer.periodic(const Duration(hours:1),(_) async {await pruneAcknowledgedLocalMetadata(db);});
 // Background heartbeat: the website can distinguish screen state from GPS health.
 // Native Activity writes screen transitions to an app-private file; if the Activity
 // has been destroyed, the last screen state may be stale and is labelled unknown.
 Future<void> sendTrackingHeartbeat() async {
   try {
     final token=await nuqatiValidDriverToken(api);
     if(token==null||token.isEmpty||privacy)return;
     String screen='unknown';
     final screenFile=File(path.join(await getDatabasesPath(),'nuqati_screen_state.json'));
     if(await screenFile.exists()){
       final state=jsonDecode(await screenFile.readAsString()) as Map<String,dynamic>;
       final value=state['state']?.toString();
       if(value=='locked'||value=='unlocked')screen=value!;
     }
     final now=DateTime.now().toUtc();
     int? nativeTrip; DateTime? nativeLastFix;
     if(Platform.isAndroid){
      final nativeDbFile=File(path.join(await getDatabasesPath(),'nuqati_native_tracking.db'));
      if(await nativeDbFile.exists()){
       final nativeDb=await openDatabase(nativeDbFile.path,readOnly:true,singleInstance:false);
       try{
        final active=await nativeDb.rawQuery('SELECT id FROM trips WHERE ended_ms IS NULL ORDER BY id DESC LIMIT 1');
        if(active.isNotEmpty)nativeTrip=(active.first['id'] as num).toInt();
        final lastRows=await nativeDb.rawQuery('SELECT MAX(at_ms) AS at_ms FROM raw_fixes');
        final at=(lastRows.isNotEmpty?lastRows.first['at_ms']:null);
        if(at is num)nativeLastFix=DateTime.fromMillisecondsSinceEpoch(at.toInt(),isUtc:true);
       }finally{await nativeDb.close();}
      }
     }
     // Last confirmed queue snapshot is only known while the phone can reach
     // the server. During outages the dashboard must label it as stale.
     final queuedGps=Sqflite.firstIntValue(await db.rawQuery('SELECT COUNT(*) FROM gps_queue'))??0;
     final queuedTrips=Sqflite.firstIntValue(await db.rawQuery('SELECT COUNT(*) FROM local_trips'))??0;
     final queuedEvents=Sqflite.firstIntValue(await db.rawQuery('''
       SELECT COUNT(*) FROM safety_live_events e
       LEFT JOIN safety_event_receipts r ON r.event_id=e.event_id
       LEFT JOIN safety_event_sync_errors x ON x.event_id=e.event_id
       WHERE r.event_id IS NULL AND x.event_id IS NULL'''))??0;
     final isTripActive=nativeTrip!=null || activeTrip!=null;
     final last=nativeLastFix??lastCaptureFixReceivedAt??lastMonitorFixReceivedAt;
     final age=last==null?null:math.max(0,now.difference(last).inSeconds);
     final response=await nuqatiHttpPost(Uri.parse('$api/api/v1/mobile/tracking-heartbeat'),
       headers:{'Authorization':'Bearer $token','Content-Type':'application/json'},
       body:jsonEncode({'screen_state':screen,'trip_active':isTripActive,
         'gps_fix_age_s':age,'connectivity_policy_version':2,
         'queued_gps_points':queuedGps,'queued_safety_events':queuedEvents,
         'queued_trips':queuedTrips,
         'captured_at':now.toIso8601String()}),timeout:const Duration(seconds:12));
     if(response.statusCode>=200&&response.statusCode<300){
       if(!serverReachable){
         serverReachable=true;nextSyncAttempt=null;syncFailureCount=0;
         await nuqatiLog('NETWORK_RECOVERED_FROM_HEARTBEAT');
         unawaited(nuqatiImportNativeRecords().then((_)=>flush()));
       }
     }
     if(response.statusCode<200||response.statusCode>=300){
       // Authentication errors are not VPN failures; 5xx may indicate an
       // unavailable backend. Preserve session and offline data in both cases.
       if(response.statusCode>=500 && serverReachable){
         serverReachable=false;
         await nuqatiLog('NETWORK_UNREACHABLE_SERVER status=${response.statusCode}');
       }
       await nuqatiLog('TRACKING_HEARTBEAT_REJECTED status=${response.statusCode}');
     }
   }catch(e){
     if(nuqatiIsTransportFailure(e) && serverReachable){
       serverReachable=false;
       await nuqatiLog('NETWORK_UNREACHABLE_HEARTBEAT',e);
     }
     await nuqatiLog('TRACKING_HEARTBEAT_FAILED',e);
   }
 }
 // One reachability check per minute while disconnected. This verifies our
 // HTTPS endpoint through the currently selected Android/VPN route; it neither
 // bypasses the VPN nor treats general internet access as Nuqati connectivity.
 Future<void> probeAndRecover() async {
   if(serverReachable || connectionProbeBusy || privacy)return;
   connectionProbeBusy=true;
   try {
     final response=await nuqatiHttpGet(Uri.parse('$api/api/v1/health'),timeout:const Duration(seconds:8));
     if(response.statusCode!=200)return;
     final body=jsonDecode(response.body);
     if(body is! Map || body['service']!='nuqati-api' || body['status']!='ok')return;
     serverReachable=true;
     nextSyncAttempt=null;syncFailureCount=0;
     await nuqatiLog('NETWORK_RECOVERED_SERVER_HEALTH');
     await nuqatiImportNativeRecords();
     await flush(); // Receipts control deletion; interrupted uploads remain queued.
     await sendTrackingHeartbeat();
   }catch(e){
     // Avoid a new diagnostic line every minute during a multi-day VPN outage.
     // The heartbeat already records the network error class and hostname.
   }finally{connectionProbeBusy=false;}
 }
 service.on('syncHeartbeatNow').listen((_) => unawaited(sendTrackingHeartbeat()));
 Timer.periodic(const Duration(seconds:60),(_){
   unawaited(sendTrackingHeartbeat());
   unawaited(probeAndRecover());
 });
 unawaited(sendTrackingHeartbeat());
 Timer.periodic(const Duration(seconds:60),(_) => unawaited(nuqatiUploadDiagnostics()));
 unawaited(nuqatiUploadDiagnostics());
 Timer.periodic(const Duration(minutes:2),(_) => checkMaintenance());
 // Messages from the fleet manager: announced from here too, so a message reaches a driver whose app screen is closed.
 Timer.periodic(const Duration(minutes:2),(_) => unawaited(nuqatiCheckInbox(api)));
 Future<void>.delayed(const Duration(seconds:25),()=>unawaited(nuqatiCheckInbox(api)));
 Timer.periodic(const Duration(seconds:45),(_) async {
   if(privacy||monitorRestarting)return;
   // This watch belongs to the legacy Flutter GPS stream. Once native Android tracking is primary, beginMonitoring() deliberately
   // never restarts that stream, so its "last fix" time can only grow: without this line the timer logged GPS_MONITOR_STALE_FIX
   // every 45 seconds for the rest of the day, a false alarm that said nothing about the real tracker.
   if(await secure.read(key:'nuqati_native_primary')=='1')return;
   final stale=lastMonitorFixReceivedAt!=null &&
       DateTime.now().toUtc().difference(lastMonitorFixReceivedAt!).inSeconds>60;
   if(monitorSub==null||stale){
     monitorRestarting=true;
     try{
       if(stale){await nuqatiLog('GPS_MONITOR_STALE_FIX');await monitorSub?.cancel();monitorSub=null;}
       if(await trackingPermissionsReady())await beginMonitoring();
     }catch(e){await nuqatiLog('GPS_MONITOR_RECOVERY_FAILED',e);}
     finally{monitorRestarting=false;}
   }
 });
 Timer.periodic(const Duration(seconds:20),(_) async {
   if(privacy||autoBusy||captureRestarting)return;
   // Native Android owns GPS capture when enabled. Never restart a competing Flutter stream.
   if(await secure.read(key:'nuqati_native_primary')=='1')return;
   final stale=lastCaptureFixReceivedAt!=null &&
       DateTime.now().toUtc().difference(lastCaptureFixReceivedAt!).inSeconds>45;
   if(locationSub!=null&&!stale)return;
   captureRestarting=true;
   try {
    final unfinished=await db.query('local_trips',where:'ended_at IS NULL AND driver_id=? AND company_id=?',whereArgs:[(await recordingOwner())?['driver_id']??-1,(await recordingOwner())?['company_id']??-1],orderBy:'started_at DESC',limit:1);
    if(unfinished.isNotEmpty&&await trackingPermissionsReady()){
      final id=unfinished.first['local_id'] as int;
      // An absent stream is not necessarily a stale GPS fix; log the actual condition.
      await nuqatiLog('GPS_CAPTURE_WATCHDOG_RESTART trip=$id stale=$stale stream_missing=${locationSub==null}');
      if(stale){await locationSub?.cancel();locationSub=null;}
      await startCapture(id);
    }
   }catch(e){await nuqatiLog('GPS_CAPTURE_WATCHDOG_FAILED',e);}
   finally{captureRestarting=false;}
 });
 unawaited(checkMaintenance());
 unawaited(flush());
 // Resume monitoring after a normal service restart; never bypass persisted Privacy Mode.
 privacy=(await secure.read(key:'nuqati_privacy_mode'))=='1';
 if(privacy){service.stopSelf();return;}
 final unfinished=await db.query('local_trips',where:'ended_at IS NULL AND driver_id=? AND company_id=?',whereArgs:[(await recordingOwner())?['driver_id']??-1,(await recordingOwner())?['company_id']??-1],orderBy:'started_at DESC',limit:1);
 if(unfinished.isNotEmpty && await secure.read(key:'nuqati_native_primary')!='1')await startCapture(unfinished.first['local_id'] as int);
 await beginMonitoring();
 if(Platform.isAndroid && await secure.read(key:'nuqati_native_primary')=='1'){unawaited(nuqatiImportNativeRecords().then((_)=>flush()));}
}

Future<void> startBackgroundTrip(int tripId) async {
 if(Platform.isIOS)return; // CoreLocation native service owns iOS trips.
 if(!await trackingPermissionsReady()){await nuqatiLog('TRIP_START_DENIED_PERMISSION');return;}
 final service=FlutterBackgroundService();
 if(!await service.isRunning()){await nuqatiLog('STARTING_BACKGROUND_SERVICE');await service.startService();}
 // Allow the background isolate to register its event listeners.
 await Future<void>.delayed(const Duration(milliseconds:900));
 service.invoke('startTrip',{'trip_id':tripId});
 await nuqatiLog('START_TRIP_SENT trip=$tripId');
}

Future<void> stopBackgroundTrip() async {
 if(Platform.isIOS)return;
 FlutterBackgroundService().invoke('stopTrip');
}

Future<void> ensureAutomaticMonitoring() async {
 const store=nuqatiSecureStorage;
 if(await store.read(key:'nuqati_privacy_mode')=='1')return;
 if((await store.read(key:'nuqati_driver_access_token'))?.isEmpty!=false)return;
 if(await store.read(key:'nuqati_account_kind')=='passenger')return;   // a passenger account records no trips
 await nuqatiStartNative();
}
// Privacy choices are queued before the UI changes; only timestamps and toggles are stored.
// No location, route, or speed is collected by this audit mechanism.
Future<void> queuePrivacyEvidence(bool enabled) async {
 final db=await openTrackingDatabase();
 final now=DateTime.now().toUtc();
 final eventId='privacy_${now.microsecondsSinceEpoch}_${enabled?1:0}';
 await db.insert('privacy_evidence_queue',{
  'event_id':eventId,'privacy_enabled':enabled?1:0,'selected_at':now.toIso8601String(),
 },conflictAlgorithm:ConflictAlgorithm.ignore);
}
Future<void> syncPrivacyEvidence() async {
 try {
  const secure=nuqatiSecureStorage;
  final access=await nuqatiValidDriverToken(api);
  if(access==null||access.isEmpty)return;
  final db=await openTrackingDatabase();
  final events=await db.query('privacy_evidence_queue',orderBy:'selected_at ASC',limit:100);
  for(final event in events){
   final response=await nuqatiHttpPost(Uri.parse('$api/api/v1/mobile/privacy-evidence'),
    headers:{'Authorization':'Bearer $access','Content-Type':'application/json'},
    body:jsonEncode({'event_id':event['event_id'],
     'privacy_enabled':event['privacy_enabled']==1,'selected_at':event['selected_at']}));
   if(response.statusCode<200||response.statusCode>=300)break;
   await db.delete('privacy_evidence_queue',where:'event_id = ?',whereArgs:[event['event_id']]);
  }
 }catch(e,s){await nuqatiLog('PRIVACY_EVIDENCE_SYNC_FAILED',e,s);}
}
// Lightweight non-location activity audit. Offline events retry until acknowledged.
Future<void> queueLifecycleEvent(String type) async {
 final db=await openTrackingDatabase();
 await db.execute('CREATE TABLE IF NOT EXISTS lifecycle_queue (event_id TEXT PRIMARY KEY,event_type TEXT NOT NULL,occurred_at TEXT NOT NULL)');
 final now=DateTime.now().toUtc();
 await db.insert('lifecycle_queue',{'event_id':'life_${now.microsecondsSinceEpoch}_${type}',
  'event_type':type,'occurred_at':now.toIso8601String()},conflictAlgorithm:ConflictAlgorithm.ignore);
}
Future<void> syncLifecycleEvents() async {
 try {
  final access=await nuqatiValidDriverToken(api);if(access==null||access.isEmpty)return;
  final db=await openTrackingDatabase();
  await db.execute('CREATE TABLE IF NOT EXISTS lifecycle_queue (event_id TEXT PRIMARY KEY,event_type TEXT NOT NULL,occurred_at TEXT NOT NULL)');
  for(final r in await db.query('lifecycle_queue',orderBy:'occurred_at ASC',limit:100)){
   final reply=await nuqatiHttpPost(Uri.parse('$api/api/v1/mobile/lifecycle-event'),
     headers:{'Authorization':'Bearer $access','Content-Type':'application/json'},body:jsonEncode(r));
   if(reply.statusCode<200||reply.statusCode>=300)break;
   await db.delete('lifecycle_queue',where:'event_id=?',whereArgs:[r['event_id']]);
  }
 }catch(e){await nuqatiLog('LIFECYCLE_SYNC_DEFERRED',e);}
}
Future<void> markFirstAuthenticatedLaunch() async {
 const store=nuqatiSecureStorage;
 if(await store.read(key:'nuqati_first_authenticated_launch_recorded')=='1')return;
 await queueLifecycleEvent('first_authenticated_launch');
 await store.write(key:'nuqati_first_authenticated_launch_recorded',value:'1');
 await syncLifecycleEvents();
}
Future<void> syncNotificationEvidence() async {
 try {
  const secure=nuqatiSecureStorage;
  final access=await nuqatiValidDriverToken(api);
  if(access==null||access.isEmpty)return;
  final db=await openTrackingDatabase();
  final events=await db.query('notification_evidence_queue',orderBy:'selected_at ASC',limit:100);
  for(final event in events){
   final response=await nuqatiHttpPost(Uri.parse('$api/api/v1/mobile/notification-evidence'),
    headers:{'Authorization':'Bearer $access','Content-Type':'application/json'},
    body:jsonEncode({'event_id':event['event_id'],
     'notifications_enabled':event['notifications_enabled']==1,'selected_at':event['selected_at']}));
   if(response.statusCode<200||response.statusCode>=300)break;
   await db.delete('notification_evidence_queue',where:'event_id = ?',whereArgs:[event['event_id']]);
  }
 }catch(e,s){await nuqatiLog('NOTIFICATION_EVIDENCE_SYNC_FAILED',e,s);}
}
Future<void> setFullPrivacy(bool enabled) async {
 const store=nuqatiSecureStorage;
 // Android rejects privacy while its native trip is active; persist only after success.
 if(enabled){await nuqatiNative.invokeMethod('privacyOn');await store.write(key:'nuqati_privacy_mode',value:'1');FlutterBackgroundService().invoke('privacyOn');}
 else{await nuqatiNative.invokeMethod('privacyOff');await store.write(key:'nuqati_privacy_mode',value:'0');await ensureAutomaticMonitoring();}
}
bool? _nuqatiLastObservedVpn;
Future<void> nuqatiObserveAndroidVpnRoute() async {
 if(!Platform.isAndroid)return;
 try {
  final snapshot=await nuqatiNative.invokeMapMethod<String,dynamic>('networkStatus');
  final active=snapshot?['vpn_active']==true;
  if(_nuqatiLastObservedVpn==active)return;
  _nuqatiLastObservedVpn=active;
  // Only route/capability booleans, never VPN app, account, URL or GPS.
  await nuqatiLog('NETWORK_ROUTE_CHANGED vpn_active=$active internet_capability=${snapshot?['internet_capability']==true} validated=${snapshot?['validated']==true}');
 }catch(_){/* Network observation is optional and cannot interrupt GPS/sync. */}
}

Future<void> syncPendingTripsOnce() async {
 try {
  unawaited(nuqatiObserveAndroidVpnRoute());
  await nuqatiImportNativeRecords();
  final service=FlutterBackgroundService();
  if(!await service.isRunning())await service.startService();
  await Future<void>.delayed(const Duration(milliseconds:900));
  service.invoke('syncNow');
  service.invoke('syncHeartbeatNow');
 }catch(e,s){await nuqatiLog('SYNC_WAKE_FAILED',e,s);}
}

class DriverApp extends StatefulWidget{const DriverApp({super.key});@override State<DriverApp> createState()=>_DriverAppState();}
class _DriverAppState extends State<DriverApp> with WidgetsBindingObserver{
 // In-app updates (Google Play): see checkForAppUpdate.
 Timer? updateTimer; StreamSubscription<InstallStatus>? updateStatusSub; DateTime? lastUpdateCheckAt;
 bool updateChecking=false, updateReady=false, updateUnavailableLogged=false;
 final iqama=TextEditingController(),password=TextEditingController(),oldPassword=TextEditingController(),newPassword=TextEditingController();
 String token='',name='',plate='',company='',vehicleModel='',vehicleDoor='',vehicleYear='',logoData='',status='Sign in with your Iqama / Saudi ID';
 dynamic vehicleNoticeSource;   // /api/v1/mobile/me as last read: the home line about the vehicle's status (nuqatiVehicleNotice)
 static const _secureStore=nuqatiSecureStorage;
 bool privacyMode=false; String privacyRequestStatus='none'; int? privacyRequestId; Timer? privacyApprovalTimer; Timer? permissionAuditTimer; bool permissionWarningOpen=false; DateTime? lastPermissionWarning; bool coachExpanded=false; Timer? nativeStatusTimer; Timer? nativeSyncTimer; bool nativeStatusPolling=false; String? lastNativeGpsState; DateTime lastNativeLiveLogAt=DateTime.fromMillisecondsSinceEpoch(0);
 int? displayedTripNumber; int? displayedNumberForTrip;
 Future<void> updateDisplayedTripNumber(int id) async {
  try {
   final rows=await (await openTrackingDatabase()).query('local_trips',columns:['trip_number'],where:'local_id=?',whereArgs:[id],limit:1);
   final number=rows.isEmpty?null:(rows.first['trip_number'] as num?)?.toInt();
   if(mounted&&tripId==id&&(displayedTripNumber!=number||displayedNumberForTrip!=id)){
    setState((){displayedTripNumber=number;displayedNumberForTrip=id;});
   }
  }catch(e){await nuqatiLog('TRIP_NUMBER_READ_FAILED',e);}
 }
 bool online=true; Timer? onlineProbe; bool rememberMe=true; bool biometricSignInReady=false; bool biometricEnabled=false; String biometricName=''; int? lastLoginFailureStatus; bool loginPasswordVisible=false; bool odometerPromptChecking=false; bool historyPromptShowing=false; bool initialHistoryDue=false;
 double? displayedOdometer; double? pendingOdometerFloor; DateTime? pendingOdometerFloorAt; double liveTripKm=0; int? liveTripKmId; Map<String,dynamic>? smartOil; List<dynamic> careReminders=[]; bool monthlyOdometerDue=false, careBusy=false, monthlyPromptShowing=false; DateTime? careLastFetch; Timer? careRefreshTimer;
 String phone=''; int? tripEndRemaining; bool completedTrip=false; int tab=0; double speedKmh=0, accelerationKmhS=0, score=100;
 int speedingCount=0, brakingCount=0, accelerationCount=0, corneringCount=0, severeCount=0;
 // Passenger mode (nuqati_adaptive.dart, NuqatiPassengerButton): what the button shows, read again every few seconds.
 NuqatiPassengerView passengerView=const NuqatiPassengerView(passenger:false,scope:'next'); bool passengerBusy=false; Timer? passengerTimer;
 // How many times this trip the driver was warned for a call or video call while driving (evaluateCameraActivity). Shown as the
 // sixth tile of My points; it is information only and does not change the trip points.
 int phoneUseCount=0;
 static const EventChannel cameraActivityEvents=EventChannel('nuqati/camera_activity');
 StreamSubscription<dynamic>? cameraActivitySubscription;
 // Always on (December 2026): no switch. The speed comes from the company's settings (phase4 camera_use_speed_kmh).
 bool cameraActivityMonitoring=true, otherCameraBusy=false; double cameraWarningSpeedKmh=20;
 DateTime? cameraBusySince, lastCameraObservation;
 bool changePasswordExpanded=false; bool notificationsEnabled=true; bool notificationReminderShowing=false;
 Timer? scoreRefreshTimer; bool safetyCountsLoading=false; bool scoreRefreshing=false; bool officialScoreReady=false; Map<String,dynamic>? officialScoreBreakdown;
 Map<String,dynamic> assistContacts={}; bool assistanceBusy=false; String assistanceCategory='manager'; final assistanceDescription=TextEditingController();
 // iPhone home screen: the shortcuts (messages, vehicle, awards) are hidden until the driver pulls the list down; Low Power Mode watch.
 bool shortcutsOpen=false; final pullReveal=NuqatiPullReveal(); bool powerSaveOn=false; Timer? powerSaveTimer; DateTime? powerSavePromptedAt;
 String alert='Drive safely to keep your score green.';
 DateTime? lastAlertAt;
 DateTime? lastLocalViolationAt; double? lastLocalHeading; DateTime? lastLocalHeadingAt;
 StreamSubscription<Position>? positionSubscription;
 DateTime? lastUploadedFix; bool uploadingFix=false;
 double speedLimit=100, harshAcceleration=10.8, harshBraking=10.8;
 Map<String,bool> enabledEvents={'speeding':true,'harsh_acceleration':true,'harsh_braking':true,'harsh_cornering':true};
 Timer? policyTimer;
 Timer? inboxTimer; int inboxUnread=0;
 // iPhone and Android: gives the server the address Apple (iPhone) or Google (Android, Firebase) issued for this phone, so a message reaches it with the app closed (driver_push.dart).
 late final NuqatiPushRegistrar pushRegistrar=NuqatiPushRegistrar(
  readToken:()async{if(!(Platform.isIOS||Platform.isAndroid))return null;final answer=await nuqatiNative.invokeMapMethod<String,dynamic>('pushToken');final value=answer?['token'];return value is String?value:null;},
  send:(addressOfPhone,lang)async{try{await call('/api/v1/mobile/push/register',method:'POST',body:{'token':addressOfPhone,'language':lang,'platform':Platform.isAndroid?'android':'ios'});return true;}catch(e){await nuqatiLog('PUSH_REGISTER_FAILED',e);return false;}});
 Timer? livePositionRequestTimer;
 String? _lastPositionRequestId;
 Future<void> pollLivePositionRequest() async {
   // Foreground-only cooperation: never wake the phone from privacy mode,
   // never generate a fictitious location and never clear local trip records.
   if(token.isEmpty || privacyMode || !mounted) return;
   try {
     final permission=await Geolocator.checkPermission();
     if(permission!=LocationPermission.always && permission!=LocationPermission.whileInUse)return;
     if(!await Geolocator.isLocationServiceEnabled())return;
     final command=await call('/api/v1/mobile/live-position-request');
     if(command['status']!='pending')return;
     final id=(command['request_id']??'').toString();
     if(id.isEmpty || id==_lastPositionRequestId)return;
     final fix=await Geolocator.getCurrentPosition(locationSettings:const LocationSettings(
       accuracy:LocationAccuracy.bestForNavigation,timeLimit:Duration(seconds:12)));
     if(privacyMode || !mounted || token.isEmpty || fix.accuracy>100 || fix.accuracy<0)return;
     await call('/api/v1/mobile/live-position-reply',method:'POST',body:{
       'request_id':id,'latitude':fix.latitude,'longitude':fix.longitude,
       'accuracy_m':fix.accuracy,'speed_kmh':(fix.speed*3.6).clamp(0.0,350.0),
       'recorded_at':fix.timestamp.toUtc().toIso8601String(),
     });
     _lastPositionRequestId=id;
   }catch(e){await nuqatiLog('LIVE_POSITION_REQUEST_UNAVAILABLE',e);}
 }
 void startLivePositionRequestPolling(){
   livePositionRequestTimer?.cancel();
   livePositionRequestTimer=Timer.periodic(const Duration(seconds:20),(_){unawaited(pollLivePositionRequest());});
   unawaited(pollLivePositionRequest());
 }
 Future<void> syncDrivingPolicy() async {
   if(token.isEmpty)return;
   unawaited(flushCameraObservations());   // every minute: camera observations made without internet
   final ownCompany=await _secureStore.read(key:'nuqati_driver_company_id');
   Future<void> applyCached(String raw) async {
     final policy=Map<String,dynamic>.from(jsonDecode(raw) as Map);
     if(ownCompany==null||policy['company_id']?.toString()!=ownCompany)return;
     final result=await nuqatiNative.invokeMapMethod<String,dynamic>('setPolicy',{'policy':raw});
     if(result?['saved']!=true)throw StateError('Native policy persistence not confirmed');
     final switches=policy['enabled'];
     if(mounted)setState(() {
       speedLimit=(policy['speeding_kmh'] as num).toDouble();
       harshAcceleration=(policy['harsh_accel_ms2'] as num).toDouble()*3.6;
       harshBraking=(policy['harsh_brake_ms2'] as num).toDouble()*3.6;
       if(switches is Map){for(final key in enabledEvents.keys){enabledEvents[key]=switches[key]!=false;}}
       final phase4=policy['phase4'];
       final cameraSpeed=phase4 is Map?phase4['camera_use_speed_kmh']:null;
       if(cameraSpeed is num&&cameraSpeed>0)cameraWarningSpeedKmh=cameraSpeed.toDouble();
       truckBanRules=nuqatiTruckBanRules(policy);   // truck ban times for the truck held (20 December 2026)
     });
   }
   // Load cached thresholds immediately, even without connectivity.
   final cached=await _secureStore.read(key:'nuqati_driving_policy');
   if(cached!=null){try{await applyCached(cached);}catch(e){await nuqatiLog('POLICY_CACHE_LOAD_FAILED',e);}}
   try {
     final policy=await call('/api/v1/mobile/driving-policy');
     if(ownCompany==null||policy['company_id']?.toString()!=ownCompany)throw StateError('Policy belongs to a different company');
     final raw=jsonEncode(policy);
     final old=cached==null?null:jsonDecode(cached) as Map;
     final version=policy['policy_version']?.toString()??'';
     final changed=old==null || old['policy_version']?.toString()!=version || jsonEncode(old)!=raw;
     if(changed){
       // Native storage must succeed before replacing the Flutter cache.
       await applyCached(raw);
       await _secureStore.write(key:'nuqati_driving_policy',value:raw);
       await nuqatiLog('COMPANY_POLICY_SAVED version=$version');
     }
     if(version.isNotEmpty){
       final ackKey='nuqati_policy_acked_${ownCompany}';
       if(await _secureStore.read(key:ackKey)!=version){
         try{
           await call('/api/v1/mobile/driving-policy/ack',method:'POST',body:{'policy_version':version});
           await _secureStore.write(key:ackKey,value:version);
           await nuqatiLog('COMPANY_POLICY_ACK version=$version');
         }catch(e){await nuqatiLog('COMPANY_POLICY_ACK_RETRY',e);}
       }
     }
   }catch(e){await nuqatiLog('POLICY_OFFLINE_CACHE_USED',e);}
 }

 String language='en';
 bool get english=>language=='en';
 Future<void> changeLanguage(String next) async {nuqatiAppLanguage.value=next;await _secureStore.write(key:nuqatiLanguageKey,value:next);try{await nuqatiNative.invokeMethod('setLanguage',{'language':next});}catch(_){ }unawaited(Future<void>.delayed(const Duration(seconds:1),refreshScoreWidget));if(mounted)setState((){language=next;refreshLocalTripFeedbackLanguage();});}
 Future<void> restoreLanguage() async {final next=await nuqatiLanguage();nuqatiAppLanguage.value=next;try{await nuqatiNative.invokeMethod('setLanguage',{'language':next});}catch(_){ }if(mounted)setState((){language=next;refreshLocalTripFeedbackLanguage();});startPowerSaveWatch();if(!Platform.isIOS){await checkBatterySaverWarning();}}
 bool batterySaverDialogOpen=false;
 Future<void> checkBatterySaverWarning() async {
  if(!mounted||batterySaverDialogOpen)return;
  try {
   final on=await nuqatiNative.invokeMethod<bool>('isPowerSaveMode')??false;
   if(!on||!mounted)return;
   batterySaverDialogOpen=true;
   await showDialog<void>(context:context,builder:(context)=>AlertDialog(
    title:Text(localizedAlert(language,'Turn off Battery Saver','أوقف وضع توفير الطاقة','بیٹری سیور بند کریں')),
    content:Text(localizedAlert(language,'Battery Saver can interrupt background trip recording. Disable it in Android settings, then return to Nuqati.','قد يوقف وضع توفير الطاقة تسجيل الرحلات في الخلفية. أوقفه من إعدادات أندرويد ثم ارجع إلى نقاطي.','بیٹری سیور پس منظر میں سفر کی ریکارڈنگ روک سکتا ہے۔ اسے اینڈرائیڈ سیٹنگز میں بند کریں، پھر نقاطی پر واپس آئیں۔')),
    actions:[TextButton(onPressed:()=>Navigator.pop(context),child:Text(localizedAlert(language,'Later','لاحقاً','بعد میں'))),TextButton(onPressed:(){nuqatiNative.invokeMethod('openPowerSaveSettings');Navigator.pop(context);},child:Text(localizedAlert(language,'Open settings','فتح الإعدادات','سیٹنگز کھولیں')))]));
  }catch(e){await nuqatiLog('POWER_SAVE_CHECK_FAILED',e);}finally{batterySaverDialogOpen=false;}
 }
 // iPhone Low Power Mode: iOS cannot switch it off for the app, so the app shows a banner on every screen while it is on, asks once the driver
 // is not on a trip (and again every ten minutes while it stays on), and the native recorder posts a notice if it is turned on while the app is closed.
 // Android: the same banner (in Android's words) while Battery Saver is on; Android keeps its own one-time dialog (checkBatterySaverWarning)
 // and is not asked again every ten minutes.
 void startPowerSaveWatch(){powerSaveTimer?.cancel();powerSaveTimer=Timer.periodic(const Duration(seconds:8),(_){unawaited(refreshPowerSave());});unawaited(refreshPowerSave());}
 Future<void> refreshPowerSave() async {
  if(!mounted)return;
  unawaited(refreshUsageAccess());   // asked at the same moments: when the app opens and when it comes back to the front
  bool on;
  try{on=await nuqatiNative.invokeMethod<bool>('isPowerSaveMode')??false;}catch(e){await nuqatiLog('POWER_SAVE_CHECK_FAILED',e);return;}
  if(!mounted)return;
  if(on!=powerSaveOn)setState(()=>powerSaveOn=on);
  if(!on){powerSavePromptedAt=null;return;}
  final last=powerSavePromptedAt;
  if(Platform.isIOS&&token.isNotEmpty&&tripId==null&&!batterySaverDialogOpen&&(last==null||DateTime.now().difference(last)>const Duration(minutes:10)))unawaited(showPowerSavePrompt());
 }
 Future<void> openPowerSaveSettings() async {
  try{if(Platform.isAndroid){await nuqatiNative.invokeMethod('openPowerSaveSettings');}else{await Geolocator.openAppSettings();}}catch(e){await nuqatiLog('POWER_SAVE_SETTINGS_FAILED',e);}
 }
 Future<void> showPowerSavePrompt() async {
  if(!mounted||batterySaverDialogOpen)return;
  batterySaverDialogOpen=true;powerSavePromptedAt=DateTime.now();
  try{await showNuqatiPowerSavePrompt(context,language:language,onOpenSettings:openPowerSaveSettings);}
  catch(e){await nuqatiLog('POWER_SAVE_PROMPT_FAILED',e);}finally{batterySaverDialogOpen=false;}
 }
 Widget powerSaveBanner()=>NuqatiPowerSaveBanner(language:language,android:Platform.isAndroid,onOpenSettings:openPowerSaveSettings,onCheck:refreshPowerSave);
 
 Future<void> requestTrackingConsentIfNeeded({bool force=false}) async {
  if(permissionPromptInProgress||!mounted||isPassenger)return;
  permissionPromptInProgress=true;
  try {
   final prompted=(await _secureStore.read(key:'nuqati_permissions_prompt_v2'))=='1';
   final location=await Geolocator.checkPermission();
   final notifications=await ph.Permission.notification.status;
   final battery=await ph.Permission.ignoreBatteryOptimizations.status;
   // Only show the onboarding explanation once. Changes or revocations are
   // handled by Check tracking permissions, not a repeated login dialog.
   final needsPrompt=force||!prompted;
   if(!needsPrompt||!mounted)return;
   // Remember that onboarding was shown even if the driver chooses Later.
   // A manual Settings action can reopen it when requested.
   await _secureStore.write(key:'nuqati_permissions_prompt_v2',value:'1');
   final proceed=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
    title:Text(tr('Set up location once','إعداد الموقع لمرة واحدة')),
    content:Text(tr(Platform.isIOS?'Allow precise location and Always access for background iOS trip tracking. iOS does not guarantee location relaunch after force quit or restart.':'Allow precise location now so Nuqati can detect trips. For automatic tracking when the app is closed, Android may require a one-time Allow all the time selection in app settings. Nuqati will not show this setup on every login.','اسمح بالموقع الدقيق الآن لتسجيل الرحلات. لتتبع الرحلات تلقائياً عند إغلاق التطبيق قد يتطلب أندرويد اختيار السماح طوال الوقت من إعدادات التطبيق لمرة واحدة. لن نكرر هذا الإعداد عند كل تسجيل دخول.')),
    actions:[
      TextButton(onPressed:()=>Navigator.pop(ctx,false),child:Text(tr('Later','لاحقاً'))),
      ElevatedButton(onPressed:()=>Navigator.pop(ctx,true),child:Text(tr('Continue','متابعة'))),
    ],
   ));
   if(proceed!=true||!mounted)return;
   if(!await Geolocator.isLocationServiceEnabled()){
    await Geolocator.openLocationSettings();
   }
   var permission=await Geolocator.checkPermission();
   if(permission==LocationPermission.denied){permission=await Geolocator.requestPermission();}
   // Android 11+ may require a one-time system settings step for background
   // location; requesting here cannot silently grant Always access.
   if(permission==LocationPermission.whileInUse){await ph.Permission.locationAlways.request();}
   await ph.Permission.notification.request();
   if(Platform.isAndroid)await ph.Permission.ignoreBatteryOptimizations.request();
   if(!mounted)return;
   final afterLocation=await Geolocator.checkPermission();
   final afterNotifications=await ph.Permission.notification.status;
   final afterBattery=await ph.Permission.ignoreBatteryOptimizations.status;
   final complete=afterLocation==LocationPermission.always&&afterNotifications.isGranted&&(Platform.isIOS||afterBattery.isGranted);
   await showDialog<void>(context:context,builder:(ctx)=>AlertDialog(
    title:Text(tr(complete?'Tracking permissions ready':(Platform.isIOS?'Finish setup in iOS settings':'Finish setup in Android settings'),complete?'صلاحيات التتبع جاهزة':'أكمل الإعداد من إعدادات أندرويد')),
    content:Text(complete
      ? tr('Thank you. Nuqati can now track trips in the background and send alerts reliably.','شكراً لك. يمكن لنقاطي الآن تتبع الرحلات في الخلفية وإرسال التنبيهات بشكل موثوق.')
      : tr('To track automatically with the app closed, Android may require Allow all the time in App settings once. You can also review this later using Check tracking permissions.','للتتبع التلقائي بعد إغلاق التطبيق قد تحتاج إلى اختيار السماح طوال الوقت من إعدادات التطبيق لمرة واحدة. يمكنك المراجعة لاحقاً عبر فحص صلاحيات التتبع.')),
    actions:[
      TextButton(onPressed:()=>Navigator.pop(ctx),child:Text(tr('Close','إغلاق'))),
      if(!complete)TextButton(onPressed:(){Navigator.pop(ctx);Geolocator.openAppSettings();},child:Text(tr('App settings','إعدادات التطبيق'))),
    ],
   ));
  } finally {permissionPromptInProgress=false;}
 }

Future<void> checkTrackingRequirements() async {
  final location=await Geolocator.checkPermission();
  final notifications=await ph.Permission.notification.status;
  // The battery-optimisation exemption exists on Android only; iOS has Background App Refresh instead (a setting, not a request).
  final battery=Platform.isAndroid?await ph.Permission.ignoreBatteryOptimizations.status:null;
  if(!mounted)return;
  await showDialog<void>(context:context,builder:(ctx)=>AlertDialog(
   title:Text(tr('Tracking setup','إعداد التتبع')),
   content:Text(Platform.isIOS
     ?'Location: $location\nNotifications: $notifications\n\nRequired: Location = Always, Notifications = Allowed, and Background App Refresh = On for Nuqati. If any of these are missing, finish them in iOS Settings > Nuqati.'
     :'Location: $location\nNotifications: $notifications\nBattery optimization exemption: $battery\n\nRequired: Location = Allow all the time, Notifications = Allowed, Battery = Unrestricted. If any of these are missing, finish them in Android settings.'),
   actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Close')),TextButton(onPressed:(){Navigator.pop(ctx);Geolocator.openAppSettings();},child:const Text('App settings')),TextButton(onPressed:()async{Navigator.pop(ctx);await ph.Permission.notification.request();if(Platform.isAndroid)await ph.Permission.ignoreBatteryOptimizations.request();},child:const Text('Request permissions'))]));
 }

 bool gpsReady=false, gpsChecking=false; String nativeGpsState='waiting'; int lastAlertedNativeEventId=0; int lastShownGeofenceSeq=0; int lastLoggedZoneCrossings=0; DateTime lastGeofenceLogAt=DateTime.fromMillisecondsSinceEpoch(0); int lastLoggedWakeCount=-1; DateTime lastIdleLogAt=DateTime.fromMillisecondsSinceEpoch(0); DateTime? lastGpsFix; Timer? gpsWatchdog; bool gpsWarningShown=false; bool permissionPromptInProgress=false;
 static const Map<String,String> urduLabels={
 // added 18 December 2026: these showed Arabic to Urdu readers
 'Set up location once':'لوکیشن ایک بار سیٹ کریں','Later':'بعد میں','Continue':'جاری رکھیں','Thank you. Nuqati can now track trips in the background and send alerts reliably.':'شکریہ۔ نقاطی اب پس منظر میں سفر ریکارڈ کر سکتا ہے اور انتباہات بروقت بھیج سکتا ہے۔','To track automatically with the app closed, Android may require Allow all the time in App settings once. You can also review this later using Check tracking permissions.':'ایپ بند ہونے پر خودکار ٹریکنگ کے لیے اینڈرائیڈ میں ایک بار ایپ کی ترتیبات سے «ہر وقت اجازت دیں» منتخب کرنا پڑ سکتا ہے۔ آپ اسے بعد میں «ٹریکنگ اجازتیں چیک کریں» سے بھی دیکھ سکتے ہیں۔','Safety event saved · live coaching points updated':'حفاظتی واقعہ محفوظ ہو گیا · پوائنٹس اپ ڈیٹ ہو گئے','Time for a break':'وقفے کا وقت ہو گیا','Driving hours':'ڈرائیونگ کے اوقات','Privacy Mode approved and activated':'پرائیویسی موڈ منظور اور فعال ہو گیا','Privacy approval ended; tracking resumed':'پرائیویسی کی منظوری ختم؛ ٹریکنگ دوبارہ شروع','Background location needs attention':'پس منظر لوکیشن پر توجہ درکار ہے','Nuqati needs Location set to Allow all the time, with phone location services enabled, to record trips while the app is closed. Open Android app settings to update permission.':'ایپ بند ہونے پر سفر ریکارڈ کرنے کے لیے نقاطی کو لوکیشن کی «ہر وقت اجازت» اور فون کی لوکیشن سروسز آن چاہییں۔ اجازت بدلنے کے لیے اینڈرائیڈ میں ایپ کی ترتیبات کھولیں۔','Open settings':'سیٹنگز کھولیں','Tracking resumed':'ٹریکنگ دوبارہ شروع ہو گئی','Finish your active trip before requesting Privacy Mode.':'پرائیویسی موڈ کی درخواست سے پہلے جاری سفر ختم کریں۔','Privacy approval is pending. Tracking remains ON.':'پرائیویسی کی منظوری زیر التوا ہے۔ ٹریکنگ جاری ہے۔','Privacy request sent. Tracking remains ON until approved.':'پرائیویسی کی درخواست بھیج دی گئی۔ منظوری تک ٹریکنگ جاری رہے گی۔','Sign out the current driver before signing in again.':'دوبارہ سائن ان کرنے سے پہلے موجودہ ڈرائیور کو سائن آؤٹ کریں۔','Actual scheduled remaining':'شیڈول کے مطابق باقی','Overdue by':'تاخیر','Smart estimated remaining':'اندازے کے مطابق باقی','Smart estimate is advisory; GPS stationary time is not measured engine idling.':'اندازہ صرف رہنمائی کے لیے ہے؛ جی پی ایس پر رکنے کا وقت انجن کے چلتے رہنے کی پیمائش نہیں۔','Engine oil':'انجن آئل','Spark plugs':'اسپارک پلگ','Gear oil':'گیئر آئل','Tyres':'ٹائر','Initial vehicle maintenance details':'گاڑی کی دیکھ بھال کی ابتدائی معلومات','Enter the actual odometer. For each service, choose I don’t know or provide the last change / next due mileage. No unknown values will be guessed.':'اصل اوڈومیٹر درج کریں۔ ہر سروس کے لیے «مجھے معلوم نہیں» منتخب کریں یا پچھلی تبدیلی / اگلی سروس کی ریڈنگ درج کریں۔ نامعلوم قدروں کا اندازہ نہیں لگایا جائے گا۔','Current odometer (km)':'موجودہ اوڈومیٹر (کلومیٹر)','I know the service mileage':'مجھے سروس کی ریڈنگ معلوم ہے','Enter accurate details':'درست معلومات درج کریں','I do not know — record as unknown':'مجھے معلوم نہیں — نامعلوم درج کریں','Mileage provided':'ریڈنگ کی قسم','Last changed at (km)':'پچھلی تبدیلی (کلومیٹر)','Next change at (km)':'اگلی تبدیلی (کلومیٹر)','Odometer (km)':'اوڈومیٹر (کلومیٹر)','Oil type / change interval':'تیل کی قسم / تبدیلی کا وقفہ','5,000 km oil':'5,000 کلومیٹر والا تیل','10,000 km oil':'10,000 کلومیٹر والا تیل','Enter a valid current odometer':'درست موجودہ اوڈومیٹر درج کریں','Enter a valid mileage':'درست ریڈنگ درج کریں','Save details':'معلومات محفوظ کریں','Vehicle maintenance information saved':'گاڑی کی دیکھ بھال کی معلومات محفوظ ہو گئیں','Enter your actual dashboard odometer in kilometres. Do not enter trip distance.':'ڈیش بورڈ کا اصل اوڈومیٹر کلومیٹر میں درج کریں۔ سفر کا فاصلہ درج نہ کریں۔','Save':'محفوظ کریں','Odometer saved on server':'اوڈومیٹر سرور پر محفوظ ہو گیا','Could not save odometer':'اوڈومیٹر محفوظ نہیں ہو سکا','Confirm maintenance completed':'سروس مکمل ہونے کی تصدیق کریں','Only confirm if the service was actually completed. Enter the actual odometer.':'صرف تب تصدیق کریں جب سروس واقعی مکمل ہو۔ اصل اوڈومیٹر درج کریں۔','Service odometer (km)':'سروس کے وقت اوڈومیٹر (کلومیٹر)','Cancel':'منسوخ کریں','Service completed':'سروس مکمل','Service saved. Next maintenance interval started.':'سروس محفوظ ہو گئی۔ اگلی سروس کا وقفہ شروع ہو گیا۔','Could not confirm maintenance':'سروس کی تصدیق نہیں ہو سکی','Maintenance due / overdue':'سروس کا وقت / تاخیر','OVERDUE':'تاخیر','DUE SOON':'جلد درکار','Done — confirm service':'مکمل — سروس کی تصدیق کریں','Choose your own password':'اپنا پاس ورڈ منتخب کریں','Your company gave you a temporary password. Choose your own to continue.':'آپ کی کمپنی نے آپ کو عارضی پاس ورڈ دیا ہے۔ جاری رکھنے کے لیے اپنا پاس ورڈ منتخب کریں۔','Save my password':'میرا پاس ورڈ محفوظ کریں','Turn on phone location to start recording.':'ریکارڈنگ شروع کرنے کے لیے فون کی لوکیشن آن کریں۔','Allow location access to start recording.':'ریکارڈنگ شروع کرنے کے لیے لوکیشن کی اجازت دیں۔','Trip started. Acquiring GPS outdoors; points will record when a valid fix arrives.':'سفر شروع ہو گیا۔ کھلی جگہ پر جی پی ایس سگنل لیا جا رہا ہے؛ درست مقام ملنے پر ریکارڈنگ شروع ہو گی۔','Model':'ماڈل','Door number':'دروازہ نمبر','Odometer':'اوڈومیٹر','Excessive':'شدید','Local driving events · counted on this phone':'مقامی ڈرائیونگ واقعات · اسی فون پر شمار','This trip can now only be changed by your manager.':'اب یہ سفر صرف آپ کا مینیجر بدل سکتا ہے۔','Your company has been told where you are.':'آپ کی کمپنی کو آپ کے مقام کی اطلاع دے دی گئی ہے۔','Vehicle assignment verified online.':'گاڑی کی تفویض آن لائن تصدیق ہو گئی۔',
 'Periodic maintenance':'دوری دیکھ بھال','My Vehicle · Receive / Return':'میری گاڑی · وصولی / واپسی',
 'NUQATI · Driver':'نقاطی · ڈرائیور','A new version of Nuqati is ready':'نقاطی کا نیا ورژن تیار ہے','Restart to update':'اپ ڈیٹ کے لیے دوبارہ شروع کریں','My points':'میرے پوائنٹس','Driving':'ڈرائیونگ','Settings':'ترتیبات',
 'GPS status':'جی پی ایس کی حالت','Ready':'تیار','Check required':'جانچ ضروری','Check GPS':'جی پی ایس چیک کریں',
 'MY SAFE TRIP':'میرا محفوظ سفر','Start green. Stay safe. Earn a better score.':'محفوظ ڈرائیونگ کریں اور بہتر اسکور حاصل کریں۔',
 'Your driving summary':'ڈرائیونگ کا خلاصہ','Speeding':'تیز رفتاری','Braking':'سخت بریک','Acceleration':'تیز ایکسلریشن','Cornering':'تیز موڑ','Phone use':'فون کا استعمال',
 'YOUR DRIVING COACH':'آپ کا ڈرائیونگ کوچ','Small changes make every trip safer and more efficient.':'چھوٹی تبدیلیاں ہر سفر کو زیادہ محفوظ اور مؤثر بناتی ہیں۔',
 'Accelerate smoothly':'رفتار نرمی سے بڑھائیں','Press the accelerator gently to avoid wasting fuel.':'ایندھن بچانے کے لیے ایکسلریٹر آہستہ دبائیں۔',
 'Brake early and gently':'وقت پر آہستہ بریک لگائیں','Leave more distance to reduce sudden braking and brake wear.':'اچانک بریک اور بریک کی گھسائی سے بچنے کے لیے زیادہ فاصلہ رکھیں۔',
 'Keep a steady, safe speed':'مستقل اور محفوظ رفتار رکھیں','Follow posted speed limits and adapt to road conditions.':'رفتار کی حد اور سڑک کے حالات کا خیال رکھیں۔',
 'Tips are general guidance. Your score is a GPS-based estimate, not a measured fuel saving.':'یہ عمومی مشورے ہیں۔ آپ کا اسکور جی پی ایس پر مبنی تخمینہ ہے، ایندھن کی بچت کی پیمائش نہیں۔',
 'Driving safety notifications':'ڈرائیونگ حفاظتی اطلاعات','Mute driving warnings only. Trips, scores and GPS continue.':'صرف ڈرائیونگ انتباہات بند ہوں گے۔ سفر، اسکور اور GPS جاری رہیں گے۔','Driving safety alerts are off':'ڈرائیونگ حفاظتی انتباہات بند ہیں','Enable alerts':'انتباہات فعال کریں','A trip has started. Enable safety notifications in Settings to receive driving warnings. GPS tracking and scoring continue when alerts are off.':'سفر شروع ہو گیا ہے۔ وارننگ کے لیے ترتیبات میں اطلاعات فعال کریں۔ GPS اور اسکور جاری رہیں گے۔',
 'CURRENT SPEED':'موجودہ رفتار','Company speed threshold':'کمپنی کی رفتار کی حد','Harsh braking':'سخت بریک','Harsh acceleration':'تیز ایکسلریشن','Harsh cornering':'تیز موڑ',
 'Acceleration / Deceleration':'رفتار بڑھنا / گھٹنا','Severe events':'شدید واقعات','Driver profile':'ڈرائیور کی معلومات',
 'Name':'نام','Iqama / Saudi ID':'اقامہ / سعودی شناختی نمبر','Iqama / Saudi ID number':'اقامہ / سعودی شناختی نمبر',
 'Phone':'فون','Not provided':'دستیاب نہیں','Company':'کمپنی','Language':'زبان',
 'Check tracking permissions':'ٹریکنگ اجازتیں چیک کریں','Change password':'پاس ورڈ تبدیل کریں',
 'Current password':'موجودہ پاس ورڈ','New password (8+, letters and numbers)':'نیا پاس ورڈ (کم از کم 8، حروف اور اعداد)',
 'Update password':'پاس ورڈ اپ ڈیٹ کریں','LOG OUT':'لاگ آؤٹ','Log out':'لاگ آؤٹ',
 'Password':'پاس ورڈ','Remember me / automatic sign in':'مجھے یاد رکھیں / خودکار لاگ ان',
 'Signing in...':'لاگ ان ہو رہا ہے...','Sign in':'لاگ ان',
 'ENABLE PRIVACY MODE':'پرائیویسی موڈ آن کریں','DISABLE PRIVACY MODE':'پرائیویسی موڈ بند کریں',
 'Tracking setup':'ٹریکنگ کی ترتیب','Close':'بند کریں','App settings':'ایپ کی ترتیبات',
 'Location settings':'مقام کی ترتیبات','App permissions':'ایپ کی اجازتیں',
 'GPS signal lost during trip. Restore location services.':'سفر کے دوران جی پی ایس سگنل ختم ہو گیا۔ لوکیشن سروسز دوبارہ آن کریں۔',
 'Trip in progress':'سفر جاری ہے','Trip ended':'سفر ختم ہوا','Waiting for trip':'سفر کا انتظار',
 'Trip ending in':'سفر ختم ہونے میں','Ends in':'ختم ہونے میں','Speed limit':'رفتار کی حد','Trip':'سفر','In trip':'سفر میں','Ended':'ختم','2 pts per event · 3 severe':'واقعہ 2 پوائنٹس · شدید 3','GPS records during trips and uploads when online. Scores are pilot indicators, not certified ratings.':'سفر کے دوران مقام ریکارڈ ہوتا ہے اور آن لائن ہونے پر اپ لوڈ ہوتا ہے۔ پوائنٹس تجرباتی اشارے ہیں، مصدقہ ریٹنگ نہیں۔','Driver':'ڈرائیور','Vehicle':'گاڑی',
 'Privacy Mode ON':'پرائیویسی موڈ فعال','Privacy Mode OFF':'پرائیویسی موڈ بند',
 'Fleet Driver Companion':'فلیٹ ڈرائیور ساتھی',
 'Select language':'زبان منتخب کریں','Show password':'پاس ورڈ دکھائیں','Hide password':'پاس ورڈ چھپائیں',
 'Enter first odometer reading':'پہلی بار اوڈومیٹر ریڈنگ درج کریں','Correct odometer reading':'اوڈومیٹر ریڈنگ درست کریں',
 'By Al-Riadah Workshop':'الریادہ ورکشاپ کی جانب سے',
 'Request workshop help':'ورکشاپ سے مدد طلب کریں',
 'Workshop assistance':'ورکشاپ کی مدد',
 'Workshop manager / complaint':'ورکشاپ مینیجر / شکایت',
 'Mechanic':'مکینک',
 'Electrician':'الیکٹریشن',
 'Towing':'گاڑی ٹو کروائیں',
 'Describe the issue':'مسئلہ بیان کریں',
 'Share current location?':'کیا موجودہ مقام شیئر کریں؟',
 'Share one GPS point with the workshop for this request. Your Privacy Mode remains unchanged.':'اس درخواست کے لیے ورکشاپ کے ساتھ صرف ایک جی پی ایس مقام شیئر کریں۔ پرائیویسی موڈ تبدیل نہیں ہوگا۔',
 'No':'نہیں',
 'Share':'شیئر کریں',
 'Send request':'درخواست بھیجیں',
 'Request delivered':'درخواست پہنچ گئی',
 'Request NOT delivered. Connect to internet or call the workshop.':'درخواست نہیں پہنچی۔ انٹرنیٹ سے جڑیں یا ورکشاپ کو فون کریں۔',
 'Workshop phone not configured':'ورکشاپ کا فون نمبر درج نہیں ہے',
 'For urgent danger, stop safely and call emergency services. Offline requests cannot be delivered; call directly.':'فوری خطرے میں محفوظ مقام پر رکیں اور ایمرجنسی خدمات کو کال کریں۔ آف لائن درخواست نہیں پہنچ سکتی؛ براہ راست فون کریں۔',
 };
 String tr(String en,String ar)=>language=='ur'?(urduLabels[en]??ar):language=='ar'?ar:en;
 String get tripStateLabel=>privacyMode?tr('Privacy Mode ON','وضع الخصوصية مفعّل'):tripId!=null?tr('In trip','في رحلة'):tripJustEnded?tr('Ended','انتهت'):tr('Waiting for trip','بانتظار رحلة');
 Color get scoreColor=>officialScoreReady?(officialRag=='green'?const Color(0xff62df96):officialRag=='amber'?const Color(0xffffc45b):officialRag=='red'?const Color(0xffff6675):Colors.white54):(score>=90?const Color(0xff62df96):score>=60?const Color(0xffffc45b):const Color(0xffff6675));
 String get rating=>officialScoreReady?(officialRag??'NO DATA').toUpperCase():(score>=90?'GREEN':score>=60?'AMBER':'RED');
 // Driver's live trip points are calculated on-device, including without internet.
 // The server retains its independent, distance-normalized historical score.
 // App-only coaching: normal 2 points and excessive 3 points; backend RAG untouched.
 Future<void> _persistLocalTripScore() async {
   final id=tripId;if(id==null)return;
   try {await _secureStore.write(key:'nuqati_live_trip_score',value:jsonEncode({
     'trip_id':id,'score':score,'speeding':speedingCount,'braking':brakingCount,
     'acceleration':accelerationCount,'cornering':corneringCount,'severe':severeCount,'phone_use':phoneUseCount,
   }));}catch(e){await nuqatiLog('LOCAL_SCORE_SAVE_FAILED',e);}
 }
 Future<void> _restoreLocalTripScore(int id) async {
   try {
     final raw=await _secureStore.read(key:'nuqati_live_trip_score');
     if(raw==null)return;
     final data=jsonDecode(raw) as Map<String,dynamic>;
     if(data['trip_id']!=id||!mounted||tripId!=id)return;
     setState((){
       score=((data['score'] as num?)?.toDouble()??100).clamp(0.0,100.0);
       speedingCount=(data['speeding'] as num?)?.toInt()??0;
       brakingCount=(data['braking'] as num?)?.toInt()??0;
       accelerationCount=(data['acceleration'] as num?)?.toInt()??0;
       corneringCount=(data['cornering'] as num?)?.toInt()??0;
       severeCount=(data['severe'] as num?)?.toInt()??0;
       phoneUseCount=(data['phone_use'] as num?)?.toInt()??0;
     });
   }catch(e){await nuqatiLog('LOCAL_SCORE_RESTORE_FAILED',e);}
 }
 Future<void> _clearLocalTripScore() async {
   try{await _secureStore.delete(key:'nuqati_live_trip_score');}catch(_){}
 }
 Future<void> restoreCameraActivityMonitoring() async {
  // Always on: an opt-out saved by an older version is removed and ignored.
  await _secureStore.delete(key:'nuqati_camera_activity_monitoring');
  if(mounted)setState(()=>cameraActivityMonitoring=true);
  startCameraActivityObservation();
  unawaited(flushCameraObservations());
 }
 void startCameraActivityObservation(){
  cameraActivitySubscription?.cancel();
  if(!cameraActivityMonitoring)return;
  cameraActivitySubscription=cameraActivityEvents.receiveBroadcastStream().listen((value){
   if(!mounted||!cameraActivityMonitoring)return;
   final busy=value==true;
   if(busy!=otherCameraBusy){otherCameraBusy=busy;cameraBusySince=busy?DateTime.now():null;}
  },onError:(Object error){unawaited(nuqatiLog('CAMERA_ACTIVITY_OBSERVER_UNAVAILABLE',error));});
 }
 void evaluateCameraActivity(double speed){
  unawaited(evaluatePhoneUse(speed));   // the two phone-use events (a phone call, phone text); see below
  if(Platform.isIOS)return;   // on iPhone a call is one of those two events; what follows is Android's "another app has the camera"
  if(privacyMode||tripId==null||!otherCameraBusy||speed<=cameraWarningSpeedKmh)return;
  final now=DateTime.now();
  if(cameraBusySince==null||now.difference(cameraBusySince!).inSeconds<5)return;
  if(lastCameraObservation!=null&&now.difference(lastCameraObservation!).inMinutes<5)return;
  lastCameraObservation=now;
  if(mounted){setState((){phoneUseCount++;});}else{phoneUseCount++;}
  unawaited(takePhoneUsePoints('possible_camera_use_driving'));
  // Android: another app opened a camera. iPhone: a call is in progress (iOS does not tell apps about the camera).
  final warning=Platform.isIOS
   ?say('Do not use calls or video calls while driving. It is dangerous.','لا تستخدم المكالمات أو مكالمات الفيديو أثناء القيادة، فهي خطيرة.','گاڑی چلاتے ہوئے کال یا ویڈیو کال نہ کریں۔ یہ خطرناک ہے۔')
   :say('Do not use video calls while driving. It is dangerous.','لا تستخدم مكالمات الفيديو أثناء القيادة، فهي خطيرة.','گاڑی چلاتے ہوئے ویڈیو کال نہ کریں۔ یہ خطرناک ہے۔');
  notifyDriver(warning,severe:true);
  // Shown even when driving-warning notifications are muted: this one is a safety rule of the company, not a coaching tip.
  unawaited(initializeViolationAlerts(requestPermission:false).then((_)=>nuqatiAlerts.show(73429,
      Platform.isIOS?say('Call while driving','مكالمة أثناء القيادة','ڈرائیونگ کے دوران کال'):say('Video call while driving','مكالمة فيديو أثناء القيادة','ڈرائیونگ کے دوران ویڈیو کال'),warning,
      const NotificationDetails(android:AndroidNotificationDetails('nuqati_violations_v1','Driving safety warnings',timeoutAfter:nuqatiAlertLifetimeMs,visibility:NotificationVisibility.public,importance:Importance.high,priority:Priority.high),
        iOS:DarwinNotificationDetails(presentAlert:true,presentSound:true,interruptionLevel:InterruptionLevel.timeSensitive))))
    .catchError((Object e){unawaited(nuqatiLog('CAMERA_ALERT_FAILED',e));}));
  unawaited(sendCameraActivityObservation(speed));
 }
 // Kept on the phone until the server has it, so an observation made without internet is not lost.
 Future<void> sendCameraActivityObservation(double speed) async {
  final now=DateTime.now().toUtc();
  final id='camera_${now.microsecondsSinceEpoch}';
  try{
   final db=await openTrackingDatabase();
   await db.execute('CREATE TABLE IF NOT EXISTS camera_observation_queue (event_id TEXT PRIMARY KEY, payload TEXT NOT NULL)');
   await db.insert('camera_observation_queue',{'event_id':id,'payload':jsonEncode({'event_id':id,'event_type':Platform.isIOS?'call_active_driving':'possible_camera_use_driving',
    'speed_kmh':speed,'observed_at':now.toIso8601String()})},conflictAlgorithm:ConflictAlgorithm.ignore);
   await nuqatiLog('CAMERA_USE_WHILE_DRIVING speed_kmh=${speed.toStringAsFixed(0)}');
  }catch(e){await nuqatiLog('CAMERA_OBSERVATION_QUEUE_FAILED',e);}
  await flushCameraObservations();
 }
 Future<void> flushCameraObservations() async {
  if(token.isEmpty)return;
  try{
   final db=await openTrackingDatabase();
   await db.execute('CREATE TABLE IF NOT EXISTS camera_observation_queue (event_id TEXT PRIMARY KEY, payload TEXT NOT NULL)');
   for(final row in await db.query('camera_observation_queue',limit:50)){
    try{
     await call('/api/v1/mobile/safety-observation',method:'POST',body:jsonDecode(row['payload'] as String));
    }on NuqatiApiException catch(e){
     if(e.statusCode!=409&&e.statusCode!=422)return;   // kept for the next try (session, server)
     await nuqatiLog('CAMERA_OBSERVATION_REFUSED status=${e.statusCode} ${e.detail}');
    }
    await db.delete('camera_observation_queue',where:'event_id=?',whereArgs:[row['event_id']]);
   }
  }catch(e){await nuqatiLog('CAMERA_OBSERVATION_UPLOAD_DEFERRED',e);}
 }
 // Phone use while driving (December 2026): two events, both from the native state asked here. A phone call: any call in
 // progress. Phone text: typing or using an app that is not a map (how that is known differs by phone; see the native side). Asked
 // about every two seconds, only during a trip above the company's speed; the rules are NuqatiPhoneUseWatch (nuqati_driver_help.dart).
 final NuqatiPhoneUseWatch phoneUseWatch=NuqatiPhoneUseWatch();
 DateTime? lastPhoneUsePoll; bool phoneUsePolling=false, phoneUseStateFailed=false;
 bool? usageAccess; bool usageAccessLater=false;
 Future<void> evaluatePhoneUse(double speed) async {
  if(privacyMode||tripId==null||speed<=cameraWarningSpeedKmh){phoneUseWatch.reset();inCab('phone_use',false,speed);return;}
  final now=DateTime.now();
  // calling for help is not a violation: nothing is counted or sounded for ten minutes after an emergency number was dialed from the app
  if(nuqatiEmergencyQuiet(emergencyDialAt,now)){phoneUseWatch.reset();inCab('phone_use',false,speed);return;}
  if(phoneUsePolling||(lastPhoneUsePoll!=null&&now.difference(lastPhoneUsePoll!).inMilliseconds<1500))return;
  phoneUsePolling=true;lastPhoneUsePoll=now;
  try{
   final state=await nuqatiNative.invokeMethod<Map<dynamic,dynamic>>('phoneUseState');
   if(state==null)return;
   if(Platform.isAndroid){final allowed=state['usage_access']==true;if(allowed!=usageAccess){if(mounted){setState(()=>usageAccess=allowed);}else{usageAccess=allowed;}}}
   final calling=nuqatiPhoneCall(state), texting=nuqatiPhoneText(state,ios:Platform.isIOS);
   inCab('phone_use',calling||texting,speed);
   final kinds=phoneUseWatch.observe(call:calling,text:texting,now:now);
   for(final kind in kinds){recordPhoneUse(kind,speed);}
  }catch(e){
   if(!phoneUseStateFailed){phoneUseStateFailed=true;unawaited(nuqatiLog('PHONE_USE_STATE_UNAVAILABLE',e));}
  }finally{phoneUsePolling=false;}
 }
 // In-vehicle buzzer / voice (19 December 2026) for what the app judges itself: the road's limit and phone use. The sound
 // itself is made by the native recorder (NuqatiInCabAlerts in Kotlin and Swift), which keeps the delay, the duration and the
 // repeats; it is told here whether the event is going on. "Not going on" is sent once, not at every check.
 final Map<String,bool> inCabActive={};
 void inCab(String kind,bool active,double speed){
  if(!active&&inCabActive[kind]!=true)return;
  inCabActive[kind]=active;
  unawaited(nuqatiNative.invokeMethod('inCabAlert',{'kind':kind,'active':active,'speed_kmh':speed}).catchError((Object e)=>nuqatiLog('IN_CAB_ALERT_FAILED',e)));
 }
 void recordPhoneUse(String kind,double speed){
  if(mounted){setState((){phoneUseCount++;});}else{phoneUseCount++;}
  unawaited(takePhoneUsePoints(kind));
  final words=nuqatiPhoneUseWarning(language,kind);
  notifyDriver(words[1],severe:true);
  unawaited(initializeViolationAlerts(requestPermission:false).then((_)=>nuqatiAlerts.show(kind==nuqatiPhoneCallEvent?73430:73431,words[0],words[1],
      const NotificationDetails(android:AndroidNotificationDetails('nuqati_violations_v1','Driving safety warnings',timeoutAfter:nuqatiAlertLifetimeMs,visibility:NotificationVisibility.public,importance:Importance.high,priority:Priority.high),
        iOS:DarwinNotificationDetails(presentAlert:true,presentSound:true,interruptionLevel:InterruptionLevel.timeSensitive))))
    .catchError((Object e){unawaited(nuqatiLog('PHONE_USE_ALERT_FAILED',e));}));
  unawaited(sendPhoneUseObservation(speed,kind));
 }
 // The same queue as the camera observation: kept on the phone until the server has it.
 Future<void> sendPhoneUseObservation(double speed,String kind) async {
  final now=DateTime.now().toUtc();
  final id='phone_${now.microsecondsSinceEpoch}';
  try{
   final db=await openTrackingDatabase();
   await db.execute('CREATE TABLE IF NOT EXISTS camera_observation_queue (event_id TEXT PRIMARY KEY, payload TEXT NOT NULL)');
   await db.insert('camera_observation_queue',{'event_id':id,'payload':jsonEncode({'event_id':id,'event_type':kind,'speed_kmh':speed,'observed_at':now.toIso8601String()})},conflictAlgorithm:ConflictAlgorithm.ignore);
   await nuqatiLog('PHONE_USE_WHILE_DRIVING kind=$kind speed_kmh=${speed.toStringAsFixed(0)}');
  }catch(e){await nuqatiLog('PHONE_USE_QUEUE_FAILED',e);}
  await flushCameraObservations();
 }
 // Two points off the trip's 100 for a phone use, like any other warning: written to the phone's table (so the trip's final points
 // count it, whoever works them out), and shown at once.
 Future<void> takePhoneUsePoints(String kind) async {
  final id=tripId;if(id==null)return;
  try{
   final db=await openTrackingDatabase();
   await nuqatiRecordPhoneUsePoints(db,id,kind,DateTime.now());
   final points=nuqatiPointsFromCounts(await nuqatiCountLocalEvents(db,id)).toDouble();
   if(tripId==id){if(mounted){setState(()=>score=points);}else{score=points;}}
  }catch(e){await nuqatiLog('PHONE_USE_POINTS_FAILED',e);}
  await _persistLocalTripScore();
 }
 // Android: whether the driver allowed "Usage access" (asked when the app opens and when it comes back from Settings).
 Future<void> refreshUsageAccess() async {
  if(!Platform.isAndroid)return;
  try{
   final state=await nuqatiNative.invokeMethod<Map<dynamic,dynamic>>('phoneUseState');
   final allowed=state?['usage_access']==true;
   if(mounted&&allowed!=usageAccess)setState(()=>usageAccess=allowed);
  }catch(e){unawaited(nuqatiLog('USAGE_ACCESS_CHECK_FAILED',e));}
 }
 Future<void> openUsageAccess() async {
  try{await nuqatiNative.invokeMethod('openUsageAccess');}catch(e){unawaited(nuqatiLog('USAGE_ACCESS_SETTINGS_FAILED',e));}
 }
 // Home's strip for Android's Usage access: nothing on iPhone, nothing once allowed or after "Later".
 Widget usageAccessStrip()=>Platform.isAndroid&&usageAccess==false&&!usageAccessLater
   ?NuqatiUsageAccessStrip(language:language,onOpenSettings:()=>unawaited(openUsageAccess()),onLater:()=>setState(()=>usageAccessLater=true))
   :const SizedBox.shrink();
 void notifyDriver(String message,{bool severe=false}){
   final now=DateTime.now();
   if(lastAlertAt!=null&&now.difference(lastAlertAt!).inSeconds<8)return;
   lastAlertAt=now; if(mounted)setState(()=>alert=message);
 }
 void evaluate(Position p){
   final now=DateTime.now();
   if(p.accuracy>35||now.difference(p.timestamp).inSeconds>5)return;
   lastGpsFix=now;if(mounted&&(!gpsReady||gpsWarningShown))setState(()=>gpsReady=true);gpsWarningShown=false;
   final newSpeed=p.speed.isFinite&&p.speed>0?p.speed*3.6:0.0;
   double newAccel=0;
   if(lastPosition!=null&&lastTime!=null){
     final secs=now.difference(lastTime!).inMilliseconds/1000;
     if(secs>=1&&secs<=12)newAccel=(newSpeed-speedKmh)/secs;
   }
   if(mounted)setState((){speedKmh=newSpeed;accelerationKmhS=newAccel;});
   bool harshCorner=false;
   if(newSpeed>=20&&p.heading.isFinite&&p.heading>=0&&p.accuracy<=20){
     if(lastLocalHeading!=null&&lastLocalHeadingAt!=null){
       final secs=now.difference(lastLocalHeadingAt!).inMilliseconds/1000;
       final turn=((p.heading-lastLocalHeading!+540)%360)-180;
       harshCorner=secs>=1&&secs<=5&&turn.abs()/secs>=18;
     }
     lastLocalHeading=p.heading;lastLocalHeadingAt=now;
   }else{lastLocalHeading=null;lastLocalHeadingAt=null;}
   evaluateCameraActivity(newSpeed);
   // Background tracking owns notification-aligned event counts and live provisional scoring.
   lastPosition=p;lastTime=now;
 }

 Future<void> _loadSafetyCounts(int id) async {
  if(safetyCountsLoading)return;
  safetyCountsLoading=true;
  try{
   final db=await openTrackingDatabase();
   // Native Android saves its violations before emitting notifications. Read directly
   // from native SQLite for near-live counts, without waiting for the 30/60s importer.
   // Flutter-originated legacy trips continue to read their original queue.
   List<Map<String,Object?>> rows;
   if(Platform.isAndroid && id>=nuqatiNativeIdOffset){
    final nativePath=path.join(await getDatabasesPath(),'nuqati_native_tracking.db');
    if(await File(nativePath).exists()){
     final nativeDb=await openDatabase(nativePath,readOnly:true,singleInstance:false);
     try{
      rows=await nativeDb.rawQuery('SELECT kind AS event_type, COUNT(*) AS total FROM events WHERE trip_id=? GROUP BY kind',[id-nuqatiNativeIdOffset]);
     }finally{await nativeDb.close();}
    }else{
     rows=await db.rawQuery('SELECT event_type, COUNT(*) AS total FROM safety_live_events WHERE trip_id=? GROUP BY event_type',[id]);
    }
   }else if(Platform.isIOS && id>=nuqatiNativeIdOffset){
    final native=await nuqatiNative.invokeListMethod<dynamic>('eventCounts',{'trip_id':id-nuqatiNativeIdOffset});
    rows=(native??const []).map((e)=>Map<String,Object?>.from(e as Map)).toList();
   }else{
    rows=await db.rawQuery('SELECT event_type, COUNT(*) AS total FROM safety_live_events WHERE trip_id=? GROUP BY event_type',[id]);
   }
   final phoneUses=await nuqatiCountPhoneUse(db,id);   // phone use costs 2 points each, with the driving events
   final road=await nuqatiCountRoadSpeeding(db,id);   // the road's own limit: counted always, points only when On
   if(!mounted||tripId!=id)return;
   if(road.on+road.trial!=roadSpeedingCount){roadTrip=id;setState(()=>roadSpeedingCount=road.on+road.trial);}
   int sp=0,br=0,ac=0,co=0;
   for(final row in rows){final total=(row['total'] as num?)?.toInt()??0;switch(row['event_type']){
    case 'speeding':case 'excessive_speeding':sp+=total;break;
    case 'harsh_braking':case 'excessive_harsh_braking':br+=total;break;
    case 'harsh_acceleration':case 'excessive_harsh_acceleration':ac+=total;break;
    case 'harsh_cornering':co=total;break;
   }}
   final severe=rows.where((r)=>(r['event_type'] as String).startsWith('excessive_')).fold<int>(0,(sum,r)=>sum+((r['total'] as num?)?.toInt()??0));
   final points=nuqatiPointsFromCounts({for(final row in rows) row['event_type'] as String:(row['total'] as num).toInt(),if(phoneUses>0)nuqatiPhoneUsePointsKey:phoneUses,if(road.on>0)nuqatiRoadSpeedingKey:road.on}).toDouble();
   if(sp!=speedingCount||br!=brakingCount||ac!=accelerationCount||co!=corneringCount||severe!=severeCount||points!=score){
    setState((){speedingCount=sp;brakingCount=br;accelerationCount=ac;corneringCount=co;severeCount=severe;score=points;});
    await _persistLocalTripScore();
    await nuqatiLog('LIVE_COACHING_COUNTS_SYNCED speed=$sp braking=$br acceleration=$ac cornering=$co');
   }
  }catch(e){await nuqatiLog('LOCAL_SAFETY_COUNTER_READ_FAILED',e);}
  finally{safetyCountsLoading=false;}
 }
 Future<void> _onSafetyEvent(Map<String,dynamic>? event) async {
  if(!mounted||event==null||privacyMode)return;
  final id=(event['trip_id'] as num?)?.toInt();
  if(id==null||id!=tripId)return;
  await _loadSafetyCounts(id);
   if(mounted)setState(()=>alert=tr('Safety event saved · live coaching points updated','تم حفظ حدث السلامة وتحديث نقاط القيادة')); 
 }
 DateTime? lastEndedAt;
 // "Ended" is shown for 10 seconds after a trip ends, then the state goes back to "Waiting for trip" by itself (the last trip's result stays below).
 Timer? endedLabelTimer;
 static const int endedLabelSeconds=10;
 bool get tripJustEnded=>completedTrip&&lastEndedAt!=null&&DateTime.now().toUtc().difference(lastEndedAt!).inSeconds<endedLabelSeconds;
 void showEndedThenWaiting(){endedLabelTimer?.cancel();endedLabelTimer=Timer(const Duration(seconds:endedLabelSeconds),(){if(mounted)setState((){});});}
 int? lastOfficialTripId;
 double? previousOfficialScore;
 String officialFeedback='';
 String localTripFeedback='';
 int? localResultPoints;
 int? localResultPreviousPoints;
 void refreshLocalTripFeedbackLanguage(){
  final points=localResultPoints;
  if(points!=null && localTripFeedback.isNotEmpty){
   localTripFeedback=nuqatiLocalProgressMessage(points,localResultPreviousPoints,language);
  }
 }
 Future<void> showLocalTripResult(int id) async {
  try {
   final db=await openTrackingDatabase();
   final row=await db.query('local_score_history',where:'trip_id = ?',whereArgs:[id],limit:1);
   if(row.isEmpty)return;
   final points=(row.first['points'] as num).toInt();
   final older=await db.query('local_score_history',where:'trip_id != ? AND ended_at < ?',whereArgs:[id,row.first['ended_at']],orderBy:'ended_at DESC',limit:1);
   final currentEnd=DateTime.tryParse(row.first['ended_at'] as String)?.toLocal();
   final priorEnd=older.isEmpty?null:DateTime.tryParse(older.first['ended_at'] as String)?.toLocal();
   final sameDay=currentEnd!=null&&priorEnd!=null&&currentEnd.year==priorEnd.year&&currentEnd.month==priorEnd.month&&currentEnd.day==priorEnd.day;
   final previous=sameDay?(older.first['points'] as num).toInt():null;
   final message=nuqatiLocalProgressMessage(points,previous,language);
   if(mounted)setState((){score=points.toDouble();localResultPoints=points;localResultPreviousPoints=previous;localTripFeedback=message;});
  }catch(e){await nuqatiLog('LOCAL_SCORE_DISPLAY_FAILED',e);}
 }

 String? officialRag;
 bool officialLowerBetter=false;
 Timer? officialPollTimer;
 // Official Flexible RAG stays exclusively on backend reports.
 // This app never requests, converts, or validates a backend driver score.
 Future<void> _checkOfficialTripScore() async {}
 void _scheduleOfficialScoreCheck() {}
 // Driving hours (December 2026): the server works out, from the trips, when the driver's next break is due under his company's
 // rules (backend/app/features/driving_hours.py). The phone asks every five minutes and counts down by itself in between: a line on
 // the Driving page ("Break in 25 min"), and a warning with sound 30 and 10 minutes before and when the break is due. Never a score.
 DateTime? breakDueAt; List<int> breakWarnBefore=const [30,10]; int breakLengthMin=45; final Set<String> breakWarned={};
 Timer? drivingHoursTimer; Timer? drivingHoursTick; String drivingHoursLine=''; bool drivingHoursTripSeen=false;
 // The road's own speed limit on the Driving page (December 2026), when the company's setting "Speeding by road limit" is On
 // (backend/app/features/road_speed.py). The gauge shows the road's limit instead of the company's single number, and over it by
 // more than the company's margin for its hold time the driver hears a warning and the Speeding count goes up (unless the phone's
 // own rule already counted that moment). The road pieces round him come from the server cell by cell (NuqatiRoadLimits).
 final NuqatiRoadLimits roadLimits=NuqatiRoadLimits(); final NuqatiRoadStore roadStore=NuqatiRoadStore(); bool roadSyncing=false; bool roadSpeedOn=false, roadFetching=false, roadOverWarned=false;
 int? roadLimitKmh; int roadSpeedingCount=0, roadCountAtOver=0; int? roadTrip; DateTime roadNextAsk=DateTime.fromMillisecondsSinceEpoch(0);
 DateTime? roadOverSince, roadUnderSince; List<double>? roadLastPoint; double? roadHeading; final NuqatiRoadEntryWatch roadEntryWatch=NuqatiRoadEntryWatch();
 // Truck ban times (20 December 2026, the owner): for a truck (HV/MT) that is not exempt, the policy carries the cities' and roads'
 // ban hours (backend/app/features/truck_bans.py). A line on the Driving page says whether trucks may enter the nearest one now and
 // until when; during a trip the driver hears a buzzer and a voice when approaching a city under ban, a banned road ahead, a ban
 // starting in 30 and 10 minutes while inside, and when inside during the ban. An entry from outside during the ban is sent to the
 // server, which checks it before the manager sees it (and before it counts in the score, if the company chose so).
 List<Map<String,dynamic>> truckBanRules=const []; final NuqatiTruckBanWatch truckBanWatch=NuqatiTruckBanWatch();
 String truckBanLine=''; bool truckBanOn=false; int? truckBanTrip;
 DateTime truckBanLineAt=DateTime.fromMillisecondsSinceEpoch(0), truckBanCheckedAt=DateTime.fromMillisecondsSinceEpoch(0);
 void tickTruckBans(Map<String,dynamic> state){
  if(!mounted||token.isEmpty||privacyMode||isPassenger||truckBanRules.isEmpty){
   if(truckBanLine.isNotEmpty&&mounted)setState(()=>truckBanLine='');
   return;
  }
  final parts=(state['last_position']??'').toString().split(',');
  final lat=parts.length>=2?double.tryParse(parts[0]):null, lon=parts.length>=2?double.tryParse(parts[1]):null;
  final fixMs=(state['last_accepted_fix_ms'] as num?)?.toInt()??0;
  final now=DateTime.now();
  final fresh=lat!=null&&lon!=null&&now.millisecondsSinceEpoch-fixMs<30000;
  if(now.difference(truckBanLineAt).inSeconds>=30){
   truckBanLineAt=now;
   final status=nuqatiTruckBanStatus(truckBanRules,lat,lon,now,language);
   if(status.text!=truckBanLine||status.banned!=truckBanOn)setState((){truckBanLine=status.text;truckBanOn=status.banned;});
  }
  if(tripId==null){if(truckBanTrip!=null){truckBanWatch.reset();truckBanTrip=null;}return;}
  if(truckBanTrip!=tripId){truckBanWatch.reset();truckBanTrip=tripId;}
  if(!fresh||now.difference(truckBanCheckedAt).inSeconds<10)return;
  truckBanCheckedAt=now;
  final la=lat!, lo=lon!;
  for(final alert in truckBanWatch.check(truckBanRules,la,lo,now)){
   final words=nuqatiTruckBanWords(alert);
   unawaited(nuqatiNative.invokeMethod('inCabSay',{'words':words}).catchError((Object e)=>nuqatiLog('TRUCK_BAN_SAY_FAILED',e)));
   unawaited(showViolationAlert(words[language=='ar'?'ar':language=='ur'?'ur':'en']!,2900,title:say('Truck ban','منع الشاحنات','ٹرکوں پر پابندی')));
   unawaited(nuqatiLog('TRUCK_BAN_ALERT kind=${alert.kind} rule=${alert.rule['id']}'));
   if(alert.report)unawaited(reportTruckBanEntry(alert.rule,now,la,lo));
  }
 }
 Future<void> reportTruckBanEntry(Map<String,dynamic> rule,DateTime at,double lat,double lon) async {
  try{await call('/api/v1/mobile/truck-bans/entered',method:'POST',body:{'rule_id':rule['id'],'at':at.toUtc().toIso8601String(),'lat':lat,'lon':lon});}
  catch(e){await nuqatiLog('TRUCK_BAN_ENTRY_NOT_SENT',e);}
 }
 // The owner, 23 December 2026: "if the road is 110 and the limit I set is 100, ignore mine; if the road's speed is not clear, the
 // general speed applies." While the road's limit is known and the company judges by it (On, not Trial), the recorder is told every
 // few seconds, and its general speed rule stays silent; it applies again 15 s after the last telling, or at once when told "no".
 bool roadJudges=false; DateTime roadJudgesToldAt=DateTime.fromMillisecondsSinceEpoch(0);
 void tellRoadJudges(bool judges){
  final now=DateTime.now();
  if(judges==roadJudges&&(!judges||now.difference(roadJudgesToldAt).inSeconds<5))return;
  roadJudges=judges;roadJudgesToldAt=now;
  unawaited(nuqatiNative.invokeMethod('roadRule',{'judges':judges}).catchError((Object e)=>nuqatiLog('ROAD_RULE_NOT_TOLD',e)));
 }
 void tickRoadSpeed(Map<String,dynamic> state){
  if(!mounted||token.isEmpty||privacyMode||isPassenger||tripId==null){
   if(roadLimitKmh!=null&&mounted)setState(()=>roadLimitKmh=null);
   roadOverSince=null;roadOverWarned=false;tellRoadJudges(false);return;
  }
  if(roadTrip!=tripId){roadTrip=tripId;roadSpeedingCount=0;roadOverSince=null;roadOverWarned=false;roadLastPoint=null;roadHeading=null;roadEntryWatch.reset();}
  // "latitude,longitude,accuracy" from the recorder (the iPhone's status has no separate accuracy; an older recorder sends no accuracy:
  // the fix was already accepted by the recorder's own filter, so it counts as good)
  final parts=(state['last_position']??'').toString().split(',');
  final lat=parts.length>=2?double.tryParse(parts[0]):null, lon=parts.length>=2?double.tryParse(parts[1]):null;
  final fixMs=(state['last_accepted_fix_ms'] as num?)?.toInt()??0;
  final accuracy=(parts.length>=3?double.tryParse(parts[2]):null)??(state['last_accuracy_m'] as num?)?.toDouble()??20.0;
  final now=DateTime.now();
  if(lat==null||lon==null||now.millisecondsSinceEpoch-fixMs>10000){
   inCab('road_speeding',false,0);tellRoadJudges(false);
   if(roadLimitKmh!=null)setState(()=>roadLimitKmh=null);
   return;
  }
  final last=roadLastPoint;
  if(last==null){roadLastPoint=[lat,lon];}
  else{
   final moved=NuqatiRoadLimits.distanceTo(lat,lon,[0,0,0,last[0],last[1],last[0],last[1]]);
   if(moved>=15){roadHeading=NuqatiRoadLimits.bearing(last[0],last[1],lat,lon);roadLastPoint=[lat,lon];}
  }
  final missing=roadLimits.missing(lat,lon);
  if(!roadFetching&&now.isAfter(roadNextAsk)&&(missing.isNotEmpty||roadLimits.version==0)){
   roadFetching=true;
   unawaited(() async {
    final ask=missing.isEmpty?NuqatiRoadLimits.around(lat,lon):missing;
    // offline maps (16 December 2026): the cells kept on the phone first, so the limit shows at once and without internet
    try{final saved=await roadStore.load(ask);if(saved!=null){roadLimits.apply(saved);roadSpeedOn=true;}}catch(e){await nuqatiLog('ROAD_SPEED_STORE_READ_FAILED',e);}
    try{
     if(!online&&roadLimits.missing(lat,lon).isEmpty){roadNextAsk=DateTime.now().add(const Duration(seconds:30));return;}
     final r=await call('/api/v1/mobile/road-speed/cells?categories=2&cells=${ask.join(',')}');   // 2: between cities and turns
     if(r['enabled']==true){roadLimits.apply(r);roadSpeedOn=true;unawaited(roadStore.save(r).catchError((Object e)=>nuqatiLog('ROAD_SPEED_STORE_SAVE_FAILED',e)));}
     else{roadSpeedOn=false;roadNextAsk=DateTime.now().add(const Duration(minutes:5));if(mounted&&roadLimitKmh!=null)setState(()=>roadLimitKmh=null);}
    }catch(e){roadNextAsk=DateTime.now().add(const Duration(seconds:30));await nuqatiLog('ROAD_SPEED_CELLS_UNAVAILABLE',e);}
    finally{roadFetching=false;}
   }());
  }
  if(!roadSpeedOn){inCab('road_speeding',false,0);tellRoadJudges(false);return;}
  final limit=roadLimits.limitAt(lat,lon,roadHeading,accuracy);
  tellRoadJudges(limit!=null&&roadLimits.mode=='on');
  if(limit!=roadLimitKmh)setState(()=>roadLimitKmh=limit);
  inCab('road_speeding',limit!=null&&speedKmh>limit+roadLimits.marginKmh,speedKmh);
  // entering a slower road or a turn (23 December 2026): the recorder says the reminder when the company chose it
  final entered=roadEntryWatch.check(limit,roadLimits.lastWasTurn,speedKmh,now);
  if(entered!=null)unawaited(nuqatiNative.invokeMethod('inCabAlert',{'kind':'road_limit_change','moment':true,'limit_kmh':entered.limitKmh,'turn':entered.turn}).catchError((Object e)=>nuqatiLog('ROAD_ENTRY_ALERT_FAILED',e)));
  if(limit!=null&&speedKmh>limit+roadLimits.marginKmh){
   roadUnderSince=null;
   if(roadOverSince==null){roadOverSince=now;roadCountAtOver=speedingCount;}
   if(!roadOverWarned&&now.difference(roadOverSince!).inSeconds>=roadLimits.holdSeconds){
    roadOverWarned=true;
    if(speedingCount<=roadCountAtOver){setState(()=>roadSpeedingCount+=1);unawaited(takePhoneUsePoints(roadLimits.mode=='on'?nuqatiRoadSpeedingKey:'${nuqatiRoadSpeedingKey}_trial'));}
    unawaited(showViolationAlert(say('Speed limit $limit km/h here. Please slow down.','حد السرعة هنا $limit كم/س. خفف السرعة من فضلك.','یہاں رفتار کی حد $limit کلومیٹر فی گھنٹہ ہے۔ براہ کرم رفتار کم کریں۔'),2801,title:tr('Speed limit','حد السرعة')));
   }
  }else{
   roadUnderSince??=now;
   if(now.difference(roadUnderSince!).inSeconds>=4){roadOverSince=null;roadOverWarned=false;}
  }
 }
 Future<void> refreshDrivingHours() async {
  if(!mounted||token.isEmpty||privacyMode||isPassenger)return;
  try{
   final r=await call('/api/v1/mobile/driving-hours');
   final due=r['enabled']==true&&r['break_due_at'] is String?DateTime.tryParse(r['break_due_at'] as String):null;
   final warn=r['warn_before_min'];
   breakWarnBefore=warn is List?warn.whereType<num>().map((n)=>n.toInt()).toList():const [30,10];
   if(r['break_min'] is num)breakLengthMin=(r['break_min'] as num).toInt();
   breakDueAt=due?.toUtc();
   tickDrivingHours();
  }catch(e){await nuqatiLog('DRIVING_HOURS_UNAVAILABLE',e);}
 }
 String breakText(int minutes){
  final h=minutes~/60,m=minutes%60;
  return english?(h>0?'$h h $m min':'$m min'):(h>0?'$h س $m د':'$m د');
 }
 void tickDrivingHours(){
  // a trip has just started: ask once the server has it (the trip itself counts toward the next break)
  if(tripId!=null&&!drivingHoursTripSeen){unawaited(Future<void>.delayed(const Duration(seconds:45),refreshDrivingHours));}
  drivingHoursTripSeen=tripId!=null;
  final due=breakDueAt;
  String line='';
  if(due!=null&&tripId!=null){
   final left=due.difference(DateTime.now().toUtc()).inSeconds/60.0;
   final mins=left.ceil();
   line=mins<=0?tr('Time for a break','حان وقت الاستراحة'):say('Break in ${breakText(mins)}','استراحة بعد ${breakText(mins)}','وقفہ ${breakText(mins)} میں');
   final key=due.toIso8601String();
   for(final w in breakWarnBefore){
    if(left>0&&left<=w&&breakWarned.add('$key/$w')){
     unawaited(showViolationAlert(say('A $breakLengthMin-minute break is due in ${breakText(mins)}. Plan a safe place to stop.','الاستراحة ($breakLengthMin دقيقة) بعد ${breakText(mins)}. خطط لمكان آمن للتوقف.','$breakLengthMin منٹ کا وقفہ ${breakText(mins)} میں ہے۔ رکنے کے لیے محفوظ جگہ کا سوچ لیں۔'),2700+w,title:tr('Driving hours','ساعات القيادة')));
    }
   }
   if(left<=0&&breakWarned.add('$key/0')){
    unawaited(showViolationAlert(say('Time for a $breakLengthMin-minute break. Stop when it is safe.','حان وقت الاستراحة ($breakLengthMin دقيقة). توقف عندما يكون ذلك آمنًا.','$breakLengthMin منٹ کے وقفے کا وقت ہو گیا۔ محفوظ ہو تو رک جائیں۔'),2700,title:tr('Driving hours','ساعات القيادة')));
   }
  }
  if(line!=drivingHoursLine&&mounted)setState(()=>drivingHoursLine=line);
 }
 @override void initState(){super.initState();drivingHoursTimer=Timer.periodic(const Duration(minutes:5),(_)=>unawaited(refreshDrivingHours()));drivingHoursTick=Timer.periodic(const Duration(seconds:30),(_)=>tickDrivingHours());unawaited(Future<void>.delayed(const Duration(seconds:15),refreshDrivingHours));passengerTimer=Timer.periodic(const Duration(seconds:5),(_)=>unawaited(refreshPassenger()));unawaited(refreshPassenger());updateTimer=Timer.periodic(const Duration(minutes:2),(_){if(mounted&&token.isNotEmpty)unawaited(checkForAppUpdate());});unawaited(Future<void>.delayed(const Duration(seconds:20),checkForAppUpdate));privacyApprovalTimer=Timer.periodic(const Duration(seconds:30),(_){if(mounted&&token.isNotEmpty)unawaited(refreshPrivacyApproval());});permissionAuditTimer=Timer.periodic(const Duration(minutes:5),(_){if(mounted&&token.isNotEmpty)unawaited(verifyAlwaysLocationPermission());});nativeSyncTimer=Timer.periodic(const Duration(seconds:30), (_) async { if(!mounted || privacyMode) return; if(token.isNotEmpty || (await nuqatiUploadPasses()).isNotEmpty) unawaited(syncPendingTripsOnce()); });nativeStatusTimer=Timer.periodic(const Duration(seconds:2),(_) async {if(nativeStatusPolling||!mounted||token.isEmpty||privacyMode)return;nativeStatusPolling=true;try{final state=await nuqatiNativeStatus();unawaited(handleCrashCandidate(state['crash_candidate']));tickRoadSpeed(state);tickTruckBans(state);final id=(state['active_trip_id'] as num?)?.toInt();final previousTrip=tripId;final previousKm=liveTripKm;final fixMs=(state['last_accepted_fix_ms'] as num?)?.toInt()??0;final fresh=fixMs>0&&DateTime.now().millisecondsSinceEpoch-fixMs<15000;final nativeSpeed=(state['last_speed_kmh'] as num?)?.toDouble()??0.0;final accelerationAt=(state['last_acceleration_at_ms'] as num?)?.toInt()??0;final accelerationFresh=fresh&&accelerationAt>0&&DateTime.now().millisecondsSinceEpoch-accelerationAt<6000;final nativeAcceleration=(state['last_acceleration_valid']==true&&accelerationFresh)?(((state['last_acceleration_ms2'] as num?)?.toDouble()??0.0)*3.6):0.0;final stationaryMs=(state['stationary_since_ms'] as num?)?.toInt()??0;final endDelay=(state['trip_end_delay_s'] as num?)?.toInt()??240;final nativeCountdown=id!=null&&stationaryMs>0?(endDelay-((DateTime.now().millisecondsSinceEpoch-stationaryMs)~/1000)).clamp(0,endDelay):null;final gpsState=(state['gps_state']??'unknown').toString();nativeGpsState=gpsState;final callbackMs=(state['last_gps_callback_ms'] as num?)?.toInt()??0;if(!fresh && gpsState!=lastNativeGpsState){lastNativeGpsState=gpsState;unawaited(nuqatiLog('NATIVE_GPS_STATUS state=$gpsState callback_age_s=${callbackMs>0?(DateTime.now().millisecondsSinceEpoch-callbackMs)~/1000:-1}'));}
      // One line a minute while a trip is recorded, numbers only (no position): shows in Maintenance > App Diagnostics whether the phone is counting distance and why not.
      if(Platform.isIOS&&id!=null&&DateTime.now().difference(lastNativeLiveLogAt).inSeconds>=60){lastNativeLiveLogAt=DateTime.now();unawaited(nuqatiLog('IOS_TRIP_LIVE distance_m=${((state['distance_m'] as num?)?.toDouble()??0.0).toStringAsFixed(0)} step_s=${((state['last_step_s'] as num?)?.toDouble()??0.0).toStringAsFixed(2)} speed_kmh=${nativeSpeed.toStringAsFixed(0)} gps=$gpsState fresh=$fresh notifications=${state['notification_auth']} last_alert_error=${state['last_alert_error']} presenter=${state['presenter']} stopped_notice=${state['stopped_notice']} trip_notices=${state['trip_notices']} limit_kmh=${state['limit_kmh']} peak_kmh=${((state['peak_speed_kmh'] as num?)?.toDouble()??0.0).toStringAsFixed(0)} brake_limit=${state['brake_limit_ms2']} peak_brake=${((state['peak_brake_ms2'] as num?)?.toDouble()??0.0).toStringAsFixed(1)} accel_limit=${state['accel_limit_ms2']} peak_accel=${((state['peak_accel_ms2'] as num?)?.toDouble()??0.0).toStringAsFixed(1)} policy=${state['policy_loaded']} zones=${state['zone_count']}'));}
      // With no trip: once in 5 minutes, what decides whether a closed app starts a trip by itself (numbers and words only, no position).
      if(Platform.isIOS&&id==null&&DateTime.now().difference(lastIdleLogAt).inMinutes>=5){lastIdleLogAt=DateTime.now();unawaited(nuqatiLog('IOS_WAKE_STATE location=${state['location_auth']} fence=${state['fence']} fence_error=${state['fence_error']} regions=${state['regions']} started_by_ios=${state['launched_by_system']} wakes=${state['wake_count']} last_wake=${state['last_wake_source']} last_wake_age_s=${state['last_wake_age_s']} bg_session=${state['bg_session']} service_session=${state['service_session']} live_update_age_s=${state['live_update_age_s']} live_update_error=${state['live_update_error']}'));}
      // A start by iOS itself (the app was closed) is written once, so the diagnostics show how often it happens.
      final wakeCount=(state['wake_count'] as num?)?.toInt()??0;
      if(Platform.isIOS&&wakeCount!=lastLoggedWakeCount){
       if(lastLoggedWakeCount>=0)unawaited(nuqatiLog('IOS_WOKEN_BY_LOCATION source=${state['last_wake_source']} wakes=$wakeCount'));
       lastLoggedWakeCount=wakeCount;
      }
      // A new driving warning from the recorder. The notification itself is the recorder's and iOS shows it with the app open as well as in
      // the background (NuqatiNotificationPresenter in the Swift recorder), so the app only puts the words in its own warning card. Only a
      // warning from the last 20 seconds, so opening the app does not replay old ones.
      final recent=state['recent_events'];
      if(Platform.isIOS&&recent is List){
       for(final raw in recent){
        if(raw is! Map)continue;
        final eventId=(raw['id'] as num?)?.toInt()??0;
        if(eventId<=lastAlertedNativeEventId)continue;
        lastAlertedNativeEventId=eventId;
        final eventAge=(raw['age_s'] as num?)?.toInt()??-1;
        if(eventAge>=0&&eventAge<=20&&notificationsEnabled&&WidgetsBinding.instance.lifecycleState==AppLifecycleState.resumed){
         final warning=nuqatiViolationText(language,(raw['kind']??'').toString());
         notifyDriver(warning,severe:true);
        }
       }
      }
      // A geofence crossing: the same way, the notification is the recorder's (1,000,000 + its number) and the app only shows the card.
      final zoneSeq=(state['geofence_seq'] as num?)?.toInt()??0;
      if(Platform.isIOS&&zoneSeq>0&&zoneSeq!=lastShownGeofenceSeq){
       lastShownGeofenceSeq=zoneSeq;
       final zoneAge=(state['geofence_age_s'] as num?)?.toInt()??-1;
       if(zoneAge>=0&&zoneAge<=20&&notificationsEnabled&&WidgetsBinding.instance.lifecycleState==AppLifecycleState.resumed){
        final zoneText=nuqatiGeofenceText(language,(state['geofence_name']??'').toString(),state['geofence_inside']==true,(state['geofence_limit_kmh'] as num?)?.toDouble()??0.0);
        if(mounted)setState(()=>alert=zoneText);
       }
      }
      // What the recorder did with the company's geofences, written to App Diagnostics: a crossing (and whether it was announced or why not),
      // and once a minute how many zones are known, how many the phone is inside, and when an accurate fix last checked them.
      if(Platform.isIOS){
       final crossings=(state['geofence_crossings'] as num?)?.toInt()??0;
       if(crossings>lastLoggedZoneCrossings){
        lastLoggedZoneCrossings=crossings;
        unawaited(nuqatiLog('IOS_GEOFENCE_CROSSING n=$crossings name=${state['geofence_crossing_name']} inside=${state['geofence_crossing_inside']} result=${state['geofence_note']} trip=${id!=null} notifications=${state['notification_auth']}'));
       }
       if(DateTime.now().difference(lastGeofenceLogAt).inSeconds>=60&&(state['zone_count'] as num?)!=null&&((state['zone_count'] as num).toInt()>0)){
        lastGeofenceLogAt=DateTime.now();
        unawaited(nuqatiLog('IOS_GEOFENCE_STATE zones=${state['zone_count']} inside=${state['zones_inside']} checked_age_s=${state['zone_checked_age_s']} skipped_accuracy=${state['zone_skipped_accuracy']} crossings=$crossings trip=${id!=null} policy=${state['policy_loaded']}'));
       }
      }
      if(!mounted)return;
      if(previousTrip!=null && id==null){
        if(displayedOdometer!=null){
         final floor=displayedOdometer!+previousKm;
         if(pendingOdometerFloor==null || floor>pendingOdometerFloor!) {
          pendingOdometerFloor=floor;pendingOdometerFloorAt=DateTime.now().toUtc();
          unawaited(_secureStore.write(key:'nuqati_pending_odometer_floor',value:floor.toString()));
          unawaited(_secureStore.write(key:'nuqati_pending_odometer_floor_at',value:pendingOdometerFloorAt!.toIso8601String()));
         }
        }
        completedTrip=true;lastEndedAt=DateTime.now().toUtc();showEndedThenWaiting();
        // Native tracking does not emit Flutter's old trip-ended event. Import
        // and finalize local history ourselves for reliable previous-trip scores.
        unawaited(() async {
         try{
          await nuqatiImportNativeRecords();
          final localDb=await openTrackingDatabase();
          await nuqatiFinalizeLocalPoints(localDb,previousTrip,DateTime.now());
          await showLocalTripResult(previousTrip);
         }catch(e){await nuqatiLog('NATIVE_TRIP_SCORE_FINALIZE_FAILED',e);}
        }());
        unawaited(syncPendingTripsOnce());
      }
      if(id!=null && previousTrip!=nuqatiNativeIdOffset+id){
       completedTrip=false;score=100;speedingCount=0;brakingCount=0;accelerationCount=0;corneringCount=0;severeCount=0;phoneUseCount=0;
       localTripFeedback='';officialScoreReady=false;officialRag=null;
       unawaited(_clearLocalTripScore());
       unawaited(syncPendingTripsOnce());
       unawaited(remindNotificationsAtTripStart());
      }
      setState((){gpsReady=fresh;tripId=id==null?null:nuqatiNativeIdOffset+id;speedKmh=fresh?nativeSpeed:0.0;accelerationKmhS=id!=null?nativeAcceleration:0.0;tripEndRemaining=nativeCountdown;liveTripKmId=id==null?null:nuqatiNativeIdOffset+id;liveTripKm=id==null?0.0:((state['distance_m'] as num?)?.toDouble()??0.0)/1000;});evaluateCameraActivity(fresh?nativeSpeed:0.0);}catch(e){unawaited(nuqatiLog('NATIVE_STATUS_POLL_FAILED',e));}finally{nativeStatusPolling=false;}});scoreRefreshTimer=Timer.periodic(const Duration(seconds:5),(_){final id=tripId;if(mounted&&id!=null&&!privacyMode){unawaited(_loadSafetyCounts(id));unawaited(updateDisplayedTripNumber(id));}});careRefreshTimer=Timer.periodic(const Duration(minutes:5),(_){if(mounted&&token.isNotEmpty)unawaited(refreshVehicleCare(askMonthly:false));});unawaited(() async {final v=await _secureStore.read(key:'nuqati_pending_odometer_floor');final at=await _secureStore.read(key:'nuqati_pending_odometer_floor_at');final f=double.tryParse(v??'');if(mounted&&f!=null)setState((){pendingOdometerFloor=f;pendingOdometerFloorAt=DateTime.tryParse(at??'');});await restoreVehicleCareCache();}());FlutterBackgroundService().on('driverSafetyEvent').listen((data){unawaited(_onSafetyEvent(data));});FlutterBackgroundService().on('localTripEnded').listen((data){final id=(data?['trip_id'] as num?)?.toInt();if(id!=null)unawaited(showLocalTripResult(id));});FlutterBackgroundService().on('trackingError').listen((event){if(mounted)setState(()=>status='GPS tracking stopped: check location permission and settings');});FlutterBackgroundService().on('tripState').listen((event){if(false && mounted&&!privacyMode)setState((){final next=(event?['trip_id'] as num?)?.toInt();if(tripId!=null&&next==null){final endedId=tripId!;completedTrip=true;lastEndedAt=DateTime.now().toUtc();officialScoreReady=false;officialScoreBreakdown=null;WidgetsBinding.instance.addPostFrameCallback((_){if(mounted)unawaited(showLocalTripResult(endedId));});}if(next!=null&&tripId!=next){unawaited(remindNotificationsAtTripStart());completedTrip=false;score=100;localTripFeedback='';officialScoreReady=false;officialLowerBetter=false;officialScoreBreakdown=null;officialFeedback='';officialRag=null;officialPollTimer?.cancel();speedingCount=0;brakingCount=0;accelerationCount=0;corneringCount=0;severeCount=0;phoneUseCount=0;lastLocalViolationAt=null;lastLocalHeading=null;lastLocalHeadingAt=null;unawaited(_restoreLocalTripScore(next).then((_)=>(_loadSafetyCounts(next))));}if(next!=tripId){liveTripKm=0;liveTripKmId=next;}tripId=next;tripEndRemaining=null;if(next!=null)FlutterBackgroundService().invoke('liveDistanceRequest');});});FlutterBackgroundService().on('liveDistance').listen((event){if(!mounted)return;final id=(event?['trip_id'] as num?)?.toInt();final km=(event?['km'] as num?)?.toDouble();if(id!=null&&km!=null&&id==tripId&&km>=0)setState((){liveTripKmId=id;liveTripKm=km;});});FlutterBackgroundService().on('tripCountdown').listen((event){if(mounted)setState(()=>tripEndRemaining=(event?['remaining'] as num?)?.toInt());});WidgetsBinding.instance.addObserver(this);WidgetsBinding.instance.addPostFrameCallback((_){if(mounted){restoreLanguage();restorePrivacyState();restoreNotificationPreference();restoreCameraActivityMonitoring();unawaited(() async {await requestTrackingConsentIfNeeded();if(mounted)await restoreSavedSession();if(mounted&&token.isNotEmpty){unawaited(refreshPrivacyApproval());unawaited(verifyAlwaysLocationPermission());}}());}});}

 // Asks Google Play whether a newer build exists. Called 20 seconds after the app starts, 8 seconds after it returns to the foreground
 // (the delay lets the trip state load first) and every 2 minutes while it is open; the 6-hour throttle makes most calls do nothing.
 // Copies that did not come from Play (test APKs) get an error from Play: logged once, then ignored.
 Future<void> checkForAppUpdate() async {
  if(!Platform.isAndroid||updateChecking||!mounted||token.isEmpty||tripId!=null)return;
  final now=DateTime.now();
  final last=lastUpdateCheckAt;
  if(last!=null&&now.isBefore(last.add(nuqatiUpdateCheckEvery)))return;
  updateChecking=true;
  lastUpdateCheckAt=now;
  try{
   final info=await InAppUpdate.checkForUpdate();
   if(info.installStatus==InstallStatus.downloaded){
    if(mounted)setState(()=>updateReady=true);
    return;
   }
   final choice=info.updateAvailability==UpdateAvailability.developerTriggeredUpdateInProgress
     ?'immediate' // Play requires an immediate update that was interrupted to be resumed
     :nuqatiUpdateChoice(
       available:info.updateAvailability==UpdateAvailability.updateAvailable,
       immediateAllowed:info.immediateUpdateAllowed,flexibleAllowed:info.flexibleUpdateAllowed,
       priority:info.updatePriority,staleDays:info.clientVersionStalenessDays);
   if(choice=='none')return;
   await nuqatiLog('APP_UPDATE_AVAILABLE choice=$choice code=${info.availableVersionCode} priority=${info.updatePriority} stale_days=${info.clientVersionStalenessDays}');
   if(!mounted||tripId!=null)return; // a trip may have started while Play was answering
   if(choice=='flexible')watchAppUpdateDownload();
   final result=choice=='immediate'?await InAppUpdate.performImmediateUpdate():await InAppUpdate.startFlexibleUpdate();
   if(result==AppUpdateResult.userDeniedUpdate){
    // Ask again tomorrow, not at every check.
    lastUpdateCheckAt=now.add(nuqatiUpdateAskAgainAfterDenial-nuqatiUpdateCheckEvery);
    await nuqatiLog('APP_UPDATE_DECLINED choice=$choice');
   }else if(result==AppUpdateResult.inAppUpdateFailed){
    await nuqatiLog('APP_UPDATE_FAILED choice=$choice');
   }
  }catch(e){
   if(!updateUnavailableLogged){
    updateUnavailableLogged=true;
    final code=(e is PlatformException?e.code:e.runtimeType.toString()).replaceAll(RegExp(r'[^A-Za-z0-9_\-]'),'_');
    await nuqatiLog('APP_UPDATE_UNAVAILABLE reason=${code.length>40?code.substring(0,40):code}');
   }
  }finally{
   updateChecking=false;
  }
 }
 // Listens (only once a flexible update has been started) for the moment the download is finished.
 void watchAppUpdateDownload(){
  if(updateStatusSub!=null)return;
  updateStatusSub=InAppUpdate.installUpdateListener.listen((status){
   if(status==InstallStatus.downloaded){
    if(mounted)setState(()=>updateReady=true);
    unawaited(nuqatiLog('APP_UPDATE_DOWNLOADED'));
   }else if(status==InstallStatus.failed){
    unawaited(nuqatiLog('APP_UPDATE_FAILED choice=flexible'));
   }
  },onError:(Object _){});
 }
 // The banner's button. Play installs the downloaded build and restarts the app; tracking restarts by itself after the update.
 Future<void> restartForUpdate() async {
  if(tripId!=null)return;
  await nuqatiLog('APP_UPDATE_RESTARTING');
  try{
   await InAppUpdate.completeFlexibleUpdate();
  }catch(_){
   if(mounted)setState(()=>updateReady=false);
   lastUpdateCheckAt=null;
   await nuqatiLog('APP_UPDATE_FAILED choice=restart');
  }
 }
 @override void didChangeAppLifecycleState(AppLifecycleState state){
   if(state==AppLifecycleState.resumed && Platform.isIOS){unawaited(nuqatiNative.invokeMethod('clearOldAlerts').catchError((_)=>null));}
   if(state==AppLifecycleState.resumed && token.isNotEmpty){unawaited(Future<void>.delayed(const Duration(seconds:8),checkForAppUpdate));unawaited(nuqatiImportNativeRecords());unawaited(refreshVehicleCare());unawaited(refreshInbox());unawaited(refreshSmartOil());unawaited(refreshScoreWidget());unawaited(sendWaitingCleaningPhotos());restorePrivacyState();unawaited(refreshPrivacyApproval());unawaited(verifyAlwaysLocationPermission());unawaited(syncPendingTripsOnce());unawaited(syncPrivacyEvidence());unawaited(syncNotificationEvidence());if(tripId!=null){FlutterBackgroundService().invoke('liveDistanceRequest');unawaited(_loadSafetyCounts(tripId!));unawaited(remindNotificationsAtTripStart());}}
 }
 @override void dispose(){WidgetsBinding.instance.removeObserver(this);drivingHoursTimer?.cancel();drivingHoursTick?.cancel();passengerTimer?.cancel();riderTimer?.cancel();kindTimer?.cancel();cleaningTimer?.cancel();onlineProbe?.cancel();endedLabelTimer?.cancel();powerSaveTimer?.cancel();timer?.cancel();policyTimer?.cancel();inboxTimer?.cancel();livePositionRequestTimer?.cancel();scoreRefreshTimer?.cancel();officialPollTimer?.cancel();careRefreshTimer?.cancel();nativeStatusTimer?.cancel();nativeSyncTimer?.cancel();privacyApprovalTimer?.cancel();permissionAuditTimer?.cancel();updateTimer?.cancel();updateStatusSub?.cancel();gpsWatchdog?.cancel();positionSubscription?.cancel();cameraActivitySubscription?.cancel();iqama.dispose();password.dispose();oldPassword.dispose();newPassword.dispose();super.dispose();}
 // Tap on the GPS sign (iPhone and Android): green means the recorder has a usable fix right now (accurate to 30 m or better, under 15 seconds old);
 // orange means it has not, and this says what is missing.
 void showGpsExplanation(){
  final String text;
  if(privacyMode){text=localizedAlert(language,'Privacy Mode is on: GPS is not recorded.','وضع الخصوصية مفعّل: لا يتم تسجيل GPS.','پرائیویسی موڈ آن ہے: GPS ریکارڈ نہیں ہوتا۔');}
  else if(gpsReady){text=localizedAlert(language,'GPS locked: the position is accurate to 30 m or better and was updated in the last 15 seconds.','الموقع مثبّت: الدقة ٣٠ م أو أفضل وتم التحديث خلال آخر ١٥ ثانية.','GPS لاک ہے: درستگی 30 میٹر یا بہتر ہے اور پچھلے 15 سیکنڈ میں اپ ڈیٹ ہوا۔');}
  else if(nativeGpsState=='location_error'){text=Platform.isAndroid?localizedAlert(language,'Location is unavailable. Check that Location is on and Nuqati may use it "All the time" in the app settings.','الموقع غير متاح. تأكد من تشغيل الموقع وأن نقاطي مسموح له باستخدامه «طوال الوقت» في إعدادات التطبيق.','لوکیشن دستیاب نہیں۔ لوکیشن آن ہو اور ایپ سیٹنگز میں نقاطی کو «ہر وقت» اجازت ہو۔'):localizedAlert(language,'Location is unavailable. Check that Location Services are on and Nuqati is set to Always in Settings.','الموقع غير متاح. تأكد من تشغيل خدمات الموقع وأن نقاطي مضبوط على «دائماً» في الإعدادات.','لوکیشن دستیاب نہیں۔ لوکیشن سروسز آن ہوں اور سیٹنگز میں نقاطی «ہمیشہ» پر ہو۔');}
  else if(nativeGpsState=='speed_spike'||nativeGpsState=='rejected_displacement_spike'){text=localizedAlert(language,'GPS is jumping. It turns green when the position is steady.','إشارة GPS غير مستقرة. تصبح خضراء عندما يثبت الموقع.','GPS غیر مستحکم ہے۔ پوزیشن مستحکم ہونے پر سبز ہو جائے گا۔');}
  else{text=localizedAlert(language,'Waiting for GPS. It turns green when the signal is accurate to 30 m or better, which is usually not possible indoors: go outside or near a window.','بانتظار GPS. يصبح أخضر عندما تكون الدقة ٣٠ م أو أفضل، وهذا غالباً غير ممكن داخل المباني: اخرج أو اقترب من نافذة.','GPS کا انتظار ہے۔ جب سگنل 30 میٹر یا بہتر درست ہو تو سبز ہو جاتا ہے، عمارت کے اندر یہ عموماً ممکن نہیں: باہر جائیں یا کھڑکی کے قریب۔');}
  ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(text)));
 }
 void startGpsWatchdog(){
   gpsWatchdog?.cancel();gpsWarningShown=false;
   gpsWatchdog=Timer.periodic(const Duration(seconds:20),(_)async{
     // iPhone and Android: the recorder owns the GPS and the sign follows its status (every 2 seconds, see nativeStatusTimer); this watchdog
     // only knows the fixes of the app's own position stream, which is not running there, and would turn the sign orange for good.
     if(!mounted||tripId==null||Platform.isIOS||Platform.isAndroid)return;
     final enabled=await Geolocator.isLocationServiceEnabled();
     final stale=lastGpsFix==null||DateTime.now().difference(lastGpsFix!).inSeconds>45;
     if(!enabled||stale){
       if(mounted)setState(()=>gpsReady=false);
       if(!gpsWarningShown){gpsWarningShown=true;if(mounted){setState(()=>status=tr('GPS signal lost during trip. Restore location services.','انقطعت إشارة الموقع أثناء الرحلة. أعد تشغيل الموقع.'));unawaited(nuqatiLog('GPS_WATCHDOG_STALE_FIX'));}}
     }else{gpsWarningShown=false;}
   });
 }
 void startLocalMonitoring(){
   // Native service owns GPS; UI obtains read-only status instead of a second stream.
   if(Platform.isAndroid || Platform.isIOS)return;
   positionSubscription?.cancel();lastPosition=null;lastTime=null;
   positionSubscription=Geolocator.getPositionStream(locationSettings:AndroidSettings(accuracy:LocationAccuracy.high,distanceFilter:0,intervalDuration:const Duration(seconds:2))).listen((p){evaluate(p);},onError:(Object e){if(mounted)setState(()=>status=friendlyError(e));});
 }

 int? tripId; Timer? timer; Position? lastPosition; DateTime? lastTime; bool busy=false; Map<String,dynamic>? report;
 Map<String,String> get headers=>{'Content-Type':'application/json',if(token.isNotEmpty)'Authorization':'Bearer $token'};
 Future<Map<String,dynamic>> call(String path,{String method='GET',Object? body}) async{
  final uri=Uri.parse('$api$path'); if(!path.startsWith('/api/v1/auth/driver-iqama-login')){final fresh=await nuqatiValidDriverToken(api);if(fresh!=null)token=fresh;} final http.Response r;
  try{r=await (method=='POST'?nuqatiHttpPost(uri,headers:headers,body:jsonEncode(body??{}),timeout:const Duration(seconds:15)):method=='PUT'?nuqatiHttpPut(uri,headers:headers,body:jsonEncode(body??{}),timeout:const Duration(seconds:15)):nuqatiHttpGet(uri,headers:headers,timeout:const Duration(seconds:15)));}
  catch(e){if(nuqatiIsNetworkFailure(e))markOffline();rethrow;}
  markOnline();
  Map<String,dynamic> data;
  try {data=jsonDecode(r.body) as Map<String,dynamic>;}catch(_){throw NuqatiApiException(r.statusCode,'Server returned HTTP ${r.statusCode} (non-JSON response)');}
  if(r.statusCode==401&&!path.startsWith('/api/v1/auth/'))unawaited(handleSessionEnded());
  if(r.statusCode>=400)throw NuqatiApiException(r.statusCode,'${data['detail']??'HTTP ${r.statusCode}'}');return data;
 }
 Future<void> restoreNotificationPreference() async {
  final saved=await _secureStore.read(key:'nuqati_alerts_enabled');
  if(mounted)setState(()=>notificationsEnabled=saved!='0');
  try{await nuqatiNative.invokeMethod('setAlertsEnabled',{'enabled':saved!='0'});}
  catch(e){await nuqatiLog('NATIVE_ALERT_PREFERENCE_RESTORE_FAILED',e);}
  unawaited(syncNotificationEvidence());
 }
 Future<void> setNotificationPreference(bool enabled) async {
  await _secureStore.write(key:'nuqati_alerts_enabled',value:enabled?'1':'0');
  final now=DateTime.now().toUtc();
  final db=await openTrackingDatabase();
  await db.insert('notification_evidence_queue',{
   'event_id':'alert_${now.microsecondsSinceEpoch}_${enabled?1:0}',
   'notifications_enabled':enabled?1:0,'selected_at':now.toIso8601String(),
  },conflictAlgorithm:ConflictAlgorithm.ignore);
  try{await nuqatiNative.invokeMethod('setAlertsEnabled',{'enabled':enabled});}
  catch(e){await nuqatiLog('NATIVE_ALERT_PREFERENCE_SAVE_FAILED',e);}
  if(mounted)setState(()=>notificationsEnabled=enabled);
  unawaited(syncNotificationEvidence());
 }
 Future<void> remindNotificationsAtTripStart() async {
  if(notificationReminderShowing||!mounted)return;
  final optedIn=(await _secureStore.read(key:'nuqati_alerts_enabled'))!='0';
  final allowed=(await ph.Permission.notification.status).isGranted;
  if(optedIn&&allowed)return;
  notificationReminderShowing=true;
  try {
   if(!mounted)return;
   await showDialog<void>(context:context,builder:(ctx)=>AlertDialog(
    title:Text(tr('Driving safety alerts are off','تنبيهات سلامة القيادة متوقفة')),
    content:Text(tr('A trip has started. Enable safety notifications in Settings to receive driving warnings. GPS tracking and scoring continue when alerts are off.','بدأت رحلة. يمكنك تفعيل تنبيهات السلامة من الإعدادات لاستقبال التحذيرات. يستمر تتبع GPS واحتساب النقاط عند إيقاف التنبيهات.')),
    actions:[
      TextButton(onPressed:()=>Navigator.pop(ctx),child:Text(tr('Later','لاحقاً'))),
      TextButton(onPressed:()async{Navigator.pop(ctx);if(!optedIn)await setNotificationPreference(true);if(!allowed){final asked=await ph.Permission.notification.request();if(!asked.isGranted)await Geolocator.openAppSettings();}},child:Text(tr('Enable alerts','تفعيل التنبيهات'))),
    ],
   ));
  }finally{notificationReminderShowing=false;}
 }
 Future<void> refreshPrivacyApproval() async {
  if(!mounted||token.isEmpty)return;
  try{
   if(await _secureStore.read(key:'nuqati_privacy_disable_pending')=='1'){
    await call('/api/v1/mobile/privacy-request/disable',method:'POST');
    await _secureStore.delete(key:'nuqati_privacy_disable_pending');
   }
   final response=await call('/api/v1/mobile/privacy-request/status');
   final next=(response['status']??'none').toString();
   final id=(response['id'] as num?)?.toInt();
   if(!mounted)return;
   setState((){privacyRequestStatus=next;privacyRequestId=id;});
   if((next=='approved'||next=='active') && id!=null && !privacyMode){
    // Never interrupt an active trip; approval remains waiting until trip ends.
    final active=await locallyActiveTrip();
    final native=await nuqatiNativeStatus();
    if(tripId!=null||active!=null||native['active_trip_id']!=null)return;
    await call('/api/v1/mobile/privacy-request/$id/activate',method:'POST');
    await nuqatiNative.invokeMethod('authorizePrivacy');
    await setFullPrivacy(true);
    await queuePrivacyEvidence(true);unawaited(syncPrivacyEvidence());
    if(mounted)setState((){privacyMode=true;privacyRequestStatus='active';status=tr('Privacy Mode approved and activated','تمت الموافقة على وضع الخصوصية وتفعيله');});
   }else if(privacyMode && next!='active'){
    // Revocation/expiration: fail safe to normal tracking.
    await setFullPrivacy(false);
    await queuePrivacyEvidence(false);unawaited(syncPrivacyEvidence());
    if(mounted)setState((){privacyMode=false;status=tr('Privacy approval ended; tracking resumed','انتهت الموافقة على الخصوصية، استؤنف التتبع');});
   }
  }catch(e){unawaited(nuqatiLog('PRIVACY_APPROVAL_POLL_FAILED',e));}
 }
 Future<void> verifyAlwaysLocationPermission() async {
  if(!mounted||token.isEmpty||privacyMode||permissionWarningOpen||isPassenger)return;
  if(lastPermissionWarning!=null && DateTime.now().difference(lastPermissionWarning!).inMinutes<20)return;
  final enabled=await Geolocator.isLocationServiceEnabled();
  final access=await Geolocator.checkPermission();
  if(enabled&&access==LocationPermission.always)return;
  if(!mounted)return;
  lastPermissionWarning=DateTime.now();permissionWarningOpen=true;
  try{
   await showDialog<void>(context:context,builder:(ctx)=>AlertDialog(
    title:Text(tr('Background location needs attention','مطلوب تفعيل الموقع في الخلفية')),
    content:Text(tr('Nuqati needs Location set to Allow all the time, with phone location services enabled, to record trips while the app is closed. Open Android app settings to update permission.','يحتاج نقاطي إلى السماح بالموقع طوال الوقت وتفعيل خدمات الموقع لتسجيل الرحلات عند إغلاق التطبيق. افتح إعدادات التطبيق لتعديل الإذن.')),
    actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:Text(tr('Later','لاحقاً'))),TextButton(onPressed:(){Navigator.pop(ctx);Geolocator.openAppSettings();},child:Text(tr('Open settings','فتح الإعدادات')))]));
  }finally{permissionWarningOpen=false;}
 }
 Future<void> restorePrivacyState() async {
  final enabled=(await _secureStore.read(key:'nuqati_privacy_mode'))=='1';
  if(mounted)setState(()=>privacyMode=enabled);
  if(!enabled)unawaited(ensureAutomaticMonitoring());
 }
 // Settings > Privacy Mode: the same request as before, with a dialog when it cannot be changed right now.
 Future<void> privacySwitchTapped() async {
  if(busy)return;
  if(!privacyMode&&(tripId!=null||await locallyActiveTrip()!=null)){
   await showNotice(icon:Icons.directions_car_filled_outlined,title:say('Trip in progress','رحلة جارية','سفر جاری ہے'),
    message:say('Privacy Mode can be requested after this trip ends.','يمكن طلب وضع الخصوصية بعد انتهاء هذه الرحلة.','یہ سفر ختم ہونے کے بعد پرائیویسی موڈ کی درخواست دی جا سکتی ہے۔'));
   return;
  }
  if(!privacyMode&&(privacyRequestStatus=='pending'||privacyRequestStatus=='approved')){
   await showNotice(icon:Icons.hourglass_top_rounded,title:say('Request sent','تم إرسال الطلب','درخواست بھیج دی گئی'),
    message:privacyRequestStatus=='approved'
     ?say('Approved. Privacy Mode starts after the current trip.','تمت الموافقة. يبدأ وضع الخصوصية بعد الرحلة الحالية.','منظور ہو گیا۔ موجودہ سفر کے بعد پرائیویسی موڈ شروع ہوگا۔')
     :say('Your manager has not answered yet. Tracking stays on until it is approved.','لم يرد المدير بعد. يستمر التتبع حتى الموافقة.','مینیجر نے ابھی جواب نہیں دیا۔ منظوری تک ٹریکنگ جاری رہے گی۔'));
   return;
  }
  await togglePrivacy();
 }
 Future<void> togglePrivacy() async {
  if(busy||token.isEmpty)return;
  setState(()=>busy=true);
  try{
   if(privacyMode){
    // Disable native privacy BEFORE contacting server, so offline does not prolong privacy.
    await setFullPrivacy(false);
    await queuePrivacyEvidence(false);unawaited(syncPrivacyEvidence());
    if(mounted)setState((){privacyMode=false;privacyRequestStatus='none';status=tr('Tracking resumed','تم استئناف التتبع');});
    await _secureStore.write(key:'nuqati_privacy_disable_pending',value:'1');
    try{await call('/api/v1/mobile/privacy-request/disable',method:'POST');await _secureStore.delete(key:'nuqati_privacy_disable_pending');}catch(e){unawaited(nuqatiLog('PRIVACY_DISABLE_SERVER_RETRY_NEEDED',e));}
   }else{
    if(tripId!=null || await locallyActiveTrip()!=null || (await nuqatiNativeStatus())['active_trip_id']!=null){
     if(mounted)setState(()=>status=tr('Finish your active trip before requesting Privacy Mode.','أنهِ الرحلة الجارية قبل طلب وضع الخصوصية.'));
     return;
    }
    if(privacyRequestStatus=='pending'||privacyRequestStatus=='approved'){
     if(mounted)setState(()=>status=tr('Privacy approval is pending. Tracking remains ON.','طلب الخصوصية بانتظار الموافقة. التتبع مستمر.'));
     return;
    }
    final result=await call('/api/v1/mobile/privacy-request',method:'POST',body:{'reason':''});
    if(mounted)setState((){privacyRequestId=(result['id'] as num?)?.toInt();privacyRequestStatus=(result['status']??'pending').toString();status=tr('Privacy request sent. Tracking remains ON until approved.','تم إرسال طلب الخصوصية. يستمر التتبع حتى الموافقة.');});
   }
  }catch(e,s){await nuqatiLog('PRIVACY_TOGGLE_FAILED',e,s);if(mounted)setState(()=>status=friendlyError(e));}
  finally{if(mounted)setState(()=>busy=false);}
 }
 Future<void> saveOfflineProfile() async {
  await _secureStore.write(key:'nuqati_offline_profile',value:jsonEncode({
   'name':name,'plate':plate,'company':company,'vehicleModel':vehicleModel,'vehicleDoor':vehicleDoor,'vehicleYear':vehicleYear,'phone':phone,'logoData':logoData,'driver_id':await _secureStore.read(key:'nuqati_driver_id'),'company_id':await _secureStore.read(key:'nuqati_driver_company_id'),'vehicle_id':await _secureStore.read(key:'nuqati_driver_vehicle_id'),
  }));
 }
 Future<void> enterSavedSession(String saved,{required bool offline}) async {
  final raw=await _secureStore.read(key:'nuqati_offline_profile');
  if(raw==null||raw.isEmpty)throw Exception('First complete one online login with Remember me enabled.');
  final profile=jsonDecode(raw) as Map<String,dynamic>;
  final storedDriver=await _secureStore.read(key:'nuqati_driver_id');
  if(storedDriver==null||storedDriver!=profile['driver_id']||await _secureStore.read(key:'nuqati_driver_company_id')!=profile['company_id'])throw StateError('Offline identity could not be verified');
  if(!mounted)return;
  setState((){token=saved;rememberMe=true;name=(profile['name']??'Driver').toString();
   plate=(profile['plate']??'Not assigned').toString();company=(profile['company']??'').toString();vehicleModel=(profile['vehicleModel']??'').toString();vehicleDoor=(profile['vehicleDoor']??'').toString();vehicleYear=(profile['vehicleYear']??'').toString();
   phone=(profile['phone']??'').toString();logoData=(profile['logoData']??'').toString();
   status=offline?'Offline session restored. Trips are saved locally until connection returns.':'Session restored';});
  await loadAccountKind();
  if(isPassenger)unawaited(showTourIfNew());   // a passenger's own short tour of the passenger home (nuqati_tour.dart)
  if(isPassenger){startInboxPolling();return;}   // a passenger: messages and the passenger home, none of a driver's duties
  if(!offline)await reconcileBackendTripStateAtLogin();
  unawaited(syncDrivingPolicy());
  policyTimer?.cancel();policyTimer=Timer.periodic(const Duration(seconds:60),(_){syncDrivingPolicy();});startInboxPolling();startLivePositionRequestPolling();
  if(!privacyMode){await restoreActiveTrip();await ensureAutomaticMonitoring();}
  unawaited(syncPendingTripsOnce());unawaited(syncPrivacyEvidence());await requestTrackingConsentIfNeeded();if(mounted)unawaited(refreshVehicleCare());if(mounted)unawaited(refreshSmartOil());
 }
 Future<void> restoreSavedSession() async {
  try {
   await refreshBiometricState();
   final lastIqama=await _secureStore.read(key:'nuqati_last_iqama');
   if(lastIqama!=null&&iqama.text.isEmpty)iqama.text=lastIqama;
   final saved=await _secureStore.read(key:'nuqati_driver_access_token');
   if(saved==null||saved.isEmpty||!mounted)return;
   if(await _secureStore.read(key:'nuqati_remember_me')!='1')return;
   // Local restoration must not depend on DNS, mobile data, or API availability.
   await enterSavedSession(saved,offline:true);
   unawaited(showTourIfNew());   // signed in: the app opens straight away (Face ID is only for signing in)
   try {
    final me=await call('/api/v1/mobile/me');
    if(mounted)setState(()=>vehicleNoticeSource=me);
    await applyAppFeatures(me['features']);
    await applyCompanyCountry(me['country']);
    applyWalletCard(me);
    applyGoogleWalletCard(me);
    Map<String,dynamic> branding={};try{branding=await call('/api/v1/mobile/branding');}catch(_){}
    if(!mounted)return;
    setState((){name=(me['full_name']??name).toString();plate=(me['vehicle']?['plate_number']??plate).toString();
     company=(me['company_name']??branding['company_name']??company).toString();vehicleModel=(me['vehicle']?['make_model']??'').toString();vehicleDoor=(me['vehicle']?['door_number']??'').toString();vehicleYear=(me['vehicle']?['year']??'').toString();phone=(me['phone']??me['phone_number']??phone).toString();
     logoData=(branding['logo_data']??logoData).toString();status='Session restored and verified online';});
    await persistRecordingOwner(me);
    final kindBefore=accountKind;
    await loadAccountKind();
    await saveOfflineProfile();
    if(isPassenger){if(kindBefore!='passenger')stopDriverDuties();return;}
    if(kindBefore=='passenger'){await startDriverDuties();return;}
    await reconcileBackendTripStateAtLogin();
   }catch(e){await nuqatiLog('SESSION_ONLINE_VERIFY_UNAVAILABLE',e);}
  }catch(e,s){await nuqatiLog('SESSION_RESTORE_FAILED',e,s);if(mounted)setState(()=>status=friendlyError(e));}
 }
 Future<void> restoreActiveTrip() async {
  if(token.isEmpty||privacyMode)return;
  final local=await locallyActiveTrip();
  if(local!=null){
   if(!mounted)return;
   setState((){tripId=local;liveTripKmId=local;liveTripKm=0;status='Active trip restored from phone storage';});FlutterBackgroundService().invoke('liveDistanceRequest');
   await _restoreLocalTripScore(local);await _loadSafetyCounts(local);
   startLocalMonitoring();startGpsWatchdog();await startBackgroundTrip(local);
   return;
  }
  try {
   final data=await call('/api/v1/mobile/trips/active');
   if(data['active']!=true)return;
   final pending=await (await openTrackingDatabase()).query('local_trips',where:'ended_at IS NOT NULL',limit:1);
   if(pending.isNotEmpty)return;
   final remote=(data['trip_id'] as num).toInt();
   final db=await openTrackingDatabase();
   final existing=await db.query('local_trips',where:'remote_id = ?',whereArgs:[remote],limit:1);
   final id=existing.isNotEmpty?existing.first['local_id'] as int:DateTime.now().microsecondsSinceEpoch;
   final number=(data['trip_number'] as num?)?.toInt();
   if(existing.isEmpty)await db.insert('local_trips',{'local_id':id,'remote_id':remote,'trip_number':number,'started_at':DateTime.now().toUtc().toIso8601String(),'ended_at':null,...await newTripOwnership()});
   else if(number!=null)await db.update('local_trips',{'trip_number':number},where:'local_id=?',whereArgs:[id]);
   if(!mounted)return;
   setState((){tripId=id;status='Active server trip restored';});
   await _restoreLocalTripScore(id);await _loadSafetyCounts(id);
   startLocalMonitoring();startGpsWatchdog();await startBackgroundTrip(id);unawaited(remindNotificationsAtTripStart());
  }catch(e){await nuqatiLog('RESTORE_REMOTE_TRIP_FAILED',e);}
 }
 Future<void> reconcileBackendTripStateAtLogin() async {
  try {
   final state=await call('/api/v1/mobile/trips/sync-state');
   final owner=await recordingOwner();
   if(owner!=null && state['driver_id']==owner['driver_id'] && state['company_id']==owner['company_id']){
    final next=(state['next_trip_number'] as num?)?.toInt();
    if(next!=null && next>0){
     await _secureStore.write(key:'nuqati_next_trip_number_${owner['company_id']}_${owner['driver_id']}',value:next.toString());
    }
   }
   await nuqatiLog('BACKEND_TRIP_STATE latest=${state['latest_trip_id']} last_number=${state['latest_trip_number']} next_number=${state['next_trip_number']} latest_status=${state['latest_trip_status']} active=${state['active_trip_id']}');
   // This is only a cached hint. The server reserves the confirmed trip number
   // when the offline-stable client_trip_id is first synchronized.
  }catch(e){await nuqatiLog('BACKEND_TRIP_STATE_UNAVAILABLE',e);}
 }
 Future<void> login()async{if(busy)return;setState(()=>busy=true);try{
  final bound=await recordingOwner();
  if(bound!=null && token.isNotEmpty){
   throw StateError(tr('Sign out the current driver before signing in again.',
       'سجل خروج السائق الحالي قبل تسجيل الدخول مجدداً.'));
  }
  final r=await call('/api/v1/auth/driver-iqama-login',method:'POST',body:{'iqama':iqama.text.trim(),'password':password.text,'device_id':await nuqatiDeviceId()});
  if(r['user']['role']!='driver')throw Exception('This account is not a driver');
  final typedPassword=password.text;   // kept for the one case below: the password an administrator chose must be replaced
  final verifiedToken=r['access_token'].toString();
  // Verify identity with the new token without replacing the existing local
  // credentials. A second driver's login must never alter the first driver's data.
  final identityResponse=await nuqatiHttpGet(Uri.parse('$api/api/v1/mobile/me'),
      headers:{'Authorization':'Bearer $verifiedToken'},timeout:const Duration(seconds:15));
  if(identityResponse.statusCode!=200)throw StateError('Unable to verify driver identity');
  final me=Map<String,dynamic>.from(jsonDecode(identityResponse.body) as Map);
  if(bound!=null && (bound['driver_id']!=(me['driver_id'] as num?)?.toInt() ||
      bound['company_id']!=(me['company_id'] as num?)?.toInt())){
   throw StateError('ANOTHER_DRIVER_ALREADY_LOGGED_IN');
  }
  await persistRecordingOwner(me);
  token=verifiedToken;
  await loadAccountKind();
  await _secureStore.write(key:'nuqati_driver_access_token',value:token);
  if(r['refresh_token']!=null)await _secureStore.write(key:'nuqati_driver_refresh_token',value:r['refresh_token'].toString());
  await _secureStore.write(key:'nuqati_remember_me',value:rememberMe?'1':'0');
  TextInput.finishAutofillContext();   // the phone's password manager offers to save the Iqama and password
  await queueLifecycleEvent('login');await markFirstAuthenticatedLaunch();unawaited(syncLifecycleEvents());unawaited(call('/api/v1/mobile/login-ack',method:'POST').catchError((Object e)=> <String,dynamic>{}));
  Map<String,dynamic> branding={};try{branding=await call('/api/v1/mobile/branding');}catch(_){}
  if(mounted)setState((){vehicleNoticeSource=me;name=me['full_name']??r['user']['full_name']??'Driver';plate=me['vehicle']?['plate_number']??'Not assigned';company=(me['company_name']??branding['company_name']??'').toString();vehicleModel=(me['vehicle']?['make_model']??'').toString();vehicleDoor=(me['vehicle']?['door_number']??'').toString();vehicleYear=(me['vehicle']?['year']??'').toString();phone=(me['phone']??me['phone_number']??'').toString();logoData=branding['logo_data']??'';status='Signed in successfully';password.clear();});
  // An administrator chose this password (users.must_change_password): the driver chooses their own before using the app.
  if(r['user']['must_change_password']==true&&mounted)await requireOwnPassword(typedPassword);
  if(rememberMe)await saveOfflineProfile();
  final signedInIqama=iqama.text.trim(),signedInPassword=password.text;
  await _secureStore.write(key:'nuqati_last_iqama',value:signedInIqama);
  unawaited(offerBiometric(signedInIqama,signedInPassword).then((_)=>showTourIfNew()));
  if(isPassenger)unawaited(showTourIfNew());   // a passenger's own short tour of the passenger home (nuqati_tour.dart)
  if(isPassenger){startInboxPolling();return;}   // a passenger: messages and the passenger home, none of a driver's duties
  await reconcileBackendTripStateAtLogin();
  unawaited(syncDrivingPolicy());policyTimer?.cancel();policyTimer=Timer.periodic(const Duration(seconds:60),(_){syncDrivingPolicy();});startInboxPolling();startLivePositionRequestPolling();if(!privacyMode){await restoreActiveTrip();await ensureAutomaticMonitoring();}unawaited(refreshPrivacyApproval());unawaited(verifyAlwaysLocationPermission());unawaited(syncPendingTripsOnce());unawaited(syncPrivacyEvidence());await requestTrackingConsentIfNeeded();if(mounted)unawaited(refreshVehicleCare());
 }catch(e,s){
  lastLoginFailureStatus=e is NuqatiApiException?e.statusCode:null;
  await nuqatiLog('DRIVER_LOGIN_FAILED',e,s);
  final networkFailure=e is SocketException || e is http.ClientException;
  final timedOut=e is TimeoutException;
  String message;
  if(timedOut){
   message=localizedAlert(language,'Connection timed out. Please try again.','انتهت مهلة الاتصال. يرجى المحاولة مرة أخرى.','کنکشن کا وقت ختم ہو گیا۔ دوبارہ کوشش کریں۔');
  }else if(networkFailure){
   message=localizedAlert(language,'No internet connection. Please check your connection and try again.','لا يوجد اتصال بالإنترنت. يرجى التحقق من الاتصال والمحاولة مرة أخرى.','انٹرنیٹ کنکشن نہیں ہے۔ اپنا کنکشن چیک کریں اور دوبارہ کوشش کریں۔');
  }else if(e is StateError && e.message.toString()=='ANOTHER_DRIVER_ALREADY_LOGGED_IN'){
   message=localizedAlert(language,'Another driver is already signed in on this device. Sign out first.',
    'يوجد سائق آخر مسجل على هذا الجهاز. يرجى تسجيل خروجه أولاً.',
    'اس ڈیوائس پر دوسرا ڈرائیور لاگ ان ہے۔ پہلے سائن آؤٹ کریں۔');
  }else if(e is NuqatiApiException && e.statusCode==409 && e.detail=='DRIVER_ALREADY_LOGGED_IN_ON_ANOTHER_DEVICE'){
   message=localizedAlert(language,
    'You are already logged in on another device. Please log out from that phone while online, or ask your administrator to release it.',
    'أنت مسجل الدخول بالفعل على جهاز آخر. سجل الخروج من الهاتف الآخر مع الاتصال بالإنترنت أو اطلب من المسؤول تحرير الجهاز.',
    'آپ پہلے ہی دوسرے فون پر لاگ ان ہیں۔ اس فون سے آن لائن لاگ آؤٹ کریں یا منتظم سے ڈیوائس ریلیز کروائیں۔');
  }else if(e is NuqatiApiException && (e.statusCode==401 || e.statusCode==403)){
   message=localizedAlert(language,'Unable to sign in. Check your credentials or contact your administrator.','تعذر تسجيل الدخول. تحقق من بيانات الدخول أو تواصل مع المسؤول.','سائن ان نہیں ہو سکا۔ اپنی معلومات چیک کریں یا منتظم سے رابطہ کریں۔');
  }else{
   message=localizedAlert(language,'Unable to sign in right now. Please try again later.','تعذر تسجيل الدخول الآن. يرجى المحاولة لاحقاً.','ابھی سائن ان نہیں ہو سکا۔ بعد میں دوبارہ کوشش کریں۔');
  }
  // Preserve the existing opted-in offline session restoration policy.
  if(networkFailure || timedOut){
   try{
    final saved=await _secureStore.read(key:'nuqati_driver_access_token');
    final optedIn=await _secureStore.read(key:'nuqati_remember_me')=='1';
    if(optedIn && saved!=null && saved.isNotEmpty)await enterSavedSession(saved,offline:true);
   }catch(error,stack){await nuqatiLog('OFFLINE_LOGIN_RESTORE_FAILED',error,stack);}
  }
  if(mounted){
   setState(()=>status=message);
   await showDialog<void>(context:context,builder:(ctx)=>AlertDialog(
    title:Text(localizedAlert(language,'Connection / sign in','الاتصال / تسجيل الدخول','کنکشن / سائن ان')),
    content:Text(message),
    actions:[TextButton(onPressed:()=>Navigator.of(ctx).pop(),child:Text(localizedAlert(language,'OK','حسناً','ٹھیک ہے')))],
   ));
  }
 }finally{if(mounted)setState(()=>busy=false);}}
 // The app's estimate after a trip goes when the server's reading reaches it, or when the company set the odometer after it (18 Dec 2026)
 void dropOdometerEstimateIfDone(Map<String,dynamic> care){
  if(pendingOdometerFloor==null)return;
  if(nuqatiKeepOdometerEstimate(estimate:pendingOdometerFloor,estimateAt:pendingOdometerFloorAt,serverKm:(care['odometer_km'] as num?)?.toDouble(),companySetAt:care['odometer_set_by_company_at'] as String?))return;
  pendingOdometerFloor=null;pendingOdometerFloorAt=null;
  unawaited(_secureStore.delete(key:'nuqati_pending_odometer_floor'));unawaited(_secureStore.delete(key:'nuqati_pending_odometer_floor_at'));
 }
 Future<void> restoreVehicleCareCache()async{
  try{final raw=await _secureStore.read(key:'nuqati_vehicle_care_cache');if(raw==null)return;
   final data=jsonDecode(raw) as Map<String,dynamic>;
   if(!mounted)return;
   setState((){displayedOdometer=(data['odometer_km'] as num?)?.toDouble();dropOdometerEstimateIfDone(data);careReminders=((data['maintenance'] as List?)??[]).where((x)=>x is Map&&(x['status']=='DUE_SOON'||x['status']=='OVERDUE')).toList();monthlyOdometerDue=data['first_odometer_due']==true;initialHistoryDue=data['initial_history_due']==true;});
  }catch(_){ }
 }
 Future<void> refreshSmartOil() async {
  if(token.isEmpty)return;
  try{
   final result=await call('/api/v1/mobile/smart-oil');
   if(mounted)setState(()=>smartOil=result);
  }catch(e){await nuqatiLog('SMART_OIL_FETCH_FAILED',e);}
 }
 Widget smartOilWarning(){
  final oil=smartOil!;
  final actual=(oil['original_next_due_km'] as num).toDouble()-(displayedOdometer??(oil['current_odometer_km'] as num).toDouble())-(tripId!=null&&liveTripKmId==tripId?liveTripKm:0);
  final smart=(oil['pilot_allowance_remaining_km'] as num).toDouble()-(tripId!=null&&liveTripKmId==tripId?liveTripKm:0);
  final enough=oil['status']=='estimate_available';
  final overdue=actual<=0||(enough&&smart<=0);
  return panel(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
   Row(children:[const Icon(Icons.oil_barrel,color:lime),const SizedBox(width:8),Expanded(child:Text('Smart Oil Life Estimator',style:const TextStyle(color:lime,fontWeight:FontWeight.bold)))]),
   const SizedBox(height:8),Text(tr(overdue?'Oil change due':'Oil change approaching',overdue?'حان موعد تغيير زيت المحرك':'اقترب موعد تغيير زيت المحرك'),style:TextStyle(color:overdue?Colors.redAccent:Colors.orangeAccent,fontWeight:FontWeight.bold)),
   const SizedBox(height:7),Text('${tr('Actual scheduled remaining','المتبقي حسب جدول الصيانة')}: ${actual<=0?tr('Overdue by','متأخر بمقدار'):''} ${actual.abs().toStringAsFixed(0)} km',style:const TextStyle(color:Colors.white)),
   if(enough)Text('${tr('Smart estimated remaining','المتبقي بالتقدير الذكي')}: ${smart<=0?tr('Overdue by','متأخر بمقدار'):''} ${smart.abs().toStringAsFixed(0)} km',style:const TextStyle(color:Colors.white70)),
   const SizedBox(height:7),Text(tr('Smart estimate is advisory; GPS stationary time is not measured engine idling.','التقدير الذكي إرشادي؛ التوقف عبر GPS لا يعني بالضرورة دوران المحرك.'),style:const TextStyle(color:Colors.white60,fontSize:11)),
  ]));
 }
 bool get shouldShowSmartOil {
  final oil=smartOil;
  if(oil==null||oil['original_next_due_km'] is! num||oil['current_odometer_km'] is! num||oil['pilot_allowance_remaining_km'] is! num)return false;
  final live=tripId!=null&&liveTripKmId==tripId?liveTripKm:0.0;
  final actual=(oil['original_next_due_km'] as num).toDouble()-(displayedOdometer??(oil['current_odometer_km'] as num).toDouble())-live;
  final smart=(oil['pilot_allowance_remaining_km'] as num).toDouble()-live;
  return actual<=500||(oil['status']=='estimate_available'&&smart<=500);
 }
 Future<void> refreshVehicleCare({bool askMonthly=true}) async {
  if(token.isEmpty||careBusy)return;
  careBusy=true;
  try {
   final result=await call('/api/v1/mobile/vehicle-care');
   if(!mounted)return;
   await _secureStore.write(key:'nuqati_vehicle_care_cache',value:jsonEncode(result));
   final nextOdometer=(result['odometer_km'] as num?)?.toDouble();
   final nextReminders=(result['maintenance'] as List?)??[];
   final due=result['first_odometer_due']==true;
   setState((){displayedOdometer=nextOdometer;dropOdometerEstimateIfDone(result);careReminders=nextReminders.where((x)=>x is Map && (x['status']=='DUE_SOON'||x['status']=='OVERDUE')).toList();monthlyOdometerDue=due;initialHistoryDue=result['initial_history_due']==true;careLastFetch=DateTime.now();});unawaited(refreshSmartOil());
   if(result['initial_history_due']==true && !historyPromptShowing && mounted){
     historyPromptShowing=true;
     WidgetsBinding.instance.addPostFrameCallback((_) async {
       try {
         // Permissions and Android settings may resume the app while its first-run
         // dialog is still mounted. Never stack the maintenance dialog on it.
         for(var attempt=0;attempt<60 && mounted;attempt++){
           final route=ModalRoute.of(context);
           if(!permissionPromptInProgress && (route==null || route.isCurrent))break;
           await Future<void>.delayed(const Duration(milliseconds:250));
         }
         if(!mounted || permissionPromptInProgress || (ModalRoute.of(context)?.isCurrent==false))return;
         await showInitialServiceHistory();
       } catch(e,s) { await nuqatiLog('INITIAL_MAINTENANCE_DIALOG_FAILED',e,s); }
       finally{historyPromptShowing=false;}
     });
   }
   // Ask once when the driver first registers an odometer reading, not monthly.
   // For each new due/overdue maintenance cycle, offer another reading correction.
   if(askMonthly && result['initial_history_due']!=true && !historyPromptShowing&&!monthlyPromptShowing&&!odometerPromptChecking&&mounted){
    odometerPromptChecking=true;
    try {
     String? promptKey;
     if(due){promptKey='first:${result['vehicle_id']}';}
     else {
      for(final service in nextReminders){
       if(service is! Map || (service['status']!='OVERDUE'&&service['status']!='DUE_SOON'))continue;
       final key='due:${result['vehicle_id']}:${service['id']}:${service['last_service_km']}:${service['next_due_km']}';
       if(await _secureStore.read(key:'nuqati_odometer_prompt_$key')!='1'){promptKey=key;break;}
      }
     }
     if(promptKey!=null&&mounted){
      final key=promptKey;
      monthlyPromptShowing=true;
      WidgetsBinding.instance.addPostFrameCallback((_)async{
       try {
        for(var attempt=0;attempt<60 && mounted;attempt++){
          if(!permissionPromptInProgress && !historyPromptShowing && (ModalRoute.of(context)?.isCurrent!=false))break;
          await Future<void>.delayed(const Duration(milliseconds:250));
        }
        if(!mounted || permissionPromptInProgress || historyPromptShowing || ModalRoute.of(context)?.isCurrent==false)return;
        await showOdometerDialog(monthly:false);
        // Due/overdue prompts are shown once per service cycle.
        if(!due)await _secureStore.write(key:'nuqati_odometer_prompt_$key',value:'1');
       }catch(e,s){await nuqatiLog('ODOMETER_DIALOG_FAILED',e,s);}
       finally{monthlyPromptShowing=false;}
      });
     }
    }finally{odometerPromptChecking=false;}
   }
  }catch(e){await nuqatiLog('VEHICLE_CARE_FETCH_FAILED',e);}
  finally{careBusy=false;}
 }
 Future<void> showInitialServiceHistory() async {
  if(!mounted || token.isEmpty) return;
  final odo=TextEditingController(text:displayedOdometer?.toStringAsFixed(0)??'');
  const services=['ENGINE_OIL','SPARK_PLUGS','TRANSMISSION_OIL','TYRES'];
  final values={for(final service in services)service:TextEditingController()};
  final knowledge={for(final service in services)service:false};
  final readingType={for(final service in services)service:'LAST'};
  int oilInterval=5000;
  String? errorText;
  bool sending=false;
  String serviceTitle(String service){
    switch(service){
     case 'ENGINE_OIL':return tr('Engine oil','زيت المحرك');
     case 'SPARK_PLUGS':return tr('Spark plugs','شمعات الاحتراق (البواجي)');
     case 'TRANSMISSION_OIL':return tr('Gear oil','زيت ناقل الحركة (القير)');
     default:return tr('Tyres','الإطارات');
    }
  }
  bool initialHistorySaved=false;
  try{
   initialHistorySaved=await showDialog<bool>(context:context,barrierDismissible:false,builder:(context)=>StatefulBuilder(builder:(ctx,update){
    return AlertDialog(
     title:Text(tr('Initial vehicle maintenance details','معلومات صيانة المركبة لأول مرة')),
     content:SizedBox(width:420,child:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[
       Text(tr('Enter the actual odometer. For each service, choose I don’t know or provide the last change / next due mileage. No unknown values will be guessed.','أدخل العداد الفعلي. لكل صيانة اختر لا أعرف أو أدخل عداد آخر تغيير أو موعد التغيير القادم. لن يتم تخمين القيم المجهولة.')),
       const SizedBox(height:12),TextField(controller:odo,keyboardType:const TextInputType.numberWithOptions(decimal:true),decoration:InputDecoration(labelText:tr('Current odometer (km)','العداد الحالي (كم)'))),
       for(final service in services)...[
        const Divider(height:24),Text(serviceTitle(service),style:const TextStyle(fontWeight:FontWeight.bold)),
        SwitchListTile(contentPadding:EdgeInsets.zero,title:Text(tr('I know the service mileage','أعرف عداد الصيانة')),subtitle:Text(knowledge[service]! ? tr('Enter accurate details','أدخل المعلومات الصحيحة'):tr('I do not know — record as unknown','لا أعرف — سجلها كمجهولة')),
          value:knowledge[service]!,onChanged:(v)=>update(()=>knowledge[service]=v)),
        if(knowledge[service]!)...[
         DropdownButtonFormField<String>(value:readingType[service],decoration:InputDecoration(labelText:tr('Mileage provided','نوع قراءة العداد')),items:[
          DropdownMenuItem(value:'LAST',child:Text(tr('Last changed at (km)','آخر تغيير عند (كم)'))),
          DropdownMenuItem(value:'NEXT',child:Text(tr('Next change at (km)','التغيير القادم عند (كم)'))),
         ],onChanged:(v){if(v!=null)update(()=>readingType[service]=v);}),
         TextField(controller:values[service],keyboardType:const TextInputType.numberWithOptions(decimal:true),decoration:InputDecoration(labelText:tr('Odometer (km)','العداد (كم)'))),
         if(service=='ENGINE_OIL')DropdownButtonFormField<int>(value:oilInterval,decoration:InputDecoration(labelText:tr('Oil type / change interval','نوع الزيت / فترة التغيير')),items:[
          DropdownMenuItem(value:5000,child:Text(tr('5,000 km oil','زيت ٥٠٠٠ كم'))),
          DropdownMenuItem(value:10000,child:Text(tr('10,000 km oil','زيت ١٠٠٠٠ كم')))
         ],onChanged:(v){if(v!=null)update(()=>oilInterval=v);}),
        ],
       ],
       if(errorText!=null)Padding(padding:const EdgeInsets.only(top:12),child:Text(errorText!,style:const TextStyle(color:Colors.redAccent))),
     ]))),
     actions:[
       TextButton(onPressed:sending?null:()=>Navigator.pop(ctx),child:Text(tr('Later','لاحقًا'))),
       FilledButton(onPressed:sending?null:()async{
        final km=double.tryParse(odo.text.trim());
        if(km==null || km<0){update(()=>errorText=tr('Enter a valid current odometer','أدخل قراءة عداد صحيحة'));return;}
        final entries=<Map<String,dynamic>>[];
        for(final service in services){
         if(!knowledge[service]!){entries.add({'service_type':service,'knowledge':'UNKNOWN'});continue;}
         final reading=double.tryParse(values[service]!.text.trim());
         if(reading==null || reading<0){update(()=>errorText='${serviceTitle(service)}: ${tr('Enter a valid mileage','أدخل قراءة عداد صحيحة')}');return;}
         entries.add({'service_type':service,'knowledge':'KNOWN','reading_type':readingType[service],
          'reading_km':reading,'oil_interval_km':service=='ENGINE_OIL'?oilInterval:null});
        }
        update((){sending=true;errorText=null;});
        try{
         await call('/api/v1/mobile/vehicle-care/initial-history',method:'POST',body:{'odometer_km':km,'services':entries});
         // Return the result without modifying parent state while this route exits.
         // The parent refresh happens only after the dialog has fully disappeared.
         if(ctx.mounted)Navigator.of(ctx).pop(true);
         return;
        }catch(e){if(ctx.mounted){update((){sending=false;errorText=friendlyError(e);});}}
       },child:Text(tr('Save details','حفظ المعلومات')))
     ],
    );
   })) == true;
  }finally{
   // Allow the reverse dialog transition to finish before disposing TextFields.
   await Future<void>.delayed(const Duration(milliseconds:700));
   odo.dispose();for(final controller in values.values){controller.dispose();}
  }
  if(initialHistorySaved && mounted){
   ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(tr('Vehicle maintenance information saved','تم حفظ معلومات صيانة المركبة'))));
   // Refresh only after the dialog's inherited widgets are fully unmounted.
   await refreshVehicleCare(askMonthly:false);
  }
 }
 Future<void> showOdometerDialog({bool monthly=false})async{
  if(!mounted||token.isEmpty)return;
  final ctrl=TextEditingController(text:displayedOdometer?.toStringAsFixed(0)??'');
  try{
   final reading=await showDialog<double>(context:context,builder:(ctx)=>AlertDialog(
    title:Text(tr(monthly?'Monthly odometer update':'Update odometer',monthly?'تحديث العداد الشهري':'تحديث عداد المركبة')),
    content:Column(mainAxisSize:MainAxisSize.min,children:[Text(tr('Enter your actual dashboard odometer in kilometres. Do not enter trip distance.','أدخل قراءة عداد السيارة الفعلية بالكيلومتر، وليس مسافة الرحلة.')),TextField(controller:ctrl,keyboardType:const TextInputType.numberWithOptions(decimal:true),decoration:InputDecoration(labelText:tr('Odometer (km)','العداد (كم)')))]),
    actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:Text(tr('Later','لاحقًا'))),FilledButton(onPressed:(){final value=double.tryParse(ctrl.text.trim());if(value==null||value<0){return;}Navigator.pop(ctx,value);},child:Text(tr('Save','حفظ')))]));
   if(reading==null||!mounted)return;
   await Future<void>.delayed(const Duration(milliseconds:450));
   if(!mounted)return;
   await call('/api/v1/mobile/vehicle-care/odometer',method:'POST',body:{'reading_km':reading});
   if(mounted)ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(tr('Odometer saved on server','تم حفظ العداد على الخادم'))));
   await refreshVehicleCare(askMonthly:false);
  }catch(e){if(mounted)ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text('${tr('Could not save odometer','تعذر حفظ العداد')}: ${friendlyError(e)}')));}
  finally{ctrl.dispose();}
 }
 Future<void> confirmServiceCompletion(Map<String,dynamic> service)async{
  if(token.isEmpty||!mounted)return;
  final id=(service['id'] as num?)?.toInt();if(id==null)return;
  final ctrl=TextEditingController(text:displayedOdometer?.toStringAsFixed(0)??'');
  try{
   final km=await showDialog<double>(context:context,builder:(ctx)=>AlertDialog(
    title:Text(tr('Confirm maintenance completed','تأكيد إتمام الصيانة')),
    content:Column(mainAxisSize:MainAxisSize.min,children:[Text('${service['service_type']} — ${tr('Only confirm if the service was actually completed. Enter the actual odometer.','أكد فقط إذا اكتملت الصيانة فعليًا، وأدخل قراءة العداد الفعلية.')}'),TextField(controller:ctrl,keyboardType:const TextInputType.numberWithOptions(decimal:true),decoration:InputDecoration(labelText:tr('Service odometer (km)','عداد الصيانة (كم)')))]),
    actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:Text(tr('Cancel','إلغاء'))),FilledButton(onPressed:(){final n=double.tryParse(ctrl.text.trim());if(n!=null&&n>=0)Navigator.pop(ctx,n);},child:Text(tr('Service completed','تمت الصيانة')))]));
   if(km==null)return;
   await call('/api/v1/mobile/vehicle-care/maintenance/$id/complete',method:'POST',body:{'confirmed':true,'reading_km':km});
   if(mounted)ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(tr('Service saved. Next maintenance interval started.','تم حفظ الصيانة وبدء دورة الصيانة التالية.'))));
   await refreshVehicleCare(askMonthly:false);
  }catch(e){if(mounted)ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text('${tr('Could not confirm maintenance','تعذر تأكيد الصيانة')}: ${friendlyError(e)}')));}
  finally{ctrl.dispose();}
 }
 Widget maintenanceDriverCard()=>panel(child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
  Row(children:[const Icon(Icons.build_circle_outlined,color:Colors.redAccent),const SizedBox(width:8),Expanded(child:Text(tr('Maintenance due / overdue','صيانة مستحقة / متأخرة'),style:const TextStyle(color:Colors.white,fontWeight:FontWeight.bold))),IconButton(onPressed:()=>refreshVehicleCare(askMonthly:false),icon:const Icon(Icons.refresh,color:Colors.white))]),
  ...careReminders.map((item){final m=Map<String,dynamic>.from(item as Map);final overdue=m['status']=='OVERDUE';return Padding(padding:const EdgeInsets.only(top:10),child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[Text('${m['service_type']} · ${overdue?tr('OVERDUE','متأخرة'):tr('DUE SOON','قريبة الاستحقاق')} · ${m['remaining_km']} km',style:const TextStyle(color:Colors.redAccent,fontSize:12,fontWeight:FontWeight.bold)),Align(alignment:Alignment.centerRight,child:TextButton(onPressed:()=>confirmServiceCompletion(m),child:Text(tr('Done — confirm service','تم — تأكيد الصيانة'),style:const TextStyle(color:lime))))]));}),
 ]));
 Future<void> refresh()async{if(token.isEmpty)return;try{final r=await call('/api/v1/fleet/report?period=daily');if(mounted)setState(()=>report=r);}catch(_){}}
 // The required step after signing in with a password an administrator chose (a new account or a reset). The server is not asked to
 // refuse anything meanwhile (trips and GPS must always upload); the app asks here, and the dialog cannot be closed until it is done.
 Future<void> requireOwnPassword(String currentPassword)async{
  final chosen=TextEditingController();String? problem;bool sending=false;
  await showDialog<void>(context:context,barrierDismissible:false,builder:(context)=>StatefulBuilder(builder:(ctx,update)=>PopScope(canPop:false,child:AlertDialog(
   title:Text(tr('Choose your own password','اختر كلمة مرور خاصة بك')),
   content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[
    Text(tr('Your company gave you a temporary password. Choose your own to continue.','أعطتك الشركة كلمة مرور مؤقتة. اختر كلمة مرور خاصة بك للمتابعة.')),
    const SizedBox(height:12),
    TextField(controller:chosen,obscureText:true,decoration:InputDecoration(labelText:tr('New password (8+, letters and numbers)','كلمة المرور الجديدة (8 أحرف على الأقل، حروف وأرقام)'))),
    if(problem!=null)Padding(padding:const EdgeInsets.only(top:10),child:Text(problem!,style:const TextStyle(color:Colors.redAccent))),
   ])),
   actions:[FilledButton(onPressed:sending?null:()async{
    final next=chosen.text;
    if(!nuqatiDriverPasswordOk(next)){update(()=>problem=nuqatiDriverPasswordRule(language));return;}
    update((){sending=true;problem=null;});
    try{
     await call('/api/v1/mobile/change-password',method:'POST',body:{'current_password':currentPassword,'new_password':next});
     await NuqatiBiometric.updatePassword(nuqatiSecureStorage,next);
     if(ctx.mounted)Navigator.pop(ctx);
    }catch(e){update((){sending=false;problem=friendlyError(e);});}
   },child:Text(tr('Save my password','حفظ كلمة المرور')))],
  ))));
  chosen.dispose();
 }
 // Forgot password: a driver has no email on file and the company made the account, so the company resets it
 // (dashboard, the driver's page, Reset password) and hands over a temporary password, which the driver then changes here.
 Future<void> forgotPassword()async{
  await showDialog<void>(context:context,builder:(ctx)=>AlertDialog(
   title:Text(say('Forgot your password?','نسيت كلمة المرور؟','پاس ورڈ بھول گئے؟')),
   content:Text(say('Ask your company administrator to reset it in the Nuqati dashboard. You get a temporary password: sign in with it, then choose your own in Settings, Change password. Nobody from Nuqati will ask you for your password.',
    'اطلب من مسؤول شركتك إعادة تعيينها من لوحة تحكم نقاطي. ستحصل على كلمة مرور مؤقتة: سجّل الدخول بها، ثم اختر كلمة مرورك من الإعدادات، تغيير كلمة المرور. لن يطلب منك أحد من نقاطي كلمة مرورك.',
    'اپنی کمپنی کے منتظم سے کہیں کہ نقاطی ڈیش بورڈ میں اسے ری سیٹ کرے۔ آپ کو عارضی پاس ورڈ ملے گا: اس سے سائن ان کریں، پھر سیٹنگز، پاس ورڈ تبدیل کریں میں اپنا پاس ورڈ منتخب کریں۔ نقاطی کا کوئی بھی شخص آپ سے پاس ورڈ نہیں مانگے گا۔')),
   actions:[FilledButton(onPressed:()=>Navigator.of(ctx).pop(),child:Text(say('OK','حسناً','ٹھیک ہے')))]));
 }
 Future<void> changePassword()async{if(!nuqatiDriverPasswordOk(newPassword.text)){if(mounted)setState(()=>status=nuqatiDriverPasswordRule(language));return;}try{await call('/api/v1/mobile/change-password',method:'POST',body:{'current_password':oldPassword.text,'new_password':newPassword.text});final changedTo=newPassword.text;TextInput.finishAutofillContext();oldPassword.clear();newPassword.clear();await NuqatiBiometric.updatePassword(nuqatiSecureStorage,changedTo);if(mounted)setState(()=>status='Password changed');}catch(e){if(mounted)setState(()=>status=friendlyError(e));}}
 Future<void> uploadFix(Position pos) async {
   final id=tripId;
   if(id==null||uploadingFix||pos.accuracy>50)return;
   final stamp=pos.timestamp;
   if(lastUploadedFix!=null&&stamp.difference(lastUploadedFix!).inMilliseconds<900)return;
   if(DateTime.now().difference(stamp).inSeconds>15)return;
   uploadingFix=true;
   try {
     double accel=0;
     if(lastUploadPosition!=null&&lastUploadedFix!=null){
       final secs=stamp.difference(lastUploadedFix!).inMilliseconds/1000;
       if(secs>0)accel=((pos.speed-lastUploadPosition!.speed)/secs).clamp(-30.0,30.0);
     }
     await call('/api/v1/mobile/trips/$id/sample',method:'POST',body:{
       'latitude':pos.latitude,'longitude':pos.longitude,'accuracy_m':pos.accuracy,
       'speed_kmh':pos.speed<0?0:pos.speed*3.6,'acceleration_ms2':accel,
       'gps_age_seconds':DateTime.now().difference(stamp).inMilliseconds.clamp(0,3600000)/1000
     });
     lastUploadedFix=stamp;lastUploadPosition=pos;
     if(mounted)setState(()=>status='GPS recorded · ${pos.accuracy.round()} m accuracy');
   }catch(e){if(mounted)setState(()=>status=friendlyError(e));}
   finally{uploadingFix=false;}
 }
 Position? lastUploadPosition;
 Future<void> sample() async {
   if(tripId==null||uploadingFix)return;
   try {final pos=await Geolocator.getCurrentPosition(locationSettings:const LocationSettings(accuracy:LocationAccuracy.high,timeLimit:Duration(seconds:15)));await uploadFix(pos);}
   catch(e){if(mounted)setState(()=>status=say('GPS is not available. Check that Location is on.','نظام GPS غير متاح. تأكد من تشغيل الموقع.','جی پی ایس دستیاب نہیں۔ لوکیشن آن ہونا یقینی بنائیں۔'));}
 }
 Future<void> start()async{
  if(busy||tripId!=null)return;
  // Do not block the trip for a 15-second cold-fix timeout. The foreground
  // tracking service starts acquisition and records only usable GPS samples.
  // Auto-start movement validation remains strict and unchanged.
  if(!await Geolocator.isLocationServiceEnabled()){
   if(mounted)setState(()=>status=tr('Turn on phone location to start recording.','شغّل موقع الهاتف لبدء التسجيل.'));
   return;
  }
  var permission=await Geolocator.checkPermission();
  if(permission==LocationPermission.denied)permission=await Geolocator.requestPermission();
  if(permission==LocationPermission.denied||permission==LocationPermission.deniedForever){
   if(mounted)setState(()=>status=tr('Allow location access to start recording.','اسمح بالوصول إلى الموقع لبدء التسجيل.'));
   return;
  }
  setState(()=>busy=true);
  try{
   final db=await openTrackingDatabase();
   final id=DateTime.now().microsecondsSinceEpoch;
   await db.insert('local_trips',{'local_id':id,'remote_id':null,'started_at':DateTime.now().toUtc().toIso8601String(),'ended_at':null,...await newTripOwnership()});
   if(mounted)setState((){liveTripKm=0;liveTripKmId=id;tripId=id;completedTrip=false;officialFeedback='';localTripFeedback='';officialRag=null;officialPollTimer?.cancel();tripEndRemaining=null;status='Trip recording locally (syncs when online)';score=100;officialScoreReady=false;officialLowerBetter=false;officialScoreBreakdown=null;speedKmh=0;accelerationKmhS=0;speedingCount=0;brakingCount=0;accelerationCount=0;corneringCount=0;severeCount=0;phoneUseCount=0;lastLocalViolationAt=null;lastLocalHeading=null;lastLocalHeadingAt=null;unawaited(_clearLocalTripScore());alert='Safe trip started. Keep it green!';tab=0;});
   startLocalMonitoring();startGpsWatchdog();await startBackgroundTrip(id);
   if(mounted&&!gpsReady)setState(()=>status=tr('Trip started. Acquiring GPS outdoors; points will record when a valid fix arrives.','بدأت الرحلة. جارٍ التقاط إشارة GPS في مكان مفتوح؛ يبدأ تسجيل النقاط عند توفر موقع دقيق.'));
  }catch(e,s){await nuqatiLog('START_LOCAL_FAILED',e,s);if(mounted)setState(()=>status=friendlyError(e));}
  finally{if(mounted)setState(()=>busy=false);}
 }
 Future<void> finish()async{
  if(busy)return;
  final id=tripId??await locallyActiveTrip();
  if(id==null)return;
  if(mounted)setState(()=>busy=true);
  try{
   final db=await openTrackingDatabase();
   await db.update('local_trips',{'ended_at':DateTime.now().toUtc().toIso8601String()},where:'local_id = ?',whereArgs:[id]);
   await stopBackgroundTrip();
   timer?.cancel();timer=null;livePositionRequestTimer?.cancel();livePositionRequestTimer=null;gpsWatchdog?.cancel();gpsWatchdog=null;
   await positionSubscription?.cancel();positionSubscription=null;
   if(mounted)setState((){tripId=null;completedTrip=true;lastEndedAt=DateTime.now().toUtc();showEndedThenWaiting();tripEndRemaining=null;officialScoreReady=false;officialScoreBreakdown=null;status='Trip stopped and saved on phone. Pending data will sync when online.';});
   // A short-lived sync attempt is optional; local Stop never waits for internet.
   unawaited(syncPendingTripsOnce());
   // Locally persist the finished-trip score even without a backend connection.
   unawaited(() async {try{await nuqatiFinalizeLocalPoints(db,id,DateTime.now());await showLocalTripResult(id);}catch(e){await nuqatiLog('LOCAL_TRIP_FINALIZE_FAILED',e);}}());
  }catch(e,s){await nuqatiLog('STOP_LOCAL_FAILED',e,s);if(mounted)setState(()=>status=friendlyError(e));}
  finally{if(mounted)setState(()=>busy=false);}
 }
 /// Asks the server whether this account was made inactive. Only an answer that says so counts; no answer means "not known".
 Future<bool> accountInactiveOnServer() async {
  if(token.isEmpty)return false;
  try{await call('/api/v1/mobile/me');return false;}
  on NuqatiApiException catch(e){return nuqatiAccountInactiveAnswer(e.statusCode,e.detail);}
  catch(_){return false;}
 }
 Future<void> logout()async{
  Map<dynamic,dynamic>? native;
  try{native=await nuqatiNative.invokeMapMethod<dynamic,dynamic>('status');}catch(_){ }
  // iPhone: the page said "Waiting for trip" and sign-out said "Trip in progress" when a finished trip was still open in the
  // phone's own table. Copy what the recorder has and close such a leftover before deciding.
  if(Platform.isIOS&&tripId==null&&native?['active_trip_id']==null){
   try{await nuqatiImportIOSRecords();}catch(e){await nuqatiLog('IOS_IMPORT_BEFORE_SIGN_OUT_FAILED',e);}
   await nuqatiCloseLeftoverIOSTrips();
  }
  final localOpen=await locallyActiveTrip();
  // An account the manager made inactive signs out at once, trip or no trip: the trip is closed on the phone first (December 2026).
  if((tripId!=null || localOpen!=null || native?['active_trip_id']!=null) && await accountInactiveOnServer()){
   await nuqatiLog('LOGOUT_INACTIVE_ACCOUNT_ENDS_TRIP');
   await finish();
   // a trip only the phone's recorder knows about is stopped too
   if(native?['active_trip_id']!=null){try{await stopBackgroundTrip();}catch(e){await nuqatiLog('LOGOUT_INACTIVE_RECORDER_STOP_FAILED',e);}}
  }else if(tripId!=null || localOpen!=null || native?['active_trip_id']!=null){
   await nuqatiLog('LOGOUT_BLOCKED_ACTIVE_TRIP');
   await nuqatiLog('LOGOUT_BLOCKED_BY ui_trip=${tripId!=null} phone_table=${localOpen!=null} recorder=${native?['active_trip_id']!=null}');
   await showNotice(icon:Icons.directions_car_filled_outlined,
    title:say('Trip in progress','رحلة جارية','سفر جاری ہے'),
    message:say('You can sign out after this trip ends. Park the vehicle: the trip ends by itself after a few minutes without moving.',
     'يمكنك تسجيل الخروج بعد انتهاء هذه الرحلة. أوقف المركبة: تنتهي الرحلة تلقائياً بعد بضع دقائق من التوقف.',
     'یہ سفر ختم ہونے کے بعد آپ سائن آؤٹ کر سکتے ہیں۔ گاڑی کھڑی کریں: چند منٹ رکنے کے بعد سفر خود ختم ہو جاتا ہے۔'));
   return;
  }
// Online server release must succeed before clearing this device's session.
  // No credentials, owner binding or unsent trips are erased on network failure.
  if(busy)return;
  setState(()=>busy=true);
  try{
   await unregisterPush();
   // Trips not uploaded yet do not hold the driver here: they are reported as ended, and the phone keeps an upload pass that
   // lets them finish uploading after sign-out (only trips recorded before it, for 14 days, nothing else).
   final owner=await recordingOwner();
   var pending=0;
   if(owner!=null){
    await nuqatiImportNativeRecords();
    final db=await openTrackingDatabase();
    final trips=await db.query('local_trips',where:'driver_id=? AND company_id=?',whereArgs:[owner['driver_id'],owner['company_id']]);
    pending=trips.length;
    for(final trip in trips.where((t)=>t['ended_at']!=null&&t['remote_id']!=null)){
     try{await call('/api/v1/mobile/trips/${trip['remote_id']}/ended',method:'POST',body:{'ended_at':trip['ended_at']});}
     catch(e){await nuqatiLog('LOGOUT_TRIP_ENDED_NOT_REPORTED local_trip=${trip['local_id']}',e);}
    }
   }
   final out=await call('/api/v1/auth/driver-logout',method:'POST',body:{'keep_uploading':pending>0});
   if(owner!=null&&out['upload_token'] is String){
    await nuqatiSaveUploadPass(owner['driver_id']!,owner['company_id']!,out['upload_token'] as String,(out['upload_token_expires_in'] as num?)?.toInt()??0);
    await nuqatiLog('LOGOUT_UPLOAD_PASS_KEPT pending_trips=$pending');
    unawaited(syncPendingTripsOnce());
   }
  }on NuqatiApiException catch(e){
   if(e.statusCode!=401){
    await nuqatiLog('ONLINE_LOGOUT_FAILED',e);
    if(mounted)setState(()=>status=localizedAlert(language,
     'Sign-out could not be completed right now. Please try again.',
     'تعذر إكمال تسجيل الخروج الآن. يرجى المحاولة مرة أخرى.',
     'ابھی سائن آؤٹ مکمل نہیں ہو سکا۔ دوبارہ کوشش کریں۔'));
    if(mounted)setState(()=>busy=false);
    return;
   }
   // Already signed out on the server (dashboard, expiry): finish it here instead of refusing.
   await nuqatiLog('LOGOUT_SESSION_ALREADY_ENDED');
  }catch(e){
   await nuqatiLog('ONLINE_LOGOUT_FAILED',e);
   if(mounted)setState(()=>status=localizedAlert(language,
    'Logout requires an internet connection. Your account is still active on this phone.',
    'يتطلب تسجيل الخروج اتصالاً بالإنترنت. حسابك لا يزال نشطاً على هذا الهاتف.',
    'لاگ آؤٹ کے لیے انٹرنیٹ ضروری ہے۔ آپ کا اکاؤنٹ اسی فون پر فعال ہے۔'));
   if(mounted)setState(()=>busy=false);
   return;
  }
  // Face ID / fingerprint stays available to sign in again after signing out (owner's choice, December 2026); turning it off in
  // Settings, a refused password or a fresh install removes it.
  await clearLocalSession();
  password.clear();
  await refreshBiometricState();
 }
 // ---- Errors the driver can read, and the "No internet" banner ----
 // Any request that fails for lack of a connection shows the banner; any answer from the server hides it again. While it is up,
 // the app checks every 15 seconds and uploads what is waiting as soon as the connection is back.
 void markOffline(){
  if(!online)return;
  if(mounted)setState(()=>online=false);else{online=false;}
  onlineProbe?.cancel();
  onlineProbe=Timer.periodic(const Duration(seconds:15),(_)=>unawaited(checkConnection()));
 }
 void markOnline(){
  if(online)return;
  onlineProbe?.cancel();onlineProbe=null;
  if(mounted)setState(()=>online=true);else{online=true;}
  if(token.isNotEmpty){unawaited(syncPendingTripsOnce());unawaited(sendWaitingCleaningPhotos());}
 }
 Future<void> checkConnection() async {
  try{
   final r=await nuqatiHttpGet(Uri.parse('$api/api/v1/health'),timeout:const Duration(seconds:8));
   if(r.statusCode>0)markOnline();
  }catch(e){if(!nuqatiIsNetworkFailure(e))markOnline();}
 }
 // One sentence, in the driver's language, instead of the raw exception ("SocketException: Failed host lookup ...").
 String friendlyError(Object e){
  if(nuqatiIsNetworkFailure(e))return say('No internet connection. Your trips are saved on the phone.','لا يوجد اتصال بالإنترنت. رحلاتك محفوظة على الهاتف.','انٹرنیٹ کنکشن نہیں ہے۔ آپ کے سفر فون پر محفوظ ہیں۔');
  if(e is TimeoutException)return say('The server is taking too long to answer. Please try again.','الخادم يستغرق وقتاً طويلاً للرد. حاول مرة أخرى.','سرور جواب دینے میں بہت وقت لے رہا ہے۔ دوبارہ کوشش کریں۔');
  if(e is NuqatiApiException){
   if(e.statusCode>=500)return say('The server has a problem right now. Please try again shortly.','يواجه الخادم مشكلة حالياً. حاول بعد قليل.','سرور میں ابھی مسئلہ ہے۔ تھوڑی دیر بعد کوشش کریں۔');
   if(e.statusCode==429)return say('Too many attempts. Please wait a moment.','محاولات كثيرة. انتظر قليلاً.','بہت زیادہ کوششیں۔ تھوڑا انتظار کریں۔');
   return e.detail;
  }
  if(e is StateError)return e.message.toString();
  // not explained above: reported to support, and said politely with the reference support can look up
  return nuqatiPoliteErrorText(language,nuqatiErrors.capture(e,null));
 }
 Future<void> showNotice({required IconData icon,required String title,required String message}) async {
  if(!mounted)return;
  await showDialog<void>(context:context,builder:(ctx)=>AlertDialog(
   icon:Icon(icon,size:38,color:lime),title:Text(title,textAlign:TextAlign.center),content:Text(message,textAlign:TextAlign.center),
   actionsAlignment:MainAxisAlignment.center,
   actions:[FilledButton(onPressed:()=>Navigator.of(ctx).pop(),child:Text(say('OK','حسناً','ٹھیک ہے')))],
  ));
 }
 Widget offlineBanner()=>Container(
  margin:const EdgeInsets.only(bottom:12),padding:const EdgeInsets.fromLTRB(14,12,8,12),
  decoration:BoxDecoration(color:const Color(0xFF3A2A12),borderRadius:BorderRadius.circular(16),border:Border.all(color:const Color(0xFFF2C14E).withOpacity(.6))),
  child:Row(children:[
   const Icon(Icons.wifi_off_rounded,color:Color(0xFFF2C14E)),const SizedBox(width:12),
   Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,mainAxisSize:MainAxisSize.min,children:[
    Text(say('No internet connection','لا يوجد اتصال بالإنترنت','انٹرنیٹ کنکشن نہیں'),style:const TextStyle(color:Colors.white,fontWeight:FontWeight.w700)),
    const SizedBox(height:2),
    Text(say('Trips keep recording and upload when you are back online.','يستمر تسجيل الرحلات وسيتم رفعها عند عودة الاتصال.','سفر ریکارڈ ہوتے رہیں گے اور کنکشن واپس آنے پر اپ لوڈ ہوں گے۔'),style:const TextStyle(color:Colors.white70,fontSize:12.5)),
   ])),
   TextButton(onPressed:()=>unawaited(checkConnection()),child:Text(say('Retry','إعادة المحاولة','دوبارہ کوشش کریں'),style:const TextStyle(color:Color(0xFFF2C14E)))),
  ]),
 );
 // ---- Face ID / fingerprint (nuqati_biometric.dart) ----
 String say(String en,String ar,String ur)=>localizedAlert(language,en,ar,ur);
 Future<void> refreshBiometricState() async {
  final on=await NuqatiBiometric.enabled(nuqatiSecureStorage);
  final ready=await NuqatiBiometric.hasCredentials(nuqatiSecureStorage)&&await NuqatiBiometric.available();
  final method=on||ready?await NuqatiBiometric.name(say):'';
  if(mounted)setState((){biometricEnabled=on;biometricSignInReady=ready;biometricName=method;});
 }
 Future<void> offerBiometric(String iqamaValue,String passwordValue) async {
  try{
   if(!rememberMe||iqamaValue.isEmpty||passwordValue.isEmpty||!await NuqatiBiometric.available())return;
   if(await NuqatiBiometric.enabled(nuqatiSecureStorage)){await NuqatiBiometric.turnOn(nuqatiSecureStorage,iqamaValue,passwordValue);return;}
   if(await NuqatiBiometric.asked(nuqatiSecureStorage)||!mounted)return;
   final method=await NuqatiBiometric.name(say);
   if(!mounted)return;
   final yes=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
    icon:Icon(method=='Face ID'?Icons.face_retouching_natural:Icons.fingerprint,size:40),
    title:Text(say('Use $method next time?','استخدام $method في المرة القادمة؟','اگلی بار $method استعمال کریں؟')),
    content:Text(say('Next time you sign in, use $method instead of typing your password. While you are signed in, Nuqati opens by itself. You can turn it off in Settings.',
     'في المرة القادمة التي تسجّل فيها الدخول، استخدم $method بدلاً من كتابة كلمة المرور. أثناء تسجيل دخولك يفتح نقاطي تلقائياً. يمكنك إيقافه من الإعدادات.',
     'اگلی بار سائن ان کرتے وقت پاس ورڈ لکھنے کے بجائے $method استعمال کریں۔ سائن ان رہنے پر نقاطی خود کھل جاتا ہے۔ اسے سیٹنگز میں بند کر سکتے ہیں۔')),
    actions:[TextButton(onPressed:()=>Navigator.of(ctx).pop(false),child:Text(say('Not now','ليس الآن','ابھی نہیں'))),
     FilledButton(onPressed:()=>Navigator.of(ctx).pop(true),child:Text(say('Use $method','استخدام $method','$method استعمال کریں')))],
   ));
   await nuqatiSecureStorage.write(key:NuqatiBiometric.askedKey,value:'1');
   if(yes!=true)return;
   if(!await NuqatiBiometric.authenticate(say('Confirm it is you to turn on $method','أكّد هويتك لتفعيل $method','$method آن کرنے کے لیے تصدیق کریں')))return;
   await NuqatiBiometric.turnOn(nuqatiSecureStorage,iqamaValue,passwordValue);
   await nuqatiLog('BIOMETRIC_TURNED_ON');
   await refreshBiometricState();
  }catch(e){await nuqatiLog('BIOMETRIC_OFFER_FAILED',e);}
 }
 // The app tour (nuqati_tour.dart): once per driver on this phone, never over the lock screen; replayed from Settings.
 /// The tour takes the driver around: each step names its page and the app opens it behind the tour's card (nuqati_tour.dart).
 /// A passenger account has one page, so there is nowhere to go.
 void tourGoTo(NuqatiTourPage page){
  if(!mounted||token.isEmpty||isPassenger)return;
  setState((){tab=page==NuqatiTourPage.driving?1:page==NuqatiTourPage.settings?2:0;shortcutsOpen=page==NuqatiTourPage.shortcuts;});
 }
 Future<void> showTourIfNew() async {
  try{
   final owner=await recordingOwner();
   if(owner==null||!mounted||token.isEmpty)return;
   await nuqatiShowTourOnce(context,nuqatiSecureStorage,owner['driver_id']!,language,onPage:tourGoTo,passenger:isPassenger);
  }catch(e){await nuqatiLog('TOUR_FAILED',e);}
 }
 Future<void> signInWithBiometric() async {
  final kept=await NuqatiBiometric.credentials(nuqatiSecureStorage);
  if(kept==null||busy)return;
  if(!await NuqatiBiometric.authenticate(say('Sign in to Nuqati','تسجيل الدخول إلى نقاطي','نقاطی میں سائن ان کریں')))return;
  iqama.text=kept.iqama;password.text=kept.password;rememberMe=true;lastLoginFailureStatus=null;
  await login();
  if(token.isEmpty&&lastLoginFailureStatus==401){
   // The password was changed elsewhere: forget it; the next password sign-in offers it again.
   await NuqatiBiometric.forget(nuqatiSecureStorage);password.clear();
   await refreshBiometricState();
  }
 }
 Future<void> setBiometric(bool on) async {
  if(!on){await NuqatiBiometric.forget(nuqatiSecureStorage);await nuqatiSecureStorage.write(key:NuqatiBiometric.askedKey,value:'1');await refreshBiometricState();return;}
  if(!await NuqatiBiometric.available()){
   if(mounted)setState(()=>status=say('Set up Face ID or a fingerprint in the phone settings first.','قم بإعداد بصمة الوجه أو الإصبع في إعدادات الهاتف أولاً.','پہلے فون کی سیٹنگز میں فیس آئی ڈی یا فنگر پرنٹ سیٹ کریں۔'));
   return;
  }
  final typed=TextEditingController();
  final entered=await showDialog<String>(context:context,builder:(ctx)=>AlertDialog(
   title:Text(say('Confirm your password','أكّد كلمة المرور','اپنے پاس ورڈ کی تصدیق کریں')),
   content:TextField(controller:typed,obscureText:true,autofocus:true,decoration:InputDecoration(labelText:say('Password','كلمة المرور','پاس ورڈ'))),
   actions:[TextButton(onPressed:()=>Navigator.of(ctx).pop(),child:Text(say('Cancel','إلغاء','منسوخ کریں'))),
    FilledButton(onPressed:()=>Navigator.of(ctx).pop(typed.text),child:Text(say('Continue','متابعة','جاری رکھیں')))],
  ));
  typed.dispose();
  final iqamaValue=(await _secureStore.read(key:'nuqati_last_iqama'))??iqama.text.trim();
  if(entered==null||entered.isEmpty||iqamaValue.isEmpty)return;
  final method=await NuqatiBiometric.name(say);
  if(!await NuqatiBiometric.authenticate(say('Confirm it is you to turn on $method','أكّد هويتك لتفعيل $method','$method آن کرنے کے لیے تصدیق کریں')))return;
  await NuqatiBiometric.turnOn(nuqatiSecureStorage,iqamaValue,entered);
  await refreshBiometricState();
 }
 // Everything signing out removes from this phone: the sign-in, the owner binding, cached profile and policy. Trips recorded on
 // the phone are kept (they upload with the next sign-in, or with an upload pass).
 Future<void> clearLocalSession() async {
  await clearScoreWidget();   // the Home Screen widget must not keep showing a signed-out driver's score
  timer?.cancel();timer=null;inboxTimer?.cancel();inboxTimer=null;livePositionRequestTimer?.cancel();livePositionRequestTimer=null;gpsWatchdog?.cancel();gpsWatchdog=null;positionSubscription?.cancel();positionSubscription=null;await cameraActivitySubscription?.cancel();cameraActivitySubscription=null;try{await nuqatiNative.invokeMethod('stop');}catch(_){ }riderTimer?.cancel();riderTimer=null;kindTimer?.cancel();kindTimer=null;cleaningTimer?.cancel();cleaningTimer=null;cleaningDone=false;cleaningPhotos=0;accountKind='driver';riderHome=const NuqatiRiderHome();riderLines=const <NuqatiRiderLine>[];sosState=NuqatiSosState.idle;riderMessage='';riderMessageBad=false;await _secureStore.delete(key:'nuqati_account_kind');await _secureStore.delete(key:'nuqati_privacy_disable_pending');await _secureStore.delete(key:'nuqati_driver_access_token');await _secureStore.delete(key:'nuqati_driver_refresh_token');await _secureStore.delete(key:'nuqati_remember_me');await _secureStore.delete(key:'nuqati_offline_profile');await _secureStore.delete(key:'nuqati_driver_company_id');await _secureStore.delete(key:'nuqati_driver_id');await _secureStore.delete(key:'nuqati_driver_vehicle_id');try{await nuqatiNative.invokeMethod('clearRecordingOwner');}catch(_){}await _secureStore.delete(key:'nuqati_driving_policy');try{await const MethodChannel('nuqati/native_tracking').invokeMethod('clearPolicy');}catch(_){ }await _secureStore.delete(key:'nuqati_vehicle_care_cache');setState((){token='';name='';plate='';company='';vehicleModel='';vehicleDoor='';vehicleYear='';logoData='';displayedOdometer=null;careReminders=[];inboxUnread=0;monthlyOdometerDue=false;report=null;status='Signed out';busy=false;});
 }
 // The server no longer accepts this phone's sign-in: an administrator signed the driver out from the dashboard, the sign-in
 // expired, or the account was reset or disabled. The app says so and returns to the sign-in screen, so the driver can sign
 // in again; before this it stayed on the home screen and even refused to sign out.
 bool sessionEndedHandling=false;
 Future<void> handleSessionEnded() async {
  if(sessionEndedHandling||token.isEmpty)return;
  sessionEndedHandling=true;
  try{
   await nuqatiLog('SESSION_ENDED_BY_SERVER');
   try{await unregisterPush();}catch(_){}
   await clearLocalSession();
   await refreshBiometricState();
   if(!mounted)return;
   setState(()=>status=localizedAlert(language,'You have been signed out.','تم تسجيل خروجك.','آپ کو سائن آؤٹ کر دیا گیا ہے۔'));
   await showDialog<void>(context:context,barrierDismissible:false,builder:(ctx)=>AlertDialog(
    icon:const Icon(Icons.lock_clock_outlined,size:36),
    title:Text(localizedAlert(language,'You have been signed out','تم تسجيل خروجك','آپ سائن آؤٹ ہو گئے')),
    content:Text(localizedAlert(language,
     'Your session ended or your administrator signed you out. Sign in again to continue. Trips recorded on this phone are kept and upload after you sign in.',
     'انتهت جلستك أو قام المسؤول بتسجيل خروجك. سجّل الدخول مرة أخرى للمتابعة. الرحلات المسجلة على هذا الهاتف محفوظة وسيتم رفعها بعد تسجيل الدخول.',
     'آپ کا سیشن ختم ہو گیا یا منتظم نے آپ کو سائن آؤٹ کر دیا۔ جاری رکھنے کے لیے دوبارہ سائن ان کریں۔ اس فون پر ریکارڈ شدہ سفر محفوظ ہیں اور سائن ان کے بعد اپ لوڈ ہوں گے۔')),
    actions:[FilledButton(onPressed:()=>Navigator.of(ctx).pop(),child:Text(localizedAlert(language,'Sign in again','تسجيل الدخول مجدداً','دوبارہ سائن ان کریں')))],
   ));
  }finally{sessionEndedHandling=false;}
 }
 String? _decodedLogoSource;
 Uint8List? _decodedLogoBytes;
 Uint8List? get logoBytes{
  if(logoData==_decodedLogoSource)return _decodedLogoBytes;
  _decodedLogoSource=logoData;
  _decodedLogoBytes=null;
  try{
   if(logoData.startsWith('data:image/') && logoData.length<450000){
    _decodedLogoBytes=base64Decode(logoData.split(',').last);
   }
  }catch(_){_decodedLogoBytes=null;}
  return _decodedLogoBytes;
 }
 Widget brand(){final bytes=logoBytes;return Column(children:[if(bytes!=null)Image.memory(bytes,height:90,fit:BoxFit.contain)else const NuqatiMark(size:88,color:lime),const SizedBox(height:12),Text(company.isNotEmpty?company:'NUQATI',textAlign:TextAlign.center,style:const TextStyle(color:Colors.white,fontSize:25,fontWeight:FontWeight.bold)),Text(tr('Fleet Driver Companion','رفيق سائق الأسطول'),style:const TextStyle(color:lime,fontSize:13)),const SizedBox(height:14),const NuqatiSolutionsEmblem(key:Key('solutions-emblem'),width:132),const SizedBox(height:4),Text(tr('By Al-Riadah Workshop','من ورشة حلول الريادة'),textAlign:TextAlign.center,style:const TextStyle(color:Colors.white70,fontSize:11,fontWeight:FontWeight.w600))]);}
 Widget field(TextEditingController c,String label,{bool secret=false,bool numeric=false,Iterable<String>? hints=const<String>[]})=>TextField(controller:c,obscureText:secret,autofillHints:hints,keyboardType:numeric?TextInputType.number:TextInputType.text,maxLength:numeric?10:null,style:const TextStyle(color:Colors.white),decoration:InputDecoration(labelText:label,labelStyle:const TextStyle(color:Colors.white70),filled:true,fillColor:blue,border:OutlineInputBorder(borderRadius:BorderRadius.circular(12))));
 Widget action(String title,VoidCallback? onPressed,{bool secondary=false})=>ConstrainedBox(constraints:const BoxConstraints(minWidth:double.infinity,minHeight:50),child:ElevatedButton(onPressed:onPressed,style:ElevatedButton.styleFrom(backgroundColor:secondary?blue:lime,foregroundColor:secondary?Colors.white:navy,shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(12))),child:Text(title,style:const TextStyle(fontWeight:FontWeight.bold))));

 Widget panel({required Widget child})=>Container(width:double.infinity,margin:EdgeInsets.only(bottom:NuqatiScreen.of(context).fit(14)),padding:EdgeInsets.all(NuqatiScreen.of(context).fit(18)),decoration:BoxDecoration(color:blue.withOpacity(.9),borderRadius:BorderRadius.circular(22),border:Border.all(color:Colors.white12)),child:Material(type:MaterialType.transparency,child:child));
 // Tiles and rows come from nuqati_adaptive.dart: no fixed heights, equal heights per row, columns follow the width and font size.
 Widget compactMetric(String label,String value,IconData icon)=>NuqatiMetricTile(label:label,value:value,icon:icon,accent:lime,fill:navy.withOpacity(.55));
 Widget homeTab()=>Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
  if(nuqatiLocationShareNotice(vehicleNoticeSource,language).isNotEmpty)panel(child:Row(children:[const Icon(Icons.share_location,color:Color(0xFF60A5FA),size:22),const SizedBox(width:10),
   Expanded(child:Text(nuqatiLocationShareNotice(vehicleNoticeSource,language),style:const TextStyle(color:Colors.white,fontSize:14,fontWeight:FontWeight.w600)))])),
  if(tripId==null&&nuqatiVehicleNotice(vehicleNoticeSource,language).isNotEmpty)panel(child:Row(children:[const Icon(Icons.car_repair,color:Color(0xFFFB923C),size:24),const SizedBox(width:10),
   Expanded(child:Text(nuqatiVehicleNotice(vehicleNoticeSource,language),style:const TextStyle(color:Colors.white,fontSize:14.5,fontWeight:FontWeight.w700)))])),
  if(updateReady&&tripId==null)panel(child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
   Row(children:[const Icon(Icons.system_update,color:lime,size:22),const SizedBox(width:10),Expanded(child:Text(tr('A new version of Nuqati is ready','نسخة جديدة من نقاطي جاهزة'),style:const TextStyle(color:Colors.white,fontWeight:FontWeight.bold)))]),
   const SizedBox(height:12),
   action(tr('Restart to update','إعادة التشغيل للتحديث'),restartForUpdate),
  ])),
  // iPhone and Android: hidden until the driver pulls the list down (nuqati_driver_help.dart); the handle shows the number of unread messages.
  // the company's switches (applyAppFeatures): the panel goes when none of its four is on
  if(nuqatiAnyFeatureOn(appFeatures,const['messages','awards','vehicle_handover','maintenance']))
  NuqatiShortcutsPanel(open:shortcutsOpen,language:language,unread:inboxUnread,onToggle:()=>setState(()=>shortcutsOpen=!shortcutsOpen),children:[messagesAction(),awardsAction(),vehicleActions()]),
  panel(child:Column(children:[
   NuqatiDriverCard(name:name,gpsReady:gpsReady,gpsLabel:'GPS',onGpsTap:showGpsExplanation,facts:[
    if(company.isNotEmpty)NuqatiFact(icon:Icons.business,label:tr('Company','الشركة'),text:company),
    NuqatiFact(icon:Icons.directions_car,label:tr('Vehicle','المركبة'),text:plate,color:lime,bold:true),
    if(vehicleModel.isNotEmpty||vehicleYear.isNotEmpty)NuqatiFact(label:tr('Model','الطراز'),text:'$vehicleModel${vehicleYear.isNotEmpty?' ($vehicleYear)':''}'),
    if(vehicleDoor.isNotEmpty)NuqatiFact(icon:Icons.tag,label:tr('Door number','رقم الباب'),text:vehicleDoor),
    // "≈" in front while a trip is running: the number then includes the distance of this trip so far (it used to say "(live estimate)").
    NuqatiFact(icon:Icons.straighten,label:tr('Odometer','عداد المركبة'),text:"${tripId!=null?'≈ ':''}${displayedOdometer==null?'—':((pendingOdometerFloor!=null && pendingOdometerFloor!>displayedOdometer! ? pendingOdometerFloor! : displayedOdometer!)+(tripId!=null&&liveTripKmId==tripId?liveTripKm:0)).toStringAsFixed(1)} km"),
   ]),
   const SizedBox(height:10),Row(children:[Icon(tripId!=null?Icons.directions_car:Icons.flag_outlined,color:lime,size:19),const SizedBox(width:7),Expanded(child:Text(tripId!=null&&displayedNumberForTrip==tripId&&displayedTripNumber!=null?'${tr('Trip','الرحلة')} #$displayedTripNumber · $tripStateLabel':tripStateLabel,style:const TextStyle(color:Colors.white,fontWeight:FontWeight.bold))),if(tripId!=null&&tripEndRemaining!=null)Text('${tr('Ends in','تنتهي خلال')} $tripEndRemaining s',style:const TextStyle(color:Colors.orangeAccent,fontSize:12,fontWeight:FontWeight.bold))]),
   const SizedBox(height:9),NuqatiScoreRing(value:officialScoreReady&&officialScoreBreakdown?['score']==null?'—':score.toStringAsFixed(officialScoreReady?1:0),label:rating,progress:score/100,color:scoreColor),
   if(tripId!=null)Padding(padding:const EdgeInsets.only(top:10),child:NuqatiEqualGrid(spacing:7,minTileWidth:72,children:[
    compactMetric(tr('Speeding','تجاوز السرعة'),'${speedingCount+roadSpeedingCount}',Icons.speed),   // with the road's own limit, as on the Driving page
    compactMetric(tr('Braking','الفرملة'),'$brakingCount',Icons.warning_amber),
    compactMetric(tr('Acceleration','التسارع'),'$accelerationCount',Icons.trending_up),
    compactMetric(tr('Cornering','الانعطاف'),'$corneringCount',Icons.turn_right),
    compactMetric(tr('Excessive','شديد'),'$severeCount',Icons.priority_high),
    // Android: video calls (another app using the camera). iPhone: any call. One word for both.
    compactMetric(tr('Phone use','استخدام الهاتف'),'$phoneUseCount',Icons.phone_in_talk),
   ])),
   if(tripId==null&&completedTrip)const SizedBox(height:16),
   if(tripId==null&&completedTrip)Text(localizedAlert(language,'FINAL LOCAL TRIP POINTS','نقاط الرحلة المحلية النهائية','سفر کے حتمی مقامی پوائنٹس'),style:const TextStyle(color:lime,fontSize:11,fontWeight:FontWeight.bold)),
   if(tripId==null&&completedTrip)Text(localizedAlert(language,'Trip points / 100 · App coaching only','نقاط الرحلة من 100 · إرشاد من التطبيق فقط','سفر کے پوائنٹس / 100 · صرف ایپ کی رہنمائی'),textAlign:TextAlign.center,style:const TextStyle(color:Colors.white70,fontSize:10)),
   if(tripId==null&&completedTrip&&localTripFeedback.isNotEmpty)Padding(padding:const EdgeInsets.only(top:8),child:Text(localTripFeedback,textDirection:language=='en'?TextDirection.ltr:TextDirection.rtl,textAlign:TextAlign.center,style:const TextStyle(color:Colors.white,fontSize:12))),
   // 14 below the ring: the sentence used to touch it
   if(alert.isNotEmpty)Padding(key:const Key('score-sentence'),padding:const EdgeInsets.only(top:14),child:Text(alert,textAlign:TextAlign.center,maxLines:2,overflow:TextOverflow.ellipsis,style:const TextStyle(color:Colors.white70,fontSize:11))),
  ])),
  if(featureOn('maintenance')&&careReminders.isNotEmpty)...[maintenanceDriverCard(),action(tr('Correct odometer reading','تصحيح قراءة العداد'),()=>showOdometerDialog())],
  if(featureOn('maintenance')&&monthlyOdometerDue)action(tr('Enter first odometer reading','أدخل قراءة العداد لأول مرة'),()=>showOdometerDialog()),
  if(featureOn('maintenance')&&shouldShowSmartOil)smartOilWarning(),
  if(tripId==null&&completedTrip)panel(child:Column(children:[Text(tr('Local driving events · counted on this phone','أحداث القيادة المحلية · محسوبة على هذا الهاتف'),style:const TextStyle(color:lime,fontWeight:FontWeight.bold)),const SizedBox(height:8),NuqatiEqualGrid(spacing:6,minTileWidth:110,maxColumns:4,children:[compactMetric(tr('Speeding','تجاوز السرعة'),'$speedingCount',Icons.speed),compactMetric(tr('Braking','فرملة حادة'),'$brakingCount',Icons.warning_amber),compactMetric(tr('Acceleration','تسارع حاد'),'$accelerationCount',Icons.trending_up),compactMetric(tr('Cornering','انعطاف حاد'),'$corneringCount',Icons.turn_right)])])),
  // The passenger button: a plain button of the same shape and size as "Request workshop help", directly above it, with no card.
  // It is on Home only (it was also at the top of the Driving page until December 2026).
  // Android, until allowed (or "Later" for this session): why Nuqati asks for Usage access, and the way to the setting.
  usageAccessStrip(),
  // December 2026: "Your driving coach" comes first, above the three buttons (it was under them, at the very end of Home).
  SizedBox(height:NuqatiScreen.of(context).fit(14)),
  coachingCard(),
  // A document expired or about to expire (his own, or his vehicle's): one line on Home that opens My digital documents.
  if(featureOn('documents'))
  if(nuqatiDocsDue(docsOwn,docsVehicle).isNotEmpty)Padding(key:const Key('document-reminder'),padding:const EdgeInsets.only(bottom:10),child:NuqatiDocumentReminder(language:language,items:nuqatiDocsDue(docsOwn,docsVehicle),onTap:()=>unawaited(openDocuments()))),
  if(featureOn('passenger_mode'))Padding(key:const Key('passenger-plain'),padding:const EdgeInsets.only(bottom:10),child:passengerButton()),
  if(featureOn('workshop_help'))action(tr('Request workshop help','طلب مساعدة الورشة'),showAssistance),
  // Daily cleaning photos: under the workshop button, the same shape, in blue (nuqati_adaptive.dart, NuqatiCleaningButton).
  if(featureOn('vehicle_cleaning'))Padding(key:const Key('cleaning-button'),padding:const EdgeInsets.only(top:10),child:NuqatiCleaningButton(language:language,done:cleaningDone,photos:cleaningPhotos,busy:cleaningBusy,waiting:cleaningWaitingToday?cleaningWaiting:0,onPressed:()=>unawaited(startCleaning()))),
  const SizedBox(height:10),
 ]);
 Future<void> getAssistanceContacts() async {
  try {final contacts=await call('/api/v1/mobile/assistance/contacts');await _secureStore.write(key:'nuqati_assistance_contacts',value:jsonEncode(contacts));if(mounted)setState(()=>assistContacts=contacts);}
  catch(_){final cached=await _secureStore.read(key:'nuqati_assistance_contacts');if(cached!=null){try{if(mounted)setState(()=>assistContacts=jsonDecode(cached));}catch(_){}}}
 }
 Future<void> callWorkshop(String category) async {
  final phone=(assistContacts[category]??'').toString().trim();
  if(phone.isEmpty){if(mounted)ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(tr('Workshop phone not configured','رقم الورشة غير محدد'))));return;}
  final uri=Uri(scheme:'tel',path:phone.replaceAll(RegExp(r'[^0-9+]'),''));
  if(!await launchUrl(uri,mode:LaunchMode.externalApplication) && mounted){ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Cannot open dialer')));}
 }
 // The full privacy policy and the terms of use on the website (nuqati_adaptive.dart, NuqatiPublicPage), opened in the phone's browser.
 Future<void> openPublicPage(NuqatiPublicPage page) async {
  var opened=false;
  try{opened=await launchUrl(Uri.parse(nuqatiPublicPageUrl(api,page,language)),mode:LaunchMode.externalApplication);}catch(_){}
  if(!opened&&mounted){ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(say('Cannot open the page. Check the internet connection.','تعذّر فتح الصفحة. تحقق من الاتصال بالإنترنت.','صفحہ نہیں کھل سکا۔ انٹرنیٹ کنکشن چیک کریں۔'))));}
 }
 // A fresh fix (up to 10 seconds), else the last position the phone knows if it is under 10 minutes old, else none: the request is never held back.
 Future<NuqatiPlace?> assistancePlace()=>nuqatiAssistancePlace(
  fresh:(wait)async{try{final p=await Geolocator.getCurrentPosition(desiredAccuracy:LocationAccuracy.high).timeout(wait);return NuqatiPlace(p.latitude,p.longitude,p.accuracy,p.timestamp);}catch(_){return null;}},
  lastKnown:()async{try{final p=await Geolocator.getLastKnownPosition();return p==null?null:NuqatiPlace(p.latitude,p.longitude,p.accuracy,p.timestamp);}catch(_){return null;}},
  now:DateTime.now);
 Future<void> submitAssistance(StateSetter updateDialog) async {
  // The description is optional: a category and the phone's position are enough for the workshop to act.
  if(assistanceBusy)return;
  updateDialog(()=>assistanceBusy=true);
  try {
   // The phone's position goes with every request, found automatically (no question): one position only, tracking and Privacy Mode are not touched.
   final place=await assistancePlace();
   final lat=place?.latitude,lon=place?.longitude,acc=place?.accuracyM;
   final response=await call('/api/v1/mobile/assistance/requests',method:'POST',body:{'category':assistanceCategory,'description':assistanceDescription.text.trim(),'latitude':lat,'longitude':lon,'location_accuracy_m':acc});
   if(response['delivered']!=true || response['id']==null)throw Exception('Server did not confirm delivery');
   if(!mounted)return;
   updateDialog(()=>assistanceBusy=false);
   Navigator.of(context).pop();assistanceDescription.clear();
   ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text('${tr('Request delivered','تم إرسال الطلب')} #${response['id']} · ${place!=null?localizedAlert(language,'your location was sent','تم إرسال موقعك','آپ کا مقام بھیج دیا گیا'):localizedAlert(language,'no location (turn on Location for Nuqati)','بدون موقع (فعّل الموقع لنقاطي)','مقام کے بغیر (نقاطی کے لیے لوکیشن آن کریں)')}')));
   } catch (e) {
    await nuqatiLog('ASSISTANCE_SUBMISSION_FAILED', e);
    if (mounted) {
     ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
       content: Text(
        "${tr('Request NOT delivered. Connect to internet or call the workshop.', 'لم يتم إرسال الطلب. اتصل بالإنترنت أو اتصل بالورشة.')} ${friendlyError(e)}",
        maxLines: 4,
       ),
      ),
     );
    }
   }
  finally{if(mounted){try{updateDialog(()=>assistanceBusy=false);}catch(_){}}}
 }
 Future<void> showAssistance() async {
  await getAssistanceContacts();
  if(!mounted)return;
  const kinds=<(String,String,String,String,IconData)>[
   ('manager','Manager / complaint','المدير / شكوى','مینیجر / شکایت',Icons.support_agent),
   ('mechanic','Mechanic','ميكانيكي','مکینک',Icons.build_outlined),
   ('electrician','Electrician','كهربائي','الیکٹریشن',Icons.bolt_outlined),
   ('towing','Towing','سطحة','ٹوئنگ',Icons.local_shipping_outlined),
  ];
  await showDialog<void>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,refresh)=>Dialog(
   backgroundColor:navy,insetPadding:const EdgeInsets.symmetric(horizontal:18,vertical:24),
   shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(24),side:BorderSide(color:lime.withOpacity(.35))),
   child:ConstrainedBox(constraints:const BoxConstraints(maxWidth:460),child:SingleChildScrollView(padding:const EdgeInsets.fromLTRB(18,18,18,16),child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.stretch,children:[
    Row(children:[
     Container(width:44,height:44,decoration:BoxDecoration(color:lime.withOpacity(.16),shape:BoxShape.circle,border:Border.all(color:lime.withOpacity(.55))),child:const Icon(Icons.handyman_outlined,color:lime,size:24)),
     const SizedBox(width:12),
     Expanded(child:Text(say('Workshop help','مساعدة الورشة','ورکشاپ سے مدد'),style:const TextStyle(color:Colors.white,fontSize:19,fontWeight:FontWeight.w800))),
     IconButton(key:const Key('assistance-close'),onPressed:()=>Navigator.pop(ctx),icon:const Icon(Icons.close,color:Colors.white70),tooltip:tr('Close','إغلاق')),
    ]),
    const SizedBox(height:14),
    Text(say('What do you need?','ماذا تحتاج؟','آپ کو کیا چاہیے؟'),style:const TextStyle(color:Colors.white70,fontSize:13,fontWeight:FontWeight.w700)),
    const SizedBox(height:8),
    // four tiles, two in a row: the chosen one is lime
    for(var row=0;row<2;row++)Padding(padding:const EdgeInsets.only(bottom:8),child:IntrinsicHeight(child:Row(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
     for(var col=0;col<2;col++)...[
      if(col==1)const SizedBox(width:8),
      Expanded(child:Builder(builder:(_){
       final item=kinds[row*2+col];final chosen=assistanceCategory==item.$1;
       return Material(color:chosen?lime:Colors.white.withOpacity(.06),borderRadius:BorderRadius.circular(16),child:InkWell(key:Key('assistance-${item.$1}'),borderRadius:BorderRadius.circular(16),
        onTap:()=>refresh(()=>assistanceCategory=item.$1),
        child:Container(padding:const EdgeInsets.symmetric(horizontal:8,vertical:12),decoration:BoxDecoration(borderRadius:BorderRadius.circular(16),border:Border.all(color:chosen?lime:Colors.white24)),
         child:Column(mainAxisAlignment:MainAxisAlignment.center,children:[
          Icon(item.$5,color:chosen?navy:lime,size:26),const SizedBox(height:6),
          Text(say(item.$2,item.$3,item.$4),textAlign:TextAlign.center,maxLines:2,overflow:TextOverflow.ellipsis,style:TextStyle(color:chosen?navy:Colors.white,fontSize:13,fontWeight:FontWeight.w800,height:1.2)),
         ]))));
      })),
     ],
    ]))),
    const SizedBox(height:6),
    TextField(key:const Key('assistance-description'),controller:assistanceDescription,minLines:2,maxLines:4,maxLength:2000,style:const TextStyle(color:Colors.white),cursorColor:lime,
     decoration:InputDecoration(
      hintText:say('Describe the issue (optional)','اشرح المشكلة (اختياري)','مسئلہ بیان کریں (اختیاری)'),hintStyle:const TextStyle(color:Colors.white38),counterText:'',
      filled:true,fillColor:Colors.white.withOpacity(.06),contentPadding:const EdgeInsets.all(12),
      enabledBorder:OutlineInputBorder(borderRadius:BorderRadius.circular(14),borderSide:const BorderSide(color:Colors.white24)),
      focusedBorder:OutlineInputBorder(borderRadius:BorderRadius.circular(14),borderSide:const BorderSide(color:lime)))),
    const SizedBox(height:12),
    ConstrainedBox(constraints:const BoxConstraints(minHeight:50),child:ElevatedButton.icon(key:const Key('assistance-send'),
     onPressed:assistanceBusy?null:()=>submitAssistance(refresh),
     icon:assistanceBusy?const SizedBox(width:18,height:18,child:CircularProgressIndicator(strokeWidth:2,color:navy)):const Icon(Icons.my_location,size:20),
     label:FittedBox(fit:BoxFit.scaleDown,child:Text(say('Send with my location','إرسال مع موقعي','میرے مقام کے ساتھ بھیجیں'),maxLines:1,style:const TextStyle(fontWeight:FontWeight.w800,fontSize:15))),
     style:ElevatedButton.styleFrom(backgroundColor:lime,foregroundColor:navy,disabledBackgroundColor:lime.withOpacity(.5),shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(14))))),
    const SizedBox(height:8),
    ConstrainedBox(constraints:const BoxConstraints(minHeight:46),child:OutlinedButton.icon(key:const Key('assistance-call'),
     onPressed:()=>callWorkshop(assistanceCategory),
     icon:const Icon(Icons.call,size:19),
     label:FittedBox(fit:BoxFit.scaleDown,child:Text(say('Call instead','اتصال بدلاً من ذلك','اس کے بجائے کال کریں'),maxLines:1,style:const TextStyle(fontWeight:FontWeight.w700))),
     style:OutlinedButton.styleFrom(foregroundColor:Colors.white,side:const BorderSide(color:Colors.white30),shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(14))))),
   ]))))));
 }
 Widget coachingCard()=>!featureOn('driving_coach')?const SizedBox.shrink():panel(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
  InkWell(onTap:()=>setState(()=>coachExpanded=!coachExpanded),child:Row(children:[const Icon(Icons.eco_outlined,color:lime),const SizedBox(width:10),Expanded(child:Text(tr('YOUR DRIVING COACH','مدرب قيادتك'),style:const TextStyle(color:lime,fontSize:15,fontWeight:FontWeight.w800))),Icon(coachExpanded?Icons.expand_less:Icons.expand_more,color:lime)])),
  if(coachExpanded)...[
  const SizedBox(height:10),
  Text(tr('Small changes make every trip safer and more efficient.','تغييرات بسيطة تجعل كل رحلة أكثر أماناً وكفاءة.'),style:const TextStyle(color:Colors.white70)),
  const SizedBox(height:16),
  coachingTip(Icons.trending_up,tr('Accelerate smoothly','زِد السرعة بسلاسة'),tr('Press the accelerator gently to avoid wasting fuel.','اضغط على دواسة الوقود تدريجياً لتقليل الهدر في الوقود.')),
  coachingTip(Icons.pan_tool_outlined,tr('Brake early and gently','اضغط المكابح مبكراً وبهدوء'),tr('Leave more distance to reduce sudden braking and brake wear.','اترك مسافة أمان لتقليل الفرملة الحادة وتآكل المكابح.')),
  coachingTip(Icons.speed,tr('Keep a steady, safe speed','حافظ على سرعة آمنة وثابتة'),tr('Follow posted speed limits and adapt to road conditions.','التزم بحدود السرعة وعدّل قيادتك حسب ظروف الطريق.')),
  const SizedBox(height:8),Text(tr('Tips are general guidance. Your score is a GPS-based estimate, not a measured fuel saving.','هذه نصائح عامة. نقاطك تقديرية من GPS وليست قياساً لتوفير الوقود.'),style:const TextStyle(color:Colors.white54,fontSize:11))
  ]
 ]));
 Widget coachingTip(IconData icon,String heading,String detail)=>Padding(padding:const EdgeInsets.only(bottom:14),child:Row(crossAxisAlignment:CrossAxisAlignment.start,children:[Icon(icon,color:lime,size:22),const SizedBox(width:12),Expanded(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Text(heading,style:const TextStyle(color:Colors.white,fontWeight:FontWeight.w700)),const SizedBox(height:4),Text(detail,style:const TextStyle(color:Colors.white70,fontSize:12))]))]));
 // The Driving page: one screen for any phone (nuqati_adaptive.dart, NuqatiDrivingBoard). The speed gauge and the four counters share the
 // height between the top bar and the bottom tabs; the connection status and the GPS note are small lines at the bottom of the same page.
 Future<void> refreshPassenger() async {
  if(token.isEmpty)return;
  try{
   final view=await nuqatiPassengerViewNow(await openTrackingDatabase());
   if(mounted&&(view.passenger!=passengerView.passenger||view.scope!=passengerView.scope))setState((){passengerView=view;});
  }catch(e){await nuqatiLog('PASSENGER_VIEW_FAILED',e);}
 }
 // The Passenger / Driver button. The choice is kept on the phone and goes up with the trip; when the server already knows the
 // trip it is told at once as well (the dashboard then shows it without waiting for the trip to finish).
 Future<void> togglePassenger() async {
  if(passengerBusy)return;
  // One-way for a trip: on stays on until the trip is done, then it is off again for the next trip.
  if(nuqatiPassengerLocked(passengerView)){
   await nuqatiLog('PASSENGER_OFF_REFUSED scope=${passengerView.scope}');
   await showNotice(icon:Icons.airline_seat_recline_normal,
    title:say('Passenger Mode is ON','وضع الراكب مفعّل','مسافر موڈ آن ہے'),
    message:say('You cannot turn Passenger Mode off until this trip is done. It goes back to OFF by itself for your next trip. If this trip is yours as the driver, ask your manager to change it.',
     'لا يمكنك إيقاف وضع الراكب حتى تنتهي هذه الرحلة. يعود إلى الإيقاف تلقائياً في رحلتك القادمة. إن كنت أنت سائق هذه الرحلة فاطلب من مديرك تغييرها.',
     'جب تک یہ سفر ختم نہ ہو آپ مسافر موڈ بند نہیں کر سکتے۔ اگلے سفر کے لیے یہ خود بخود بند ہو جائے گا۔ اگر اس سفر کے ڈرائیور آپ ہیں تو اپنے مینیجر سے تبدیلی کا کہیں۔'));
   return;
  }
  final wanted=!passengerView.passenger;
  // Turning it on for a trip cannot be taken back, so it is asked once.
  if(wanted&&passengerView.scope!='next'){
   final sure=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
    title:Text(say('Turn on Passenger Mode?','تفعيل وضع الراكب؟','مسافر موڈ آن کریں؟')),
    content:Text(say('This trip will not count for your score. You cannot turn it off until the trip is done.','لن تُحتسب هذه الرحلة في نقاطك. لا يمكنك إيقافه حتى تنتهي الرحلة.','یہ سفر آپ کے اسکور میں شمار نہیں ہوگا۔ سفر ختم ہونے تک آپ اسے بند نہیں کر سکتے۔')),
    actions:[TextButton(key:const Key('passenger-confirm-no'),onPressed:()=>Navigator.pop(ctx,false),child:Text(say('Cancel','إلغاء','منسوخ کریں'))),
     ElevatedButton(key:const Key('passenger-confirm-yes'),onPressed:()=>Navigator.pop(ctx,true),child:Text(say('Turn on','تفعيل','آن کریں')))]));
   if(sure!=true||!mounted)return;
  }
  setState((){passengerBusy=true;});
  try{
   final db=await openTrackingDatabase();
   final remote=await nuqatiPassengerPressed(db,wanted);
   await nuqatiLog('PASSENGER_${wanted?'ON':'OFF'} scope=${passengerView.scope} remote_trip=${remote??'-'}');
   if(remote!=null){
    try{
     final bearer=await nuqatiValidDriverToken(api);
     if(bearer!=null){
      final r=await nuqatiHttpPost(Uri.parse('$api/api/v1/mobile/trips/$remote/passenger'),headers:{'Content-Type':'application/json','Authorization':'Bearer $bearer'},body:jsonEncode({'passenger':wanted}));
      if(r.statusCode==409){
       // A manager has already decided this trip, or it ended too long ago: the phone's choice is not taken.
       await db.insert('trip_passenger',{'local_id':-remote,'passenger':wanted?0:1,'changed_at':DateTime.now().toUtc().toIso8601String()},conflictAlgorithm:ConflictAlgorithm.replace);
       if(mounted)setState((){status=tr('This trip can now only be changed by your manager.','لا يمكن تغيير هذه الرحلة الآن إلا من المدير.');});
      }
     }
    }catch(e){await nuqatiLog('PASSENGER_NOT_SENT remote_trip=$remote',e);}   // it still goes up with the trip's finish
   }
   await refreshPassenger();
  }catch(e){await nuqatiLog('PASSENGER_PRESS_FAILED',e);}
  finally{if(mounted)setState((){passengerBusy=false;});}
 }
 // ---- My documents and vehicle cleaning (December 2026) -----------------------------------------------------------------------
 // Documents: the driver's licence and Iqama, and the inspection, insurance and registration of the vehicle he is linked to: a photo
 // and an expiry day each (the server keeps a vehicle's documents with the vehicle). Cleaning: once a day, 1 to 4 photos taken with
 // the camera at that moment (the gallery is never offered); the server removes the photos after 72 hours.
 List<NuqatiDocItem> docsOwn=const <NuqatiDocItem>[]; List<NuqatiDocItem>? docsVehicle; String docsPlate='';
 bool docsLoading=false; String docsBusy=''; String docsMessage=''; bool docsProblem=false;
 final ValueNotifier<int> docsTick=ValueNotifier<int>(0);
 bool cleaningDone=false; int cleaningPhotos=0; bool cleaningBusy=false; Timer? cleaningTimer;
 // photos saved on the phone and not yet with the server: how many, and whether some are today's (then today is not asked again)
 int cleaningWaiting=0; bool cleaningWaitingToday=false; bool cleaningSending=false;
 void docsChanged(VoidCallback change){if(mounted){setState(change);}else{change();}docsTick.value++;}
 String docsProblemText(Object e){
  if(nuqatiIsNetworkFailure(e)||e is TimeoutException)return say('No internet connection. Try again.','لا يوجد اتصال بالإنترنت. حاول مرة أخرى.','انٹرنیٹ کنکشن نہیں۔ دوبارہ کوشش کریں۔');
  if(e is NuqatiApiException)return e.detail;
  return say('Something went wrong. Try again.','حدث خطأ. حاول مرة أخرى.','کچھ غلط ہو گیا۔ دوبارہ کوشش کریں۔');
 }
 Future<void> refreshDocuments() async {
  if(token.isEmpty)return;
  docsChanged((){docsLoading=true;});
  try{
   final data=await call('/api/v1/mobile/documents');
   final vehicle=data['vehicle'] is Map?Map<String,dynamic>.from(data['vehicle'] as Map):null;
   docsChanged((){docsOwn=NuqatiDocItem.listFromJson(data['driver']);docsVehicle=vehicle==null?null:NuqatiDocItem.listFromJson(vehicle['items']);docsPlate=(vehicle?['plate_number']??'').toString();docsLoading=false;});
  }catch(e){docsChanged((){docsLoading=false;docsMessage=docsProblemText(e);docsProblem=true;});}
 }
 Future<void> openDocuments() async {
  docsMessage='';docsProblem=false;
  unawaited(refreshDocuments());
  await Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>ValueListenableBuilder<int>(valueListenable:docsTick,builder:(_,__,___)=>NuqatiDocumentsPage(
   language:language,own:docsOwn,vehicle:docsVehicle,plate:docsPlate,loading:docsLoading,busyKind:docsBusy,message:docsMessage,messageIsProblem:docsProblem,
   onScan:(item)=>unawaited(docScan(item)),onRefresh:refreshDocuments))));
 }
 // Scan only (the owner, 18 December 2026): the driver never types a day or keeps a photo. The licence, the Iqama and the
 // registration are photographed now or chosen from his photos; on an iPhone the phone reads the text itself (Apple's Vision,
 // Arabic and English) and sends it with the photo, on Android the server reads the photo. The server checks it is his own card
 // (his ID number on the licence and the Iqama, the name is not looked at; his vehicle's plate on the registration), saves the
 // number and the expiry day, and keeps the photo only of a card that shows no day (his manager sets it from the photo). Another
 // person's card or vehicle is refused. Each document is scanned once: again only near its expiry, or when his manager asks.
 Future<void> docScan(NuqatiDocItem item) async {
  if(!item.canScan)return;
  if(item.kind=='mvpi'){await docScanMvpi(item);return;}
  final source=await showModalBottomSheet<ImageSource>(context:context,backgroundColor:blue,builder:(ctx)=>SafeArea(child:Column(mainAxisSize:MainAxisSize.min,children:[
   ListTile(key:const Key('doc-scan-camera'),leading:const Icon(Icons.photo_camera_outlined,color:lime),title:Text(say('Take a photo of the card','التقاط صورة للبطاقة','کارڈ کی تصویر لیں'),style:const TextStyle(color:Colors.white)),onTap:()=>Navigator.pop(ctx,ImageSource.camera)),
   ListTile(key:const Key('doc-scan-gallery'),leading:const Icon(Icons.photo_library_outlined,color:lime),title:Text(say('Choose a photo of the card','اختيار صورة للبطاقة','کارڈ کی تصویر منتخب کریں'),style:const TextStyle(color:Colors.white)),onTap:()=>Navigator.pop(ctx,ImageSource.gallery)),
   Padding(padding:const EdgeInsets.fromLTRB(16,0,16,12),child:Text(say('The photo is only read to fill the expiry date. It is not kept.','تُقرأ الصورة فقط لتعبئة تاريخ الانتهاء ولا تُحفظ.','تصویر صرف میعاد کی تاریخ پڑھنے کے لیے ہے، محفوظ نہیں ہوتی۔'),style:const TextStyle(color:Colors.white60,fontSize:12.5))),
  ])));
  if(source==null)return;
  Uint8List? bytes;
  try{
   final file=await ImagePicker().pickImage(source:source,imageQuality:80,maxWidth:2000,maxHeight:2000);
   if(file==null)return;
   bytes=await file.readAsBytes();
   if(source==ImageSource.camera){try{await File(file.path).delete();}catch(_){ }}
  }catch(e){docsChanged((){docsMessage=say('The camera or the photos could not be opened. Check the permission in the phone settings.','تعذر فتح الكاميرا أو الصور. تحقق من الصلاحية في إعدادات الهاتف.','کیمرہ یا تصاویر نہیں کھل سکیں۔ فون کی سیٹنگز میں اجازت چیک کریں۔');docsProblem=true;});return;}
  if(bytes.length>940000){docsChanged((){docsMessage=say('The photo is too large. Take it again a little farther away.','الصورة كبيرة جداً. التقطها مرة أخرى من مسافة أبعد قليلاً.','تصویر بہت بڑی ہے۔ تھوڑا دور سے دوبارہ لیں۔');docsProblem=true;});return;}
  final png=bytes.length>4&&bytes[0]==0x89&&bytes[1]==0x50;
  final photo=<String,dynamic>{'mime_type':png?'image/png':'image/jpeg','data_base64':base64Encode(bytes)};
  docsChanged((){docsBusy=item.kind;docsMessage=say('Reading the card…','جاري قراءة البطاقة…','کارڈ پڑھا جا رہا ہے…');docsProblem=false;});
  Map<String,dynamic> found=const {};
  try{
   String? onPhone;
   if(Platform.isIOS){try{onPhone=await nuqatiNative.invokeMethod<String>('readText',bytes);}catch(e){await nuqatiLog('DOCUMENT_SCAN_IOS_READ_FAILED',e);}}
   found=await call('/api/v1/mobile/documents/${item.kind}/read',method:'POST',body:<String,dynamic>{...photo,'language':language,if(onPhone!=null&&onPhone.trim().isNotEmpty)'text':onPhone});
  }catch(e){await nuqatiLog('DOCUMENT_SCAN_FAILED',e);docsChanged((){docsBusy='';docsMessage=docsProblemText(e);docsProblem=true;});return;}
  final verdict=(found['verdict']??'unread').toString();
  final told=(language=='ar'?found['message_ar']:found['message'])?.toString()??'';
  if(verdict!='ok'){docsChanged((){docsBusy='';docsMessage=told.isNotEmpty?told:say('The card could not be read. Take the photo again.','تعذرت قراءة البطاقة. التقط الصورة مرة أخرى.','کارڈ پڑھا نہیں جا سکا۔ دوبارہ تصویر لیں۔');docsProblem=true;});return;}
  final day=found['expires_on'] as String?;
  final expired=day!=null&&(DateTime.tryParse(day)?.isBefore(DateTime.now().subtract(const Duration(days:1)))??false);
  docsChanged((){docsBusy='';docsProblem=expired;docsMessage=day==null
   ?say('Checked and saved. This card does not show its expiry date: your manager will set it.','تم التحقق والحفظ. هذه البطاقة لا تُظهر تاريخ الانتهاء: سيحدده مديرك.','جانچ کر محفوظ کر دیا۔ اس کارڈ پر میعاد کی تاریخ نہیں: مینیجر لکھے گا۔')
   :expired?say('Saved, but this card expired on $day. Renew it, then scan the new one.','تم الحفظ، لكن هذه البطاقة انتهت في $day. جدّدها ثم امسح الجديدة.','محفوظ، مگر یہ کارڈ $day کو ختم ہو گیا۔ تجدید کر کے نیا اسکین کریں۔')
   :say('Checked and saved. Valid until $day.','تم التحقق والحفظ. ساري حتى $day.','جانچ کر محفوظ کر دیا۔ $day تک درست۔');});
  await refreshDocuments();
 }
 // MVPI: scan the sticker and go (the owner, 18 December 2026): the day is read from the SASO page and saved at once, with the
 // sticker's serial as the number; nothing to confirm.
 Future<void> docScanMvpi(NuqatiDocItem item) async {
  final found=await Navigator.of(context).push<Map<String,String?>>(MaterialPageRoute(builder:(_)=>NuqatiMvpiScanPage(language:language)));
  if(found==null||found['expires_on']==null)return;
  final expired=found['state']=='expired';
  docsChanged((){docsBusy=item.kind;docsMessage='';docsProblem=false;});
  try{
   await call('/api/v1/mobile/documents/${item.kind}',method:'PUT',body:<String,dynamic>{'expires_on':found['expires_on'],if(found['serial']!=null)'number':found['serial']});
   docsChanged((){docsProblem=expired;docsMessage=expired?say('Saved. The inspection has expired (${found['expires_on']}).','تم الحفظ. الفحص منتهٍ (${found['expires_on']}).','محفوظ۔ معائنہ ختم ہو چکا ہے (${found['expires_on']})۔')
    :say('Saved. The inspection is valid until ${found['expires_on']}.','تم الحفظ. الفحص ساري حتى ${found['expires_on']}.','محفوظ۔ معائنہ ${found['expires_on']} تک درست ہے۔');});
   await refreshDocuments();
  }catch(e){docsChanged((){docsMessage=docsProblemText(e);docsProblem=true;});}
  finally{docsChanged((){docsBusy='';});}
 }
 Future<void> refreshCleaning() async {
  if(token.isEmpty||isPassenger)return;
  await sendWaitingCleaningPhotos();
  try{
   final data=await call('/api/v1/mobile/cleaning/today');
   if(mounted)setState((){cleaningDone=data['done']==true;cleaningPhotos=(data['photos'] as num?)?.toInt()??0;});
  }catch(_){ /* the button stays as it was; a press says what is wrong */ }
 }
 // 1 to 4 photos, each taken now with the camera (ImageSource.camera only: the gallery is never offered), then sent together.
 Future<void> startCleaning() async {
  if(cleaningBusy||cleaningDone)return;
  if(cleaningWaitingToday){
   // today's photos are saved on the phone: try to send them now, and say where they are
   setState(()=>cleaningBusy=true);
   final problem=await sendWaitingCleaningPhotos();
   if(!mounted)return;
   setState(()=>cleaningBusy=false);
   ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(cleaningResultText(problem))));
   return;
  }
  final taken=<Uint8List>[];
  final takenAt=<DateTime>[];
  String note='';
  final send=await showDialog<bool>(context:context,barrierDismissible:false,builder:(ctx)=>StatefulBuilder(builder:(ctx,refresh)=>Dialog(
   backgroundColor:navy,insetPadding:const EdgeInsets.symmetric(horizontal:18,vertical:24),
   shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(24),side:BorderSide(color:NuqatiCleaningButton.blue.withOpacity(.5))),
   child:ConstrainedBox(constraints:const BoxConstraints(maxWidth:460),child:SingleChildScrollView(padding:const EdgeInsets.fromLTRB(18,18,18,16),child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.stretch,children:[
    Row(children:[
     Container(width:44,height:44,decoration:BoxDecoration(color:NuqatiCleaningButton.blue.withOpacity(.18),shape:BoxShape.circle,border:Border.all(color:NuqatiCleaningButton.blue)),child:const Icon(Icons.cleaning_services_outlined,color:NuqatiCleaningButton.blue,size:24)),
     const SizedBox(width:12),
     Expanded(child:Text(say('Vehicle cleaning','تنظيف المركبة','گاڑی کی صفائی'),style:const TextStyle(color:Colors.white,fontSize:19,fontWeight:FontWeight.w800))),
     IconButton(key:const Key('cleaning-close'),onPressed:()=>Navigator.pop(ctx,false),icon:const Icon(Icons.close,color:Colors.white70)),
    ]),
    const SizedBox(height:10),
    Text(say('Take 1 to 4 photos of the clean vehicle now. Once a day.','التقط من 1 إلى 4 صور للمركبة النظيفة الآن. مرة واحدة يومياً.','صاف گاڑی کی ابھی 1 سے 4 تصاویر لیں۔ دن میں ایک بار۔'),style:const TextStyle(color:Colors.white70,fontSize:13)),
    const SizedBox(height:12),
    if(taken.isNotEmpty)GridView.count(shrinkWrap:true,physics:const NeverScrollableScrollPhysics(),crossAxisCount:2,mainAxisSpacing:8,crossAxisSpacing:8,childAspectRatio:4/3,children:[
     for(var i=0;i<taken.length;i++)Stack(fit:StackFit.expand,children:[
      ClipRRect(borderRadius:BorderRadius.circular(12),child:Image.memory(taken[i],fit:BoxFit.cover)),
      Positioned(top:4,right:4,child:Material(color:Colors.black54,shape:const CircleBorder(),child:InkWell(customBorder:const CircleBorder(),onTap:()=>refresh((){taken.removeAt(i);takenAt.removeAt(i);}),child:const Padding(padding:EdgeInsets.all(5),child:Icon(Icons.close,color:Colors.white,size:18))))),
     ]),
    ]),
    if(note.isNotEmpty)Padding(padding:const EdgeInsets.only(top:8),child:Text(note,style:const TextStyle(color:Color(0xffffb4ab),fontSize:13))),
    const SizedBox(height:12),
    if(taken.length<4)ConstrainedBox(constraints:const BoxConstraints(minHeight:48),child:OutlinedButton.icon(key:const Key('cleaning-take'),
     onPressed:() async {
      try{
       final file=await ImagePicker().pickImage(source:ImageSource.camera,imageQuality:45,maxWidth:1280,maxHeight:1280);
       if(file==null)return;
       final bytes=await file.readAsBytes();
       try{await File(file.path).delete();}catch(_){ }
       if(bytes.length>940000){refresh(()=>note=say('That photo is too large. Take it again.','تلك الصورة كبيرة جداً. التقطها مرة أخرى.','وہ تصویر بہت بڑی ہے۔ دوبارہ لیں۔'));return;}
       refresh((){taken.add(bytes);takenAt.add(DateTime.now());note='';});
      }catch(e){refresh(()=>note=say('The camera could not be opened. Allow the camera for Nuqati in the phone settings.','تعذر فتح الكاميرا. اسمح بالكاميرا لنقاطي من إعدادات الهاتف.','کیمرہ نہیں کھل سکا۔ فون کی سیٹنگز میں نقاطی کے لیے کیمرے کی اجازت دیں۔'));}
     },
     icon:const Icon(Icons.photo_camera_outlined,size:20),
     label:Text(taken.isEmpty?say('Take a photo','التقاط صورة','تصویر لیں'):say('Take another photo','التقاط صورة أخرى','ایک اور تصویر لیں')),
     style:OutlinedButton.styleFrom(foregroundColor:Colors.white,side:const BorderSide(color:Colors.white30),shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(14))))),
    const SizedBox(height:8),
    ConstrainedBox(constraints:const BoxConstraints(minHeight:50),child:ElevatedButton.icon(key:const Key('cleaning-send'),
     onPressed:taken.isEmpty?null:()=>Navigator.pop(ctx,true),
     icon:const Icon(Icons.send_rounded,size:20),
     label:Text(say('Send ${taken.length} photos','إرسال ${taken.length} صور','${taken.length} تصاویر بھیجیں'),style:const TextStyle(fontWeight:FontWeight.w800,fontSize:15)),
     style:ElevatedButton.styleFrom(backgroundColor:NuqatiCleaningButton.blue,foregroundColor:Colors.white,disabledBackgroundColor:NuqatiCleaningButton.blue.withOpacity(.35),shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(14))))),
   ]))))));
  if(send!=true||taken.isEmpty||!mounted)return;
  setState(()=>cleaningBusy=true);
  // Saved on the phone first, then sent: with no internet they stay saved and go by themselves when it is back.
  String problem='';
  try{
   final owner=int.tryParse(await _secureStore.read(key:'nuqati_driver_id')??'');
   if(owner==null)throw StateError('no driver');
   final db=await openTrackingDatabase();
   for(var i=0;i<taken.length;i++){await nuqatiSaveCleaningPhoto(db,owner,taken[i],takenAt[i]);}
   problem=await sendWaitingCleaningPhotos();
  }catch(e){await nuqatiLog('CLEANING_PHOTOS_SAVE_FAILED',e);problem=docsProblemText(e);}
  await nuqatiLog('CLEANING_PHOTOS taken=${taken.length} waiting=$cleaningWaiting');
  if(!mounted)return;
  setState(()=>cleaningBusy=false);
  ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(cleaningResultText(problem))));
 }
 String cleaningResultText(String problem){
  if(problem.isNotEmpty)return problem;
  if(cleaningWaiting>0)return say('Saved on your phone. The photos will be sent when the internet is back.','حُفظت على هاتفك. ستُرسل الصور عند عودة الإنترنت.','آپ کے فون میں محفوظ ہو گئیں۔ انٹرنیٹ واپس آنے پر تصاویر بھیج دی جائیں گی۔');
  return say('Cleaning photos sent. Thank you.','تم إرسال صور التنظيف. شكراً لك.','صفائی کی تصاویر بھیج دی گئیں۔ شکریہ۔');
 }
 // Sends the photos that wait on the phone, oldest first. Called after photos are taken, when the app opens or comes back, when the
 // connection returns, and every ten minutes. A photo leaves the phone only when the server has it or refuses it for good; with no
 // internet (or a busy server) everything stays for the next try. Returns what the server refused, or '' .
 Future<String> sendWaitingCleaningPhotos() async {
  if(token.isEmpty||isPassenger||cleaningSending)return '';
  cleaningSending=true;
  String problem='';
  try{
   final owner=int.tryParse(await _secureStore.read(key:'nuqati_driver_id')??'');
   if(owner==null)return '';
   final db=await openTrackingDatabase();
   final waiting=await nuqatiWaitingCleaningPhotos(db,owner,DateTime.now());
   for(final row in waiting){
    final id=row['photo_id'] as String;
    final data=await db.query('cleaning_photo_outbox',columns:['data'],where:'photo_id = ?',whereArgs:[id],limit:1);
    if(data.isEmpty)continue;
    try{
     final reply=await call('/api/v1/mobile/cleaning/photo',method:'POST',body:<String,dynamic>{'mime_type':'image/jpeg','data_base64':base64Encode(data.first['data'] as Uint8List),'taken_at':row['taken_at']});
     await db.delete('cleaning_photo_outbox',where:'photo_id = ?',whereArgs:[id]);
     if(nuqatiCleaningIsToday(DateTime.parse(row['taken_at'] as String),DateTime.now())&&mounted)setState((){cleaningDone=reply['done']==true;cleaningPhotos=(reply['photos'] as num?)?.toInt()??cleaningPhotos;});
    }catch(e){
     final keep=nuqatiCleaningKeepAfterFailure(network:nuqatiIsNetworkFailure(e)||e is TimeoutException,status:e is NuqatiApiException?e.statusCode:null);
     if(keep)break;   // no internet or a busy server: this one and the rest wait
     await db.delete('cleaning_photo_outbox',where:'photo_id = ?',whereArgs:[id]);
     await nuqatiLog('CLEANING_PHOTO_REFUSED',e);
     problem=docsProblemText(e);
    }
   }
   final left=await nuqatiWaitingCleaningPhotos(db,owner,DateTime.now());
   final today=left.any((row)=>nuqatiCleaningIsToday(DateTime.parse(row['taken_at'] as String),DateTime.now()));
   if(mounted){setState((){cleaningWaiting=left.length;cleaningWaitingToday=today;});}else{cleaningWaiting=left.length;cleaningWaitingToday=today;}
  }catch(e){await nuqatiLog('CLEANING_OUTBOX_FAILED',e);}
  finally{cleaningSending=false;}
  return problem;
 }
 // ---- Passenger accounts (December 2026) ------------------------------------------------------------------------------------
 // The server says what the account is (`kind` in /mobile/me, kept in secure storage with the identity). A passenger rides the
 // company's buses: he sees the passenger home below and none of a driver's pages, and this phone starts no tracking for him. His
 // place is read once for a check-in, a check-out and an SOS, and at no other time.
 String accountKind='driver';
 bool get isPassenger=>accountKind=='passenger';
 NuqatiRiderHome riderHome=const NuqatiRiderHome();
 bool riderBusy=false; String riderMessage=''; bool riderMessageBad=false; NuqatiSosState sosState=NuqatiSosState.idle;
 List<NuqatiRiderLine> riderLines=const <NuqatiRiderLine>[]; int riderDays=0; bool riderLinesLoading=false; String riderLinesProblem='';
 Timer? riderTimer; Timer? kindTimer;
 // Android: the same card in Google Wallet. The server makes a signed link (/mobile/wallet/google-card) and the phone opens it:
 // Google Wallet shows the card and its own Save button. Shown only when the server says it can (/mobile/me 'google_wallet_card').
 // Pressing it again later sends fresh numbers to the card already saved.
 bool googleWalletAvailable=false; bool googleWalletBusy=false;
 void applyGoogleWalletCard(dynamic me){
  // Google Wallet is on Android only; decided here, so the Settings page itself stays the same on both phones
  final next=Platform.isAndroid&&me is Map&&me['google_wallet_card']==true;
  if(next==googleWalletAvailable)return;
  if(mounted){setState(()=>googleWalletAvailable=next);}else{googleWalletAvailable=next;}
 }
 Future<void> addGoogleWalletCard() async {
  if(googleWalletBusy||!Platform.isAndroid)return;
  setState(()=>googleWalletBusy=true);
  String note='';
  try{
   final bearer=await nuqatiValidDriverToken(api);
   final r=await nuqatiHttpGet(Uri.parse('$api/api/v1/mobile/wallet/google-card?language=${language=='ar'?'ar':'en'}'),headers:{'Authorization':'Bearer ${bearer??token}'});
   if(r.statusCode!=200){
    await nuqatiLog('GOOGLE_WALLET_HTTP_${r.statusCode}');
    note=say('The card is not available right now. Try again later.','البطاقة غير متاحة الآن. حاول لاحقاً.','کارڈ ابھی دستیاب نہیں۔ بعد میں کوشش کریں۔');
   }else{
    final body=jsonDecode(utf8.decode(r.bodyBytes));
    final link=Uri.tryParse(body is Map?(body['save_url']??'').toString():'');
    // only Google's own save page is ever opened
    if(link==null||link.scheme!='https'||link.host!='pay.google.com'||!await launchUrl(link,mode:LaunchMode.externalApplication)){
     await nuqatiLog('GOOGLE_WALLET_NOT_OPENED');
     note=say('This phone could not open Google Wallet.','تعذّر فتح محفظة Google على هذا الهاتف.','یہ فون گوگل والیٹ نہیں کھول سکا۔');
    }
   }
  }catch(e){await nuqatiLog('GOOGLE_WALLET_FAILED',e);note=docsProblemText(e);}
  if(!mounted)return;
  setState(()=>googleWalletBusy=false);
  if(note.isNotEmpty)ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(note)));
 }
 // iPhone: the driver's card in Apple Wallet (name, vehicle, score for 7 days, service reminders, awards; near a workshop it comes
 // to the lock screen). The server makes and signs the card; the button is shown only when the server says it can
 // (/mobile/me 'wallet_card'). Pressing it again later replaces the card with fresh numbers.
 bool walletCardAvailable=false; bool walletBusy=false;
 void applyWalletCard(dynamic me){
  // Apple Wallet is on iPhone only; decided here, so the Settings page itself stays the same on both phones
  final next=Platform.isIOS&&me is Map&&me['wallet_card']==true;
  if(next==walletCardAvailable)return;
  if(mounted){setState(()=>walletCardAvailable=next);}else{walletCardAvailable=next;}
 }
 Future<void> addWalletCard() async {
  if(walletBusy||!Platform.isIOS)return;
  setState(()=>walletBusy=true);
  String note='';
  try{
   final bearer=await nuqatiValidDriverToken(api);
   final r=await nuqatiHttpGet(Uri.parse('$api/api/v1/mobile/wallet/card?language=${language=='ar'?'ar':'en'}'),headers:{'Authorization':'Bearer ${bearer??token}'});
   if(r.statusCode!=200){
    await nuqatiLog('WALLET_CARD_HTTP_${r.statusCode}');
    note=say('The card is not available right now. Try again later.','البطاقة غير متاحة الآن. حاول لاحقاً.','کارڈ ابھی دستیاب نہیں۔ بعد میں کوشش کریں۔');
   }else{
    final result=await nuqatiNative.invokeMethod<String>('addWalletCard',<String,dynamic>{'data':r.bodyBytes});
    if(result!='shown'){
     await nuqatiLog('WALLET_CARD_$result');
     note=say('This iPhone could not open the card.','تعذّر فتح البطاقة على هذا الآيفون.','یہ آئی فون کارڈ نہیں کھول سکا۔');
    }
   }
  }catch(e){await nuqatiLog('WALLET_CARD_FAILED',e);note=docsProblemText(e);}
  if(!mounted)return;
  setState(()=>walletBusy=false);
  if(note.isNotEmpty)ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(note)));
 }
 // The score on the phone's home screen: the iPhone widgets (driver_app/ios_score_widget, also the Lock Screen) and the Android
 // widget (driver_app/android_score_widget). The app asks the server for the
 // driver's own score for the last 7 days and hands it to the widget; the widget itself has no network. Called when the app opens or comes
 // back, every ten minutes while it is open (so a finished trip shows soon after), and when the language changes.
 // The driver's region for offline road speed, on Wi-Fi only, when due (new road data or a week since): nuqati_road_store.dart.
 Future<void> syncRoadRegion() async {
  if(roadSyncing||token.isEmpty||isPassenger||privacyMode)return;
  roadSyncing=true;
  try{final n=await roadStore.syncRegion(call);if(n>0)await nuqatiLog('ROAD_REGION_SYNCED cells=$n');}
  catch(e){await nuqatiLog('ROAD_REGION_SYNC_FAILED',e);}
  finally{roadSyncing=false;}
 }
 Future<void> refreshScoreWidget() async {
  if(!(Platform.isIOS||Platform.isAndroid)||token.isEmpty||isPassenger)return;
  try{
   final summary=await call('/api/v1/mobile/score-summary');
   // the widgets' own pass, so they read yesterday's score by themselves at 5 AM; a server without it: the app keeps them current
   String? pass;
   try{final p=await call('/api/v1/mobile/score-widget-pass');if(p is Map&&p['pass'] is String)pass=p['pass'] as String;}catch(_){}
   await nuqatiNative.invokeMethod('updateScoreWidget',<String,dynamic>{'json':jsonEncode(nuqatiScoreWidgetData(summary,language,DateTime.now(),pass:pass,api:api))});
  }catch(e){
   // no internet, or a server not yet updated: the widget keeps the last score it was given
   if(!nuqatiIsNetworkFailure(e))await nuqatiLog('SCORE_WIDGET_REFRESH_FAILED',e);
  }
 }
 Future<void> clearScoreWidget() async {
  if(!(Platform.isIOS||Platform.isAndroid))return;
  try{await nuqatiNative.invokeMethod('updateScoreWidget',<String,dynamic>{});}catch(_){}
 }
 // Which parts of the app this driver's company uses: the Super Admin's switches on the dashboard, sent in /mobile/me as 'features'
 // (the owner, 2026-12-09). Everything is on until the server says otherwise, and the last answer is kept for a start with no internet.
 Map<String,bool> appFeatures=nuqatiAppFeatures(null);
 bool featureOn(String key)=>appFeatures[key]!=false;
 Future<void> applyAppFeatures(dynamic value,{bool store=true}) async {
  if(value is! Map)return;   // a server not yet updated says nothing: keep what is shown
  final next=nuqatiAppFeatures(value);
  if(store){try{await _secureStore.write(key:'nuqati_app_features',value:jsonEncode(next));}catch(_){}}
  if(nuqatiSameFeatures(next,appFeatures))return;
  await nuqatiLog('APP_FEATURES off=${nuqatiFeaturesOff(next).join(",")}');
  if(mounted){setState(()=>appFeatures=next);}else{appFeatures=next;}
 }
 // Emergency numbers (the owner, 21 December 2026): a red button in the title bar opens the numbers of the company's country
 // (nuqati_driver_help.dart: nuqatiEmergencyNumbers; the sheet is NuqatiEmergencySheet in nuqati_adaptive.dart). The company can turn
 // it off ('emergency_numbers'). A press opens the phone's dialer with the number filled in; phone use is then not judged for ten minutes.
 String companyCountry='SA';
 DateTime? emergencyDialAt;
 Future<void> applyCompanyCountry(dynamic value,{bool store=true}) async {
  if(value is! String||value.trim().length!=2)return;   // a server not yet updated says nothing: Saudi Arabia, as the server assumes
  final next=value.trim().toUpperCase();
  if(store){try{await _secureStore.write(key:'nuqati_company_country',value:next);}catch(_){}}
  if(next==companyCountry)return;
  if(mounted){setState(()=>companyCountry=next);}else{companyCountry=next;}
 }
 bool get emergencyShown=>token.isNotEmpty&&featureOn('emergency_numbers')&&nuqatiEmergencyNumbers(companyCountry).isNotEmpty;
 // The office first when the app knows its number: the passenger's transport office, or for a driver the workshop manager's contact
 // (only while the company uses "Request workshop help", which is what shows the workshop's numbers).
 List<NuqatiEmergencyLine> emergencyLines(){
  final office=nuqatiDialDigits(isPassenger?riderHome.officePhone:(featureOn('workshop_help')?assistContacts['manager']:''));
  return [
   if(office.isNotEmpty)NuqatiEmergencyLine(kind:'office',name:say('Office','المكتب','دفتر'),number:office),
   for(final n in nuqatiEmergencyNumbers(companyCountry))NuqatiEmergencyLine(kind:n.key,name:n.name(language),number:n.number,note:n.note(language)),
  ];
 }
 Future<void> showEmergencyNumbers() async {
  final picked=await showModalBottomSheet<NuqatiEmergencyLine>(context:context,backgroundColor:blue,isScrollControlled:true,
   shape:const RoundedRectangleBorder(borderRadius:BorderRadius.vertical(top:Radius.circular(24))),
   builder:(ctx)=>Directionality(textDirection:language=='en'?TextDirection.ltr:TextDirection.rtl,child:NuqatiEmergencySheet(language:language,lines:emergencyLines(),onCall:(line)=>Navigator.pop(ctx,line))));
  if(picked!=null)await dialEmergency(picked);
 }
 Future<void> dialEmergency(NuqatiEmergencyLine line) async {
  final digits=nuqatiDialDigits(line.number);
  if(digits.isEmpty)return;
  if(line.kind!='office')emergencyDialAt=DateTime.now();
  unawaited(nuqatiLog('EMERGENCY_DIAL ${line.kind}'));
  var opened=false;
  try{opened=await launchUrl(Uri(scheme:'tel',path:digits),mode:LaunchMode.externalApplication);}catch(_){}
  if(!opened&&mounted){ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(say('Cannot open the dialer. Call $digits from your phone.','تعذّر فتح لوحة الاتصال. اتصل بالرقم $digits من جوالك.','ڈائلر نہیں کھل سکا۔ اپنے فون سے $digits پر کال کریں۔'))));}
 }
 Future<void> loadAccountKind() async {
  try{final kept=await _secureStore.read(key:'nuqati_app_features');if(kept!=null)await applyAppFeatures(jsonDecode(kept),store:false);}catch(_){}
  try{final kept=await _secureStore.read(key:'nuqati_company_country');if(kept!=null)await applyCompanyCountry(kept,store:false);}catch(_){}
  final stored=await _secureStore.read(key:'nuqati_account_kind');
  final next=stored=='passenger'?'passenger':'driver';
  if(mounted){setState(()=>accountKind=next);}else{accountKind=next;}
  // the administrator can change the account while it is signed in: ask every two minutes, never during a trip
  kindTimer??=Timer.periodic(const Duration(minutes:2),(_){unawaited(refreshAccountKindFromServer());});
  riderTimer?.cancel();riderTimer=null;
  cleaningTimer?.cancel();cleaningTimer=null;
  if(next=='driver'){cleaningTimer=Timer.periodic(const Duration(minutes:10),(t){unawaited(refreshCleaning());unawaited(refreshScoreWidget());unawaited(syncRoadRegion());if(t.tick%6==0)unawaited(refreshDocuments());});unawaited(refreshScoreWidget());unawaited(syncRoadRegion());unawaited(refreshCleaning());unawaited(refreshDocuments());}
  if(next=='passenger'){
   riderTimer=Timer.periodic(const Duration(seconds:30),(_){unawaited(refreshRiderHome());});
   unawaited(refreshRiderHome());unawaited(refreshRiderAttendance());
  }
 }
 void stopDriverDuties(){
  policyTimer?.cancel();policyTimer=null;livePositionRequestTimer?.cancel();livePositionRequestTimer=null;gpsWatchdog?.cancel();gpsWatchdog=null;
  if(mounted)setState((){plate='Not assigned';vehicleModel='';vehicleDoor='';vehicleYear='';tab=0;shortcutsOpen=false;});
 }
 Future<void> startDriverDuties() async {
  if(mounted)setState(()=>tab=0);
  unawaited(syncDrivingPolicy());policyTimer?.cancel();policyTimer=Timer.periodic(const Duration(seconds:60),(_){syncDrivingPolicy();});
  startLivePositionRequestPolling();
  if(!privacyMode){await restoreActiveTrip();await ensureAutomaticMonitoring();}
  await requestTrackingConsentIfNeeded();
  if(mounted)unawaited(refreshVehicleCare());
 }
 Future<void> refreshAccountKindFromServer() async {
  if(token.isEmpty||tripId!=null||!online)return;
  try{
   final me=await call('/api/v1/mobile/me');
   await applyAppFeatures(me['features']);   // the company's switches follow within two minutes, like the account type
   await applyCompanyCountry(me['country']);
   applyWalletCard(me);
   applyGoogleWalletCard(me);
   final next=(me['kind']??'driver').toString()=='passenger'?'passenger':'driver';
   if(next==accountKind)return;
   await nuqatiLog('ACCOUNT_KIND_CHANGED to=$next');
   await persistRecordingOwner(me);
   await loadAccountKind();
   if(next=='passenger'){stopDriverDuties();}
   else{
    if(mounted)setState((){plate=(me['vehicle']?['plate_number']??'Not assigned').toString();vehicleModel=(me['vehicle']?['make_model']??'').toString();vehicleDoor=(me['vehicle']?['door_number']??'').toString();vehicleYear=(me['vehicle']?['year']??'').toString();});
    await startDriverDuties();
   }
   await saveOfflineProfile();
  }catch(e){await nuqatiLog('ACCOUNT_KIND_CHECK_UNAVAILABLE',e);}
 }
 String riderProblem(Object e){
  if(nuqatiIsNetworkFailure(e)||e is TimeoutException)return say('No internet connection. Try again.','لا يوجد اتصال بالإنترنت. حاول مرة أخرى.','انٹرنیٹ کنکشن نہیں۔ دوبارہ کوشش کریں۔');
  if(e is NuqatiApiException&&e.statusCode==404)return say('No bus of your company has this code.','لا توجد حافلة في شركتك بهذا الرمز.','آپ کی کمپنی کی کسی بس کا یہ کوڈ نہیں۔');
  if(e is NuqatiApiException&&e.statusCode==422)return say('This is not a bus code.','هذا ليس رمز حافلة.','یہ بس کا کوڈ نہیں ہے۔');
  if(e is NuqatiApiException)return e.detail;
  return say('Something went wrong. Try again.','حدث خطأ. حاول مرة أخرى.','کچھ غلط ہو گیا۔ دوبارہ کوشش کریں۔');
 }
 Future<void> refreshRiderHome() async {
  if(token.isEmpty||!isPassenger)return;
  try{final data=await call('/api/v1/mobile/passenger/home');if(mounted)setState(()=>riderHome=NuqatiRiderHome.fromJson(data));}
  catch(e){
   // 403: the administrator made this account a driver; find out now instead of in two minutes
   if(e is NuqatiApiException&&e.statusCode==403)unawaited(refreshAccountKindFromServer());
  }
 }
 Future<void> refreshRiderAttendance() async {
  if(token.isEmpty||!isPassenger)return;
  final now=DateTime.now();final month='${now.year}-${now.month.toString().padLeft(2,'0')}';
  if(mounted)setState((){riderLinesLoading=true;riderLinesProblem='';});
  try{
   final data=await call('/api/v1/mobile/passenger/attendance?month=$month');
   if(mounted)setState((){riderLines=NuqatiRiderLine.listFromJson(data['lines']);riderDays=(data['days'] as num?)?.toInt()??0;riderLinesLoading=false;});
  }catch(e){if(mounted)setState((){riderLinesLoading=false;riderLinesProblem=riderLines.isEmpty?riderProblem(e):'';});}
 }
 // One reading, for this action only. Without permission or without a fix the action still goes through, without a place.
 Future<Map<String,dynamic>> riderPlace({Duration wait=const Duration(seconds:5)}) async {
  try{
   var permission=await Geolocator.checkPermission();
   if(permission==LocationPermission.denied)permission=await Geolocator.requestPermission();
   if(permission==LocationPermission.denied||permission==LocationPermission.deniedForever)return <String,dynamic>{};
   final p=await Geolocator.getCurrentPosition(desiredAccuracy:LocationAccuracy.high).timeout(wait);
   return <String,dynamic>{'latitude':p.latitude,'longitude':p.longitude,'accuracy_m':p.accuracy};
  }catch(_){return riderLastPlace(const Duration(minutes:5));}
 }
 Future<Map<String,dynamic>> riderLastPlace(Duration newerThan) async {
  try{
   final p=await Geolocator.getLastKnownPosition();
   if(p!=null&&DateTime.now().difference(p.timestamp).abs()<=newerThan)return <String,dynamic>{'latitude':p.latitude,'longitude':p.longitude,'accuracy_m':p.accuracy};
  }catch(_){ }
  return <String,dynamic>{};
 }
 Future<void> riderCheckIn(String scanned) async {
  final code=nuqatiBusCodeFrom(scanned);
  if(code.isEmpty){setState((){riderMessage=say('This is not a bus code.','هذا ليس رمز حافلة.','یہ بس کا کوڈ نہیں ہے۔');riderMessageBad=true;});return;}
  if(riderBusy)return;
  setState((){riderBusy=true;riderMessage='';riderMessageBad=false;});
  try{
   final place=await riderPlace();
   final data=await call('/api/v1/mobile/passenger/check-in',method:'POST',body:<String,dynamic>{'code':code,...place});
   if(mounted)setState((){riderHome=NuqatiRiderHome.fromJson(data);riderMessage=say('Checked in.','تم تسجيل الصعود.','چیک اِن ہو گیا۔');});
   unawaited(refreshRiderAttendance());
  }catch(e){if(mounted)setState((){riderMessage=riderProblem(e);riderMessageBad=true;});}
  finally{if(mounted)setState(()=>riderBusy=false);}
 }
 Future<void> riderCheckOut() async {
  if(riderBusy)return;
  setState((){riderBusy=true;riderMessage='';riderMessageBad=false;});
  try{
   final place=await riderPlace();
   final data=await call('/api/v1/mobile/passenger/check-out',method:'POST',body:place);
   if(mounted)setState((){riderHome=NuqatiRiderHome.fromJson(data);riderMessage=say('Checked out.','تم تسجيل النزول.','چیک آؤٹ ہو گیا۔');});
   unawaited(refreshRiderAttendance());
  }catch(e){if(mounted)setState((){riderMessage=riderProblem(e);riderMessageBad=true;});unawaited(refreshRiderHome());}
  finally{if(mounted)setState(()=>riderBusy=false);}
 }
 Future<void> riderArrived() async {
  if(riderBusy)return;
  setState((){riderBusy=true;riderMessage='';riderMessageBad=false;});
  try{
   final data=await call('/api/v1/mobile/passenger/arrived',method:'POST');
   if(mounted)setState(()=>riderHome=NuqatiRiderHome.fromJson(data));
  }catch(e){if(mounted)setState((){riderMessage=riderProblem(e);riderMessageBad=true;});}
  finally{if(mounted)setState(()=>riderBusy=false);}
 }
 // The SOS goes out at once with the place the phone already knows (if it is under two minutes old); a better place, when the phone
 // finds one, is sent to the same alert (the server joins a second send within a minute to the first).
 // Crash detection (December 2026). The recorder (NuqatiCrashJudge in the native code) keeps what it found in "crash_candidate"; the
 // status poll brings it here. On trial (the company's default) it is reported without a word to the driver. With the company's
 // setting "on" the driver is asked "Are you OK?" with a 30-second countdown from the moment of the jolt: "I'm OK" is reported and
 // nothing else happens; "Call for help", or no answer, raises an alert for the company's managers (backend/app/features/crash_checks.py).
 // A report that cannot be sent is kept and sent again on the next poll; only then is the finding cleared on the phone.
 int crashHandledId=0; bool crashAsking=false; Map<String,dynamic>? crashPending;
 Future<void> handleCrashCandidate(dynamic raw) async {
  if(crashAsking)return;
  if(crashPending!=null){await flushCrashCheck();return;}
  if(raw is! String||raw.isEmpty)return;
  Map<String,dynamic> found;
  try{found=Map<String,dynamic>.from(jsonDecode(raw) as Map);}catch(_){try{await nuqatiNative.invokeMethod('crashSeen');}catch(_){ }return;}
  final id=(found['id'] as num?)?.toInt()??0;
  if(id==0||id==crashHandledId)return;
  crashHandledId=id; crashAsking=true;
  try{
   final atMs=(found['at_ms'] as num?)?.toInt()??DateTime.now().millisecondsSinceEpoch;
   final age=DateTime.now().millisecondsSinceEpoch-atMs;
   String outcome='trial';
   if(found['mode']=='on'){
    await nuqatiLog('CRASH_CHECK_ASKING age_ms=$age');
    // the app was closed for longer than the countdown: the driver did not answer
    outcome=age>=30000?'no_answer':await askAreYouOk(30-(age~/1000));
   }
   crashPending={'candidate_id':id,'detected_at_ms':atMs,'peak_g':(found['peak_g'] as num?)?.toDouble()??0.0,
    'speed_before_kmh':(found['speed_before_kmh'] as num?)?.toDouble()??0.0,'outcome':outcome,
    if(found['latitude'] is num&&found['longitude'] is num&&(found['latitude'] as num)!=0)...{'latitude':found['latitude'],'longitude':found['longitude']}};
   await flushCrashCheck();
  }finally{crashAsking=false;}
 }
 Future<void> flushCrashCheck() async {
  final body=crashPending;
  if(body==null)return;
  try{
   await call('/api/v1/mobile/crash-checks',method:'POST',body:body);
   crashPending=null;
   try{await nuqatiNative.invokeMethod('crashSeen');}catch(_){ }
   await nuqatiLog('CRASH_CHECK_SENT outcome=${body['outcome']}');
   if(mounted&&(body['outcome']=='help'||body['outcome']=='no_answer')){
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content:Text(tr('Your company has been told where you are.','تم إبلاغ شركتك بموقعك.'))));
   }
  }catch(e){await nuqatiLog('CRASH_CHECK_NOT_SENT',e);}
 }
 Future<String> askAreYouOk(int seconds) async {
  if(!mounted)return 'no_answer';
  unawaited(HapticFeedback.heavyImpact());
  final answer=await showDialog<String>(context:context,barrierDismissible:false,useRootNavigator:true,
   builder:(_)=>NuqatiAreYouOk(seconds:seconds.clamp(5,30),language:language));
  return answer??'no_answer';
 }
 Future<void> raiseSos() async {
  if(sosState==NuqatiSosState.sending)return;
  setState((){sosState=NuqatiSosState.sending;riderMessage='';riderMessageBad=false;});
  unawaited(HapticFeedback.heavyImpact());
  try{
   await call('/api/v1/mobile/sos',method:'POST',body:await riderLastPlace(const Duration(minutes:2)));
   if(mounted)setState((){sosState=NuqatiSosState.sent;riderMessage=say('SOS sent. Your company has been alerted.','تم إرسال نداء الاستغاثة. تم تنبيه شركتك.','ایس او ایس بھیج دیا گیا۔ آپ کی کمپنی کو اطلاع دے دی گئی ہے۔');});
   final place=await riderPlace(wait:const Duration(seconds:10));
   if(place.isNotEmpty){try{await call('/api/v1/mobile/sos',method:'POST',body:place);}catch(_){ }}
  }catch(e){
   await nuqatiLog('SOS_NOT_SENT',e);
   if(mounted)setState((){sosState=NuqatiSosState.failed;riderMessageBad=true;riderMessage=say('SOS was NOT sent. Check your connection and hold the circle again, or call the office now.','لم يُرسل نداء الاستغاثة. تحقق من الاتصال واضغط مطولاً على الدائرة مجدداً، أو اتصل بالمكتب الآن.','ایس او ایس نہیں بھیجا گیا۔ کنکشن چیک کریں اور دائرے کو دوبارہ دبائے رکھیں، یا ابھی دفتر کو کال کریں۔');});
  }
 }
 Future<void> riderCall(String number) async {
  final digits=number.replaceAll(RegExp(r'[^0-9+]'),'');
  if(digits.isEmpty)return;
  if(!await launchUrl(Uri(scheme:'tel',path:digits),mode:LaunchMode.externalApplication) && mounted){ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Cannot open dialer')));}
 }
 Future<void> riderOpenMap() async {
  final lat=riderHome.busLatitude,lng=riderHome.busLongitude;
  if(lat==null||lng==null)return;
  await launchUrl(Uri.parse('https://www.google.com/maps/search/?api=1&query=$lat,$lng'),mode:LaunchMode.externalApplication);
 }
 Future<void> riderScan() async {
  final scanned=await Navigator.of(context).push<String>(MaterialPageRoute<String>(builder:(_)=>NuqatiBusScanPage(language:language)));
  if(scanned!=null&&scanned.isNotEmpty&&mounted)await riderCheckIn(scanned);
 }
 Future<void> riderTypeCode() async {
  final box=TextEditingController();
  final typed=await showDialog<String>(context:context,builder:(ctx)=>AlertDialog(
   backgroundColor:blue,
   title:Text(say('Bus code','رمز الحافلة','بس کا کوڈ'),style:const TextStyle(color:Colors.white)),
   content:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.start,children:[
    Text(say('The six letters and numbers under the QR code on the sticker.','الأحرف والأرقام الستة تحت رمز QR على الملصق.','اسٹیکر پر کیو آر کوڈ کے نیچے چھ حروف اور اعداد۔'),style:const TextStyle(color:Colors.white70,fontSize:13)),
    const SizedBox(height:10),
    TextField(key:const Key('rider-code-field'),controller:box,autofocus:true,textCapitalization:TextCapitalization.characters,maxLength:8,textDirection:TextDirection.ltr,
     style:const TextStyle(color:Colors.white,fontSize:24,letterSpacing:4,fontWeight:FontWeight.w800),
     decoration:const InputDecoration(hintText:'ABC 234',hintStyle:TextStyle(color:Colors.white24),counterText:'')),
   ]),
   actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:Text(say('Cancel','إلغاء','منسوخ کریں'))),
    TextButton(onPressed:()=>Navigator.pop(ctx,box.text),child:Text(say('Check in','تسجيل الصعود','چیک اِن')))],
  ));
  if(typed!=null&&typed.trim().isNotEmpty&&mounted)await riderCheckIn(typed);
 }
 Widget passengerHome(BoxConstraints box){
  final screen=NuqatiScreen.of(context);
  final side=nuqatiPageSidePadding(box.maxWidth,minPadding:screen.tight?14:18);
  final now=DateTime.now();
  return RefreshIndicator(color:navy,backgroundColor:lime,onRefresh:()async{await refreshRiderHome();await refreshRiderAttendance();},child:ListView(key:const Key('passenger-home'),physics:const AlwaysScrollableScrollPhysics(),padding:EdgeInsets.fromLTRB(side,screen.fit(14),side,screen.fit(18)),children:[
   if(!online)offlineBanner(),
   Text(name,textAlign:TextAlign.center,maxLines:1,overflow:TextOverflow.ellipsis,style:const TextStyle(color:Colors.white,fontSize:19,fontWeight:FontWeight.w800)),
   if(company.isNotEmpty)Text(company,textAlign:TextAlign.center,maxLines:1,overflow:TextOverflow.ellipsis,style:const TextStyle(color:Colors.white60,fontSize:13)),
   SizedBox(height:screen.fit(16)),
   Center(child:NuqatiSosButton(language:language,state:sosState,onFire:()=>unawaited(raiseSos()),diameter:screen.tight?164:190)),
   SizedBox(height:screen.fit(10)),
   if(riderMessage.isNotEmpty)Padding(padding:EdgeInsets.only(bottom:screen.fit(10)),child:Text(riderMessage,key:const Key('rider-message'),textAlign:TextAlign.center,style:TextStyle(color:riderMessageBad?const Color(0xffffb4ab):lime,fontSize:14,fontWeight:FontWeight.w700))),
   if(sosState==NuqatiSosState.failed&&riderHome.officePhone.isNotEmpty)Padding(padding:EdgeInsets.only(bottom:screen.fit(10)),child:action(say('Call the office','اتصل بالمكتب','دفتر کو کال کریں'),()=>unawaited(riderCall(riderHome.officePhone)))),
   NuqatiRiderBoardCard(home:riderHome,language:language,busy:riderBusy,onScan:()=>unawaited(riderScan()),onType:()=>unawaited(riderTypeCode()),onCheckOut:()=>unawaited(riderCheckOut()),onArrived:()=>unawaited(riderArrived())),
   NuqatiRiderBusCard(home:riderHome,language:language,onMap:()=>unawaited(riderOpenMap()),onCallDriver:()=>unawaited(riderCall(riderHome.driverPhone)),onCallOffice:()=>unawaited(riderCall(riderHome.officePhone))),
   messagesAction(),
   SizedBox(height:screen.fit(10)),
   NuqatiRiderAttendanceCard(language:language,month:'${now.year}-${now.month.toString().padLeft(2,'0')}',days:riderDays,lines:riderLines,loading:riderLinesLoading,problem:riderLinesProblem),
   Padding(padding:EdgeInsets.only(top:screen.fit(6)),child:Text(say('Your location is sent only when you check in, check out or send an SOS.','يُرسل موقعك فقط عند تسجيل الصعود أو النزول أو إرسال نداء استغاثة.','آپ کا مقام صرف چیک اِن، چیک آؤٹ یا ایس او ایس کے وقت بھیجا جاتا ہے۔'),textAlign:TextAlign.center,style:const TextStyle(color:Colors.white54,fontSize:11.5))),
   // Passengers have no Settings tab: the same two website links as under the sign-in form.
   Padding(padding:EdgeInsets.only(top:screen.fit(8)),child:NuqatiPublicLinks(language:language,onOpen:(page)=>unawaited(openPublicPage(page)))),
  ]));
 }
 Widget passengerButton()=>NuqatiPassengerButton(view:passengerView,language:language,busy:passengerBusy,onPressed:()=>unawaited(togglePassenger()));
 Widget drivingPage(BoxConstraints box){
  final screen=NuqatiScreen.of(context);
  final side=nuqatiPageSidePadding(box.maxWidth,minPadding:screen.tight?14:18);
  return Padding(padding:EdgeInsets.fromLTRB(side,screen.fit(10),side,screen.fit(10)),child:Column(children:[
   if(powerSaveOn)Padding(padding:EdgeInsets.only(bottom:screen.fit(8)),child:powerSaveBanner()),
   if(drivingHoursLine.isNotEmpty)Padding(padding:EdgeInsets.only(bottom:screen.fit(8)),child:NuqatiBreakLine(text:drivingHoursLine,due:breakDueAt!=null&&!breakDueAt!.isAfter(DateTime.now().toUtc()))),
   if(truckBanLine.isNotEmpty)Padding(padding:EdgeInsets.only(bottom:screen.fit(8)),child:NuqatiBreakLine(text:truckBanLine,due:truckBanOn)),
   Expanded(child:NuqatiDrivingBoard(
    speedKmh:speedKmh,limitKmh:roadSpeedOn&&roadLimitKmh!=null?roadLimitKmh!.toDouble():speedLimit,
    speedLabel:tr('CURRENT SPEED','السرعة الحالية'),limitLabel:tr('Speed limit','حد السرعة'),
    events:[
     NuqatiBoardEvent(label:tr('Speeding','تجاوز السرعة'),count:speedingCount+roadSpeedingCount,icon:Icons.speed),
     NuqatiBoardEvent(label:tr('Harsh braking','فرملة حادة'),count:brakingCount,icon:Icons.south),
     NuqatiBoardEvent(label:tr('Harsh acceleration','تسارع حاد'),count:accelerationCount,icon:Icons.north),
     NuqatiBoardEvent(label:tr('Harsh cornering','انعطاف حاد'),count:corneringCount,icon:Icons.turn_right),
    ],
    accelerationText:'${accelerationKmhS.toStringAsFixed(1)} km/h/s',accelerationLabel:tr('Acceleration / Deceleration','التسارع / التباطؤ'),
    severeText:tr('Severe events','المخالفات الشديدة'),severeCount:severeCount,
    status:status,
    footer:tr('GPS records during trips and uploads when online. Scores are pilot indicators, not certified ratings.','يُسجَّل الموقع أثناء الرحلة ويُرفع عند توفر الإنترنت. النقاط تجريبية وليست تقييماً معتمداً.'),
    accent:lime,fill:blue.withOpacity(.9))),
  ]));
 }
 Future<bool> handoverPreflight() async {
  // Only a trip still being driven holds the car. Finished trips keep uploading after the handover, and after signing out
  // (upload pass): the server accepts them for the car the driver had then (handover records), and once the phone has said a
  // trip ended (POST .../ended) it no longer counts as a trip in progress, so the next driver can start at once.
  if(tripId!=null||await locallyActiveTrip()!=null)return false;
  try{final native=await nuqatiNativeStatus();if(native['active_trip_id']!=null)return false;}catch(_){return false;}
  await nuqatiImportNativeRecords();
  final db=await openTrackingDatabase();
  final owner=await recordingOwner();
  if(owner!=null){
   final ended=await db.query('local_trips',where:'driver_id=? AND company_id=? AND ended_at IS NOT NULL AND remote_id IS NOT NULL',whereArgs:[owner['driver_id'],owner['company_id']]);
   for(final trip in ended){
    try{
     await call('/api/v1/mobile/trips/${trip['remote_id']}/ended',method:'POST',body:{'ended_at':trip['ended_at']});
    }on NuqatiApiException catch(e){
     // 404/410: the server has no open trip for it (deleted, or not started there yet): nothing holds the car.
     if(e.statusCode!=404&&e.statusCode!=410){await nuqatiLog('HANDOVER_TRIP_ENDED_REFUSED local_trip=${trip['local_id']} status=${e.statusCode}');return false;}
    }catch(e){await nuqatiLog('HANDOVER_TRIP_ENDED_UNAVAILABLE local_trip=${trip['local_id']}',e);return false;}
   }
   unawaited(syncPendingTripsOnce());
  }
  return true;
 }
 Future<void> refreshHandoverIdentity() async {
  final me=await call('/api/v1/mobile/me');
  final oldVehicle=await _secureStore.read(key:'nuqati_driver_vehicle_id');
  final newVehicle=me['vehicle'] is Map?me['vehicle']['id']?.toString():null;
  // Only the confirmed server record is allowed to replace the recorded owner.
  await persistRecordingOwner(me);
  await loadAccountKind();
  if(oldVehicle!=newVehicle){
   await _secureStore.delete(key:'nuqati_vehicle_care_cache');
   await _secureStore.delete(key:'nuqati_pending_odometer_floor');
   await _secureStore.delete(key:'nuqati_pending_odometer_floor_at');
  }
  if(!mounted)return;
  setState((){
   if(oldVehicle!=newVehicle){displayedOdometer=null;pendingOdometerFloor=null;careReminders=[];smartOil=null;monthlyOdometerDue=false;initialHistoryDue=false;}
   plate=(me['vehicle']?['plate_number']??'Not assigned').toString();
   vehicleModel=(me['vehicle']?['make_model']??'').toString();
   vehicleDoor=(me['vehicle']?['door_number']??'').toString();
   vehicleYear=(me['vehicle']?['year']??'').toString();
   status=tr('Vehicle assignment verified online.','تم التحقق من ربط المركبة إلكترونياً.');
  });
  await saveOfflineProfile();
  if(newVehicle!=null)unawaited(refreshVehicleCare());
 }
 Future<void> openVehicleHandover() async {
  if(token.isEmpty)return;
  await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>VehicleHandoverPage(
   api:api,language:language,accessToken:()=>nuqatiValidDriverToken(api),
   canSwitchVehicle:handoverPreflight,onAssignmentChanged:refreshHandoverIdentity,
   // One folder per driver in the app's private storage: an unfinished handover survives a lost connection or a closed app.
   draftFolder:()async{
    final owner=await recordingOwner();
    if(owner==null)return null;
    return Directory(path.join(await getDatabasesPath(),'handover_drafts','${owner['company_id']}_${owner['driver_id']}'));
   })));
  // Supervisor might have approved the handover while the page was open.
  try{await refreshHandoverIdentity();}catch(_){}
 }
// The home screen entries. Choosing one closes the iPhone shortcuts panel, so the home screen is clean when the driver comes back.
 void collapseShortcuts(){if(shortcutsOpen)setState(()=>shortcutsOpen=false);}
 Future<void> openAndCollapse(Future<void> Function() open){collapseShortcuts();return open();}
 // Messages and My awards draw nothing when the company has turned them off (applyAppFeatures).
 Widget messagesAction()=>!featureOn('messages')?const SizedBox.shrink():action(inboxUnread>0?localizedAlert(language,'Messages ($inboxUnread new)','الرسائل ($inboxUnread جديدة)','پیغامات ($inboxUnread نئے)'):localizedAlert(language,'Messages','الرسائل','پیغامات'),()=>openAndCollapse(openInbox),secondary:inboxUnread==0);
 Widget awardsAction()=>!featureOn('awards')?const SizedBox.shrink():action(localizedAlert(language,'My awards','جوائزي','میرے اعزازات'),()=>openAndCollapse(openAwards),secondary:true);
// Messages from the fleet manager (driver_inbox.dart): checked every minute while the app is open and whenever it comes back to the front.
 Future<void> refreshInbox() async {
  if(token.isEmpty)return;
  final unread=await nuqatiCheckInbox(api);
  final shown=featureOn('messages')?unread:0;   // no "new" mark for messages the company has turned off
  if(shown!=null&&mounted&&shown!=inboxUnread)setState(()=>inboxUnread=shown);
  if(Platform.isIOS||Platform.isAndroid)unawaited(pushRegistrar.ensure(language));
  // Android: the app is in front, so the server's generic "new message" notice has done its work.
  unawaited(nuqatiClearGenericMessageNotice());
 }
 // Sign-out: this phone stops receiving this driver's notifications. Best effort and before the server ends the session.
 Future<void> unregisterPush() async {
  if(!(Platform.isIOS||Platform.isAndroid))return;
  try{
   final answer=await nuqatiNative.invokeMapMethod<String,dynamic>('pushToken');final value=answer?['token'];
   if(value is String&&value.isNotEmpty)await call('/api/v1/mobile/push/unregister',method:'POST',body:{'token':value,'platform':Platform.isAndroid?'android':'ios'});
  }catch(e){await nuqatiLog('PUSH_UNREGISTER_FAILED',e);}
  pushRegistrar.forget();
 }
 void startInboxPolling(){
  inboxTimer?.cancel();
  inboxTimer=Timer.periodic(const Duration(seconds:60),(_){unawaited(refreshInbox());});
  unawaited(refreshInbox());
 }
 Future<void> openInbox() async {
  if(token.isEmpty)return;
  await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>DriverInboxPage(
   language:language,api:HttpDriverInboxApi(api:api,accessToken:()=>nuqatiValidDriverToken(api)))));
  unawaited(refreshInbox());
 }
 // "My awards" (driver_awards.dart): the driver's own awards, the company's honour roll and the hide-my-name switch. Online only.
 Future<void> openAwards() async {
  if(token.isEmpty)return;
  await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>DriverAwardsPage(
   language:language,api:HttpDriverAwardsApi(api:api,accessToken:()=>nuqatiValidDriverToken(api)))));
 }
 Future<void> openVehicleMaintenance() async {
  if(token.isEmpty)return;
  await Navigator.of(context).push(MaterialPageRoute(builder:(_)=>VehicleMaintenancePage(
   language:language,service:HttpVehicleServiceApi(api:api,accessToken:()=>nuqatiValidDriverToken(api)))));
  // A new battery or tyres moves the vehicle's odometer on the server: refresh what this screen shows about the vehicle.
  try{unawaited(refreshVehicleCare());}catch(_){}
 }
 // Two buttons side by side: the vehicle handover and, next to it, the periodic maintenance page (history, reminders, warranties and
 // the battery / tyres invoice buttons). On a very narrow screen they stack so neither label is squeezed.
 Widget vehicleActions()=>LayoutBuilder(builder:(context,box){
  final handover=action(tr('My Vehicle · Receive / Return','مركبتي · استلام / تسليم'),()=>openAndCollapse(openVehicleHandover),secondary:true);
  final maintenance=action(tr('Periodic maintenance','الصيانة الدورية'),()=>openAndCollapse(openVehicleMaintenance),secondary:true);
  // the company's switches: one of the two alone takes the full width, neither leaves nothing
  if(!featureOn('vehicle_handover')&&!featureOn('maintenance'))return const SizedBox.shrink();
  if(!featureOn('vehicle_handover'))return maintenance;
  if(!featureOn('maintenance'))return handover;
  if(box.maxWidth<340)return Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[handover,const SizedBox(height:8),maintenance]);
  // Side by side the labels may wrap to two or three lines, so the buttons are built here (action() forces an infinite minimum width,
  // which IntrinsicHeight cannot measure) and both take the height of the taller one.
  Widget half(String label,VoidCallback onTap)=>ElevatedButton(onPressed:onTap,
   style:ElevatedButton.styleFrom(backgroundColor:blue,foregroundColor:Colors.white,minimumSize:const Size(0,50),padding:const EdgeInsets.symmetric(horizontal:8,vertical:10),shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(12))),
   child:Text(label,textAlign:TextAlign.center,style:const TextStyle(fontWeight:FontWeight.bold)));
  return IntrinsicHeight(child:Row(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
   Expanded(child:half(tr('My Vehicle · Receive / Return','مركبتي · استلام / تسليم'),()=>openAndCollapse(openVehicleHandover))),const SizedBox(width:8),
   Expanded(child:half(tr('Periodic maintenance','الصيانة الدورية'),()=>openAndCollapse(openVehicleMaintenance)))]));
 });
 // Settings: grouped cards (nuqati_adaptive.dart). The vehicle buttons are hidden until the driver pulls the list down (the same handle and
 // gesture as the home screen, on iPhone and Android), the two notification switches keep their explanation behind a small "i", and the language is one
 // segmented bar whose words never wrap.
 Widget settingsTab(){
  final screen=NuqatiScreen.of(context);
  final lastDigits=iqama.text.length>=4?iqama.text.substring(iqama.text.length-4):'';
  Widget group(List<Widget> children)=>Container(width:double.infinity,margin:EdgeInsets.only(bottom:screen.fit(12)),padding:EdgeInsets.symmetric(horizontal:screen.fit(16),vertical:screen.fit(6)),decoration:BoxDecoration(color:blue.withOpacity(.9),borderRadius:BorderRadius.circular(22),border:Border.all(color:Colors.white12)),child:Material(type:MaterialType.transparency,child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:children)));
  const hairline=Divider(height:1,thickness:1,color:Colors.white10);
  return Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
   if(nuqatiAnyFeatureOn(appFeatures,const['vehicle_handover','maintenance']))NuqatiShortcutsPanel(open:shortcutsOpen,language:language,unread:0,handleLabel:localizedAlert(language,'My vehicle','مركبتي','میری گاڑی'),onToggle:()=>setState(()=>shortcutsOpen=!shortcutsOpen),children:[vehicleActions()]),
   NuqatiProfileCard(name:name,title:localizedAlert(language,'Driver','سائق','ڈرائیور'),rows:[
    NuqatiProfileRow(icon:Icons.badge_outlined,label:tr('Iqama / Saudi ID','الإقامة / الهوية'),value:'••••$lastDigits',ltr:true),
    NuqatiProfileRow(icon:Icons.phone_outlined,label:tr('Phone','الهاتف'),value:phone.isEmpty?tr('Not provided','غير متوفر'):phone,ltr:phone.isNotEmpty),
    NuqatiProfileRow(icon:Icons.business,label:tr('Company','الشركة'),value:company.isEmpty?'—':company),
   ]),
   SizedBox(height:screen.fit(12)),
   group([
    Padding(padding:EdgeInsets.only(top:screen.fit(8),bottom:screen.fit(10)),child:Row(children:[const Icon(Icons.language,color:lime,size:20),const SizedBox(width:10),Text(tr('Language','اللغة'),style:const TextStyle(color:Colors.white,fontSize:15.5,fontWeight:FontWeight.w700))])),
    NuqatiSegmented(labels:const['English','العربية','اردو'],selected:language=='ar'?1:(language=='ur'?2:0),onSelected:(index)=>changeLanguage(const['en','ar','ur'][index])),
    SizedBox(height:screen.fit(10)),
   ]),
   group([
    NuqatiSwitchRow(icon:Icons.notifications_active_outlined,title:tr('Driving safety notifications','إشعارات سلامة القيادة'),
     description:tr('Mute driving warnings only. Trips, scores and GPS continue.','إيقاف تنبيهات القيادة فقط. يستمر تسجيل الرحلات والنقاط وGPS.'),
     showLabel:localizedAlert(language,'Show details','عرض التفاصيل','تفصیل دکھائیں'),hideLabel:localizedAlert(language,'Hide details','إخفاء التفاصيل','تفصیل چھپائیں'),
     value:notificationsEnabled,onChanged:(value)=>setNotificationPreference(value)),
    hairline,
    NuqatiSwitchRow(icon:Icons.shield_outlined,
     title:privacyRequestStatus=='pending'?say('Privacy Mode · waiting for approval','وضع الخصوصية · بانتظار الموافقة','پرائیویسی موڈ · منظوری کا انتظار')
      :privacyRequestStatus=='approved'?say('Privacy Mode · approved, starts after the trip','وضع الخصوصية · تمت الموافقة، يبدأ بعد الرحلة','پرائیویسی موڈ · منظور، سفر کے بعد شروع')
      :say('Privacy Mode','وضع الخصوصية','پرائیویسی موڈ'),
     description:say('Pauses GPS recording while you are off duty. Your manager approves the request; it cannot start during a trip. Tracking stays on until it is approved.',
      'يوقف تسجيل الموقع خارج أوقات العمل. يوافق المدير على الطلب، ولا يمكن تفعيله أثناء الرحلة. يستمر التتبع حتى الموافقة.',
      'ڈیوٹی کے بعد جی پی ایس ریکارڈنگ روکتا ہے۔ درخواست مینیجر منظور کرتا ہے؛ سفر کے دوران شروع نہیں ہو سکتا۔ منظوری تک ٹریکنگ جاری رہتی ہے۔'),
     showLabel:localizedAlert(language,'Show details','عرض التفاصيل','تفصیل دکھائیں'),hideLabel:localizedAlert(language,'Hide details','إخفاء التفاصيل','تفصیل چھپائیں'),
     value:privacyMode,onChanged:(_)=>unawaited(privacySwitchTapped())),
   ]),
   group([
    NuqatiSwitchRow(icon:Icons.fingerprint,title:say('Face ID / fingerprint','بصمة الوجه / الإصبع','فیس آئی ڈی / فنگر پرنٹ'),
     description:say('Sign in with Face ID, a fingerprint or the phone passcode instead of typing your password, also after signing out. While you are signed in, Nuqati opens by itself without asking.',
      'سجّل الدخول بالوجه أو البصمة أو رمز الهاتف بدلاً من كتابة كلمة المرور، حتى بعد تسجيل الخروج. أثناء تسجيل دخولك يفتح نقاطي تلقائياً دون أن يطلب شيئاً.',
      'پاس ورڈ لکھنے کے بجائے چہرے، فنگر پرنٹ یا فون پاس کوڈ سے سائن ان کریں، سائن آؤٹ کے بعد بھی۔ سائن ان رہنے پر نقاطی بغیر پوچھے خود کھل جاتا ہے۔'),
     showLabel:localizedAlert(language,'Show details','عرض التفاصيل','تفصیل دکھائیں'),hideLabel:localizedAlert(language,'Hide details','إخفاء التفاصيل','تفصیل چھپائیں'),
     value:biometricEnabled,onChanged:(value)=>unawaited(setBiometric(value))),
    hairline,
    NuqatiActionTile(icon:Icons.verified_user_outlined,title:tr('Check tracking permissions','فحص صلاحيات التتبع'),onTap:checkTrackingRequirements),
    hairline,
    NuqatiActionTile(icon:Icons.tour_outlined,title:say('App tour','جولة في التطبيق','ایپ کا تعارف'),onTap:()=>unawaited(nuqatiShowTour(context,language,onPage:tourGoTo,passenger:isPassenger))),
    hairline,
    if(walletCardAvailable&&!isPassenger)...[NuqatiActionTile(key:const Key('wallet-card'),icon:Icons.wallet_outlined,title:say('My card in Apple Wallet','بطاقتي في محفظة Apple','ایپل والیٹ میں میرا کارڈ'),trailing:const Icon(Icons.chevron_right,color:Colors.white54),onTap:()=>unawaited(addWalletCard())),hairline],
    if(googleWalletAvailable&&!isPassenger)...[NuqatiActionTile(key:const Key('google-wallet-card'),icon:Icons.wallet_outlined,title:say('My card in Google Wallet','بطاقتي في محفظة Google','گوگل والیٹ میں میرا کارڈ'),trailing:const Icon(Icons.chevron_right,color:Colors.white54),onTap:()=>unawaited(addGoogleWalletCard())),hairline],
    if(featureOn('documents'))NuqatiActionTile(key:const Key('my-documents'),icon:Icons.folder_shared_outlined,title:nuqatiDocsTitle(language),trailing:const Icon(Icons.chevron_right,color:Colors.white54),onTap:()=>unawaited(openDocuments())),
    hairline,
    // The three policies (nuqati_adaptive.dart, NuqatiPolicyPage): how points are counted, what data is kept, and the driver's choices.
    for(final kind in NuqatiPolicyKind.values)...[
     NuqatiActionTile(key:Key('policy-${kind.name}'),icon:nuqatiPolicyIcon(kind),title:nuqatiPolicyTitle(kind,language),trailing:const Icon(Icons.chevron_right,color:Colors.white54),
      onTap:()=>unawaited(Navigator.of(context).push(MaterialPageRoute<void>(builder:(_)=>NuqatiPolicyPage(kind:kind,language:language))))),
     hairline,
    ],
    // The same policy in full, and the terms of use, on the website (opens the browser).
    for(final page in NuqatiPublicPage.values)...[
     NuqatiActionTile(key:Key('settings-public-${page.name}'),icon:page==NuqatiPublicPage.privacy?Icons.public:Icons.description_outlined,title:nuqatiPublicPageTitle(page,language,full:true),trailing:const Icon(Icons.open_in_new,color:Colors.white54,size:20),onTap:()=>unawaited(openPublicPage(page))),
     hairline,
    ],
    NuqatiActionTile(icon:Icons.lock_outline,title:tr('Change password','تغيير كلمة المرور'),onTap:()=>setState(()=>changePasswordExpanded=!changePasswordExpanded),trailing:Icon(changePasswordExpanded?Icons.expand_less:Icons.expand_more,color:Colors.white54)),
    if(changePasswordExpanded)...[const SizedBox(height:6),AutofillGroup(child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[field(oldPassword,tr('Current password','كلمة المرور الحالية'),secret:true,hints:const[AutofillHints.password]),const SizedBox(height:10),field(newPassword,tr('New password (8+, letters and numbers)','كلمة المرور الجديدة (8 أحرف على الأقل، حروف وأرقام)'),secret:true,hints:const[AutofillHints.newPassword])])),const SizedBox(height:12),action(tr('Update password','تحديث كلمة المرور'),changePassword),SizedBox(height:screen.fit(10))],
   ]),
   SizedBox(width:double.infinity,child:OutlinedButton.icon(onPressed:logout,icon:const Icon(Icons.logout,size:20),label:Text(tr('LOG OUT','تسجيل الخروج'),style:const TextStyle(fontWeight:FontWeight.w800)),
    style:OutlinedButton.styleFrom(foregroundColor:Colors.redAccent,side:const BorderSide(color:Colors.redAccent,width:1.2),minimumSize:const Size(0,52),shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(16))))),
  ]);
 }
 Widget navItem(IconData icon, String title, int index) {
  return Expanded(
    child: InkWell(
      onTap: () => setState(() { tab = index; shortcutsOpen = false; }),
      borderRadius: BorderRadius.circular(18),
      child: Container(
        padding: EdgeInsets.symmetric(vertical: NuqatiScreen.of(context).fit(11)),
        constraints: BoxConstraints(minHeight: NuqatiScreen.of(context).navHeight),
        decoration: BoxDecoration(
          color: tab == index
              ? lime.withOpacity(.16)
              : Colors.transparent,
          borderRadius: BorderRadius.circular(18),
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              icon,
              color: tab == index ? lime : Colors.white70,
            ),
            const SizedBox(height: 4),
            Text(
              title,
              style: TextStyle(
                fontSize: 11,
                fontWeight: tab == index
                    ? FontWeight.bold
                    : FontWeight.normal,
                color: tab == index ? lime : Colors.white70,
              ),
            ),
          ],
        ),
      ),
    ),
  );
}
 // December 2026: the diagnostics window (a bug icon in the title bar that showed the app's internal log) is gone from the app.
 // The log is still sent to the server for support (nuqatiUploadDiagnostics), and errors are reported with a reference.
 @override Widget build(BuildContext context)=>Scaffold(
 backgroundColor:navy,
 appBar:AppBar(backgroundColor:navy,foregroundColor:Colors.white,title:FittedBox(fit:BoxFit.scaleDown,alignment:AlignmentDirectional.centerStart,child:Column(crossAxisAlignment:CrossAxisAlignment.start,mainAxisSize:MainAxisSize.min,children:[Text(token.isNotEmpty&&isPassenger?say('NUQATI · Passenger','نقاطي · الراكب','نقاطی · مسافر'):tr('NUQATI · Driver','نقاطي · السائق'))])),actions:[if(emergencyShown)NuqatiEmergencyButton(key:const Key('emergency-numbers'),language:language,onPressed:()=>unawaited(showEmergencyNumbers())),if(token.isNotEmpty)IconButton(tooltip:tr('Log out','تسجيل الخروج'),onPressed:logout,icon:const Icon(Icons.logout))]),
 bottomNavigationBar:token.isEmpty||isPassenger?null:SafeArea(child:Container(padding:const EdgeInsets.fromLTRB(12,8,12,8),decoration:const BoxDecoration(color:blue,borderRadius:BorderRadius.vertical(top:Radius.circular(24))),child:Row(children:[navItem(Icons.shield_outlined,tr('My points','نقاطي'),0),navItem(Icons.speed,tr('Driving','القيادة'),1),navItem(Icons.settings_outlined,tr('Settings','الإعدادات'),2)]))),
 body:Container(decoration:const BoxDecoration(gradient:LinearGradient(begin:Alignment.topLeft,end:Alignment.bottomRight,colors:[navy,blue,navy])),child:Stack(fit:StackFit.expand,children:[const NuqatiSolutionsBackdrop(key:Key('solutions-backdrop'),color:lime),SafeArea(top:false,child:LayoutBuilder(builder:(context,box)=>NuqatiPullRevealHost(reveal:pullReveal,open:shortcutsOpen,enabled:token.isNotEmpty&&!isPassenger&&(tab==0||tab==2),onChanged:(v)=>setState(()=>shortcutsOpen=v),child:(token.isNotEmpty&&isPassenger)?passengerHome(box):(token.isNotEmpty&&tab==1)?drivingPage(box):ListView(physics:const AlwaysScrollableScrollPhysics(),padding:EdgeInsets.fromLTRB(nuqatiPageSidePadding(box.maxWidth,minPadding:NuqatiScreen.of(context).tight?14:18),NuqatiScreen.of(context).fit(18),nuqatiPageSidePadding(box.maxWidth,minPadding:NuqatiScreen.of(context).tight?14:18),NuqatiScreen.of(context).fit(18)),children:[const SizedBox(height:10),if(!online)offlineBanner(),if(token.isNotEmpty&&powerSaveOn)powerSaveBanner(),if(token.isEmpty)brand(),if(token.isEmpty)const SizedBox(height:22),if(token.isEmpty)...[panel(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[Text(tr('Select language','اختر اللغة'),style:const TextStyle(color:lime,fontWeight:FontWeight.bold)),const SizedBox(height:8),NuqatiSegmented(labels:const['English','العربية','اردو'],selected:language=='ar'?1:(language=='ur'?2:0),onSelected:(index)=>changeLanguage(const['en','ar','ur'][index]))])),const SizedBox(height:12),AutofillGroup(child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[field(iqama,tr('Iqama / Saudi ID number','رقم الإقامة / الهوية'),numeric:true,hints:const[AutofillHints.username]),const SizedBox(height:10),TextField(controller:password,obscureText:!loginPasswordVisible,autofillHints:const[AutofillHints.password],style:const TextStyle(color:Colors.white),decoration:InputDecoration(labelText:tr('Password','كلمة المرور'),labelStyle:const TextStyle(color:Colors.white70),filled:true,fillColor:blue,border:OutlineInputBorder(borderRadius:BorderRadius.circular(12)),suffixIcon:IconButton(tooltip:loginPasswordVisible?tr('Hide password','إخفاء كلمة المرور'):tr('Show password','إظهار كلمة المرور'),onPressed:()=>setState(()=>loginPasswordVisible=!loginPasswordVisible),icon:Icon(loginPasswordVisible?Icons.visibility_off:Icons.visibility,color:lime))))])),CheckboxListTile(value:rememberMe,onChanged:(v)=>setState(()=>rememberMe=v??false),title:Text(tr('Remember me / automatic sign in','تذكرني / تسجيل الدخول تلقائياً'),style:const TextStyle(color:Colors.white)),activeColor:lime,checkColor:navy,controlAffinity:ListTileControlAffinity.leading),const SizedBox(height:16),if(biometricSignInReady)...[OutlinedButton.icon(style:OutlinedButton.styleFrom(foregroundColor:lime,side:const BorderSide(color:lime),padding:const EdgeInsets.symmetric(vertical:14),shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(14))),onPressed:busy?null:()=>unawaited(signInWithBiometric()),icon:Icon(biometricName=='Face ID'?Icons.face_retouching_natural:Icons.fingerprint),label:Text(say('Sign in with $biometricName','تسجيل الدخول باستخدام $biometricName','$biometricName سے سائن ان کریں'))),const SizedBox(height:10)],action(busy?tr('Signing in...','جارٍ تسجيل الدخول...'):tr('Sign in','تسجيل الدخول'),busy?null:login),Align(alignment:AlignmentDirectional.centerEnd,child:TextButton(key:const Key('forgot-password'),onPressed:busy?null:()=>unawaited(forgotPassword()),child:Text(say('Forgot password?','نسيت كلمة المرور؟','پاس ورڈ بھول گئے؟'),style:const TextStyle(color:lime)))),const SizedBox(height:4),NuqatiPublicLinks(language:language,onOpen:(page)=>unawaited(openPublicPage(page)))]else ...[if(tab==0)homeTab(),if(tab==2)settingsTab()],const SizedBox(height:12),Text(status,style:const TextStyle(color:Colors.white70)),const SizedBox(height:12),if(token.isNotEmpty)Text(tr('GPS records during trips and uploads when online. Scores are pilot indicators, not certified ratings.','يُسجَّل الموقع أثناء الرحلة ويُرفع عند توفر الإنترنت. النقاط تجريبية وليست تقييماً معتمداً.'),style:const TextStyle(color:Colors.orangeAccent,fontSize:11))]))))])));

}

/// The MVPI sticker (18 December 2026): the camera reads the sticker's QR code, the SASO page it points to is opened out of sight,
/// and the inspection's expiry day is read from it. Returns {'serial','expires_on','state'} or null when the driver goes back.
class NuqatiMvpiScanPage extends StatefulWidget {
  const NuqatiMvpiScanPage({super.key, required this.language});
  final String language;
  @override
  State<NuqatiMvpiScanPage> createState() => _NuqatiMvpiScanPageState();
}

class _NuqatiMvpiScanPageState extends State<NuqatiMvpiScanPage> {
  String? link, serial;
  String problem = '';
  WebViewController? web;
  Timer? poll;
  int tries = 0;
  String _t(String en, String ar, String ur) => widget.language == 'ar' ? ar : (widget.language == 'ur' ? ur : en);

  void _read(BarcodeCapture capture) {
    if (link != null) return;
    for (final code in capture.barcodes) {
      final value = code.rawValue ?? '';
      final sn = nuqatiMvpiSerialFrom(value);
      if (sn != null) {
        setState(() { link = value.trim(); serial = sn; problem = ''; });
        _open();
        return;
      }
      if (value.isNotEmpty && problem.isEmpty) {
        setState(() => problem = _t('This is not an inspection sticker.', 'هذا ليس ملصق الفحص الدوري.', 'یہ معائنے کا اسٹیکر نہیں ہے۔'));
      }
    }
  }

  void _open() {
    final controller = WebViewController()
      ..setJavaScriptMode(JavaScriptMode.unrestricted)
      ..setNavigationDelegate(NavigationDelegate(onNavigationRequest: (request) {
        final host = Uri.tryParse(request.url)?.host ?? '';
        return host == nuqatiMvpiHost || host.endsWith('.google.com') || host.endsWith('.gstatic.com') ? NavigationDecision.navigate : NavigationDecision.prevent;
      }))
      ..loadRequest(Uri.parse(link!));
    setState(() => web = controller);
    poll = Timer.periodic(const Duration(milliseconds: 700), (_) => unawaited(_look()));
  }

  Future<void> _look() async {
    final controller = web;
    if (controller == null || !mounted) return;
    tries++;
    String text = '';
    try {
      final raw = await controller.runJavaScriptReturningResult('document.body ? document.body.innerText : ""');
      text = raw is String ? raw : '$raw';
      if (text.startsWith('"')) { try { text = jsonDecode(text) as String; } catch (_) {} }
    } catch (_) {}
    final found = nuqatiMvpiReadPage(text);
    if (found['expires_on'] != null) {
      poll?.cancel();
      if (mounted) Navigator.of(context).pop(<String, String?>{'serial': serial, ...found});
      return;
    }
    if (tries > 30) {
      poll?.cancel();
      if (mounted) setState(() { problem = _t('The inspection page did not answer. Check the internet and try again.', 'لم تستجب صفحة الفحص. تحقق من الإنترنت وحاول مرة أخرى.', 'معائنے کا صفحہ جواب نہیں دے رہا۔ انٹرنیٹ چیک کر کے دوبارہ کوشش کریں۔'); web = null; link = null; tries = 0; });
    }
  }

  @override
  void dispose() { poll?.cancel(); super.dispose(); }

  @override
  Widget build(BuildContext context) => Scaffold(
        backgroundColor: Colors.black,
        appBar: AppBar(backgroundColor: Colors.black, foregroundColor: Colors.white, title: Text(_t('Scan the inspection sticker', 'مسح ملصق الفحص الدوري', 'معائنے کا اسٹیکر اسکین کریں'))),
        body: Stack(children: [
          if (link == null) MobileScanner(onDetect: _read),
          // the SASO page, loaded out of sight: only its text is read
          if (web != null) Positioned(left: 0, top: 0, width: 360, height: 640, child: Opacity(opacity: 0.01, child: IgnorePointer(child: WebViewWidget(controller: web!)))),
          if (link != null) Center(child: Column(mainAxisSize: MainAxisSize.min, children: [
            const CircularProgressIndicator(color: Color(0xFFA5D84C)),
            const SizedBox(height: 16),
            Text(_t('Reading the inspection…', 'جاري قراءة الفحص…', 'معائنہ پڑھا جا رہا ہے…'), style: const TextStyle(color: Colors.white, fontSize: 16)),
          ])),
          Align(
            alignment: Alignment.bottomCenter,
            child: Container(
              width: double.infinity,
              color: Colors.black54,
              padding: const EdgeInsets.fromLTRB(18, 14, 18, 26),
              child: Text(problem.isNotEmpty ? problem : _t('Point the camera at the QR code on the inspection sticker. If it does not read from inside, scan it from outside the windscreen.', 'وجّه الكاميرا إلى رمز QR على ملصق الفحص. إن لم يُقرأ من الداخل، امسحه من خارج الزجاج الأمامي.', 'کیمرہ معائنے کے اسٹیکر کے QR کوڈ کی طرف کریں۔ اگر اندر سے نہ پڑھے تو ونڈ اسکرین کے باہر سے اسکین کریں۔'),
                  textAlign: TextAlign.center, style: TextStyle(color: problem.isNotEmpty ? const Color(0xFFF8B4A0) : Colors.white, fontSize: 14)),
            ),
          ),
        ]),
      );
}

/// The camera page that reads the code on a bus's boarding sticker. It returns what it read; the caller decides whether that is a
/// bus code. The camera is on only while this page is open.
class NuqatiBusScanPage extends StatefulWidget {
  const NuqatiBusScanPage({super.key, required this.language});
  final String language;
  @override
  State<NuqatiBusScanPage> createState() => _NuqatiBusScanPageState();
}

class _NuqatiBusScanPageState extends State<NuqatiBusScanPage> {
  bool done = false;
  String _t(String en, String ar, String ur) => widget.language == 'ar' ? ar : (widget.language == 'ur' ? ur : en);

  void _read(BarcodeCapture capture) {
    if (done) return;
    for (final code in capture.barcodes) {
      final value = code.rawValue ?? '';
      if (nuqatiBusCodeFrom(value).isNotEmpty) {
        done = true;
        Navigator.of(context).pop(value);
        return;
      }
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        backgroundColor: Colors.black,
        appBar: AppBar(backgroundColor: Colors.black, foregroundColor: Colors.white, title: Text(_t('Scan the bus code', 'مسح رمز الحافلة', 'بس کا کوڈ اسکین کریں'))),
        body: Stack(children: [
          MobileScanner(onDetect: _read),
          Align(
            alignment: Alignment.bottomCenter,
            child: Container(
              width: double.infinity,
              color: Colors.black54,
              padding: const EdgeInsets.fromLTRB(18, 14, 18, 26),
              child: Text(
                _t('Point the camera at the sticker inside the bus. If it does not read, go back and type the code.', 'وجّه الكاميرا إلى الملصق داخل الحافلة. إن لم يُقرأ، ارجع واكتب الرمز.', 'کیمرہ بس کے اندر لگے اسٹیکر کی طرف کریں۔ اگر نہ پڑھے تو واپس جا کر کوڈ لکھیں۔'),
                textAlign: TextAlign.center,
                style: const TextStyle(color: Colors.white, fontSize: 14),
              ),
            ),
          ),
        ]),
      );
}
