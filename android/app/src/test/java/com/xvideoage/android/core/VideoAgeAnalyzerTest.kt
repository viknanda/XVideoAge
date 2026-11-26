package com.xvideoage.android.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test
import java.time.Instant
import java.time.LocalDate

class VideoAgeAnalyzerTest {
    @Test
    fun extractTweetId_supportsXAndTwitterUrls() {
        assertEquals(
            1850000000000000000L,
            VideoAgeAnalyzer.extractTweetId("Check this out https://x.com/user/status/1850000000000000000?s=20"),
        )
        assertEquals(
            1234567890123456789L,
            VideoAgeAnalyzer.extractTweetId("https://twitter.com/i/web/status/1234567890123456789"),
        )
        assertNull(VideoAgeAnalyzer.extractTweetId("https://example.com/no-status-here"))
    }

    @Test
    fun decodeSnowflake_extractsExpectedTimestamp() {
        // Tweet ID 20000000000000000 -> (20000000000000000 >> 22) + 1288834974657
        val decoded = VideoAgeAnalyzer.decodeSnowflake(20_000_000_000_000_000L)
        assertNotNull(decoded)
        assertEquals(Instant.ofEpochMilli((20_000_000_000_000_000L ushr 22) + 1_288_834_974_657L), decoded)
        assertNull(VideoAgeAnalyzer.decodeSnowflake(12345L))
    }

    @Test
    fun extractMediaIdFromThumb_parsesVideoThumbUrl() {
        val url = "https://pbs.twimg.com/ext_tw_video_thumb/1750000000000000000/pu/img/abc.jpg"
        assertEquals(1750000000000000000L, VideoAgeAnalyzer.extractMediaIdFromThumb(url))
        assertNull(VideoAgeAnalyzer.extractMediaIdFromThumb("https://pbs.twimg.com/media/abc.jpg"))
    }

    @Test
    fun parseFxTwitterJson_extractsPrimaryAndQuotedVideo() {
        val json = """
            {
              "tweet": {
                "text": "Look at this clip",
                "author": { "screen_name": "alice" },
                "media": {
                  "videos": [
                    { "thumbnail_url": "https://pbs.twimg.com/ext_tw_video_thumb/1750000000000000000/pu/img/x.jpg" }
                  ]
                },
                "community_note": { "text": "Original from 2021" }
              }
            }
        """.trimIndent()
        val parsed = VideoAgeAnalyzer.parseFxTwitterJson(json, 1850000000000000000L)
        assertNotNull(parsed)
        assertEquals("alice", parsed!!.authorHandle)
        assertEquals("Look at this clip", parsed.tweetText)
        assertEquals("Original from 2021", parsed.communityNote)
        assertNotNull(parsed.thumbUrl)
    }

    @Test
    fun parseGeminiResponse_extractsDateAndSummary() {
        val json = """
            {
              "candidates": [
                {
                  "content": {
                    "parts": [
                      { "text": "2021-05-12 | First posted on YouTube in May 2021." }
                    ]
                  }
                }
              ]
            }
        """.trimIndent()
        val signal = VideoAgeAnalyzer.parseGeminiResponse(json)
        assertEquals(LocalDate.of(2021, 5, 12), signal.earliestDate)
        assertEquals("First posted on YouTube in May 2021.", signal.summary)
        assertNull(signal.errorMessage)
    }

    @Test
    fun parseGeminiResponse_handlesNoneAndErrors() {
        val noneJson = """
            {"candidates":[{"content":{"parts":[{"text":"NONE | No earlier web appearance found."}]}}]}
        """.trimIndent()
        val noneSignal = VideoAgeAnalyzer.parseGeminiResponse(noneJson)
        assertNull(noneSignal.earliestDate)
        assertEquals("No earlier web appearance found.", noneSignal.summary)

        val errJson = """{"error":{"message":"Quota exceeded"}}"""
        val errSignal = VideoAgeAnalyzer.parseGeminiResponse(errJson)
        assertEquals("Quota exceeded", errSignal.errorMessage)
    }
}
