package com.example.nuqati_driver

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.hardware.camera2.CameraManager
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.os.Build
import android.os.Handler
import android.os.PowerManager
import io.flutter.embedding.android.FlutterFragmentActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.EventChannel
import io.flutter.plugin.common.MethodChannel
import org.json.JSONObject
import android.content.pm.PackageManager
import android.Manifest

// FlutterFragmentActivity (not FlutterActivity): Face ID / fingerprint (local_auth) needs a FragmentActivity on Android.
class MainActivity: FlutterFragmentActivity() {
  private var availability: CameraManager.AvailabilityCallback? = null
  private var screenReceiver: BroadcastReceiver? = null

  // ---- Phone use while driving (December 2026) ------------------------------------------------------------------------------
  // The app asks about every two seconds while a trip is above the company's speed. Answered here:
  //   call          a call is in progress: the phone's own (MODE_IN_CALL) or an app's, such as WhatsApp (MODE_IN_COMMUNICATION)
  //   unlocked      the screen is on and not on the lock screen
  //   usage_access  the driver allowed "Usage access" in Settings (asked once, on Home)
  //   app           what is in front, as a kind only (the package name never leaves this function):
  //                 maps (a map or navigation app), nuqati, home (the launcher), call (the dialer), system, other, unknown
  // "Phone text" is unlocked + other. Android does not let an app see another app's keyboard; knowing that an app other than a map
  // is in front is what Usage access gives. Nothing is read from the other app.
  private val mapPackages=setOf(
    "com.google.android.apps.maps","com.google.android.apps.mapslite","com.waze","com.google.android.projection.gearhead",
    "com.here.app.maps","com.sygic.aura","net.osmand","net.osmand.plus","app.organicmaps","com.mapswithme.maps.pro",
    "com.tomtom.gplay.navapp","com.huawei.maps.app","ru.yandex.yandexnavi","ru.yandex.yandexmaps","com.petalmaps.app")
  private var homePackages: Set<String>? = null
  private var frontPackage: String? = null
  private var usageReadUntilMs=0L

  private fun usageAccessGranted(): Boolean {
    val ops=getSystemService(Context.APP_OPS_SERVICE) as android.app.AppOpsManager
    @Suppress("DEPRECATION")
    val mode=if(Build.VERSION.SDK_INT>=29) ops.unsafeCheckOpNoThrow(android.app.AppOpsManager.OPSTR_GET_USAGE_STATS,android.os.Process.myUid(),packageName)
             else ops.checkOpNoThrow(android.app.AppOpsManager.OPSTR_GET_USAGE_STATS,android.os.Process.myUid(),packageName)
    return mode==android.app.AppOpsManager.MODE_ALLOWED
  }
  // The app that came to the front last. Read in steps: the first time the last two hours, afterwards only what is new.
  private fun frontApp(): String? {
    val usage=getSystemService(Context.USAGE_STATS_SERVICE) as android.app.usage.UsageStatsManager
    val now=System.currentTimeMillis()
    val from=if(usageReadUntilMs==0L) now-2*60*60*1000L else usageReadUntilMs-1000L
    val events=usage.queryEvents(from,now)
    val event=android.app.usage.UsageEvents.Event()
    while(events.hasNextEvent()) {
      events.getNextEvent(event)
      if(event.eventType==1) frontPackage=event.packageName   // 1 = an app's screen came to the front (ACTIVITY_RESUMED)
    }
    usageReadUntilMs=now
    return frontPackage
  }
  private fun appKind(pkg: String?): String {
    if(pkg==null) return "unknown"
    if(pkg==packageName) return "nuqati"
    if(pkg in mapPackages) return "maps"
    val homes=homePackages ?: runCatching {
      packageManager.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME),0).map { it.activityInfo.packageName }.toSet()
    }.getOrDefault(emptySet()).also { homePackages=it }
    if(pkg in homes||pkg.contains("launcher")) return "home"
    if(pkg.contains("dialer")||pkg.contains("incallui")||pkg=="com.android.phone"||pkg=="com.android.server.telecom") return "call"
    if(pkg=="com.android.systemui"||pkg=="android") return "system"
    return "other"
  }
  private fun phoneUseState(): Map<String, Any?> {
    val audio=getSystemService(Context.AUDIO_SERVICE) as android.media.AudioManager
    val call=audio.mode==android.media.AudioManager.MODE_IN_CALL||audio.mode==android.media.AudioManager.MODE_IN_COMMUNICATION
    val power=getSystemService(Context.POWER_SERVICE) as PowerManager
    val guard=getSystemService(Context.KEYGUARD_SERVICE) as android.app.KeyguardManager
    val unlocked=power.isInteractive&&!guard.isKeyguardLocked
    val access=runCatching { usageAccessGranted() }.getOrDefault(false)
    val app=if(access&&unlocked) runCatching { appKind(frontApp()) }.getOrDefault("unknown") else "unknown"
    return mapOf("call" to call,"unlocked" to unlocked,"usage_access" to access,"app" to app)
  }
  private fun saveScreenState(locked: Boolean) {
    try {
      val file=getDatabasePath("nuqati_screen_state.json")
      file.parentFile?.mkdirs()
      val state=if(locked) "locked" else "unlocked"
      file.writeText("{\"state\":\"$state\",\"at_ms\":${System.currentTimeMillis()}}")
    } catch (_: Exception) { }
  }
  override fun onCreate(savedInstanceState: android.os.Bundle?) {
    super.onCreate(savedInstanceState)
    val power=getSystemService(Context.POWER_SERVICE) as PowerManager
    saveScreenState(!power.isInteractive)
    val receiver=object: BroadcastReceiver() {
      override fun onReceive(context: Context?, intent: Intent?) {
        when(intent?.action) {
          Intent.ACTION_SCREEN_OFF -> saveScreenState(true)
          Intent.ACTION_SCREEN_ON -> saveScreenState(false)
        }
      }
    }
    screenReceiver=receiver
    val filter=IntentFilter().apply { addAction(Intent.ACTION_SCREEN_OFF);addAction(Intent.ACTION_SCREEN_ON) }
    if(Build.VERSION.SDK_INT>=33)registerReceiver(receiver,filter,Context.RECEIVER_NOT_EXPORTED)
    else registerReceiver(receiver,filter)
  }
  override fun configureFlutterEngine(engine: FlutterEngine) {
    super.configureFlutterEngine(engine)
    MethodChannel(engine.dartExecutor.binaryMessenger, "nuqati/native_tracking")
      .setMethodCallHandler { call, result ->
        try {
          val prefs=getSharedPreferences(NuqatiNativeTrackingService.PREFS,Context.MODE_PRIVATE)
          when(call.method) {
            "setRecordingOwner" -> {
              val driver=call.argument<Int>("driver_id") ?: 0
              val company=call.argument<Int>("company_id") ?: 0
              val vehicle=call.argument<Int>("vehicle_id") ?: 0
              if(driver<=0||company<=0||vehicle<=0)throw IllegalArgumentException("Verified driver and vehicle required")
              val oldDriver=prefs.getInt("owner_driver",0)
              val oldCompany=prefs.getInt("owner_company",0)
              if(oldDriver>0 && (oldDriver!=driver || oldCompany!=company))
                throw IllegalStateException("Another driver is signed in. Sign out first.")
              if(!prefs.edit().putInt("owner_driver",driver).putInt("owner_company",company).putInt("owner_vehicle",vehicle).commit())throw IllegalStateException("Owner not persisted")
              result.success(true)
            }
            "clearRecordingOwner" -> { prefs.edit().remove("owner_driver").remove("owner_company").remove("owner_vehicle").commit(); result.success(true) }
            "setPolicy" -> {
              val raw=call.argument<String>("policy") ?: throw IllegalArgumentException("Missing policy")
              val policy=JSONObject(raw)
              if(!policy.has("company_id") || !policy.has("policy_version") ||
                  !policy.has("speeding_kmh") || !policy.has("harsh_brake_ms2") || !policy.has("harsh_accel_ms2"))
                throw IllegalArgumentException("Invalid policy fields")
              val version=policy.getString("policy_version")
              val company=policy.get("company_id").toString()
              val old=runCatching { JSONObject(prefs.getString("policy", "{}") ?: "{}") }.getOrDefault(JSONObject())
              val unchanged=old.optString("policy_version")==version && old.optString("company_id")==company &&
                  old.toString()==policy.toString()
              if(!unchanged && !prefs.edit().putString("policy",raw).commit())
                throw IllegalStateException("Policy could not be persisted")
              // A running service reads the persisted policy on its next location callback.
              result.success(mapOf("changed" to !unchanged,"version" to version,"saved" to true))
            }
            "setLanguage" -> { val lang=call.argument<String>("language") ?: "en"; prefs.edit().putString("language",if(lang in listOf("ar","ur","en")) lang else "en").apply(); result.success(true) }
            "setAlertsEnabled" -> {
              val enabled=call.argument<Boolean>("enabled") ?: true
              if(!prefs.edit().putBoolean("alerts_enabled",enabled).commit())
                throw IllegalStateException("Safety notification preference could not be saved")
              result.success(true)
            }
            "networkStatus" -> {
              val cm=getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
              val caps=if(Build.VERSION.SDK_INT>=23) cm.getNetworkCapabilities(cm.activeNetwork) else null
              result.success(mapOf(
                "vpn_active" to (caps?.hasTransport(NetworkCapabilities.TRANSPORT_VPN)==true),
                "internet_capability" to (caps?.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)==true),
                "validated" to (caps?.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)==true)
              ))
            }
            "pushToken" -> {
              // Android's push address (Firebase Cloud Messaging) for driver_push.dart. The library is configured only when the build was given
              // the Firebase project's google-services.json (ops/android/prepare_firebase.py); without it this answers "not_configured" and the
              // app carries on as before. The listener runs on the main thread, so replying from it is allowed.
              try {
                com.google.firebase.messaging.FirebaseMessaging.getInstance().token.addOnCompleteListener { task ->
                  val address: String? = if(task.isSuccessful) task.result else null
                  result.success(mapOf("token" to address,"error" to (if(address!=null) null else (task.exception?.javaClass?.simpleName ?: "failed"))))
                }
              } catch(e:IllegalStateException) {
                result.success(mapOf("token" to null,"error" to "not_configured"))
              }
            }
            // Phone use while driving (December 2026): see phoneUseState below.
            "phoneUseState" -> result.success(phoneUseState())
            // in-vehicle buzzer / voice for what the app judges itself (the road's limit, phone use), 19 December 2026
            "inCabAlert" -> {
              val policy=runCatching { JSONObject(prefs.getString("policy","{}") ?: "{}") }.getOrDefault(JSONObject())
              val kind=call.argument<String>("kind") ?: ""
              val language=prefs.getString("language","en") ?: "en"
              if (call.argument<Boolean>("moment") == true) NuqatiInCabAlerts.moment(this,policy,language,kind,call.argument<Int>("limit_kmh"),call.argument<Boolean>("turn") == true)
              else NuqatiInCabAlerts.update(this,policy,language,kind,call.argument<Boolean>("active") == true,call.argument<Double>("speed_kmh") ?: 0.0)
              result.success(NuqatiInCabAlerts.sounds(policy,kind))
            }
            // where the road's own limit is known, the recorder's general speed rule is silent (23 December 2026)
            "roadRule" -> { NuqatiNativeTrackingService.roadRule(call.argument<Boolean>("judges") == true); result.success(true) }
            "inCabSay" -> {   // truck ban times (20 December 2026): the words come from the app
              val language=prefs.getString("language","en") ?: "en"
              val words=JSONObject(); (call.argument<Map<String,String>>("words") ?: emptyMap()).forEach { (k,v) -> words.put(k,v) }
              result.success(NuqatiInCabAlerts.announce(this,language,words))
            }
            "openUsageAccess" -> { startActivity(Intent(android.provider.Settings.ACTION_USAGE_ACCESS_SETTINGS)); result.success(true) }
            // The score for the home screen widget (driver_app/android_score_widget). No "json": signed out, the widget forgets it.
            "updateScoreWidget" -> { NuqatiScoreWidgetProvider.save(applicationContext, call.argument<String>("json")); result.success(true) }
            "isPowerSaveMode" -> { val power=getSystemService(Context.POWER_SERVICE) as PowerManager; result.success(power.isPowerSaveMode) }
            "openPowerSaveSettings" -> { startActivity(Intent(android.provider.Settings.ACTION_BATTERY_SAVER_SETTINGS)); result.success(true) }
            "clearPolicy" -> { prefs.edit().remove("policy").commit(); result.success(true) }
            "sdkInt" -> result.success(Build.VERSION.SDK_INT)
            "start" -> {
              if(checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)!=PackageManager.PERMISSION_GRANTED)
                throw SecurityException("Fine location permission required")
              if(prefs.getBoolean("privacy",false)) throw IllegalStateException("Privacy Mode enabled")
              val intent=Intent(this,NuqatiNativeTrackingService::class.java).apply { action=NuqatiNativeTrackingService.ACTION_START }
              androidx.core.content.ContextCompat.startForegroundService(this,intent)
              result.success(true)
            }
            "stop" -> {
              startService(Intent(this,NuqatiNativeTrackingService::class.java).apply { action=NuqatiNativeTrackingService.ACTION_STOP })
              result.success(true)
            }
            "privacyOn" -> {
              if(!prefs.getBoolean("privacy_approval_verified",false)) throw SecurityException("Server privacy approval required")
              if(NativeStore(this).activeTrip()!=null)
                throw IllegalStateException("Privacy Mode cannot be enabled during an active trip")
              prefs.edit().putBoolean("privacy",true).apply()
              startService(Intent(this,NuqatiNativeTrackingService::class.java).apply { action=NuqatiNativeTrackingService.ACTION_PRIVACY })
              result.success(true)
            }
            "privacyOff" -> { prefs.edit().putBoolean("privacy",false).putBoolean("privacy_approval_verified",false).commit(); result.success(true) }
            "authorizePrivacy" -> { prefs.edit().putBoolean("privacy_approval_verified",true).commit(); result.success(true) }
            // a crash the recorder found (NuqatiCrashJudge): the app has read it and answered, so it is not asked again
            "crashSeen" -> { prefs.edit().remove("crash_candidate").commit(); result.success(true) }
            "status" -> {
              val store=NativeStore(this)
              val trip=store.activeTrip()
              val db=store.readableDatabase
              val fixes=db.rawQuery("SELECT COUNT(*) FROM fixes",null).use { if(it.moveToFirst()) it.getInt(0) else 0 }
              val events=db.rawQuery("SELECT COUNT(*) FROM events",null).use { if(it.moveToFirst()) it.getInt(0) else 0 }
              val lastFix=db.rawQuery("SELECT MAX(at_ms) FROM fixes",null).use { if(it.moveToFirst()&&!it.isNull(0)) it.getLong(0) else null }
              val distance=if(trip!=null) db.rawQuery("SELECT distance_m FROM trips WHERE id=?",arrayOf(trip.toString())).use {if(it.moveToFirst())it.getDouble(0) else 0.0} else 0.0
              store.close()
              result.success(mapOf("last_position" to (prefs.getString("last_position","") ?: ""),"crash_candidate" to (prefs.getString("crash_candidate","") ?: ""),"active_trip_id" to trip,"stationary_since_ms" to (if (trip != null) prefs.getLong("stationary_since_ms",0L) else 0L),"trip_end_delay_s" to (NuqatiNativeTrackingService.TRIP_END_DELAY_MS/1000L),"fixes" to fixes,"events" to events,"last_fix_ms" to lastFix,"distance_m" to distance,"policy_version" to runCatching { JSONObject(prefs.getString("policy", "{}") ?: "{}").optString("policy_version") }.getOrDefault(""),"privacy" to prefs.getBoolean("privacy",false),"gps_state" to (prefs.getString("gps_state","unknown") ?: "unknown"),"gps_state_at" to prefs.getLong("gps_state_at",0L),"last_gps_callback_ms" to prefs.getLong("last_gps_callback_ms",0L),"last_accepted_fix_ms" to prefs.getLong("last_accepted_fix_ms",0L),"last_speed_kmh" to prefs.getFloat("last_speed_kmh",0f).toDouble(),"last_acceleration_ms2" to prefs.getFloat("last_acceleration_ms2",0f).toDouble(),"last_acceleration_valid" to prefs.getBoolean("last_acceleration_valid",false),"last_acceleration_at_ms" to prefs.getLong("last_acceleration_at_ms",0L),"alerts_enabled" to prefs.getBoolean("alerts_enabled",true),"last_accuracy_m" to prefs.getFloat("last_accuracy_m",0f).toDouble(),"gps_callback_count" to prefs.getLong("gps_callback_count",0L),"gps_provider_mode" to (prefs.getString("gps_provider_mode","none") ?: "none"),"last_callback_accuracy_m" to prefs.getFloat("last_callback_accuracy_m",-1f).toDouble(),"last_callback_provider" to (prefs.getString("last_callback_provider","unknown") ?: "unknown")))
            }
            else -> result.notImplemented()
          }
        } catch(e:Exception) { result.error("NATIVE_TRACKING",e.message,null) }
      }
    EventChannel(engine.dartExecutor.binaryMessenger, "nuqati/camera_activity")
      .setStreamHandler(object: EventChannel.StreamHandler {
        override fun onListen(arguments: Any?, events: EventChannel.EventSink?) {
          val manager=getSystemService(Context.CAMERA_SERVICE) as CameraManager
          val unavailable=mutableSetOf<String>()
          val callback=object: CameraManager.AvailabilityCallback() {
            override fun onCameraAvailable(id: String) { unavailable.remove(id); events?.success(unavailable.isNotEmpty()) }
            override fun onCameraUnavailable(id: String) { unavailable.add(id); events?.success(true) }
          }
          availability=callback
          manager.registerAvailabilityCallback(callback,Handler(mainLooper))
        }
        override fun onCancel(arguments: Any?) {
          val manager=getSystemService(Context.CAMERA_SERVICE) as CameraManager
          availability?.let { manager.unregisterAvailabilityCallback(it) }
          availability=null
        }
      })
  }
  override fun onDestroy() {
    screenReceiver?.let { unregisterReceiver(it) }
    screenReceiver=null
    val manager=getSystemService(Context.CAMERA_SERVICE) as CameraManager
    availability?.let { manager.unregisterAvailabilityCallback(it) }
    availability=null
    super.onDestroy()
  }
}
