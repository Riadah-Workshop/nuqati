// Nuqati Driver: the score on the iPhone Home Screen and Lock Screen (the owner, 2026-12-10: "show him his score, a number").
//
// Three sizes: small (the ring), wide (the ring with trips, distance and the last 7 days) and the round Lock Screen gauge. Since
// December 2026 the number is yesterday's score (05:00 to 05:00 Riyadh), new every morning at 5 AM. The app writes what it last
// heard from the server (JSON) into a keychain item in the group the two share ("<team>.<the app's bundle id>.widget", service
// "nuqati.score.widget") with a widget pass, and asks WidgetKit to redraw (NuqatiIOSNativeTracking.swift, "updateScoreWidget").
// Just after 5 AM the widget asks the server itself with that pass (/api/v1/mobile/score-widget), which reads only this driver's
// score. Signed out, or nothing written yet: "Open Nuqati".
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
    // December 2026, the day score: "period" is then "daily" and score, rag, trips and distanceKm are yesterday's (05:00 to 05:00
    // Riyadh). bars: the last 7 days, oldest first. pass + api: the widget reads the next day's numbers by itself at 5 AM.
    var day: String?
    var dayReason: String?      // "insufficient_distance" or "no_trips" when yesterday has no score
    var minKm: Double?
    var bars: [NuqatiBar]?
    var nextRefresh: Double?    // seconds since 1970: the next 5 AM in Riyadh
    var pass: String?
    var api: String?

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

struct NuqatiBar: Codable {
    var s: Double?
    var r: String?
}

extension NuqatiScore {
    /// The server's answer (/api/v1/mobile/score-widget) in the widget's own shape: the same choices as nuqatiScoreWidgetData in
    /// the app (driver_app/nuqati_driver_help.dart). Keeps the language, the pass and the address it already had.
    static func from(server: [String: Any], keeping old: NuqatiScore) -> NuqatiScore {
        func num(_ v: Any?) -> Double? { (v as? NSNumber).map { $0.doubleValue }.flatMap { $0.isFinite ? $0 : nil } }
        func colour(_ v: Any?) -> String? { let r = v as? String; return ["green", "amber", "red"].contains(r ?? "") ? r : nil }
        var out = old
        let day = server["yesterday"] as? [String: Any]
        out.score = num(day?["score"] ?? server["score"])
        out.rag = colour(day?["rag"] ?? server["rag"])
        out.period = day == nil ? ((server["period"] as? String) == "monthly" ? "monthly" : "weekly") : "daily"
        out.higherIsBetter = (server["score_direction"] as? String) != "lower_is_better"
        out.trips = (day?["trips"] ?? server["trips"]) as? Int
        out.distanceKm = num(day?["distance_km"] ?? server["distance_km"])
        out.lastTrip = num((server["last_trip"] as? [String: Any])?["score"])
        out.day = day?["date"] as? String
        out.dayReason = day?["reason"] as? String
        out.minKm = num(server["minimum_distance_km"])
        out.bars = (server["daily"] as? [[String: Any]])?.map { NuqatiBar(s: num($0["score"]), r: colour($0["rag"])) }
        if let text = server["next_refresh_at"] as? String, let at = ISO8601DateFormatter().date(from: text) { out.nextRefresh = at.timeIntervalSince1970 }
        out.updatedAt = Date().timeIntervalSince1970
        return out
    }

    /// Asks the server with the widget's pass. nil when there is no pass, no internet or the pass was refused (signed out).
    static func fetch(_ old: NuqatiScore) async -> NuqatiScore? {
        guard let pass = old.pass, let base = old.api, base.hasPrefix("https://"),
              let url = URL(string: base + "/api/v1/mobile/score-widget") else { return nil }
        var request = URLRequest(url: url, timeoutInterval: 12)
        request.setValue("Bearer " + pass, forHTTPHeaderField: "Authorization")
        guard let (data, response) = try? await URLSession.shared.data(for: request),
              (response as? HTTPURLResponse)?.statusCode == 200,
              let json = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else { return nil }
        return from(server: json, keeping: old)
    }

    /// Keeps what the widget read, so the next snapshot shows it too (the same keychain item the app writes).
    static func store(_ value: NuqatiScore) {
        guard let data = try? JSONEncoder().encode(value) else { return }
        let item: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service,
                                   kSecAttrAccount as String: account, kSecAttrAccessGroup as String: keychainGroup]
        SecItemUpdate(item as CFDictionary, [kSecValueData as String: data] as CFDictionary)
    }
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
        // The app reloads the timeline whenever it writes a new score. By itself the widget asks the server just after 5 AM in
        // Riyadh, when yesterday's score is new; if that fails (no internet) it tries again in 20 minutes.
        Task {
            var value = NuqatiScore.read()
            var failed = false
            if let stored = value, stored.pass != nil, (stored.nextRefresh ?? 0) <= Date().timeIntervalSince1970 {
                if let fresh = await NuqatiScore.fetch(stored) { value = fresh; NuqatiScore.store(fresh) } else { failed = true }
            }
            let next: Date
            if failed { next = Date().addingTimeInterval(20 * 60) }
            else if let at = value?.nextRefresh, at > Date().timeIntervalSince1970 { next = Date(timeIntervalSince1970: at + 60) }
            else { next = Date().addingTimeInterval(30 * 60) }
            completion(Timeline(entries: [NuqatiScoreEntry(date: Date(), value: value)], policy: .after(next)))
        }
    }
}

// ---- Words (the widget cannot read the app's Flutter strings) -------------------------------------------------------------------

struct NuqatiWords {
    let language: String
    private func pick(_ en: String, _ ar: String, _ ur: String) -> String { language == "ar" ? ar : (language == "ur" ? ur : en) }
    var rightToLeft: Bool { language == "ar" || language == "ur" }
    func period(_ period: String?) -> String {
        if period == "daily" { return pick("Yesterday", "أمس", "کل") }
        return period == "monthly" ? pick("This month", "هذا الشهر", "اس مہینے") : pick("Last 7 days", "آخر 7 أيام", "پچھلے 7 دن")
    }
    /// Why yesterday has no number: no trips, or too little driving for the company's minimum.
    func noDayScore(_ value: NuqatiScore) -> String {
        if value.dayReason == "no_trips" || (value.trips ?? 0) == 0 { return pick("No trips yesterday", "لا رحلات أمس", "کل کوئی سفر نہیں") }
        let km = Int((value.distanceKm ?? 0).rounded())
        return pick("Not enough driving (\(km) km)", "قيادة غير كافية (\(km) كم)", "ناکافی ڈرائیونگ (\(km) کلومیٹر)")
    }
    var lastDays: String { pick("Last 7 days", "آخر 7 أيام", "پچھلے 7 دن") }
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
                Text(value.score == nil ? (value.period == "daily" ? words.noDayScore(value) : words.noScore) : words.level(value.rag))
                    .font(.caption2).foregroundStyle(value.score == nil ? Color.secondary : nuqatiColor(value.rag))
                    .lineLimit(1).minimumScaleFactor(0.7)
            }
            .environment(\.layoutDirection, words.rightToLeft ? .rightToLeft : .leftToRight)
        } else {
            NuqatiSignedOutView(words: words)
        }
    }
}

/// The last 7 days, oldest first: a bar's height is the day's score out of 100 (full under "lower is better", the colour says the
/// level); a day without a score is a short grey stub.
struct NuqatiBars: View {
    let bars: [NuqatiBar]
    let higherIsBetter: Bool
    var body: some View {
        HStack(alignment: .bottom, spacing: 4) {
            ForEach(Array(bars.suffix(7).enumerated()), id: \.offset) { _, bar in
                let fill: CGFloat = bar.s == nil ? 0.08 : (higherIsBetter ? CGFloat(min(1, max(0.08, (bar.s ?? 0) / 100))) : 1)
                RoundedRectangle(cornerRadius: 2)
                    .fill(bar.s == nil ? Color.primary.opacity(0.18) : nuqatiColor(bar.r))
                    .frame(height: 22 * fill)
                    .frame(maxWidth: .infinity, maxHeight: 22, alignment: .bottom)
            }
        }
        .frame(height: 22)
        .environment(\.layoutDirection, .leftToRight)   // time runs left to right in every language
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
                    if value.period != "daily" { NuqatiFact(label: words.lastTrip, text: nuqatiNumber(value.lastTrip)) }
                    NuqatiFact(label: words.trips, text: value.trips.map(String.init) ?? "—")
                    NuqatiFact(label: words.distance, text: value.distanceKm.map { "\(Int($0.rounded())) \(words.km)" } ?? "—")
                    if value.period == "daily" && value.score == nil {
                        Text(words.noDayScore(value)).font(.caption2).foregroundStyle(.secondary).lineLimit(1).minimumScaleFactor(0.7)
                    }
                    if let bars = value.bars, !bars.isEmpty { NuqatiBars(bars: bars, higherIsBetter: value.higherIsBetter ?? true) }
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
        .description("Yesterday's safety score, new every morning at 5 AM, with the last 7 days.")
        .supportedFamilies([.systemSmall, .systemMedium, .accessoryCircular])
    }
}

@main
struct NuqatiScoreWidgetBundle: WidgetBundle {
    var body: some Widget { NuqatiScoreWidget() }
}
