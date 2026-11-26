import Foundation

/// Visual freshness tier for a video's age.
public enum AgeTier: String, Equatable, Sendable {
    case fresh      // < 7 days
    case recent     // 7 days ..< 90 days
    case aging      // 90 days ..< 365 days
    case old        // >= 1 year

    public var label: String {
        switch self {
        case .fresh:  return "Fresh"
        case .recent: return "Recent"
        case .aging:  return "Months Old"
        case .old:    return "Old Video"
        }
    }
}

/// Where the detected video timestamp came from.
public enum TimestampSource: String, Equatable, Sendable {
    case sourceTweet    = "Original source post"
    case mediaSnowflake = "Original video upload"
    case quotedTweet    = "Quoted post video"
    case postSnowflake  = "Post timestamp"
}

/// Result of inspecting an X/Twitter post URL for embedded video age.
public struct VideoAgeResult: Equatable, Sendable {
    public let tweetID: UInt64
    public let postDate: Date
    public let videoDate: Date
    public let source: TimestampSource
    public let hasVideo: Bool
    public let authorHandle: String?
    public let summaryText: String?

    /// True when the underlying video is meaningfully older (> 7 days) than the post sharing it.
    public var isRecycled: Bool {
        postDate.timeIntervalSince(videoDate) > 7 * 24 * 3600
    }

    public func ageTier(relativeTo now: Date = Date()) -> AgeTier {
        let days = max(0, now.timeIntervalSince(videoDate) / 86_400)
        switch days {
        case ..<7:   return .fresh
        case ..<90:  return .recent
        case ..<365: return .aging
        default:     return .old
        }
    }

    public func shortAgeString(relativeTo now: Date = Date()) -> String {
        VideoAgeAnalyzer.formatShortAge(from: videoDate, to: now)
    }

    public func recycledGapString() -> String? {
        guard isRecycled else { return nil }
        return VideoAgeAnalyzer.formatShortAge(from: videoDate, to: postDate)
    }
}

public enum VideoAgeError: LocalizedError, Equatable {
    case invalidURL

    public var errorDescription: String? {
        switch self {
        case .invalidURL:
            return "Couldn't find an X / Twitter post link."
        }
    }
}

/// Zero-dependency analyzer that extracts an embedded video's original age from an X post URL.
public struct VideoAgeAnalyzer: Sendable {
    /// Twitter/X Snowflake epoch: 2010-11-04T01:42:54.657Z (ms).
    public static let twitterEpochMs: UInt64 = 1_288_834_974_657

    private let session: URLSession

    public init(session: URLSession? = nil) {
        if let session {
            self.session = session
        } else {
            let config = URLSessionConfiguration.ephemeral
            config.timeoutIntervalForRequest = 4.0
            config.timeoutIntervalForResource = 5.0
            self.session = URLSession(configuration: config)
        }
    }

    // MARK: - Public API

    /// Extracts a 64-bit Tweet Snowflake ID from a URL or share text containing an X/Twitter link.
    public static func extractTweetID(from input: String) -> UInt64? {
        let pattern = #"(?:https?://)?(?:(?:www|mobile)\.)?(?:x\.com|twitter\.com|fxtwitter\.com|vxtwitter\.com)/(?:[^/\s]+/status(?:es)?|i/web/status)/(\d{5,22})"#
        guard let regex = try? NSRegularExpression(pattern: pattern, options: [.caseInsensitive]) else {
            return nil
        }
        let range = NSRange(input.startIndex..., in: input)
        guard let match = regex.firstMatch(in: input, range: range),
              let idRange = Range(match.range(at: 1), in: input) else {
            return nil
        }
        return UInt64(input[idRange])
    }

    /// Decodes a Twitter/X 64-bit Snowflake ID (tweet ID or media ID) into its exact UTC Date.
    public static func decodeSnowflake(_ id: UInt64) -> Date? {
        // Pre-Snowflake IDs (before Nov 2010) are < 2^22 * 1000 roughly; sanity check.
        guard id > 1_000_000_000_000 else { return nil }
        let timestampMs = (id >> 22) + twitterEpochMs
        return Date(timeIntervalSince1970: Double(timestampMs) / 1000.0)
    }

    /// Deterministic token required by X's public embed syndication endpoint.
    public static func syndicationToken(for tweetID: UInt64) -> String {
        let value = (Double(tweetID) / 1e15) * Double.pi
        return base36(value).replacingOccurrences(of: "0", with: "").replacingOccurrences(of: ".", with: "")
    }

    /// Compact human-readable age string like "3h", "5d", "4mo", "2y 3mo".
    public static func formatShortAge(from earlier: Date, to later: Date = Date()) -> String {
        let seconds = max(0, Int(later.timeIntervalSince(earlier)))
        if seconds < 60 { return "<1m" }
        let minutes = seconds / 60
        if minutes < 60 { return "\(minutes)m" }
        let hours = minutes / 60
        if hours < 24 { return "\(hours)h" }
        let days = hours / 24
        if days < 30 { return "\(days)d" }
        let months = days / 30
        if months < 12 { return "\(months)mo" }
        let years = days / 365
        let remMonths = (days % 365) / 30
        return remMonths > 0 ? "\(years)y \(remMonths)mo" : "\(years)y"
    }

    /// Analyzes an X post URL (or shared text containing one). Always returns a result if a valid
    /// Tweet ID is present, falling back cleanly to local Snowflake decoding when offline.
    public func analyze(input: String) async throws -> VideoAgeResult {
        guard let tweetID = Self.extractTweetID(from: input),
              let postDate = Self.decodeSnowflake(tweetID) else {
            throw VideoAgeError.invalidURL
        }

        // 1. Try X's official public syndication endpoint first (fast, no API key).
        if let result = await fetchFromSyndication(tweetID: tweetID, postDate: postDate) {
            return result
        }

        // 2. Fallback to FxTwitter public JSON API.
        if let result = await fetchFromFxTwitter(tweetID: tweetID, postDate: postDate) {
            return result
        }

        // 3. Zero-network instant fallback using the tweet's Snowflake ID.
        return VideoAgeResult(
            tweetID: tweetID,
            postDate: postDate,
            videoDate: postDate,
            source: .postSnowflake,
            hasVideo: false,
            authorHandle: nil,
            summaryText: nil
        )
    }

    // MARK: - Network Fetchers & Parsers

    private func fetchFromSyndication(tweetID: UInt64, postDate: Date) async -> VideoAgeResult? {
        let token = Self.syndicationToken(for: tweetID)
        guard let url = URL(string: "https://cdn.syndication.twimg.com/tweet-result?id=\(tweetID)&lang=en&token=\(token)") else {
            return nil
        }
        var request = URLRequest(url: url)
        request.setValue("application/json", forHTTPHeaderField: "Accept")

        guard let (data, response) = try? await session.data(for: request),
              let http = response as? HTTPURLResponse,
              (200..<300).contains(http.statusCode) else {
            return nil
        }
        return Self.parseSyndicationJSON(data, tweetID: tweetID, postDate: postDate)
    }

    /// Parses JSON from `cdn.syndication.twimg.com/tweet-result`. Exposed for unit testing.
    public static func parseSyndicationJSON(_ data: Data, tweetID: UInt64, postDate: Date) -> VideoAgeResult? {
        guard let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return nil
        }

        let user = json["user"] as? [String: Any]
        let handle = (user?["screen_name"] as? String).map { "@\($0)" }
        let text = json["text"] as? String

        var candidates: [(Date, TimestampSource)] = []
        var hasVideo = false

        // Inspect top-level mediaDetails
        if let media = json["mediaDetails"] as? [[String: Any]] {
            extractMediaCandidates(from: media, into: &candidates, hasVideo: &hasVideo)
        }

        // Inspect quoted tweet media (common when someone quotes an older video)
        if let quoted = json["quoted_tweet"] as? [String: Any] {
            if let qMedia = quoted["mediaDetails"] as? [[String: Any]] {
                var qHasVideo = false
                extractMediaCandidates(from: qMedia, into: &candidates, hasVideo: &qHasVideo)
                if qHasVideo {
                    hasVideo = true
                    if let qIDStr = quoted["id_str"] as? String,
                       let qID = UInt64(qIDStr),
                       let qDate = decodeSnowflake(qID) {
                        candidates.append((qDate, .quotedTweet))
                    }
                }
            }
        }

        // Pick the oldest trustworthy timestamp (preferring actual video/source dates).
        let oldest = candidates.min { $0.0 < $1.0 }
        let videoDate = oldest?.0 ?? postDate
        let source = oldest?.1 ?? .postSnowflake

        return VideoAgeResult(
            tweetID: tweetID,
            postDate: postDate,
            videoDate: videoDate,
            source: source,
            hasVideo: hasVideo,
            authorHandle: handle,
            summaryText: text
        )
    }

    private static func extractMediaCandidates(
        from mediaList: [[String: Any]],
        into candidates: inout [(Date, TimestampSource)],
        hasVideo: inout Bool
    ) {
        for item in mediaList {
            let type = (item["type"] as? String)?.lowercased() ?? ""
            let isVideo = type == "video" || type == "animated_gif"
            if isVideo { hasVideo = true }
            guard isVideo else { continue }

            // 1. source_status_id_str: present when embedding a video from an older tweet
            if let sourceStatusStr = item["source_status_id_str"] as? String,
               let sourceStatusID = UInt64(sourceStatusStr),
               let sourceDate = decodeSnowflake(sourceStatusID) {
                candidates.append((sourceDate, .sourceTweet))
            }

            // 2. Media's own Snowflake ID: reveals when the video file was uploaded to X
            if let mediaIDStr = item["id_str"] as? String,
               let mediaID = UInt64(mediaIDStr),
               let mediaDate = decodeSnowflake(mediaID) {
                candidates.append((mediaDate, .mediaSnowflake))
            }
        }
    }

    private func fetchFromFxTwitter(tweetID: UInt64, postDate: Date) async -> VideoAgeResult? {
        guard let url = URL(string: "https://api.fxtwitter.com/status/\(tweetID)") else {
            return nil
        }
        guard let (data, response) = try? await session.data(from: url),
              let http = response as? HTTPURLResponse,
              (200..<300).contains(http.statusCode),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let tweet = json["tweet"] as? [String: Any] else {
            return nil
        }

        let author = tweet["author"] as? [String: Any]
        let handle = (author?["screen_name"] as? String).map { "@\($0)" }
        let text = tweet["text"] as? String

        var hasVideo = false
        var bestDate = postDate
        var bestSource: TimestampSource = .postSnowflake

        if let media = tweet["media"] as? [String: Any],
           let videos = media["videos"] as? [[String: Any]], !videos.isEmpty {
            hasVideo = true
        }

        if let quote = tweet["quote"] as? [String: Any],
           let qMedia = quote["media"] as? [String: Any],
           let qVideos = qMedia["videos"] as? [[String: Any]], !qVideos.isEmpty {
            hasVideo = true
            if let qTimestamp = quote["created_timestamp"] as? Double {
                let qDate = Date(timeIntervalSince1970: qTimestamp)
                if qDate < bestDate {
                    bestDate = qDate
                    bestSource = .quotedTweet
                }
            }
        }

        return VideoAgeResult(
            tweetID: tweetID,
            postDate: postDate,
            videoDate: bestDate,
            source: bestSource,
            hasVideo: hasVideo,
            authorHandle: handle,
            summaryText: text
        )
    }

    // MARK: - Helpers

    private static func base36(_ value: Double) -> String {
        let digits = Array("0123456789abcdefghijklmnopqrstuvwxyz")
        var intPart = UInt64(value)
        var fracPart = value - Double(intPart)

        var intChars: [Character] = []
        if intPart == 0 {
            intChars.append("0")
        } else {
            while intPart > 0 {
                intChars.append(digits[Int(intPart % 36)])
                intPart /= 36
            }
            intChars.reverse()
        }

        var result = String(intChars)
        if fracPart > 0 {
            result.append(".")
            for _ in 0..<10 {
                fracPart *= 36
                let digit = Int(fracPart)
                result.append(digits[min(max(digit, 0), 35)])
                fracPart -= Double(digit)
                if fracPart == 0 { break }
            }
        }
        return result
    }
}
