// Nuqati Driver: the score on the iPhone Home Screen and Lock Screen (the owner, 2026-12-10: "show him his score, a number").
//
// Three sizes: small (the ring), wide (the ring with three facts beside it) and the round Lock Screen gauge. The widget has no
// network and no sign-in of its own: the app writes what it last heard from the server (JSON) into a keychain item in the group the
// two share ("<team>.<the app's bundle id>.widget", service "nuqati.score.widget") and asks WidgetKit to redraw
// (NuqatiIOSNativeTracking.swift, "updateScoreWidget"). Signed out, or nothing written yet: "Open Nuqati".
// A keychain group and not an App Group: automatic signing cannot create an App Group, and every profile allows the team's own
// keychain groups.
//
// This file is the whole extension. ops/ios/add_score_widget.rb adds it to the generated Xcode project as the target
// "NuqatiScoreWidget"; nothing here is compiled into the app itself.
import Security
import SwiftUI
import WidgetKit

struct NuqatiScore: Codable {
    var score: Double?          // the safety score of the period; nil while it holds too little driving
    var period: String?         // "weekly" (the last 7 days) or "monthly" (this month): the company's choice on the dashboard
    var rag: String?            // "green", "amber", "red"
    var higherIsBetter: Bool?   // false under the Flexible RAG model (no ring fill from the number then)
    var trips: Int?
    var distanceKm: Double?
    var lastTrip: Double?
    var language: String?       // "en", "ar", "ur": the app's own language choice
    var updatedAt: Double?      // seconds since 1970

    static let service = "nuqati.score.widget"
    static let account = "score"

    /// "<team>.<the app's bundle id>.widget". The extension's own id is the app's with ".ScoreWidget" at the end; the team's prefix
    /// is in Info.plist (ops/ios/add_score_widget.rb).
    static var keychainGroup: String {
        let id = Bundle.main.bundleIdentifier ?? ""
        let suffix = ".ScoreWidget"
        let prefix = Bundle.main.object(forInfoDictionaryKey: "NuqatiAppIdentifierPrefix") as? String ?? ""
        return prefix + (id.hasSuffix(suffix) ? String(id.dropLast(suffix.count)) : id) + ".widget"
    }

    static func read() -> NuqatiScore? {
        let query: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service,
                                    kSecAttrAccount as String: account, kSecAttrAccessGroup as String: keychainGroup,
                                    kSecReturnData as String: true, kSecMatchLimit as String: kSecMatchLimitOne]
        var found: CFTypeRef?
        guard SecItemCopyMatching(query as CFDictionary, &found) == errSecSuccess, let data = found as? Data else { return nil }
        return try? JSONDecoder().decode(NuqatiScore.self, from: data)
    }

    static let sample = NuqatiScore(score: 92, period: "weekly", rag: "green", higherIsBetter: true, trips: 18, distanceKm: 640, lastTrip: 96, language: "en",
                                    updatedAt: Date().timeIntervalSince1970)
}

struct NuqatiScoreEntry: TimelineEntry {
    let date: Date
    let value: NuqatiScore?
}

struct NuqatiScoreProvider: TimelineProvider {
    func placeholder(in context: Context) -> NuqatiScoreEntry { NuqatiScoreEntry(date: Date(), value: .sample) }

    func getSnapshot(in context: Context, completion: @escaping (NuqatiScoreEntry) -> Void) {
        completion(NuqatiScoreEntry(date: Date(), value: context.isPreview ? .sample : NuqatiScore.read()))
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<NuqatiScoreEntry>) -> Void) {
        // The app reloads the timeline whenever it writes a new score; this is only so "updated" never looks frozen for long.
        let entry = NuqatiScoreEntry(date: Date(), value: NuqatiScore.read())
        completion(Timeline(entries: [entry], policy: .after(Date().addingTimeInterval(30 * 60))))
    }
}

// ---- Words (the widget cannot read the app's Flutter strings) -------------------------------------------------------------------

struct NuqatiWords {
    let language: String
    private func pick(_ en: String, _ ar: String, _ ur: String) -> String { language == "ar" ? ar : (language == "ur" ? ur : en) }
    var rightToLeft: Bool { language == "ar" || language == "ur" }
    func period(_ period: String?) -> String {
        period == "monthly" ? pick("This month", "هذا الشهر", "اس مہینے") : pick("Last 7 days", "آخر 7 أيام", "پچھلے 7 دن")
    }
    var open: String { pick("Open Nuqati", "افتح نقاطي", "نقاطی کھولیں") }
    var noScore: String { pick("Drive more to get a score", "قُد أكثر لتحصل على درجة", "اسکور کے لیے مزید ڈرائیو کریں") }
    var trips: String { pick("Trips", "الرحلات", "سفر") }
    var distance: String { pick("Distance", "المسافة", "فاصلہ") }
    var lastTrip: String { pick("Last trip", "آخر رحلة", "آخری سفر") }
    var km: String { pick("km", "كم", "کلومیٹر") }
    var updated: String { pick("Updated", "حُدّث", "تازہ") }
    func level(_ rag: String?) -> String {
        switch rag {
        case "green": return pick("Excellent", "ممتاز", "بہترین")
        case "amber": return pick("Good, can improve", "جيد، يمكن التحسين", "اچھا، بہتر ہو سکتا ہے")
        case "red": return pick("Needs attention", "يحتاج إلى انتباه", "توجہ درکار ہے")
        default: return ""
        }
    }
}

func nuqatiColor(_ rag: String?) -> Color {
    switch rag {
    case "green": return Color(red: 0.11, green: 0.62, blue: 0.46)
    case "amber": return Color(red: 0.94, green: 0.62, blue: 0.15)
    case "red": return Color(red: 0.89, green: 0.29, blue: 0.29)
    default: return Color.secondary
    }
}

/// "92" for a whole number, "91.5" otherwise. Always Western digits, as in the app.
func nuqatiNumber(_ value: Double?) -> String {
    guard let value = value, value.isFinite else { return "—" }
    let rounded = (value * 10).rounded() / 10
    return rounded == rounded.rounded() ? String(Int(rounded)) : String(format: "%.1f", rounded)
}

/// How much of the ring is filled: the score out of 100; full when the model is "lower is better" (the colour says the level).
func nuqatiRingFill(_ value: NuqatiScore) -> Double {
    guard let score = value.score else { return 0 }
    if value.higherIsBetter == false { return 1 }
    return min(1, max(0, score / 100))
}

// ---- Views ---------------------------------------------------------------------------------------------------------------------

struct NuqatiRing: View {
    let value: NuqatiScore
    var line: CGFloat = 9

    var body: some View {
        ZStack {
            Circle().stroke(Color.primary.opacity(0.12), lineWidth: line)
            Circle().trim(from: 0, to: nuqatiRingFill(value))
                .stroke(nuqatiColor(value.rag), style: StrokeStyle(lineWidth: line, lineCap: .round))
                .rotationEffect(.degrees(-90))
            Text(nuqatiNumber(value.score))
                .font(.system(size: 30, weight: .bold, design: .rounded))
                .minimumScaleFactor(0.5).lineLimit(1)
                .padding(.horizontal, line + 4)
        }
    }
}

struct NuqatiSmallView: View {
    let value: NuqatiScore?

    var body: some View {
        let words = NuqatiWords(language: value?.language ?? "en")
        if let value = value {
            VStack(spacing: 6) {
                HStack { Text("Nuqati").font(.caption2).bold(); Spacer(); Text(words.period(value.period)).font(.caption2).foregroundStyle(.secondary) }
                NuqatiRing(value: value)
                Text(value.score == nil ? words.noScore : words.level(value.rag))
                    .font(.caption2).foregroundStyle(value.score == nil ? Color.secondary : nuqatiColor(value.rag))
                    .lineLimit(1).minimumScaleFactor(0.7)
            }
            .environment(\.layoutDirection, words.rightToLeft ? .rightToLeft : .leftToRight)
        } else {
            NuqatiSignedOutView(words: words)
        }
    }
}

struct NuqatiFact: View {
    let label: String
    let text: String
    var body: some View {
        HStack { Text(label).foregroundStyle(.secondary); Spacer(minLength: 6); Text(text).bold() }
            .font(.footnote).lineLimit(1).minimumScaleFactor(0.7)
    }
}

struct NuqatiMediumView: View {
    let value: NuqatiScore?

    var body: some View {
        let words = NuqatiWords(language: value?.language ?? "en")
        if let value = value {
            HStack(spacing: 14) {
                NuqatiRing(value: value, line: 10).frame(maxWidth: 108)
                VStack(alignment: .leading, spacing: 7) {
                    HStack { Text("Nuqati").font(.caption).bold(); Spacer(); Text(words.period(value.period)).font(.caption).foregroundStyle(.secondary) }
                    NuqatiFact(label: words.lastTrip, text: nuqatiNumber(value.lastTrip))
                    NuqatiFact(label: words.trips, text: value.trips.map(String.init) ?? "—")
                    NuqatiFact(label: words.distance, text: value.distanceKm.map { "\(Int($0.rounded())) \(words.km)" } ?? "—")
                    if let stamp = value.updatedAt {
                        (Text(words.updated + " ") + Text(Date(timeIntervalSince1970: stamp), style: .time))
                            .font(.caption2).foregroundStyle(.secondary).lineLimit(1)
                    }
                }
            }
            .environment(\.layoutDirection, words.rightToLeft ? .rightToLeft : .leftToRight)
        } else {
            NuqatiSignedOutView(words: words)
        }
    }
}

/// The Lock Screen gauge: one colour only there, so the number and how full the ring is carry everything.
struct NuqatiLockView: View {
    let value: NuqatiScore?

    var body: some View {
        if let value = value, value.score != nil {
            Gauge(value: nuqatiRingFill(value)) { Text("N") } currentValueLabel: { Text(nuqatiNumber(value.score)) }
                .gaugeStyle(.accessoryCircularCapacity)
        } else {
            ZStack { AccessoryWidgetBackground(); Text("N").font(.system(size: 22, weight: .bold, design: .rounded)) }
        }
    }
}

struct NuqatiSignedOutView: View {
    let words: NuqatiWords
    var body: some View {
        VStack(spacing: 6) {
            Text("Nuqati").font(.headline)
            Text(words.open).font(.caption).foregroundStyle(.secondary).multilineTextAlignment(.center)
        }
    }
}

struct NuqatiScoreView: View {
    @Environment(\.widgetFamily) private var family
    let entry: NuqatiScoreEntry

    var body: some View {
        switch family {
        case .accessoryCircular: NuqatiLockView(value: entry.value)
        case .systemMedium: NuqatiMediumView(value: entry.value)
        default: NuqatiSmallView(value: entry.value)
        }
    }
}

struct NuqatiScoreWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: "NuqatiScoreWidget", provider: NuqatiScoreProvider()) { entry in
            NuqatiScoreView(entry: entry).containerBackground(.fill.tertiary, for: .widget)
        }
        .configurationDisplayName("Nuqati score")
        .description("Your safety score for the last 7 days or this month.")
        .supportedFamilies([.systemSmall, .systemMedium, .accessoryCircular])
    }
}

@main
struct NuqatiScoreWidgetBundle: WidgetBundle {
    var body: some Widget { NuqatiScoreWidget() }
}
