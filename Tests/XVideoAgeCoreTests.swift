import XCTest
@testable import XVideoAgeCore

final class XVideoAgeCoreTests: XCTestCase {
    func testExtractTweetIDVariants() {
        XCTAssertEqual(
            VideoAgeAnalyzer.extractTweetID(from: "https://x.com/NASA/status/1850000000000000000?s=46"),
            1_850_000_000_000_000_000
        )
        XCTAssertEqual(
            VideoAgeAnalyzer.extractTweetID(from: "Check out this video https://twitter.com/user/status/1400000000000000000/video/1"),
            1_400_000_000_000_000_000
        )
        XCTAssertEqual(
            VideoAgeAnalyzer.extractTweetID(from: "https://mobile.twitter.com/i/web/status/1500000000000000000"),
            1_500_000_000_000_000_000
        )
        XCTAssertNil(VideoAgeAnalyzer.extractTweetID(from: "https://example.com/not-a-tweet"))
    }

    func testDecodeSnowflakeDate() {
        // Known reference: Snowflake ID 1266855794139111424 -> 2020-05-30T22:18:17.242Z
        let date = VideoAgeAnalyzer.decodeSnowflake(1_266_855_794_139_111_424)
        XCTAssertNotNil(date)
        let components = Calendar(identifier: .gregorian).dateComponents(in: TimeZone(secondsFromGMT: 0)!, from: date!)
        XCTAssertEqual(components.year, 2020)
        XCTAssertEqual(components.month, 5)
        XCTAssertEqual(components.day, 30)
    }

    func testSyndicationDetectsRecycledVideoFromSourceStatus() throws {
        // Post is from 2024, embedded video is from 2020
        let postID: UInt64 = 1_800_000_000_000_000_000
        let sourceVideoPostID: UInt64 = 1_266_855_794_139_111_424
        let postDate = try XCTUnwrap(VideoAgeAnalyzer.decodeSnowflake(postID))

        let json: [String: Any] = [
            "user": ["screen_name": "reposter"],
            "text": "Crazy clip!",
            "mediaDetails": [
                [
                    "type": "video",
                    "id_str": "1266855700000000000",
                    "source_status_id_str": String(sourceVideoPostID)
                ]
            ]
        ]
        let data = try JSONSerialization.data(withJSONObject: json)
        let result = try XCTUnwrap(VideoAgeAnalyzer.parseSyndicationJSON(data, tweetID: postID, postDate: postDate))

        XCTAssertTrue(result.hasVideo)
        XCTAssertTrue(result.isRecycled)
        XCTAssertEqual(result.authorHandle, "@reposter")
        XCTAssertEqual(result.ageTier(relativeTo: postDate), .old)
        XCTAssertNotNil(result.recycledGapString())
    }

    func testAgeTiersAndFormatting() {
        let now = Date(timeIntervalSince1970: 1_764_000_000)

        let fresh = VideoAgeResult(
            tweetID: 1, postDate: now, videoDate: now.addingTimeInterval(-3 * 3600),
            source: .mediaSnowflake, hasVideo: true, authorHandle: nil, summaryText: nil
        )
        XCTAssertEqual(fresh.ageTier(relativeTo: now), .fresh)
        XCTAssertEqual(fresh.shortAgeString(relativeTo: now), "3h")
        XCTAssertFalse(fresh.isRecycled)

        let aging = VideoAgeResult(
            tweetID: 2, postDate: now, videoDate: now.addingTimeInterval(-180 * 86_400),
            source: .mediaSnowflake, hasVideo: true, authorHandle: nil, summaryText: nil
        )
        XCTAssertEqual(aging.ageTier(relativeTo: now), .aging)
        XCTAssertEqual(aging.shortAgeString(relativeTo: now), "6mo")

        let old = VideoAgeResult(
            tweetID: 3, postDate: now, videoDate: now.addingTimeInterval(-800 * 86_400),
            source: .sourceTweet, hasVideo: true, authorHandle: nil, summaryText: nil
        )
        XCTAssertEqual(old.ageTier(relativeTo: now), .old)
        XCTAssertEqual(old.shortAgeString(relativeTo: now), "2y 2mo")
    }
}
