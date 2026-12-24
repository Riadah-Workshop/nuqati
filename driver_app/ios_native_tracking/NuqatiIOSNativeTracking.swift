// iOS companion to Android's NuqatiNativeTrackingService.
// CoreLocation owns location sampling in the background; SQLite retains native
// trips/fixes/events until Flutter imports them using durable ID cursors.
// If iOS ends the app (memory, a crash, a restart of the phone), two location services ask it to start the app again in the background:
// significant-change updates and a fence around where the phone is parked. The recorder then resumes at once and begins the trip by
// itself. Whether iOS also does this after the driver swipes the app away depends on the iOS version (see docs/IOS.md, item 19).
import Foundation
import UIKit
import Flutter
import CoreLocation
import UserNotifications
import SQLite3
import CallKit
import CoreMotion
import WidgetKit
import Security
import Vision
import PassKit
import AVFoundation

// iOS does not show a notification that arrives while its app is open, unless the app's notification-center delegate agrees (willPresent).
// That is why a warning or a geofence alert posted while Nuqati was in front only appeared inside the app, never as a notification. The
// presenter asks iOS to show every notification as a banner with its sound and to keep it in the list, exactly as with the screen locked.
// The notification center has one delegate and the Flutter plugins may take it over, so the presenter remembers the one that was there,
// hands taps to it, and is installed again before the recorder posts anything and on every status call of the app.
final class NuqatiNotificationPresenter: NSObject, UNUserNotificationCenterDelegate {
    static let shared = NuqatiNotificationPresenter()
    private var previous: UNUserNotificationCenterDelegate?

    var isInstalled: Bool { UNUserNotificationCenter.current().delegate === self }

    func install() {
        let center = UNUserNotificationCenter.current()
        if center.delegate === self { return }
        previous = center.delegate
        center.delegate = self
    }

    func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification,
                                withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void) {
        if #available(iOS 14.0, *) { completionHandler([.banner, .list, .sound]) } else { completionHandler([.alert, .sound]) }
    }

    func userNotificationCenter(_ center: UNUserNotificationCenter, didReceive response: UNNotificationResponse,
                                withCompletionHandler completionHandler: @escaping () -> Void) {
        // A notification of the recorder carries nothing for the app: a tap only opens it. Any other one is handed to the delegate that was
        // here before (the notification plugin of the app), which knows what its payload means.
        if response.notification.request.content.userInfo["nuqati_native"] != nil { completionHandler(); return }
        guard let previous = previous,
              previous.responds(to: #selector(UNUserNotificationCenterDelegate.userNotificationCenter(_:didReceive:withCompletionHandler:))) else {
            completionHandler(); return
        }
        previous.userNotificationCenter?(center, didReceive: response, withCompletionHandler: completionHandler)
    }
}

final class NuqatiIOSNativeTracking: NSObject, CLLocationManagerDelegate {
    static let shared = NuqatiIOSNativeTracking()
    private let location = CLLocationManager()
    private let prefs = UserDefaults.standard
    private var channel: FlutterMethodChannel?
    private var database: OpaquePointer?
    private var lastValid: CLLocation?
    private var movementSince: Date?
    private var movementSamples = 0
    private var movementAnchor: CLLocation?
    private var movementDistance = 0.0
    private var confirmedMovingSegments = 0
    // The moments the countdown to the end of the trip runs from. They are kept on disk as well (persistStopTimes): an app that was closed
    // and opened again goes on counting from the same moment, it does not start a whole new delay.
    private var stationarySince: Date? { didSet { if oldValue != stationarySince { persistStopTimes() } } }
    private var lastAcceleration = 0.0
    private var accelerationValid = false
    private var lastAccelerationAt: Date?
    private var lastCallback: Date?
    private var lastAccepted: Date?
    private var lastSpeedKmh = 0.0
    private var lastEventTimes: [String: Date] = [:]
    // Harsh events are judged over about two seconds of good fixes, not one pair (December 2026). One GPS speed reading that jumps
    // (a bridge, a tunnel exit, tall buildings) used to be enough for "harsh braking"; see windowChange.
    private struct MotionPoint { let at: Date; let speed: Double; let course: Double; let courseGood: Bool }
    private var motionHistory: [MotionPoint] = []
    private var drivingSince: Date?
    private var slowSince: Date?
    // The motion sensors as a second witness (company setting phase4.motion_sensor_check, off by default). They can only drop an
    // event the GPS raised, never add one, and when they give nothing the GPS decides alone.
    private let motionManager = CMMotionManager()
    private let motionQueue: OperationQueue = { let queue = OperationQueue(); queue.maxConcurrentOperationCount = 1; return queue }()
    private let motionLock = NSLock()
    private var motionSamples: [(t: Double, x: Double, y: Double, z: Double)] = []
    private var motionVetoes = 0
    private var lastMotionFelt = -1.0
    // Phone use while driving (December 2026). iOS tells an app nothing about other apps or the keyboard, so "phone text" is judged
    // from what can be known: the screen is unlocked and the phone is being held and moved. A phone in a holder turns with the
    // vehicle (about the vertical) but hardly tips; a phone in a hand tips all the time. tiltSamples keeps how fast the phone tips
    // (rad/s, the rotation that is NOT about the vertical). The sensors run for this only while the app asks (phoneUseState).
    private var tiltSamples: [(t: Double, r: Double)] = []
    private var phoneUseWantedUntil = 0.0

    // Crash detection (December 2026, company setting phase4.crash_detection: off, trial or on). During a trip the accelerometer is
    // read 50 times a second; NuqatiCrashJudge decides with three witnesses (a hard jolt, the speed falling to a stop, the phone lying
    // still), the same rule as on Android. A crash found is kept in "nuqati_crash_candidate" for the app, which asks the driver
    // "Are you OK?" (on trial it records it without a word). With "on" a notification with sound is shown at once.
    private let crashJudge = NuqatiCrashJudge()
    private let crashLock = NSLock()
    private let crashQueue: OperationQueue = { let queue = OperationQueue(); queue.maxConcurrentOperationCount = 1; return queue }()
    private var crashWatching = false
    private var crashLat = 0.0
    private var crashLon = 0.0

    private func crashMode() -> String { (policy()["phase4"] as? [String: Any])?["crash_detection"] as? String ?? "trial" }

    private func setCrashWatch(_ wanted: Bool) {
        if wanted == crashWatching { return }
        if !wanted {
            motionManager.stopAccelerometerUpdates()
            crashWatching = false
            crashLock.lock(); crashJudge.reset(); crashLock.unlock()
            return
        }
        guard motionManager.isAccelerometerAvailable else { return }
        motionManager.accelerometerUpdateInterval = 0.02
        motionManager.startAccelerometerUpdates(to: crashQueue) { [weak self] data, _ in
            guard let self = self, let a = data?.acceleration else { return }
            let g = (a.x * a.x + a.y * a.y + a.z * a.z).squareRoot()
            self.crashLock.lock()
            let found = self.crashJudge.accel(at: ProcessInfo.processInfo.systemUptime, g: g)
            let snapshot = (impact: self.crashJudge.impactAt, peak: self.crashJudge.peakG, before: self.crashJudge.speedBeforeKmh)
            if found { self.crashJudge.reset() }
            self.crashLock.unlock()
            if found { DispatchQueue.main.async { self.crashFound(impactAt: snapshot.impact, peakG: snapshot.peak, speedBefore: snapshot.before) } }
        }
        crashWatching = true
    }

    private func crashFound(impactAt: Double, peakG: Double, speedBefore: Double) {
        let mode = crashMode()
        let atMs = Int((Date().timeIntervalSince1970 - (ProcessInfo.processInfo.systemUptime - impactAt)) * 1000)
        let candidate: [String: Any] = ["id": Int(Date().timeIntervalSince1970 * 1000), "at_ms": atMs, "peak_g": peakG,
                                        "speed_before_kmh": speedBefore, "latitude": crashLat, "longitude": crashLon, "mode": mode]
        if let data = try? JSONSerialization.data(withJSONObject: candidate), let text = String(data: data, encoding: .utf8) {
            prefs.set(text, forKey: "nuqati_crash_candidate")
        }
        guard mode == "on" else { return }
        let language = prefs.string(forKey: "nuqati_language") ?? "en"
        let titles = ["en": "Are you OK?", "ar": "هل أنت بخير؟", "ur": "کیا آپ ٹھیک ہیں؟"]
        let bodies = ["en": "Nuqati felt a hard impact. Open the app to answer within 30 seconds.",
                      "ar": "رصد نقاطي صدمة قوية. افتح التطبيق للرد خلال 30 ثانية.",
                      "ur": "نقاطی نے زوردار جھٹکا محسوس کیا۔ 30 سیکنڈ میں جواب دیں۔"]
        let content = UNMutableNotificationContent()
        content.title = titles[language] ?? titles["en"]!
        content.body = bodies[language] ?? bodies["en"]!
        content.sound = .default
        deliver(content, identifier: "nuqati-crash-check")
    }

    private func setMotionWitness(_ asked: Bool) {
        let wanted = asked || Date().timeIntervalSince1970 < phoneUseWantedUntil
        if wanted == motionManager.isDeviceMotionActive { return }
        if !wanted {
            motionManager.stopDeviceMotionUpdates()
            motionLock.lock(); motionSamples.removeAll(); tiltSamples.removeAll(); motionLock.unlock()
            return
        }
        guard motionManager.isDeviceMotionAvailable else { return }
        motionManager.deviceMotionUpdateInterval = 0.1
        motionManager.startDeviceMotionUpdates(to: motionQueue) { [weak self] motion, _ in
            guard let self = self, let motion = motion else { return }
            // What the phone feels without gravity, and of that only the part across gravity: a vehicle brakes, speeds up and turns
            // in the horizontal plane however the phone is mounted. In m/s2.
            let a = motion.userAcceleration, g = motion.gravity
            let along = a.x * g.x + a.y * g.y + a.z * g.z
            let sample = (t: Date().timeIntervalSince1970, x: (a.x - along * g.x) * 9.81, y: (a.y - along * g.y) * 9.81, z: (a.z - along * g.z) * 9.81)
            // how fast the phone tips: its rotation without the part about the vertical (which is the vehicle turning)
            let w = motion.rotationRate
            let about = w.x * g.x + w.y * g.y + w.z * g.z
            let tx = w.x - about * g.x, ty = w.y - about * g.y, tz = w.z - about * g.z
            let tilt = (t: sample.t, r: (tx * tx + ty * ty + tz * tz).squareRoot())
            self.motionLock.lock()
            self.motionSamples.append(sample)
            if self.motionSamples.count > 80 { self.motionSamples.removeFirst(self.motionSamples.count - 80) }
            self.tiltSamples.append(tilt)
            if self.tiltSamples.count > 80 { self.tiltSamples.removeFirst(self.tiltSamples.count - 80) }
            self.motionLock.unlock()
        }
    }

    /// true when the phone was being held and moved in the five seconds before `at`: at least 25 readings, and in three of every
    /// ten of them the phone tipped faster than 0.3 rad/s (about 17 degrees a second). Road vibration in a holder stays well under.
    static func phoneHandled(_ samples: [(t: Double, r: Double)], at: Double) -> Bool {
        let recent = samples.filter { $0.t > at - 5 && $0.t <= at }
        if recent.count < 25 { return false }
        let moving = recent.filter { $0.r > 0.3 }.count
        return Double(moving) >= Double(recent.count) * 0.3
    }

    /// What the sensors felt (m/s2) in the four seconds before `at`: the largest of the one-second averages of the horizontal
    /// acceleration. Averaging over a second removes road vibration. nil when fewer than two of the seconds have five samples.
    static func motionWitness(_ samples: [(t: Double, x: Double, y: Double, z: Double)], at: Double) -> Double? {
        var best = 0.0, seconds = 0
        for bucket in 0..<4 {
            let from = at - Double(bucket + 1), to = at - Double(bucket)
            let inside = samples.filter { $0.t > from && $0.t <= to }
            if inside.count < 5 { continue }
            let n = Double(inside.count)
            let x: Double = inside.reduce(0.0) { $0 + $1.x } / n
            let y: Double = inside.reduce(0.0) { $0 + $1.y } / n
            let z: Double = inside.reduce(0.0) { $0 + $1.z } / n
            best = max(best, (x * x + y * y + z * z).squareRoot())
            seconds += 1
        }
        return seconds >= 2 ? best : nil
    }

    /// false only when the check is on, the sensors answered, and they felt less than half of `limit`.
    private func sensorsAgree(_ limit: Double, from p: [String: Any]) -> Bool {
        guard (p["phase4"] as? [String: Any])?["motion_sensor_check"] as? Bool == true else { return true }
        motionLock.lock(); let samples = motionSamples; motionLock.unlock()
        guard let felt = NuqatiIOSNativeTracking.motionWitness(samples, at: Date().timeIntervalSince1970) else { lastMotionFelt = -1; return true }
        lastMotionFelt = felt
        if felt >= 0.5 * limit { return true }
        motionVetoes += 1
        return false
    }

    private func resetEventWindow() { motionHistory.removeAll(); drivingSince = nil; slowSince = nil; lastEventTimes.removeAll() }

    /// The change of a value over the last two seconds or so of `points` (oldest first): speed in m/s, or the course in degrees with
    /// `angular`. The window starts at the newest point that is at least `minSeconds` old and is refused when that is more than
    /// `maxSeconds` back. It is also refused when the change is really one jump: with two or more steps inside the window, no step may
    /// go against the change (beyond `slack`) or carry more than four fifths of it. The Android recorder and the server use this rule.
    static func windowChange(_ points: [(t: Double, v: Double)], angular: Bool = false,
                             minSeconds: Double = 1.8, maxSeconds: Double = 4.5) -> (change: Double, seconds: Double)? {
        guard let end = points.last, let base = points.lastIndex(where: { end.t - $0.t >= minSeconds }) else { return nil }
        let seconds = end.t - points[base].t
        guard seconds <= maxSeconds else { return nil }
        var steps: [Double] = []
        for i in (base + 1)..<points.count {
            var step = points[i].v - points[i - 1].v
            if angular { step = (step + 540).truncatingRemainder(dividingBy: 360) - 180 }
            steps.append(step)
        }
        let total = steps.reduce(0, +)
        let slack = angular ? 3.0 : 0.5
        if steps.count > 1 {
            for step in steps {
                if step * total < 0 && abs(step) > slack { return nil }
                if abs(step) > 0.8 * abs(total) { return nil }
            }
        }
        return (change: total, seconds: seconds)
    }
    private var speedingStarted = false
    // The owner, 23 December 2026: where the road's own limit is known and the company judges by it, the general speed rule is
    // silent. The app says so every few seconds ("roadRule"); not told for 15 s, the general rule applies again.
    private var roadJudgesUntil = Date.distantPast
    private var aggressiveStarted = false
    private var lastGpsState = "waiting"
    private var distance = 0.0
    private var lastStepSeconds = 0.0   // time between the last two accepted fixes (shown in the app's diagnostics)
    private let endDelay: TimeInterval = 240
    // The last time an accepted fix showed the vehicle moving (5 km/h or more). The trip ends endDelay after it, by the clock, so a phone
    // whose fixes are all thrown away (inside a building, a basement, a tunnel) still ends its trip.
    private var lastMovingAt: Date? { didSet { if oldValue != lastMovingAt { persistStopTimes() } } }
    private var persistedMovingMs = 0
    private var watchdog: Timer?
    private var oldAlertsClearedAt = Date.distantPast
    // True from startTracking() to stopTracking(): the notice "the recorder stopped" only makes sense while the recorder is meant to run.
    private var tracking = false
    private let stoppedNoticeId = "nuqati-recorder-stopped"
    private var stoppedNoticeSetAt = Date.distantPast
    private var tripNoticeCount = 0
    private var settingsCheckedAt = Date.distantPast
    // What the driver's notification setting is, and what happened to the last warning (shown in the app's diagnostics).
    private var notificationAuth = "unknown"
    private var lastAlertError: String?
    private var lastEventId = 0
    private var lastEventKind = ""
    private var lastEventEmittedAt: Date?
    // The last few warnings (number, kind, time). The app shows every one it has not shown yet, so a braking warning is not lost
    // when a cornering warning follows it a second later.
    private var recentEvents: [(id: Int, kind: String, at: Date)] = []
    // The highest values seen during the trip, with the limits in force: the diagnostics show whether a drive reached them.
    private var peakBrake = 0.0
    private var peakAccel = 0.0
    private var peakSpeedKmh = 0.0
    // Starting by itself. launchedBySystem: this run of the app was begun by iOS for a location event (the driver did not open it).
    private var launchedBySystem = false
    private let wakeRegionId = "nuqati-wake-fence"
    // A second, wider circle around the same place. Apple's engineers say a circle under a few hundred metres may be reported late or not
    // at all where the phone only has mobile-network positions; the wide one is the backup.
    private let wideRegionId = "nuqati-wake-fence-wide"
    // What Apple offers since iOS 17/18 to keep an app receiving locations and to start it again after it was ended: a background
    // activity session, the live-updates stream and a service session. Kept as Any because the types do not exist before iOS 17/18.
    private var backgroundSession: Any?
    private var serviceSession: Any?
    private var liveTask: Any?
    private var fenceCenter: CLLocation?
    private var fenceSetAt = Date.distantPast
    private var fenceError: String?
    // Geofences from the company policy: inside or not at the last accurate fix, and the last crossing (shown by the app while it is open).
    private var zoneInside: [String: Bool] = [:]
    private var lastZoneSeq: Int { prefs.integer(forKey: "nuqati_zone_seq") }
    private var lastZoneName = ""
    private var lastZoneInside = false
    private var lastZoneLimitKmh = 0.0
    private var lastZoneAt: Date?
    // Why a crossing was or was not announced, and how often the zones were really checked: shown in the app's diagnostics, so a missing
    // notification can be explained from the phone (no accurate fix, not driving, notifications off) instead of guessed.
    private var lastDrivingAt: Date?
    private var zoneCrossings = 0
    private var lastZoneNote = ""
    private var lastCrossingName = ""
    private var lastCrossingInside = false
    private var zoneEvaluatedAt: Date?
    private var zoneSkippedAccuracy = 0
    private var zoneStateLoaded = false
    private var zoneStateSavedAt = Date.distantPast

    private var driverId: Int { prefs.integer(forKey: "nuqati_driver_id") }
    private var companyId: Int { prefs.integer(forKey: "nuqati_company_id") }
    private var vehicleId: Int { prefs.integer(forKey: "nuqati_vehicle_id") }
    private var activeTrip: Int { prefs.integer(forKey: "nuqati_active_trip_id") }
    private var privacy: Bool { prefs.bool(forKey: "nuqati_privacy") }

    private override init() {
        super.init()
        location.delegate = self
        location.activityType = .automotiveNavigation
        location.desiredAccuracy = kCLLocationAccuracyBest
        location.distanceFilter = kCLDistanceFilterNone
        location.pausesLocationUpdatesAutomatically = false
        openStore()
        NotificationCenter.default.addObserver(self, selector: #selector(powerStateChanged), name: .NSProcessInfoPowerStateDidChange, object: nil)
        if activeTrip != 0 {
            distance = (query("SELECT distance_m FROM trips WHERE id=?", [activeTrip]).first?["distance_m"] as? Double) ?? 0
            let stoppedMs = prefs.integer(forKey: "nuqati_stationary_since_ms")
            if stoppedMs > 0 { stationarySince = Date(timeIntervalSince1970: Double(stoppedMs) / 1000) }
            let movingMs = prefs.integer(forKey: "nuqati_last_moving_ms")
            if movingMs > 0 { lastMovingAt = Date(timeIntervalSince1970: Double(movingMs) / 1000); persistedMovingMs = movingMs }
        }
    }

    // Writes the two moments above to disk. The last-moving moment moves every second while driving, so it is written at most every
    // 5 seconds (the countdown is 240 s: a 5 s difference does not matter). With no open trip both are removed.
    private func persistStopTimes() {
        guard activeTrip != 0 else {
            prefs.removeObject(forKey: "nuqati_stationary_since_ms")
            prefs.removeObject(forKey: "nuqati_last_moving_ms")
            persistedMovingMs = 0
            return
        }
        if let since = stationarySince {
            prefs.set(Int(since.timeIntervalSince1970 * 1000), forKey: "nuqati_stationary_since_ms")
        } else {
            prefs.removeObject(forKey: "nuqati_stationary_since_ms")
        }
        if let moving = lastMovingAt {
            let ms = Int(moving.timeIntervalSince1970 * 1000)
            if abs(ms - persistedMovingMs) >= 5000 { prefs.set(ms, forKey: "nuqati_last_moving_ms"); persistedMovingMs = ms }
        } else {
            prefs.removeObject(forKey: "nuqati_last_moving_ms")
            persistedMovingMs = 0
        }
    }

    // Notifications from the server (APNs). AppDelegate passes on what iOS answers when the app asks for this phone's address.
    private var pushToken: String?
    private var pushError: String?

    func pushRegistered(_ deviceToken: Data) {
        pushToken = deviceToken.map { String(format: "%02x", $0) }.joined()
        pushError = nil
    }

    func pushFailed(_ error: Error) {
        pushToken = nil
        pushError = "\((error as NSError).domain) \((error as NSError).code)"
    }

    func install(messenger: FlutterBinaryMessenger) {
        NuqatiNotificationPresenter.shared.install()
        // iOS gives apps no way to see that another app uses the camera; it does report calls (phone, FaceTime, WhatsApp and other
        // call apps). The app warns and records an active call above the company's speed on the same channel Android uses for the camera.
        FlutterEventChannel(name: "nuqati/camera_activity", binaryMessenger: messenger).setStreamHandler(NuqatiCallObserver.shared)
        channel = FlutterMethodChannel(name: "nuqati/native_tracking", binaryMessenger: messenger)
        channel?.setMethodCallHandler { [weak self] call, reply in
            guard let self = self else { reply(FlutterError(code: "NATIVE_UNAVAILABLE", message: nil, details: nil)); return }
            self.onMethod(call, reply: reply)
        }
        // Restarts only after the app itself launches or iOS delivers a permitted location wakeup.
        resumeIfOwned()
        refreshNotificationSettings()
        startWatchdog()
        if activeTrip == 0 { clearStoppedNotice() }
    }

    // Called by the app delegate as soon as the app starts, before any screen or Flutter engine exists. When iOS starts the app in the
    // background for a location event (the trip of a closed app begins), nothing else would run: the screen is never created, so install()
    // is never called. The recorder takes its place here, resumes the location updates, and begins the trip once the vehicle moves.
    func launched(byLocationEvent: Bool) {
        NuqatiNotificationPresenter.shared.install()
        // Apple's engineers say the location key is not present on every launch iOS makes by itself: an app that starts in the
        // background was not opened by the driver, whatever the key says.
        let inBackground = UIApplication.shared.applicationState == .background
        launchedBySystem = inBackground || (byLocationEvent && UIApplication.shared.applicationState != .active)
        if launchedBySystem { noteWake(byLocationEvent ? "relaunch" : "relaunch_no_key") }
        resumeIfOwned()
        refreshNotificationSettings()
        startWatchdog()
        if activeTrip == 0 { clearStoppedNotice() }
    }

    private func resumeIfOwned() {
        if driverId > 0 && companyId > 0 && vehicleId > 0 && !privacy { startTracking() }
    }

    private func startWatchdog() {
        guard watchdog == nil else { return }
        let timer = Timer(timeInterval: 5, repeats: true) { [weak self] _ in self?.tick() }
        RunLoop.main.add(timer, forMode: .common)
        watchdog = timer
    }

    // What woke the app, kept so the diagnostics can show whether iOS starts it again (and how often).
    private func noteWake(_ source: String) {
        prefs.set(Int(Date().timeIntervalSince1970 * 1000), forKey: "nuqati_last_wake_ms")
        prefs.set(source, forKey: "nuqati_last_wake_source")
        prefs.set(prefs.integer(forKey: "nuqati_wake_count") + 1, forKey: "nuqati_wake_count")
    }

    // Every 5 seconds, with the app in the foreground or (through the location background mode) in the background.
    private func tick() {
        checkTripEnd()
        refreshStoppedNotice()
        if Date().timeIntervalSince(settingsCheckedAt) >= 60 { refreshNotificationSettings() }
        if Date().timeIntervalSince(oldAlertsClearedAt) >= 300 { clearOldAlerts() }
    }

    // The owner, 16 December 2026: the driving alerts leave the phone's notifications two hours after they came, so the screen is not
    // flooded. Only the alerts: the recorder's own (marked nuqati_native) and the app's safety and trip alerts (Flutter ids 2300-2499,
    // 2700, 2800-2899, 73429-73431); company messages, maintenance reminders and the "recording stopped" warning stay.
    static let alertLifetime: TimeInterval = 2 * 60 * 60
    static func clearsAfterTwoHours(identifier: String, native: Bool) -> Bool {
        if identifier == "nuqati-recorder-stopped" || identifier == "nuqati-crash-check" { return false }
        if native { return true }
        guard let id = Int(identifier) else { return false }
        return (2300...2499).contains(id) || id == 2700 || (2800...2899).contains(id) || (73429...73431).contains(id)
    }

    func clearOldAlerts() {
        oldAlertsClearedAt = Date()
        let center = UNUserNotificationCenter.current()
        center.getDeliveredNotifications { delivered in
            let limit = Date().addingTimeInterval(-NuqatiIOSNativeTracking.alertLifetime)
            let old = delivered.filter { n in
                n.date < limit && NuqatiIOSNativeTracking.clearsAfterTwoHours(identifier: n.request.identifier,
                                                                             native: n.request.content.userInfo["nuqati_native"] as? Bool == true)
            }.map { $0.request.identifier }
            if !old.isEmpty { center.removeDeliveredNotifications(withIdentifiers: old) }
        }
    }

    // A trip normally ends from the accepted fixes: stopped for endDelay. Indoors the fixes are too inaccurate and are thrown away, and
    // nothing ran that rule again after the last good fix: the countdown in the app reached 0 and the trip stayed open for ever. This
    // runs on the clock instead, whether or not any fix arrives.
    private func checkTripEnd(now: Date = Date()) {
        guard activeTrip != 0 else { return }
        if lastMovingAt == nil { lastMovingAt = now }   // a trip left open by a restart gets a whole delay before it is closed
        // The trip ended endDelay after the vehicle stopped, even if this runs much later (the app was closed and opened again).
        if let since = stationarySince, now.timeIntervalSince(since) >= endDelay { endTrip(at: since.addingTimeInterval(endDelay)); return }
        if let moving = lastMovingAt, now.timeIntervalSince(moving) >= endDelay { endTrip(at: moving.addingTimeInterval(endDelay)) }
    }

    // When the trip will end if nothing moves: from the first accepted stopped fix, or, when no usable fix has come for 20 seconds, from
    // the last moment the vehicle was seen moving. The app shows the countdown from this.
    private func idleSince(now: Date = Date()) -> Date? {
        if let since = stationarySince { return since }
        guard activeTrip != 0, let moving = lastMovingAt else { return nil }
        if let accepted = lastAccepted, now.timeIntervalSince(accepted) <= 20 { return nil }
        return moving
    }

    private func refreshNotificationSettings() {
        settingsCheckedAt = Date()
        UNUserNotificationCenter.current().getNotificationSettings { [weak self] settings in
            let name: String
            switch settings.authorizationStatus {
            case .notDetermined: name = "not_asked"
            case .denied: name = "denied"
            case .authorized: name = "allowed"
            case .provisional: name = "provisional"
            default: name = "other"
            }
            DispatchQueue.main.async { self?.notificationAuth = name }
        }
    }

    private func onMethod(_ call: FlutterMethodCall, reply: @escaping FlutterResult) {
        let args = call.arguments as? [String: Any] ?? [:]
        switch call.method {
        case "setRecordingOwner":
            guard let d = args["driver_id"] as? Int, let c = args["company_id"] as? Int,
                  let v = args["vehicle_id"] as? Int, d > 0, c > 0, v > 0 else {
                reply(FlutterError(code: "OWNER_REQUIRED", message: "Assigned driver and vehicle required", details: nil)); return
            }
            if activeTrip != 0 && (driverId != d || companyId != c || vehicleId != v) {
                reply(FlutterError(code: "ACTIVE_TRIP", message: "Cannot change driver during a trip", details: nil)); return
            }
            prefs.set(d, forKey: "nuqati_driver_id"); prefs.set(c, forKey: "nuqati_company_id"); prefs.set(v, forKey: "nuqati_vehicle_id")
            reply(true)
        case "clearRecordingOwner":
            if activeTrip != 0 { reply(FlutterError(code: "ACTIVE_TRIP", message: "Finish active trip first", details: nil)); return }
            stopTracking()
            for key in ["nuqati_driver_id", "nuqati_company_id", "nuqati_vehicle_id"] { prefs.removeObject(forKey: key) }
            reply(true)
        case "setPolicy":
            guard let raw = args["policy"] as? String,
                  let data = raw.data(using: .utf8),
                  let dictionary = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
                  dictionary["speeding_kmh"] is NSNumber,
                  dictionary["harsh_accel_ms2"] is NSNumber,
                  dictionary["harsh_brake_ms2"] is NSNumber,
                  let ownerCompany = dictionary["company_id"] as? Int,
                  ownerCompany == companyId else {
                reply(FlutterError(code: "BAD_POLICY", message: "Invalid or unrelated company policy", details: nil)); return
            }
            prefs.set(raw, forKey: "nuqati_policy")
            reply(["saved": true, "changed": true, "version": dictionary["policy_version"] ?? ""])
        case "clearPolicy": prefs.removeObject(forKey: "nuqati_policy"); reply(true)
        case "setAlertsEnabled": prefs.set(args["enabled"] as? Bool ?? true, forKey: "nuqati_alerts"); reply(true)
        case "setLanguage": prefs.set(args["language"] as? String ?? "en", forKey: "nuqati_language"); reply(true)
        case "isPowerSaveMode": reply(ProcessInfo.processInfo.isLowPowerModeEnabled)
        case "addWalletCard":
            // The driver's Apple Wallet card (the server signs it: backend/app/wallet_card_logic.py). Shows Apple's own "Add" sheet;
            // a card that is already in Wallet is replaced by the new one. Nothing is added without the driver pressing Add.
            guard PKAddPassesViewController.canAddPasses() else { reply("unavailable"); return }
            guard let typed = args["data"] as? FlutterStandardTypedData, let card = try? PKPass(data: typed.data),
                  let sheet = PKAddPassesViewController(pass: card) else { reply("invalid"); return }
            let scenes = UIApplication.shared.connectedScenes.compactMap { $0 as? UIWindowScene }
            let scene = scenes.first { $0.activationState == .foregroundActive } ?? scenes.first
            var top = scene?.windows.first { $0.isKeyWindow }?.rootViewController ?? scene?.windows.first?.rootViewController
            while let next = top?.presentedViewController { top = next }
            guard let host = top else { reply("unavailable"); return }
            host.present(sheet, animated: true) { reply("shown") }
        case "updateScoreWidget":
            // The score for the Home Screen and Lock Screen widgets (driver_app/ios_score_widget). The app and the widget share one
            // keychain group, "<team>.<bundle id>.widget"; the widget only reads. No "json": signed out, so the widget forgets it.
            let prefix = Bundle.main.object(forInfoDictionaryKey: "NuqatiAppIdentifierPrefix") as? String ?? ""
            let item: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: "nuqati.score.widget",
                                       kSecAttrAccount as String: "score",
                                       kSecAttrAccessGroup as String: prefix + (Bundle.main.bundleIdentifier ?? "") + ".widget"]
            SecItemDelete(item as CFDictionary)
            var stored = true
            if let text = args["json"] as? String, !text.isEmpty, let data = text.data(using: .utf8) {
                var add = item
                add[kSecValueData as String] = data
                // readable while the phone is locked (the Lock Screen gauge), never copied to another device
                add[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
                stored = SecItemAdd(add as CFDictionary, nil) == errSecSuccess
            }
            WidgetCenter.shared.reloadAllTimelines()
            reply(stored)
        case "inCabAlert":   // buzzer / voice for what the app judges itself: the road's limit, phone use (19 December 2026)
            let p = policy(), kind = args["kind"] as? String ?? "", language = prefs.string(forKey: "nuqati_language") ?? "en"
            if prefs.object(forKey: "nuqati_alerts") as? Bool != false {
                if args["moment"] as? Bool == true { NuqatiInCabAlerts.shared.moment(policy: p, language: language, kind: kind, limitKmh: (args["limit_kmh"] as? NSNumber)?.intValue, turn: args["turn"] as? Bool == true) }
                else { NuqatiInCabAlerts.shared.update(policy: p, language: language, kind: kind, active: args["active"] as? Bool == true,
                                                        speedKmh: (args["speed_kmh"] as? NSNumber)?.doubleValue ?? 0) }
            }
            reply(NuqatiInCabAlerts.settings(p, kind) != nil)
        case "roadRule":   // where the road's own limit is known, the general speed rule is silent (23 December 2026)
            roadJudgesUntil = args["judges"] as? Bool == true ? Date().addingTimeInterval(15) : .distantPast
            reply(true)
        case "inCabSay":   // truck ban times (20 December 2026): buzzer and the app's own words
            let language = prefs.string(forKey: "nuqati_language") ?? "en"
            var said = false
            if prefs.object(forKey: "nuqati_alerts") as? Bool != false {
                said = NuqatiInCabAlerts.shared.announce(language: language, words: args["words"] as? [String: Any] ?? [:])
            }
            reply(said)
        case "phoneUseState":
            // Asked by the app about every two seconds while a trip is above the company's speed. Keeps the motion sensors on for
            // twenty more seconds, so they stop by themselves when the app stops asking.
            let now = Date().timeIntervalSince1970
            phoneUseWantedUntil = now + 20
            setMotionWitness((policy()["phase4"] as? [String: Any])?["motion_sensor_check"] as? Bool == true)
            motionLock.lock(); let tilt = tiltSamples; motionLock.unlock()
            reply(["call": NuqatiCallObserver.shared.isCallActive,
                   "unlocked": UIApplication.shared.isProtectedDataAvailable,
                   "handled": NuqatiIOSNativeTracking.phoneHandled(tilt, at: now)])
        case "pushToken":
            // The address Apple gave this phone for notifications (hexadecimal), or nothing yet: iOS delivers it a moment after launch.
            // Asking again here is harmless, and gives a phone that failed once (no network at launch) another try.
            if pushToken == nil { UIApplication.shared.registerForRemoteNotifications() }
            let token: Any = pushToken.map { $0 as Any } ?? NSNull()   // nothing is sent to Dart as null, not as a missing key
            let problem: Any = pushError.map { $0 as Any } ?? NSNull()
            reply(["token": token, "error": problem])
        case "openPowerSaveSettings": reply(false) // iOS has no app-accessible Low Power Mode settings deep link (Dart opens the Nuqati page of Settings instead).
        case "start":
            guard !privacy, driverId > 0, vehicleId > 0 else {
                reply(FlutterError(code: "TRACKING_UNAVAILABLE", message: "Sign in and disable Privacy Mode first", details: nil)); return
            }
            startTracking(); reply(true)
        case "stop": stopTracking(); reply(true)
        case "authorizePrivacy": prefs.set(true, forKey: "nuqati_privacy_approved"); reply(true)
        case "privacyOn":
            guard prefs.bool(forKey: "nuqati_privacy_approved") else {
                reply(FlutterError(code: "PRIVACY_NOT_APPROVED", message: "Server privacy approval required", details: nil)); return
            }
            guard activeTrip == 0 else {
                reply(FlutterError(code: "ACTIVE_TRIP", message: "Cannot enable Privacy Mode during a trip", details: nil)); return
            }
            prefs.set(true, forKey: "nuqati_privacy"); stopTracking(); reply(true)
        case "privacyOff":
            prefs.set(false, forKey: "nuqati_privacy")
            prefs.set(false, forKey: "nuqati_privacy_approved")
            startTracking(); reply(true)
        case "status": reply(status())
        // 18 December 2026: the driver's licence, Iqama or registration read on the phone (Arabic and English); the server checks it
        case "readText":
            guard let bytes = (call.arguments as? FlutterStandardTypedData)?.data else { reply(""); return }
            NuqatiCardReader.read(bytes) { text in DispatchQueue.main.async { reply(text) } }
        case "clearOldAlerts": clearOldAlerts(); reply(true)
        // a crash the recorder found (NuqatiCrashJudge): the app has read it and answered, so it is not asked again
        case "crashSeen": prefs.removeObject(forKey: "nuqati_crash_candidate"); reply(true)
        case "eventCounts":
            let id = args["trip_id"] as? Int ?? 0
            reply(query("SELECT kind AS event_type,COUNT(*) AS total FROM events WHERE trip_id=? GROUP BY kind", [id]))
        case "getRecords":
            let fixCursor = max(0, args["after_fix_id"] as? Int ?? 0)
            let eventCursor = max(0, args["after_event_id"] as? Int ?? 0)
            reply([
                "trips": query("SELECT * FROM trips ORDER BY id DESC LIMIT 2000"),
                "fixes": query("SELECT * FROM fixes WHERE id>? ORDER BY id LIMIT 300", [fixCursor]),
                "events": query("SELECT * FROM events WHERE id>? ORDER BY id LIMIT 300", [eventCursor])
            ])
        default: reply(FlutterMethodNotImplemented)
        }
    }

    private func startTracking() {
        guard !privacy && driverId > 0 && companyId > 0 && vehicleId > 0 else { return }
        // CLLocationManager requires authorization and background location mode.
        location.requestAlwaysAuthorization()
        tracking = true
        if CLLocationManager.locationServicesEnabled() {
            location.allowsBackgroundLocationUpdates = true
            location.showsBackgroundLocationIndicator = true
            location.startUpdatingLocation()
            // If iOS ends the app, this service starts it again (about every 500 m the phone moves). The parked-phone fence below is
            // the faster of the two. Both need "Always" location access.
            if CLLocationManager.significantLocationChangeMonitoringAvailable() { location.startMonitoringSignificantLocationChanges() }
            // Arrivals and departures as iOS itself sees them: one more service that starts an ended app (leaving the parking place).
            location.startMonitoringVisits()
            holdSessions()
        }
    }

    // iOS 17 and later. Apple's guidance for an app that must go on after it was ended: hold a background activity session and the
    // live-updates stream, and create both again at every start of the app (also a start in the background, which "rejoins" the session
    // that was begun while the app was open); iOS then starts the app again when there are updates. iOS 18 adds the service session,
    // which states that the app needs "Always" location although no screen is open. The fixes themselves still come from the location
    // manager above: the stream is only read so that iOS keeps it (and the app) alive, and the time of its last update is kept for the
    // diagnostics. Whether this also brings back an app the driver swiped away differs by iOS version; the diagnostics show it.
    private func holdSessions() {
        if #available(iOS 17.0, *) {
            if backgroundSession == nil { backgroundSession = CLBackgroundActivitySession() }
            if liveTask == nil {
                liveTask = Task {
                    do {
                        for try await update in CLLocationUpdate.liveUpdates(.automotiveNavigation) {
                            if Task.isCancelled { break }
                            if update.location != nil {
                                UserDefaults.standard.set(Int(Date().timeIntervalSince1970), forKey: "nuqati_live_update_s")
                            }
                        }
                    } catch {
                        UserDefaults.standard.set("\((error as NSError).domain) \((error as NSError).code)", forKey: "nuqati_live_update_error")
                    }
                }
            }
        }
        if #available(iOS 18.0, *) {
            if serviceSession == nil { serviceSession = CLServiceSession(authorization: .always) }
        }
    }

    private func releaseSessions() {
        if #available(iOS 17.0, *) {
            (liveTask as? Task<Void, Never>)?.cancel()
            (backgroundSession as? CLBackgroundActivitySession)?.invalidate()
        }
        if #available(iOS 18.0, *) { (serviceSession as? CLServiceSession)?.invalidate() }
        liveTask = nil; backgroundSession = nil; serviceSession = nil
    }

    // Everything that can start the app by itself is switched off together (privacy mode, sign-out, the recorder stopped).
    private func stopTracking() {
        NuqatiInCabAlerts.shared.stopAll()
        tracking = false
        setCrashWatch(false)
        clearStoppedNotice()
        location.stopUpdatingLocation()
        location.stopMonitoringSignificantLocationChanges()
        location.stopMonitoringVisits()
        releaseSessions()
        for region in location.monitoredRegions where region.identifier == wakeRegionId || region.identifier == wideRegionId {
            location.stopMonitoring(for: region)
        }
        fenceCenter = nil
    }

    private var locationAuth: CLAuthorizationStatus {
        if #available(iOS 14.0, *) { return location.authorizationStatus }
        return CLLocationManager.authorizationStatus()
    }

    // A circle of 150 m around where the phone is parked. When the phone leaves it, iOS starts the app again if it had been ended, and the
    // recorder begins the trip as soon as the vehicle is moving. Placed again at every stop, so it is always where the vehicle is.
    private func refreshWakeFence(around fix: CLLocation) {
        guard !privacy, driverId > 0, locationAuth == .authorizedAlways,
              CLLocationManager.isMonitoringAvailable(for: CLCircularRegion.self) else { return }
        if let center = fenceCenter, fix.distance(from: center) < 80 { return }
        guard Date().timeIntervalSince(fenceSetAt) >= 30 else { return }
        for region in location.monitoredRegions where region.identifier == wakeRegionId || region.identifier == wideRegionId {
            location.stopMonitoring(for: region)
        }
        for (identifier, radius) in [(wakeRegionId, 150.0), (wideRegionId, 500.0)] {
            let region = CLCircularRegion(center: fix.coordinate, radius: radius, identifier: identifier)
            region.notifyOnEntry = false
            region.notifyOnExit = true
            location.startMonitoring(for: region)
        }
        fenceCenter = fix
        fenceSetAt = Date()
        fenceError = nil
    }

    func locationManager(_ manager: CLLocationManager, didExitRegion region: CLRegion) {
        guard region.identifier == wakeRegionId || region.identifier == wideRegionId else { return }
        noteWake(region.identifier == wideRegionId ? "wide_region_exit" : "region_exit")
        fenceCenter = nil   // the next stop places a new fence
        resumeIfOwned()
    }

    // A departure (or an arrival) reported by the visit service: the app may just have been started for it.
    func locationManager(_ manager: CLLocationManager, didVisit visit: CLVisit) {
        if UIApplication.shared.applicationState == .background { noteWake("visit") }
        resumeIfOwned()
    }

    func locationManager(_ manager: CLLocationManager, monitoringDidFailFor region: CLRegion?, withError error: Error) {
        fenceError = "\((error as NSError).domain) \((error as NSError).code)"
        fenceCenter = nil
    }

    @available(iOS 14.0, *)
    func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        if manager.authorizationStatus == .authorizedAlways && !privacy && driverId > 0 { startTracking() }
    }

    func locationManager(_ manager: CLLocationManager, didChangeAuthorization status: CLAuthorizationStatus) {
        if status == .authorizedAlways && !privacy && driverId > 0 { startTracking() }
    }

    func locationManager(_ manager: CLLocationManager, didFailWithError error: Error) {
        lastGpsState = "location_error"
    }

    func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        checkTripEnd()
        for fix in locations { process(fix) }
    }

    private func process(_ fix: CLLocation) {
        lastCallback = Date()
        guard !privacy && driverId > 0 && companyId > 0 && vehicleId > 0 else { return }
        let age = abs(fix.timestamp.timeIntervalSinceNow)
        // Why a fix is not used is told apart, so the app (and its diagnostics) can say what is wrong: "weak_signal" is the usual indoors
        // answer (a position more than 30 m uncertain, or none), "no_speed" is a fix without a speed (CoreLocation answers -1 until it knows).
        if fix.horizontalAccuracy < 0 || fix.horizontalAccuracy > 30 { lastGpsState = "weak_signal"; return }
        if age > 12 { lastGpsState = "stale_fix"; return }
        guard fix.speed >= 0, fix.speed <= 75 else {
            lastGpsState = fix.speed < 0 ? "no_speed" : "speed_spike"; return
        }
        if let prev = lastValid {
            let dt = fix.timestamp.timeIntervalSince(prev.timestamp)
            if dt <= 0 { return }
            let displacement = fix.distance(from: prev)
            if displacement > max(40, fix.speed * dt * 2.0 + 60) {
                lastGpsState = "rejected_displacement_spike"; return
            }
        }
        lastGpsState = "valid"
        lastAccepted = Date(); lastSpeedKmh = fix.speed * 3.6
        crashLat = fix.coordinate.latitude; crashLon = fix.coordinate.longitude
        prefs.set("\(fix.coordinate.latitude),\(fix.coordinate.longitude),\(fix.horizontalAccuracy)", forKey: "nuqati_last_position")   // the road's limit (main.dart)
        setCrashWatch(activeTrip != 0 && crashMode() != "off")
        if crashWatching { crashLock.lock(); crashJudge.speed(at: ProcessInfo.processInfo.systemUptime, kmh: lastSpeedKmh); crashLock.unlock() }
        let speed = lastSpeedKmh
        if speed >= 10 { lastDrivingAt = Date() }
        evaluateZones(fix: fix, speedKmh: speed)
        if activeTrip == 0 {
            // Require sustained speed + coherent displacement, never GPS speed
            // alone (which can spike when stationary in a building).
            if speed >= 10 {
                if movementSince == nil {
                    movementSince = fix.timestamp; movementSamples = 0
                    movementAnchor = fix; movementDistance = 0; confirmedMovingSegments = 0
                }
                movementSamples += 1
                if let previous = lastValid {
                    let dt = fix.timestamp.timeIntervalSince(previous.timestamp)
                    let step = fix.distance(from: previous)
                    if dt > 0 && step >= min(7, max(1.5, 1.4 * dt)) && step <= fix.speed * dt * 1.8 + 20 {
                        movementDistance += step
                        confirmedMovingSegments += 1
                    }
                }
                let net = movementAnchor.map { fix.distance(from: $0) } ?? 0
                if movementSamples >= 3 && confirmedMovingSegments >= 2 &&
                   fix.timestamp.timeIntervalSince(movementSince!) >= 5 &&
                   net >= 12 && movementDistance <= net * 1.8 + 12 {
                    beginTrip(at: fix.timestamp)
                }
            } else {
                resetMovementCandidate()
                if speed < 5 { refreshWakeFence(around: fix) }   // parked: the fence goes where the vehicle is
            }
        }
        let tid = activeTrip
        if tid != 0 {
            let timestampMs = Int(fix.timestamp.timeIntervalSince1970 * 1000)
            var acceptedMeters = 0.0
            var acceleration: Double? = nil
            if let previous = lastValid {
                let dt = fix.timestamp.timeIntervalSince(previous.timestamp)
                lastStepSeconds = dt
                // The distance counts whatever the step between two fixes (the displacement check below keeps noise out), and the
                // events are judged from 0.5 s: GPS times are not exactly one second apart, and a rule that needed "1 s or more"
                // could discard nearly every pair of fixes, leaving the odometer at zero and no violation ever detected.
                if dt > 0 && dt <= 15 {
                    let meters = fix.distance(from: previous)
                    if meters > 1 && meters < max(30, fix.speed * dt * 1.8 + 35) && fix.speed >= 1.5 {
                        acceptedMeters = meters
                    }
                    if dt >= 0.5 {
                        let measured = (fix.speed - previous.speed) / dt
                        if measured.isFinite && abs(measured) <= 8 { acceleration = measured }
                        evaluateEvents(trip: tid, fix: fix, previous: previous, dt: dt, acceleration: acceleration)
                    }
                }
            }
            accelerationValid = acceleration != nil
            peakSpeedKmh = max(peakSpeedKmh, speed)
            if let measured = acceleration {
                if measured < 0 { peakBrake = max(peakBrake, -measured) } else { peakAccel = max(peakAccel, measured) }
            }
            lastAcceleration = acceleration ?? 0
            lastAccelerationAt = fix.timestamp
            distance += acceptedMeters
            execute("INSERT INTO fixes(trip_id,at_ms,lat,lon,accuracy,speed_ms,acceleration_ms2,gps_age_seconds) VALUES(?,?,?,?,?,?,?,?)",
                    [tid, timestampMs, fix.coordinate.latitude, fix.coordinate.longitude, fix.horizontalAccuracy, fix.speed, acceleration ?? 0, age])
            execute("UPDATE trips SET distance_m=? WHERE id=?", [distance, tid])
            if speed < 5 {
                if stationarySince == nil { stationarySince = fix.timestamp }
                if fix.timestamp.timeIntervalSince(stationarySince!) >= endDelay { endTrip(at: fix.timestamp) }
            } else { stationarySince = nil; lastMovingAt = fix.timestamp }
        }
        lastValid = fix
    }

    private func resetMovementCandidate() {
        movementSince = nil; movementSamples = 0; movementAnchor = nil
        movementDistance = 0; confirmedMovingSegments = 0
    }

    private func beginTrip(at time: Date) {
        execute("INSERT INTO trips(driver_id,company_id,vehicle_id,started_ms,ended_ms,distance_m) VALUES(?,?,?,?,NULL,0)",
                [driverId,companyId,vehicleId,Int(time.timeIntervalSince1970*1000)])
        let id = Int(sqlite3_last_insert_rowid(database))
        guard id > 0 else { return }
        prefs.set(id, forKey: "nuqati_active_trip_id")
        distance = 0; stationarySince = nil; lastMovingAt = time; resetMovementCandidate()
        speedingStarted = false; aggressiveStarted = false; resetEventWindow()
        peakBrake = 0; peakAccel = 0; peakSpeedKmh = 0
        // A trip that begins while the app is closed (iOS started it for the location event): the driver is told, because nothing on
        // the screen can say so.
        if launchedBySystem && UIApplication.shared.applicationState != .active { notifyTripStarted() }
        refreshStoppedNotice(force: true)
    }

    private func notifyTripStarted() {
        guard prefs.object(forKey: "nuqati_alerts") as? Bool != false else { return }
        let content = UNMutableNotificationContent()
        content.title = "Nuqati"
        content.body = NuqatiIOSNativeTracking.tripStartedText(language: prefs.string(forKey: "nuqati_language") ?? "en")
        deliver(content, identifier: "nuqati-trip-started")
    }

    // Every notification of the recorder goes through here: iOS may show it while the app is open (NuqatiNotificationPresenter), and it is
    // marked as the recorder's own, so a tap on it only opens the app. A positive delay makes iOS itself deliver it later, which works even
    // when the app is no longer running (refreshStoppedNotice).
    private func deliver(_ content: UNMutableNotificationContent, identifier: String, after seconds: TimeInterval = 0,
                         completion: ((Error?) -> Void)? = nil) {
        content.userInfo = ["nuqati_native": true]
        NuqatiNotificationPresenter.shared.install()
        clearOldAlerts()
        let trigger: UNNotificationTrigger? = seconds > 0 ? UNTimeIntervalNotificationTrigger(timeInterval: seconds, repeats: false) : nil
        UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: identifier, content: content, trigger: trigger),
                                               withCompletionHandler: completion)
    }

    static func tripStartedText(language: String) -> String {
        switch language {
        case "ar": return "بدأ نقاطي تسجيل رحلتك."
        case "ur": return "نقاطی نے آپ کا سفر ریکارڈ کرنا شروع کر دیا۔"
        default: return "Nuqati started recording your trip."
        }
    }

    private func endTrip(at time: Date) {
        NuqatiInCabAlerts.shared.stopAll()
        let id = activeTrip
        if id == 0 { return }
        execute("UPDATE trips SET ended_ms=?,distance_m=? WHERE id=?",
                [Int(time.timeIntervalSince1970 * 1000),distance,id])
        prefs.removeObject(forKey: "nuqati_active_trip_id")
        stationarySince = nil; lastMovingAt = nil; lastValid = nil; resetMovementCandidate()
        phoneUseWantedUntil = 0   // the trip is over: the sensors are not kept on for phone use
        speedingStarted = false; aggressiveStarted = false; resetEventWindow(); setMotionWitness(false)
        clearStoppedNotice()
        notifyTripCompleted(endedAt: time)
    }

    // The driver is told that the trip has ended, with the screen off or the app closed (or open: it is shown as a banner too), and is asked
    // to open Nuqati for the score: the app uploads the trip when it opens. The words are those of the Android recorder (notifyTripCompleted
    // in NuqatiNativeTrackingService.kt). A trip that ended long ago (the app was closed for hours and has just been opened) is not
    // announced: it would be news about the past.
    private func notifyTripCompleted(endedAt: Date) {
        guard prefs.object(forKey: "nuqati_alerts") as? Bool != false, Date().timeIntervalSince(endedAt) <= 900 else { return }
        let language = prefs.string(forKey: "nuqati_language") ?? "en"
        let content = UNMutableNotificationContent()
        content.title = NuqatiIOSNativeTracking.tripCompletedTitle(language: language)
        content.body = NuqatiIOSNativeTracking.tripCompletedText(language: language)
        content.sound = .default
        deliver(content, identifier: "nuqati-trip-completed")
        tripNoticeCount += 1
    }

    static func tripCompletedTitle(language: String) -> String {
        switch language {
        case "ar": return "نقاطي - انتهت الرحلة"
        case "ur": return "نقاطی - سفر مکمل"
        default: return "Nuqati - Trip completed"
        }
    }

    static func tripCompletedText(language: String) -> String {
        switch language {
        case "ar": return "انتهت رحلتك. افتح نقاطي لمراجعة تقييم القيادة."
        case "ur": return "آپ کا سفر مکمل ہو گیا۔ ڈرائیونگ اسکور دیکھنے کے لیے نقاطی کھولیں۔"
        default: return "Your trip has ended. Open Nuqati to review your driving score."
        }
    }

    // If the app is ended while a trip is open (the driver swipes it away, or iOS ends it), none of the app runs any more, and iOS does not
    // start a swiped-away app again for a location event. A notification that iOS delivers by itself does not need the app: while a trip is
    // open the recorder keeps one scheduled a few minutes ahead and moves it forward every 30 seconds, so while the recorder runs it never
    // appears. When the app is ended it stops being moved and appears: the driver opens Nuqati and the recording goes on. It is removed when
    // the trip ends, the recorder is stopped, or the driver has turned the alerts off.
    private func refreshStoppedNotice(force: Bool = false) {
        guard activeTrip != 0, tracking, driverId > 0, !privacy, prefs.object(forKey: "nuqati_alerts") as? Bool != false else {
            if stoppedNoticeSetAt != .distantPast { clearStoppedNotice() }
            return
        }
        let now = Date()
        guard force || now.timeIntervalSince(stoppedNoticeSetAt) >= 30 else { return }
        stoppedNoticeSetAt = now
        // Stopped at a light or in a queue the trip stays open for endDelay: wait longer then, so a parked phone is not nagged.
        let wait: TimeInterval = stationarySince == nil ? 180 : endDelay + 90
        let content = UNMutableNotificationContent()
        content.title = "Nuqati"
        content.body = NuqatiIOSNativeTracking.recorderStoppedText(language: prefs.string(forKey: "nuqati_language") ?? "en")
        content.sound = .default
        // An earlier one that was shown (the app was ended, then opened again) goes away now that the recorder runs.
        UNUserNotificationCenter.current().removeDeliveredNotifications(withIdentifiers: [stoppedNoticeId])
        deliver(content, identifier: stoppedNoticeId, after: wait)
    }

    private func clearStoppedNotice() {
        stoppedNoticeSetAt = .distantPast
        let center = UNUserNotificationCenter.current()
        center.removePendingNotificationRequests(withIdentifiers: [stoppedNoticeId])
        center.removeDeliveredNotifications(withIdentifiers: [stoppedNoticeId])
    }

    static func recorderStoppedText(language: String) -> String {
        switch language {
        case "ar": return "توقف نقاطي عن تسجيل رحلتك. افتح نقاطي ليستمر التسجيل."
        case "ur": return "نقاطی نے آپ کا سفر ریکارڈ کرنا بند کر دیا۔ ریکارڈنگ جاری رکھنے کے لیے نقاطی کھولیں۔"
        default: return "Nuqati stopped recording your trip. Open Nuqati to keep it recording."
        }
    }

    private func policy() -> [String: Any] {
        guard let raw = prefs.string(forKey: "nuqati_policy")?.data(using: .utf8),
              let p = (try? JSONSerialization.jsonObject(with: raw)) as? [String: Any] else { return [:] }
        return p
    }

    private func threshold(_ key: String, _ fallback: Double, from p: [String: Any]) -> Double {
        guard let value = p[key] as? NSNumber, value.doubleValue > 0, value.doubleValue.isFinite else { return fallback }
        return value.doubleValue
    }
    private func enabled(_ key: String, from p: [String: Any]) -> Bool {
        let toggles = p["enabled"] as? [String: Any] ?? [:]
        return toggles[key] as? Bool != false
    }

    private func evaluateEvents(trip: Int, fix: CLLocation, previous: CLLocation, dt: Double, acceleration: Double?) {
        let p = policy(), speed = fix.speed * 3.6
        let limit = threshold("speeding_kmh",100,from:p)
        let margin = threshold("excessive_speed_margin_kmh",20,from:p)
        let roadJudges = Date() < roadJudgesUntil   // the road's own limit is known here: its rule judges, not the general speed
        if speed > limit && enabled("speeding",from:p) && !roadJudges {
            if !speedingStarted {
                speedingStarted = true
                emit("speeding", value:speed,trip:trip,at:fix.timestamp)
            }
            if speed >= limit + margin && !aggressiveStarted && enabled("excessive_speeding",from:p) {
                aggressiveStarted = true
                emit("excessive_speeding",value:speed,trip:trip,at:fix.timestamp)
            }
        } else if roadJudges || speed < limit - 3 { speedingStarted = false; aggressiveStarted = false }
        // In-vehicle buzzer / voice (19 December 2026): while the speeding lasts; the severe one alone while it lasts and sounds.
        let alerts = NuqatiInCabAlerts.shared, language = prefs.string(forKey: "nuqati_language") ?? "en"
        let severeSounds = aggressiveStarted && NuqatiInCabAlerts.settings(p, "excessive_speeding") != nil
        alerts.update(policy: p, language: language, kind: "speeding", active: speedingStarted && !severeSounds, speedKmh: speed)
        alerts.update(policy: p, language: language, kind: "excessive_speeding", active: aggressiveStarted, speedKmh: speed)
        // The quality the Android recorder asks for: position within 15 m and speed within 2.5 m/s (an unknown speed accuracy passes,
        // as on Android). The trip itself is still recorded from fixes up to 30 m.
        setMotionWitness((p["phase4"] as? [String: Any])?["motion_sensor_check"] as? Bool == true)
        let good = fix.horizontalAccuracy <= 15 && fix.speedAccuracy <= 2.5
        if good {
            var courseGood = fix.course >= 0
            if #available(iOS 13.4, *) { courseGood = courseGood && fix.courseAccuracy <= 20 }
            motionHistory.append(MotionPoint(at: fix.timestamp, speed: fix.speed, course: fix.course, courseGood: courseGood))
        }
        motionHistory.removeAll { fix.timestamp.timeIntervalSince($0.at) > 6 || fix.timestamp.timeIntervalSince($0.at) < 0 }
        // Really driving: 10 s at 7 km/h or more. A stop of up to 20 s (a junction, the end of a hard stop) does not end it.
        if speed >= 7 {
            if drivingSince == nil { drivingSince = fix.timestamp }
            slowSince = nil
        } else {
            if slowSince == nil { slowSince = fix.timestamp }
            if let slow = slowSince, fix.timestamp.timeIntervalSince(slow) > 20 { drivingSince = nil }
        }
        let driving = drivingSince.map { fix.timestamp.timeIntervalSince($0) >= 10 } ?? false
        _ = acceleration   // the change between two fixes: stored with the point and uploaded, no longer what an event is judged by
        if good && driving, let window = NuqatiIOSNativeTracking.windowChange(motionHistory.map { (t: $0.at.timeIntervalSince1970, v: $0.speed) }),
           max(fix.speed, fix.speed - window.change) * 3.6 >= 15 {
            let acceleration = window.change / window.seconds
            let brake = threshold("harsh_brake_ms2",3,from:p)
            let accelerate = threshold("harsh_accel_ms2",3,from:p)
            if acceleration <= -brake && enabled("harsh_braking",from:p) && sensorsAgree(brake,from:p) {
                let aggressive = abs(acceleration) >= threshold("aggressive_brake_ms2",brake*1.5,from:p) && enabled("excessive_harsh_braking",from:p)
                emit(aggressive ? "excessive_harsh_braking" : "harsh_braking",value:abs(acceleration),trip:trip,at:fix.timestamp)
            } else if acceleration >= accelerate && enabled("harsh_acceleration",from:p) && sensorsAgree(accelerate,from:p) {
                let aggressive = acceleration >= threshold("aggressive_accel_ms2",accelerate*1.5,from:p) && enabled("excessive_harsh_acceleration",from:p)
                emit(aggressive ? "excessive_harsh_acceleration" : "harsh_acceleration",value:acceleration,trip:trip,at:fix.timestamp)
            }
        }
        let phase4 = p["phase4"] as? [String: Any] ?? [:]
        let minSpeed = threshold("min_cornering_speed_kmh",25,from:phase4)
        let corner = threshold("cornering_ms2",4,from:phase4)
        // The turn is judged over the same two-second window, from fixes whose course is known within 20 degrees and that are not
        // crawling: GPS course from one pair of fixes is too noisy at town speeds.
        let turning = motionHistory.filter { $0.courseGood && $0.speed * 3.6 >= minSpeed * 0.7 }
        if good && driving && speed >= minSpeed && turning.last?.at == fix.timestamp && enabled("harsh_cornering",from:p),
           let window = NuqatiIOSNativeTracking.windowChange(turning.map { (t: $0.at.timeIntervalSince1970, v: $0.course) }, angular: true) {
            let degreesPerSecond = abs(window.change) / window.seconds
            let lateral = fix.speed * degreesPerSecond * Double.pi / 180
            if degreesPerSecond >= 18 && lateral >= corner && sensorsAgree(corner,from:p) {
                emit("harsh_cornering",value:lateral,trip:trip,at:fix.timestamp)
            }
        }
        _ = previous; _ = dt
    }

    // Geofences from the company policy (geofence_speed_zones), judged as the Android recorder does: the real shape (circle or polygon),
    // accurate fixes only (20 m), the first fix only sets the starting state. A crossing is announced while a trip is recorded and also
    // while the vehicle is moving before the trip is recorded (leaving a yard or a gate is the first thing a driver does, a few seconds
    // before the trip starts: it used to be dropped). The inside/outside state is kept on disk for a few minutes, so a recorder that was
    // restarted (the app was closed) still reports the crossing that happened meanwhile.
    private func evaluateZones(fix: CLLocation, speedKmh: Double) {
        guard fix.horizontalAccuracy > 0, fix.horizontalAccuracy <= 20 else { zoneSkippedAccuracy += 1; return }
        guard let zones = policy()["geofence_speed_zones"] as? [[String: Any]], !zones.isEmpty else {
            if !zoneInside.isEmpty { zoneInside.removeAll(); prefs.removeObject(forKey: "nuqati_zone_state") }
            return
        }
        if !zoneStateLoaded { loadZoneState() }
        zoneEvaluatedAt = Date()
        var known = Set<String>()
        var changed = false
        for zone in zones {
            let identifier: String
            if let text = zone["id"] as? String { identifier = text }
            else if let number = zone["id"] as? NSNumber { identifier = number.stringValue }
            else { continue }
            if identifier.isEmpty { continue }
            known.insert(identifier)
            let inside = zoneContains(zone, latitude: fix.coordinate.latitude, longitude: fix.coordinate.longitude)
            let before = zoneInside[identifier]
            zoneInside[identifier] = inside
            if before != inside { changed = true }
            if let before = before, before != inside { crossed(zone, inside: inside, speedKmh: speedKmh) }
        }
        let remaining = zoneInside.filter { known.contains($0.key) }
        if remaining.count != zoneInside.count { changed = true }
        zoneInside = remaining
        if changed || Date().timeIntervalSince(zoneStateSavedAt) >= 30 { saveZoneState() }
    }

    private func crossed(_ zone: [String: Any], inside: Bool, speedKmh: Double) {
        zoneCrossings += 1
        lastCrossingName = String(((zone["name"] as? String) ?? "Geofence").prefix(60)); lastCrossingInside = inside
        let driving = activeTrip != 0 || (lastDrivingAt.map { Date().timeIntervalSince($0) <= 120 } ?? false)
        if driving { announceZone(zone, inside: inside, speedKmh: speedKmh) } else { lastZoneNote = "not_driving" }
    }

    private func saveZoneState() {
        zoneStateSavedAt = Date()
        let state: [String: Any] = ["at": Int(Date().timeIntervalSince1970 * 1000), "inside": zoneInside]
        if let data = try? JSONSerialization.data(withJSONObject: state), let text = String(data: data, encoding: .utf8) {
            prefs.set(text, forKey: "nuqati_zone_state")
        }
    }

    private func loadZoneState() {
        zoneStateLoaded = true
        guard let text = prefs.string(forKey: "nuqati_zone_state"), let data = text.data(using: .utf8),
              let state = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
              let at = (state["at"] as? NSNumber)?.doubleValue,
              Date().timeIntervalSince1970 - at / 1000 <= 600,
              let inside = state["inside"] as? [String: Bool] else { return }
        zoneInside = inside
    }

    // Polygon points are [latitude, longitude]; the test is the same ray casting as the Android recorder and the dashboard.
    private func zoneContains(_ zone: [String: Any], latitude: Double, longitude: Double) -> Bool {
        let shape = (zone["shape"] as? String) ?? "circle"
        if shape == "circle" {
            guard let lat = (zone["latitude"] as? NSNumber)?.doubleValue,
                  let lon = (zone["longitude"] as? NSNumber)?.doubleValue,
                  let radius = (zone["radius_m"] as? NSNumber)?.doubleValue,
                  lat.isFinite, lon.isFinite, radius > 0 else { return false }
            return CLLocation(latitude: latitude, longitude: longitude).distance(from: CLLocation(latitude: lat, longitude: lon)) <= radius
        }
        guard let points = zone["polygon_points"] as? [[Any]], points.count >= 3 else { return false }
        var inside = false
        var j = points.count - 1
        for i in 0..<points.count {
            let a = points[i]
            let b = points[j]
            if a.count >= 2, b.count >= 2,
               let y1 = (a[0] as? NSNumber)?.doubleValue, let x1 = (a[1] as? NSNumber)?.doubleValue,
               let y2 = (b[0] as? NSNumber)?.doubleValue, let x2 = (b[1] as? NSNumber)?.doubleValue,
               (y1 > latitude) != (y2 > latitude),
               longitude < x1 + (latitude - y1) * (x2 - x1) / (y2 - y1) {
                inside.toggle()
            }
            j = i
        }
        return inside
    }

    // The notification has a number of its own (1,000,000 + the crossing's number), the same the app uses when it shows the crossing itself
    // while it is open, so a crossing is never shown twice.
    private func announceZone(_ zone: [String: Any], inside: Bool, speedKmh: Double) {
        let name = String(((zone["name"] as? String) ?? "Geofence").prefix(60))
        let limit = (zone["speed_limit_kmh"] as? NSNumber)?.doubleValue ?? 0
        // Entering a zone with its own speed limit faster than that limit: the advice replaces the plain "Entered".
        let over = inside && limit > 0 && speedKmh > limit
        let seq = lastZoneSeq + 1
        prefs.set(seq, forKey: "nuqati_zone_seq")
        lastZoneName = name; lastZoneInside = inside; lastZoneLimitKmh = over ? limit : 0; lastZoneAt = Date()
        guard prefs.object(forKey: "nuqati_alerts") as? Bool != false else { lastZoneNote = "alerts_off"; return }
        lastZoneNote = "announced"
        let language = prefs.string(forKey: "nuqati_language") ?? "en"
        let content = UNMutableNotificationContent()
        content.title = NuqatiIOSNativeTracking.zoneTitle(language: language)
        content.body = NuqatiIOSNativeTracking.zoneText(language: language, name: name, inside: inside, limitKmh: over ? limit : 0)
        content.sound = .default
        if #available(iOS 15.0, *) { content.interruptionLevel = .timeSensitive }   // through a Focus, such as Driving
        deliver(content, identifier: String(1_000_000 + seq))
    }

    // The words are those of the Android recorder (NuqatiNativeTrackingService.kt) and of the app (nuqatiGeofenceText in main.dart).
    static func zoneTitle(language: String) -> String {
        switch language {
        case "ar": return "نقاطي - المنطقة الجغرافية"
        case "ur": return "نقاطی - جغرافیائی علاقہ"
        default: return "Nuqati geofence"
        }
    }

    static func zoneText(language: String, name: String, inside: Bool, limitKmh: Double) -> String {
        if limitKmh > 0 {
            let limit = Int(limitKmh.rounded())
            switch language {
            case "ar": return "دخول منطقة \(name). الحد \(limit) كم/س. يرجى تخفيف السرعة."
            case "ur": return "\(name) میں داخل ہو رہے ہیں۔ رفتار کی حد \(limit) کلومیٹر فی گھنٹہ ہے۔ رفتار کم کریں۔"
            default: return "Entering \(name). Speed limit \(limit) km/h. Reduce your speed."
            }
        }
        switch language {
        case "ar": return (inside ? "دخول منطقة: " : "خروج من منطقة: ") + name
        case "ur": return (inside ? "علاقے میں داخل: " : "علاقے سے باہر: ") + name
        default: return (inside ? "Entered: " : "Exited: ") + name
        }
    }

    // Low Power Mode makes iOS slow background work down. iOS has no call that turns it off for an app, so the recorder (which keeps running in
    // the background through its location updates) tells the driver at once, even with the screen off. While the app is open, Flutter shows a
    // banner and a prompt (nuqati_driver_help.dart). The identifier is fixed, so a second notice replaces the first instead of piling up.
    @objc private func powerStateChanged() {
        guard ProcessInfo.processInfo.isLowPowerModeEnabled, driverId > 0, !privacy else { return }
        let texts: [String: String] = [
            "en": "Low Power Mode is on. Turn it off so Nuqati can keep recording your trips: Settings > Battery > Low Power Mode.",
            "ar": "وضع الطاقة المنخفضة مفعّل. أوقفه حتى يستمر نقاطي في تسجيل رحلاتك: الإعدادات > البطارية > وضع الطاقة المنخفضة.",
            "ur": "لو پاور موڈ آن ہے۔ اسے بند کریں تاکہ نقاطی آپ کے سفر ریکارڈ کرتا رہے: سیٹنگز > بیٹری > لو پاور موڈ۔"
        ]
        let language = prefs.string(forKey: "nuqati_language") ?? "en"
        let content = UNMutableNotificationContent()
        content.title = "Nuqati"
        content.body = texts[language] ?? texts["en"] ?? ""
        content.sound = .default
        deliver(content, identifier: "nuqati-low-power-mode")
    }

    private func emit(_ kind: String, value: Double, trip: Int, at: Date) {
        // Harsh and severe braking (or acceleration) are one incident: they share one wait of 15 s, the same on Android and on the server.
        // Speeding keeps its own: it is a session, opened and closed in evaluateEvents.
        let harsh = kind.contains("harsh")
        let group = harsh ? kind.replacingOccurrences(of: "excessive_", with: "") : kind
        if let last = lastEventTimes[group], at.timeIntervalSince(last) < (harsh ? 15 : 8) { return }
        lastEventTimes[group] = at
        execute("INSERT INTO events(trip_id,kind,value,at_ms) VALUES(?,?,?,?)",
                [trip,kind,value,Int(at.timeIntervalSince1970*1000)])
        // The app asks for these (status) to show the warning inside its own screen as well; the notification below is shown by iOS even with
        // the app open (NuqatiNotificationPresenter).
        lastEventId = Int(sqlite3_last_insert_rowid(database)); lastEventKind = kind; lastEventEmittedAt = Date()
        recentEvents.append((id: lastEventId, kind: kind, at: Date()))
        if recentEvents.count > 8 { recentEvents.removeFirst(recentEvents.count - 8) }
        guard prefs.object(forKey:"nuqati_alerts") as? Bool != false else { return }
        if harsh { NuqatiInCabAlerts.shared.moment(policy: policy(), language: prefs.string(forKey:"nuqati_language") ?? "en", kind: kind) }
        let titles: [String: [String: String]] = [
            "speeding": ["en":"Speeding detected", "ar":"تم رصد تجاوز السرعة", "ur":"رفتار زیادہ ہے"],
            "harsh_braking": ["en":"Harsh braking", "ar":"فرملة حادة", "ur":"اچانک بریک"],
            "harsh_acceleration": ["en":"Harsh acceleration", "ar":"تسارع حاد", "ur":"تیز ایکسلریشن"],
            "harsh_cornering": ["en":"Harsh cornering", "ar":"انعطاف حاد", "ur":"تیز موڑ"],
            "excessive_speeding": ["en":"Excessive speeding", "ar":"تجاوز شديد للسرعة", "ur":"بہت زیادہ رفتار"],
            "excessive_harsh_braking": ["en":"Severe harsh braking", "ar":"فرملة حادة شديدة", "ur":"شدید اچانک بریک"],
            "excessive_harsh_acceleration": ["en":"Severe harsh acceleration", "ar":"تسارع حاد شديد", "ur":"شدید تیز ایکسلریشن"]
        ]
        let language = prefs.string(forKey:"nuqati_language") ?? "en"
        let content = UNMutableNotificationContent()
        content.title = "Nuqati"
        content.body = titles[kind]?[language] ?? kind.replacingOccurrences(of:"_",with:" ")
        content.sound = .default
        if #available(iOS 15.0, *) { content.interruptionLevel = .timeSensitive }   // through a Focus, such as Driving
        // A failure (notifications switched off, for instance) is kept and shown in the app's diagnostics.
        deliver(content, identifier: String(100000 + lastEventId)) { [weak self] error in
            let problem = error.map { "\(($0 as NSError).domain) \(($0 as NSError).code)" }
            DispatchQueue.main.async { self?.lastAlertError = problem }
        }
    }

    private func recentEventsForApp() -> [[String: Any]] {
        let now = Date()
        var list: [[String: Any]] = []
        for event in recentEvents where now.timeIntervalSince(event.at) <= 30 {
            var entry: [String: Any] = [:]
            entry["id"] = event.id
            entry["kind"] = event.kind
            entry["age_s"] = Int(now.timeIntervalSince(event.at))
            list.append(entry)
        }
        return list
    }

    private func locationAuthName() -> String {
        switch locationAuth {
        case .authorizedAlways: return "always"
        case .authorizedWhenInUse: return "when_in_use"
        case .denied: return "denied"
        case .restricted: return "restricted"
        case .notDetermined: return "not_asked"
        @unknown default: return "other"
        }
    }

    private func status() -> [String: Any] {
        // The Flutter notification plugin may have taken the notification center over since the last call: take it back (it keeps the plugin
        // as the delegate that receives the taps).
        NuqatiNotificationPresenter.shared.install()
        let fmt: (Date?) -> Int = { value in value.map { Int($0.timeIntervalSince1970 * 1000) } ?? 0 }
        let p = policy()
        let wakeMs = prefs.integer(forKey: "nuqati_last_wake_ms")
        var result: [String: Any] = [
            "active_trip_id": activeTrip == 0 ? NSNull() : activeTrip as Any,
            "last_accepted_fix_ms": fmt(lastAccepted), "last_gps_callback_ms": fmt(lastCallback),
            "last_speed_kmh": lastSpeedKmh, "last_acceleration_ms2": lastAcceleration,
            "last_acceleration_valid": accelerationValid, "last_acceleration_at_ms":fmt(lastAccelerationAt),
            "stationary_since_ms":fmt(idleSince()), "trip_end_delay_s":Int(endDelay),
            "gps_state":lastGpsState,"distance_m":distance,"last_step_s":lastStepSeconds,"motion_vetoes":motionVetoes,"motion_felt_ms2":lastMotionFelt,
            "notification_auth":notificationAuth, "last_alert_error":lastAlertError ?? "",
            "last_event_id":lastEventId, "last_event_kind":lastEventKind,
            "last_event_age_s":lastEventEmittedAt.map { Int(Date().timeIntervalSince($0)) } ?? -1
        ]
        result["recent_events"] = recentEventsForApp()
        result["crash_candidate"] = prefs.string(forKey: "nuqati_crash_candidate") ?? ""
        result["last_position"] = prefs.string(forKey: "nuqati_last_position") ?? ""
        // What the drive reached, and the limits it is judged against (the values the company set, or the defaults when none arrived).
        result["peak_speed_kmh"] = peakSpeedKmh
        result["peak_brake_ms2"] = peakBrake
        result["peak_accel_ms2"] = peakAccel
        result["limit_kmh"] = threshold("speeding_kmh", 100, from: p)
        result["brake_limit_ms2"] = threshold("harsh_brake_ms2", 3, from: p)
        result["accel_limit_ms2"] = threshold("harsh_accel_ms2", 3, from: p)
        result["policy_loaded"] = prefs.string(forKey: "nuqati_policy") != nil
        result["zone_count"] = (p["geofence_speed_zones"] as? [Any])?.count ?? 0
        // The last geofence crossing (the app shows it while it is open).
        result["geofence_seq"] = lastZoneAt == nil ? 0 : lastZoneSeq
        result["geofence_name"] = lastZoneName
        result["geofence_inside"] = lastZoneInside
        result["geofence_limit_kmh"] = lastZoneLimitKmh
        result["geofence_age_s"] = lastZoneAt.map { Int(Date().timeIntervalSince($0)) } ?? -1
        result["geofence_crossings"] = zoneCrossings
        result["geofence_note"] = lastZoneNote
        result["geofence_crossing_name"] = lastCrossingName
        result["geofence_crossing_inside"] = lastCrossingInside
        result["zones_inside"] = zoneInside.filter { $0.value }.count
        result["zone_checked_age_s"] = zoneEvaluatedAt.map { Int(Date().timeIntervalSince($0)) } ?? -1
        result["zone_skipped_accuracy"] = zoneSkippedAccuracy
        // Notifications while the app is open and after it has been ended: the presenter is in place, a "recorder stopped" notice is
        // scheduled, and how many "trip completed" notices were posted since the app started.
        result["presenter"] = NuqatiNotificationPresenter.shared.isInstalled
        // The iOS 17/18 sessions that ask iOS to start an ended app again, and how long ago the live-updates stream last delivered.
        result["bg_session"] = backgroundSession != nil
        result["service_session"] = serviceSession != nil
        let liveS = prefs.integer(forKey: "nuqati_live_update_s")
        result["live_update_age_s"] = liveS > 0 ? Int(Date().timeIntervalSince1970) - liveS : -1
        result["live_update_error"] = prefs.string(forKey: "nuqati_live_update_error") ?? ""
        result["stopped_notice"] = stoppedNoticeSetAt != .distantPast
        result["trip_notices"] = tripNoticeCount
        // Starting by itself: the location permission it needs, whether iOS has started the app on its own, and the fence.
        result["location_auth"] = locationAuthName()
        result["launched_by_system"] = launchedBySystem
        result["wake_count"] = prefs.integer(forKey: "nuqati_wake_count")
        result["last_wake_source"] = prefs.string(forKey: "nuqati_last_wake_source") ?? ""
        result["last_wake_age_s"] = wakeMs > 0 ? max(0, Int(Date().timeIntervalSince1970) - wakeMs / 1000) : -1
        result["fence"] = fenceCenter == nil ? "none" : "set"
        result["fence_error"] = fenceError ?? ""
        result["regions"] = location.monitoredRegions.count
        return result
    }

    private func openStore() {
        guard let dir = FileManager.default.urls(for:.applicationSupportDirectory,in:.userDomainMask).first else { return }
        try? FileManager.default.createDirectory(at:dir,withIntermediateDirectories:true)
        if sqlite3_open(dir.appendingPathComponent("nuqati_ios_tracking.sqlite").path,&database) != SQLITE_OK { database = nil; return }
        execute("PRAGMA journal_mode=WAL")
        execute("CREATE TABLE IF NOT EXISTS trips(id INTEGER PRIMARY KEY AUTOINCREMENT,driver_id INTEGER,company_id INTEGER,vehicle_id INTEGER,started_ms INTEGER NOT NULL,ended_ms INTEGER,distance_m REAL DEFAULT 0)")
        execute("CREATE TABLE IF NOT EXISTS fixes(id INTEGER PRIMARY KEY AUTOINCREMENT,trip_id INTEGER NOT NULL,at_ms INTEGER,lat REAL,lon REAL,accuracy REAL,speed_ms REAL,acceleration_ms2 REAL,gps_age_seconds REAL)")
        execute("CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,trip_id INTEGER NOT NULL,kind TEXT,value REAL,at_ms INTEGER)")
    }

    private func bind(_ values:[Any],to stmt:OpaquePointer?) {
        for (index,value) in values.enumerated() {
            let column = Int32(index + 1)
            if let n = value as? Int { sqlite3_bind_int64(stmt,column,sqlite3_int64(n)) }
            else if let n = value as? Double { sqlite3_bind_double(stmt,column,n) }
            else if let string = value as? String {
                let transient = unsafeBitCast(-1,to:sqlite3_destructor_type.self)
                _ = string.withCString { sqlite3_bind_text(stmt,column,$0,-1,transient) }
            } else { sqlite3_bind_null(stmt,column) }
        }
    }
    private func execute(_ sql:String, _ args:[Any] = []) {
        guard let db = database else { return }
        var stmt:OpaquePointer?
        guard sqlite3_prepare_v2(db,sql,-1,&stmt,nil) == SQLITE_OK else { return }
        defer { sqlite3_finalize(stmt) }
        bind(args,to:stmt)
        _ = sqlite3_step(stmt)
    }
    private func query(_ sql:String, _ args:[Any] = []) -> [[String: Any]] {
        guard let db = database else { return [] }
        var stmt:OpaquePointer?
        guard sqlite3_prepare_v2(db,sql,-1,&stmt,nil) == SQLITE_OK else { return [] }
        defer { sqlite3_finalize(stmt) }
        bind(args,to:stmt)
        var rows:[[String:Any]]=[]
        while sqlite3_step(stmt) == SQLITE_ROW {
            var row:[String:Any]=[:]
            for i in 0..<sqlite3_column_count(stmt) {
                let key=String(cString:sqlite3_column_name(stmt,i))
                switch sqlite3_column_type(stmt,i) {
                case SQLITE_INTEGER:row[key]=Int(sqlite3_column_int64(stmt,i))
                case SQLITE_FLOAT:row[key]=sqlite3_column_double(stmt,i)
                case SQLITE_TEXT:row[key]=String(cString:sqlite3_column_text(stmt,i))
                default:row[key]=NSNull()
                }
            }
            rows.append(row)
        }
        return rows
    }
}

/// Any call in progress (phone, FaceTime, WhatsApp, Teams...: every app that uses CallKit). No permission is needed and nothing
/// about the call is read: only "a call is connected" or not. It cannot tell a voice call from a video call.
final class NuqatiCallObserver: NSObject, CXCallObserverDelegate, FlutterStreamHandler {
    static let shared = NuqatiCallObserver()
    private let observer = CXCallObserver()
    private var sink: FlutterEventSink?

    override init() {
        super.init()
        observer.setDelegate(self, queue: nil)   // main queue
    }

    private var callActive: Bool { observer.calls.contains { $0.hasConnected && !$0.hasEnded } }
    var isCallActive: Bool { callActive }

    func callObserver(_ callObserver: CXCallObserver, callChanged call: CXCall) { sink?(callActive) }

    func onListen(withArguments arguments: Any?, eventSink events: @escaping FlutterEventSink) -> FlutterError? {
        sink = events
        events(callActive)
        return nil
    }

    func onCancel(withArguments arguments: Any?) -> FlutterError? {
        sink = nil
        return nil
    }
}

/// Crash detection (December 2026): three witnesses, all needed, so a dropped phone, a pothole or a hard brake is not a crash.
///  1. a jolt: within one second at least three readings of 2.5 g or more and one of 4 g or more, not after a free fall (a phone
///     dropped falls at close to 0 g first), while the vehicle was doing at least 20 km/h in the ten seconds before;
///  2. the vehicle stops: the speed falls to 5 km/h or less within 15 seconds (no GPS at all for 4 seconds counts as stopped);
///     any speed above 15 km/h again (from 3 seconds after the jolt: the GPS lags behind a sudden stop) means the drive went on;
///  3. the phone lies still for 20 seconds after that (nine readings in ten within 0.15 g of gravity).
/// Times in seconds (system uptime); accelerations in g with gravity included. The Android recorder uses the same rule.
final class NuqatiCrashJudge {
    static let highG = 2.5, peakLimitG = 4.0, freeFallG = 0.35, minKmh = 20.0, stoppedKmh = 5.0, resumeKmh = 15.0
    static let stopWithin = 15.0, noGps = 4.0, stillFor = 20.0, stillG = 0.15
    private var samples: [(t: Double, g: Double)] = []
    private var speeds: [(t: Double, kmh: Double)] = []
    private(set) var impactAt = 0.0
    private(set) var peakG = 0.0
    private(set) var speedBeforeKmh = 0.0
    private var stoppedAt = 0.0
    private var speedAfterImpact = false

    func reset() { impactAt = 0; peakG = 0; speedBeforeKmh = 0; stoppedAt = 0; speedAfterImpact = false }

    func speed(at t: Double, kmh: Double) {
        speeds.append((t: t, kmh: kmh))
        speeds.removeAll { t - $0.t > 30 }
        if impactAt == 0 || t < impactAt { return }
        speedAfterImpact = true
        if kmh > NuqatiCrashJudge.resumeKmh && t - impactAt > 3 { reset() }      // the GPS lags a second or two behind a sudden stop
        else if kmh <= NuqatiCrashJudge.stoppedKmh && stoppedAt == 0 { stoppedAt = t }
    }

    /// One accelerometer reading; true once, when all three witnesses agree (read the values, then reset()).
    func accel(at t: Double, g: Double) -> Bool {
        samples.append((t: t, g: g))
        if let first = samples.first, t - first.t > 25 { samples.removeAll { t - $0.t > 25 } }
        if impactAt == 0 {
            if g < NuqatiCrashJudge.peakLimitG { return false }
            let second = samples.filter { t - $0.t <= 1 }
            if second.filter({ $0.g >= NuqatiCrashJudge.highG }).count < 3 { return false }
            if samples.filter({ $0.t >= t - 1.5 && $0.t <= t - 0.05 && $0.g < NuqatiCrashJudge.freeFallG }).count >= 5 { return false }
            let before = speeds.filter { $0.t >= t - 10 && $0.t <= t }.map { $0.kmh }.max() ?? 0
            if before < NuqatiCrashJudge.minKmh { return false }
            impactAt = t; peakG = second.map { $0.g }.max() ?? g; speedBeforeKmh = before; stoppedAt = 0; speedAfterImpact = false
            return false
        }
        if t - impactAt <= 1 { peakG = max(peakG, g) }
        if stoppedAt == 0 {
            if !speedAfterImpact && t - impactAt >= NuqatiCrashJudge.noGps { stoppedAt = impactAt + NuqatiCrashJudge.noGps }
            else { if t - impactAt > NuqatiCrashJudge.stopWithin { reset() }; return false }
        }
        if t - stoppedAt < NuqatiCrashJudge.stillFor { return false }
        let after = samples.filter { $0.t >= stoppedAt }
        let moving = after.filter { abs($0.g - 1) > NuqatiCrashJudge.stillG }.count
        if after.count >= 100 && moving * 10 <= after.count { return true }
        reset()
        return false
    }
}

/// Reads the text of a photographed card with Apple's Vision (on the phone; nothing is sent anywhere by it). Arabic is asked for when
/// the phone's Vision has it (newer iOS), with English always. Lines come top to bottom, each line's words as Vision gives them.
enum NuqatiCardReader {
    static func read(_ data: Data, done: @escaping (String) -> Void) {
        DispatchQueue.global(qos: .userInitiated).async {
            guard let image = UIImage(data: data), let cg = image.cgImage else { done(""); return }
            let request = VNRecognizeTextRequest { request, _ in
                let lines = (request.results as? [VNRecognizedTextObservation] ?? [])
                    .sorted { $0.boundingBox.midY > $1.boundingBox.midY }
                    .compactMap { $0.topCandidates(1).first?.string }
                done(lines.joined(separator: "\n"))
            }
            request.recognitionLevel = .accurate
            request.usesLanguageCorrection = false
            var languages = ["en-US"]
            if #available(iOS 15.0, *), let supported = try? request.supportedRecognitionLanguages(), supported.contains(where: { $0.hasPrefix("ar") }) {
                languages = ["ar-SA", "en-US"]
            }
            request.recognitionLanguages = languages
            let handler = VNImageRequestHandler(cgImage: cg, orientation: orientation(image.imageOrientation), options: [:])
            do { try handler.perform([request]) } catch { done("") }
        }
    }

    static func orientation(_ o: UIImage.Orientation) -> CGImagePropertyOrientation {
        switch o {
        case .up: return .up
        case .down: return .down
        case .left: return .left
        case .right: return .right
        case .upMirrored: return .upMirrored
        case .downMirrored: return .downMirrored
        case .leftMirrored: return .leftMirrored
        case .rightMirrored: return .rightMirrored
        @unknown default: return .up
        }
    }
}

/// In-vehicle alerts (the owner, 19 December 2026): a buzzer like an alarm, or a spoken warning, chosen on the dashboard per event
/// (backend/app/in_vehicle_alerts_logic.py), received with the driving policy under "in_cab_alerts". The same rules as the Android
/// recorder (NuqatiInCabAlerts.kt): a lasting event sounds after delay_s, again every repeat_every_s while it goes on and stops
/// when it is over; a moment's event sounds delay_s later; one alert at a time.
///
/// It plays through the playback audio session, which the ring/silent switch does not mute, and goes on with the screen locked
/// (background mode "audio", set in ops/ios/prepare_ios_project.py). Music or a call is lowered while it plays, then comes back.
final class NuqatiInCabAlerts: NSObject {
    static let shared = NuqatiInCabAlerts()
    private var activeSince: [String: Date] = [:]
    private var lastPlayed: [String: Date] = [:]
    private var pending: [String: DispatchWorkItem] = [:]
    private var playingUntil = Date.distantPast
    private var playingKind: String?
    private var player: AVAudioPlayer?
    private let speech = AVSpeechSynthesizer()
    private var release: DispatchWorkItem?

    static func settings(_ policy: [String: Any], _ kind: String) -> [String: Any]? {
        guard let all = policy["in_cab_alerts"] as? [String: Any], let one = all[kind] as? [String: Any],
              (one["mode"] as? String ?? "off") != "off" else { return nil }
        return one
    }

    private static func number(_ one: [String: Any], _ key: String, _ fallback: Double) -> Double {
        (one[key] as? NSNumber)?.doubleValue ?? fallback
    }

    func update(policy: [String: Any], language: String, kind: String, active: Bool, speedKmh: Double) {
        let s = NuqatiInCabAlerts.settings(policy, kind), now = Date()
        let minSpeed = s.flatMap { ($0["min_speed_kmh"] as? NSNumber)?.doubleValue }
        guard let one = s, active, minSpeed.map({ speedKmh >= $0 }) ?? true else {
            activeSince[kind] = nil; lastPlayed[kind] = nil
            if playingKind == kind { stop() }
            return
        }
        let since = activeSince[kind] ?? now
        activeSince[kind] = since
        guard now.timeIntervalSince(since) >= NuqatiInCabAlerts.number(one, "delay_s", 10) else { return }
        if let last = lastPlayed[kind],
           one["repeat"] as? Bool == false || now.timeIntervalSince(last) < NuqatiInCabAlerts.number(one, "repeat_every_s", 10) { return }
        if play(kind, one, language) { lastPlayed[kind] = now }
    }

    /// Entering a slower road or a turn (road_limit_change, 23 December 2026) comes with the road's limit, which takes the place
    /// of {limit} in the words; a turn has its own words (turn_words), and a sharp turn (24 December 2026: its limit is
    /// sharp_turn_max_kmh or less) has sharp_turn_words.
    func moment(policy: [String: Any], language: String, kind: String, limitKmh: Int? = nil, turn: Bool = false) {
        let base = kind.replacingOccurrences(of: "excessive_", with: "")
        guard var one = NuqatiInCabAlerts.settings(policy, base) else { return }
        if let limit = limitKmh {
            let sharpMax = (one["sharp_turn_max_kmh"] as? NSNumber)?.intValue
            let sharp = turn && sharpMax != nil && limit <= sharpMax!
            let from = (sharp ? one["sharp_turn_words"] as? [String: Any] : nil)
                ?? (turn ? one["turn_words"] as? [String: Any] : nil) ?? one["words"] as? [String: Any] ?? [:]
            one["words"] = from.mapValues { ($0 as? String ?? "").replacingOccurrences(of: "{limit}", with: String(limit)) }
        }
        pending[kind]?.cancel()
        let work = DispatchWorkItem { [weak self] in self?.pending[kind] = nil; _ = self?.play(base, one, language) }
        pending[kind] = work
        DispatchQueue.main.asyncAfter(deadline: .now() + NuqatiInCabAlerts.number(one, "delay_s", 0), execute: work)
    }

    /// Words the app chose itself (truck ban times, 20 December 2026): a short buzzer, then the words spoken.
    @discardableResult
    func announce(language: String, words: [String: Any]) -> Bool {
        return play("announce", ["mode": "both", "duration_s": 2, "words": words], language)
    }

    func stopAll() {
        activeSince.removeAll(); lastPlayed.removeAll()
        pending.values.forEach { $0.cancel() }; pending.removeAll()
        stop()
    }

    private func stop() {
        player?.stop(); player = nil
        if speech.isSpeaking { speech.stopSpeaking(at: .immediate) }
        playingKind = nil; playingUntil = .distantPast
        finishSoon(after: 0.2)
    }

    private func play(_ kind: String, _ one: [String: Any], _ language: String) -> Bool {
        let now = Date()
        if playingKind != nil && now < playingUntil { return false }   // one alert at a time
        let mode = one["mode"] as? String ?? "off"
        let seconds = min(30, max(1, NuqatiInCabAlerts.number(one, "duration_s", 5)))
        let session = AVAudioSession.sharedInstance()
        do {
            try session.setCategory(.playback, mode: .voicePrompt, options: [.duckOthers, .interruptSpokenAudioAndMixWithOthers])
            try session.setActive(true)
        } catch { return false }
        playingKind = kind
        var length = 0.0
        if mode == "buzzer" || mode == "both" {
            player = try? AVAudioPlayer(data: NuqatiInCabAlerts.beeps(seconds: seconds))
            player?.volume = 1
            player?.play()
            length = seconds
        }
        if mode == "voice" || mode == "both" {
            let words = one["words"] as? [String: Any] ?? [:]
            let code = language == "ar" ? "ar-SA" : language == "ur" ? "ur-PK" : "en-US"
            var voice = AVSpeechSynthesisVoice(language: code)
            var text = words[language] as? String ?? ""
            // Urdu (19 December 2026, the owner: it spoke English): an iPhone has no Urdu voice, so the Hindi voice reads the same
            // Urdu written in Devanagari (spoken Urdu and Hindi sound the same). English only when neither is there.
            if language == "ur" && voice == nil, let hindi = AVSpeechSynthesisVoice(language: "hi-IN"), let spoken = words["ur_spoken"] as? String, !spoken.isEmpty {
                voice = hindi; text = spoken
            }
            if voice == nil || text.isEmpty { voice = AVSpeechSynthesisVoice(language: "en-US"); text = words["en"] as? String ?? "" }
            let utterance = AVSpeechUtterance(string: text)
            utterance.voice = voice
            utterance.volume = 1
            utterance.preUtteranceDelay = length > 0 ? length + 0.3 : 0
            if !text.isEmpty { speech.speak(utterance) }
            length += 4.5
        }
        playingUntil = now.addingTimeInterval(length)
        finishSoon(after: length + 0.5)
        return true
    }

    /// The other sounds (music, a navigation app) come back once the alert is over.
    private func finishSoon(after seconds: Double) {
        release?.cancel()
        let work = DispatchWorkItem { [weak self] in
            guard let self = self, Date() >= self.playingUntil, !self.speech.isSpeaking else { return }
            self.playingKind = nil
            try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
        }
        release = work
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds, execute: work)
    }

    /// An alarm-like buzz made here, nothing to ship: 2.4 kHz beeps of 0.12 s with 0.08 s between them, for the chosen seconds.
    static func beeps(seconds: Double) -> Data {
        let rate = 22050, total = Int(Double(rate) * seconds)
        var samples = [Int16](repeating: 0, count: total)
        let period = Int(0.2 * Double(rate)), on = Int(0.12 * Double(rate))
        for i in 0..<total where i % period < on {
            samples[i] = Int16(sin(2 * Double.pi * 2400 * Double(i) / Double(rate)) * 26000)
        }
        var data = Data()
        func add<T>(_ value: T) { var v = value; data.append(Data(bytes: &v, count: MemoryLayout<T>.size)) }
        data.append("RIFF".data(using: .ascii)!); add(UInt32(36 + total * 2).littleEndian)
        data.append("WAVEfmt ".data(using: .ascii)!); add(UInt32(16).littleEndian); add(UInt16(1).littleEndian); add(UInt16(1).littleEndian)
        add(UInt32(rate).littleEndian); add(UInt32(rate * 2).littleEndian); add(UInt16(2).littleEndian); add(UInt16(16).littleEndian)
        data.append("data".data(using: .ascii)!); add(UInt32(total * 2).littleEndian)
        samples.withUnsafeBufferPointer { data.append(Data(buffer: $0)) }
        return data
    }
}
