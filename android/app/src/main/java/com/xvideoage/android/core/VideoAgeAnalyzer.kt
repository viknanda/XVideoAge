package com.xvideoage.android.core

import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneOffset
import java.time.temporal.ChronoUnit
import java.util.Base64

data class FxTwitterData(
    val authorHandle: String?,
    val tweetText: String?,
    val thumbUrl: String?,
    val quoteId: Long?,
    val communityNote: String?,
)

data class GeminiWebSignal(
    val earliestDate: LocalDate?,
    val summary: String,
    val errorMessage: String? = null,
)

data class VideoAgeResult(
    val tweetId: Long,
    val postDate: Instant,
    val videoDate: Instant,
    val sourceLabel: String,
    val authorHandle: String?,
    val thumbUrl: String?,
    val communityNote: String?,
    val webSignal: GeminiWebSignal?,
    val effectiveAgeDays: Long,
    val effectiveGapDays: Long,
    val usedWebSearchMode: Boolean,
) {
    fun badgeTitle(): String = when {
        effectiveAgeDays < 1 -> "🟢 Today · Seems Fresh..."
        effectiveAgeDays < 7 -> "🟢 ${effectiveAgeDays}d old · Seems Fresh..."
        effectiveAgeDays < 90 -> "🔵 ${effectiveAgeDays}d old · Recent"
        effectiveAgeDays < 365 -> "🟡 ${effectiveAgeDays / 30}mo old · Aging"
        else -> "🔴 ${effectiveAgeDays / 365}y+ old · Old Video"
    }

    fun recycledNote(): String? =
        if (effectiveGapDays > 0) "🔁 Recycled video (${effectiveGapDays}d older than post)" else null
}

object VideoAgeAnalyzer {
    private const val TWITTER_EPOCH_MS = 1_288_834_974_657L
    private const val GEMINI_ENDPOINT =
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent"

    private val TWEET_URL_REGEX =
        Regex("""(?i)(?:https?://)?(?:(?:www|mobile)\.)?(?:x\.com|twitter\.com|fxtwitter\.com|vxtwitter\.com)/(?:[^/\s]+/status(?:es)?|i/web/status)/(\d{5,22})""")

    private val THUMB_MEDIA_REGEX = Regex("""(?<=_thumb/)\d{15,20}""")
    private val GEMINI_DATE_PREFIX_REGEX = Regex("""^(\d{4}-\d{2}-\d{2}|NONE)\s*\|\s*(.+)$""")

    fun extractTweetId(input: String): Long? {
        val match = TWEET_URL_REGEX.find(input) ?: return null
        return match.groupValues.getOrNull(1)?.toLongOrNull()
    }

    fun decodeSnowflake(id: Long): Instant? {
        if (id <= 1_000_000_000_000L) return null
        val timestampMs = (id ushr 22) + TWITTER_EPOCH_MS
        return Instant.ofEpochMilli(timestampMs)
    }

    fun extractMediaIdFromThumb(thumbUrl: String?): Long? {
        if (thumbUrl.isNullOrBlank()) return null
        return THUMB_MEDIA_REGEX.find(thumbUrl)?.value?.toLongOrNull()
    }

    fun parseFxTwitterJson(jsonStr: String, tweetId: Long): FxTwitterData? {
        return try {
            val root = JSONObject(jsonStr)
            val tweet = root.optJSONObject("tweet") ?: return null
            val author = tweet.optJSONObject("author")?.optString("screen_name")?.takeIf { it.isNotBlank() }
            var text = tweet.optString("text").takeIf { it.isNotBlank() }
            val note = tweet.optJSONObject("community_note")?.optString("text")?.takeIf { it.isNotBlank() }

            var thumbUrl = tweet.optJSONObject("media")
                ?.optJSONArray("videos")
                ?.optJSONObject(0)
                ?.optString("thumbnail_url")
                ?.takeIf { it.isNotBlank() }

            var quoteId: Long? = null
            if (thumbUrl == null) {
                val quote = tweet.optJSONObject("quote")
                if (quote != null) {
                    thumbUrl = quote.optJSONObject("media")
                        ?.optJSONArray("videos")
                        ?.optJSONObject(0)
                        ?.optString("thumbnail_url")
                        ?.takeIf { it.isNotBlank() }
                    quoteId = quote.optString("id").toLongOrNull()
                    if (text == null) {
                        text = quote.optString("text").takeIf { it.isNotBlank() }
                    }
                }
            }

            FxTwitterData(
                authorHandle = author,
                tweetText = text,
                thumbUrl = thumbUrl,
                quoteId = quoteId,
                communityNote = note,
            )
        } catch (_: Exception) {
            null
        }
    }

    fun parseGeminiResponse(jsonStr: String): GeminiWebSignal {
        return try {
            val root = JSONObject(jsonStr)
            val errMsg = root.optJSONObject("error")?.optString("message")?.takeIf { it.isNotBlank() }
            if (errMsg != null) {
                return GeminiWebSignal(earliestDate = null, summary = "", errorMessage = errMsg)
            }
            val rawText = root.optJSONArray("candidates")
                ?.optJSONObject(0)
                ?.optJSONObject("content")
                ?.optJSONArray("parts")
                ?.optJSONObject(0)
                ?.optString("text")
                ?.trim()
                ?.takeIf { it.isNotBlank() }
                ?: return GeminiWebSignal(earliestDate = null, summary = "", errorMessage = "No text returned")

            val match = GEMINI_DATE_PREFIX_REGEX.find(rawText)
            if (match != null) {
                val prefix = match.groupValues[1]
                val summary = match.groupValues[2].trim()
                val parsedDate = if (prefix != "NONE") runCatching { LocalDate.parse(prefix) }.getOrNull() else null
                GeminiWebSignal(earliestDate = parsedDate, summary = summary)
            } else {
                GeminiWebSignal(earliestDate = null, summary = rawText)
            }
        } catch (e: Exception) {
            GeminiWebSignal(earliestDate = null, summary = "", errorMessage = e.message ?: "Parse error")
        }
    }

    fun analyze(
        input: String,
        geminiApiKey: String? = null,
        webCheckEnabled: Boolean = true,
        now: Instant = Instant.now(),
    ): VideoAgeResult? {
        val tweetId = extractTweetId(input) ?: return null
        val postDate = decodeSnowflake(tweetId) ?: return null

        val fx = fetchText("https://api.fxtwitter.com/status/$tweetId")?.let {
            parseFxTwitterJson(it, tweetId)
        }

        val mediaId = extractMediaIdFromThumb(fx?.thumbUrl)
        val (targetId, sourceLabel) = when {
            mediaId != null -> mediaId to "X Video Upload"
            fx?.quoteId != null -> fx.quoteId to "Quoted Video Post"
            else -> tweetId to "Post Date (No Video)"
        }
        val videoDate = decodeSnowflake(targetId) ?: postDate

        val todayUtc = now.atZone(ZoneOffset.UTC).toLocalDate()
        val postLocalDate = postDate.atZone(ZoneOffset.UTC).toLocalDate()
        val videoLocalDate = videoDate.atZone(ZoneOffset.UTC).toLocalDate()

        var effectiveAgeDays = ChronoUnit.DAYS.between(videoLocalDate, todayUtc).coerceAtLeast(0)
        var effectiveGapDays = ChronoUnit.DAYS.between(videoLocalDate, postLocalDate).coerceAtLeast(0)

        val shouldRunGemini = webCheckEnabled && !geminiApiKey.isNullOrBlank() && !fx?.thumbUrl.isNullOrBlank()
        var webSignal: GeminiWebSignal? = null
        if (shouldRunGemini) {
            val thumbBytes = fetchBytes(fx!!.thumbUrl!!)
            if (thumbBytes != null) {
                webSignal = queryGemini(
                    apiKey = geminiApiKey!!.trim(),
                    thumbBytes = thumbBytes,
                    caption = fx.tweetText.orEmpty(),
                )
                val webDate = webSignal.earliestDate
                if (webDate != null) {
                    val webAge = ChronoUnit.DAYS.between(webDate, todayUtc)
                    if (webAge >= 0) {
                        effectiveAgeDays = webAge
                    }
                    effectiveGapDays = ChronoUnit.DAYS.between(webDate, postLocalDate)
                }
            }
        }

        return VideoAgeResult(
            tweetId = tweetId,
            postDate = postDate,
            videoDate = videoDate,
            sourceLabel = sourceLabel,
            authorHandle = fx?.authorHandle,
            thumbUrl = fx?.thumbUrl,
            communityNote = fx?.communityNote,
            webSignal = webSignal,
            effectiveAgeDays = effectiveAgeDays,
            effectiveGapDays = effectiveGapDays,
            usedWebSearchMode = shouldRunGemini,
        )
    }

    private fun queryGemini(apiKey: String, thumbBytes: ByteArray, caption: String): GeminiWebSignal {
        val b64 = Base64.getEncoder().encodeToString(thumbBytes)
        val prompt =
            "Identify this video frame and caption, then use Google Search to find " +
                "when this video or event was first posted or seen on the web. " +
                "Reply on ONE line in this exact format: " +
                "YYYY-MM-DD | <short summary under 15 words with source>. " +
                "If only a year is known, use YYYY-01-01. " +
                "If no earlier web appearance is found, reply: " +
                "NONE | No earlier web appearance found. " +
                "Caption: $caption"

        val payload = JSONObject().apply {
            put(
                "contents",
                JSONArray().put(
                    JSONObject().put(
                        "parts",
                        JSONArray()
                            .put(
                                JSONObject().put(
                                    "inline_data",
                                    JSONObject()
                                        .put("mime_type", "image/jpeg")
                                        .put("data", b64),
                                )
                            )
                            .put(JSONObject().put("text", prompt)),
                    )
                ),
            )
            put("tools", JSONArray().put(JSONObject().put("google_search", JSONObject())))
            put(
                "generationConfig",
                JSONObject()
                    .put("temperature", 0.1)
                    .put("maxOutputTokens", 300)
                    .put("thinkingConfig", JSONObject().put("thinkingBudget", 0)),
            )
        }

        val response = postJson(GEMINI_ENDPOINT, apiKey, payload.toString())
            ?: return GeminiWebSignal(earliestDate = null, summary = "", errorMessage = "Network request failed")
        return parseGeminiResponse(response)
    }

    private fun fetchText(urlStr: String): String? = fetchBytes(urlStr)?.toString(Charsets.UTF_8)

    private fun fetchBytes(urlStr: String): ByteArray? {
        var conn: HttpURLConnection? = null
        return try {
            conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
                connectTimeout = 5_000
                readTimeout = 6_000
                setRequestProperty("Accept", "application/json,image/*")
            }
            if (conn.responseCode !in 200..299) return null
            conn.inputStream.use { input ->
                val out = ByteArrayOutputStream()
                input.copyTo(out)
                out.toByteArray()
            }
        } catch (_: Exception) {
            null
        } finally {
            conn?.disconnect()
        }
    }

    private fun postJson(urlStr: String, apiKey: String, body: String): String? {
        var conn: HttpURLConnection? = null
        return try {
            conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                doOutput = true
                connectTimeout = 8_000
                readTimeout = 15_000
                setRequestProperty("x-goog-api-key", apiKey)
                setRequestProperty("Content-Type", "application/json")
            }
            conn.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
            val stream = if (conn.responseCode in 200..299) conn.inputStream else conn.errorStream
            stream?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }
        } catch (_: Exception) {
            null
        } finally {
            conn?.disconnect()
        }
    }
}
