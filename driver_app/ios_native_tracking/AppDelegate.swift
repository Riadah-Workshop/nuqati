import UIKit
import Flutter

// Flutter 3.41+ starts iOS apps with the UIScene lifecycle: the Flutter engine is created by the scene, so there is no window or
// FlutterViewController here yet, and plugins and platform channels must be registered in didInitializeImplicitFlutterEngine.
// (Installing the recorder from didFinishLaunching by looking for the window's root view controller silently does nothing under
// UIScene, and every call on the "nuqati/native_tracking" channel then fails.) ops/ios/prepare_ios_project.py refuses a generated project that does not
// use this structure, and the iOS CI job proves the channel answers on a simulator.
@main
@objc class AppDelegate: FlutterAppDelegate, FlutterImplicitEngineDelegate {
  override func application(
    _ application: UIApplication,
    didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
  ) -> Bool {
    let launched = super.application(application, didFinishLaunchingWithOptions: launchOptions)
    // When iOS starts the app in the background for a location event (the trip of a closed app begins) there is no screen, so no Flutter
    // engine and no call to install() below: the recorder has to take its place here. It resumes the location updates and begins the trip.
    NuqatiIOSNativeTracking.shared.launched(byLocationEvent: launchOptions?[.location] != nil)
    // Asks Apple for this phone's notification address. iOS issues it whether or not the driver has allowed notifications (showing them is
    // the driver's choice in Settings); the app then gives it to the server, which uses it when a manager sends a message.
    application.registerForRemoteNotifications()
    return launched
  }

  override func application(_ application: UIApplication, didRegisterForRemoteNotificationsWithDeviceToken deviceToken: Data) {
    NuqatiIOSNativeTracking.shared.pushRegistered(deviceToken)
    super.application(application, didRegisterForRemoteNotificationsWithDeviceToken: deviceToken)
  }

  override func application(_ application: UIApplication, didFailToRegisterForRemoteNotificationsWithError error: Error) {
    NuqatiIOSNativeTracking.shared.pushFailed(error)
    super.application(application, didFailToRegisterForRemoteNotificationsWithError: error)
  }

  func didInitializeImplicitFlutterEngine(_ engineBridge: FlutterImplicitEngineBridge) {
    GeneratedPluginRegistrant.register(with: engineBridge.pluginRegistry)
    NuqatiIOSNativeTracking.shared.install(messenger: engineBridge.applicationRegistrar.messenger())
  }
}
