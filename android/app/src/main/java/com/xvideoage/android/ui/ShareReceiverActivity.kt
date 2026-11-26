package com.xvideoage.android.ui

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.TextView
import com.xvideoage.android.core.Prefs
import com.xvideoage.android.core.VideoAgeAnalyzer
import com.xvideoage.android.core.VideoAgeResult
import java.net.URLEncoder
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle
import java.util.concurrent.Executors

class ShareReceiverActivity : Activity() {
    private val executor = Executors.newSingleThreadExecutor()
    private val mainHandler = Handler(Looper.getMainLooper())
    private var activeDialog: AlertDialog? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val sharedText = extractSharedText(intent)
        if (sharedText.isNullOrBlank()) {
            showSimpleError("Not an X Post", "Share an X / Twitter post link to check its video age.")
            return
        }

        showLoadingDialog()

        val apiKey = Prefs.getGeminiApiKey(this)
        val webEnabled = Prefs.isWebCheckEnabled(this)

        executor.execute {
            val result = VideoAgeAnalyzer.analyze(
                input = sharedText,
                geminiApiKey = apiKey,
                webCheckEnabled = webEnabled,
            )
            mainHandler.post {
                if (isFinishing || isDestroyed) return@post
                activeDialog?.dismiss()
                if (result == null) {
                    showSimpleError("Not an X Post", "Share an X / Twitter post link to check its video age.")
                } else {
                    showResultDialog(result)
                }
            }
        }
    }

    override fun onDestroy() {
        activeDialog?.dismiss()
        executor.shutdownNow()
        super.onDestroy()
    }

    private fun extractSharedText(intent: Intent?): String? {
        if (intent?.action != Intent.ACTION_SEND) return null
        return intent.getStringExtra(Intent.EXTRA_TEXT)
            ?: intent.getCharSequenceExtra(Intent.EXTRA_TEXT)?.toString()
    }

    private fun showLoadingDialog() {
        val pad = (24 * resources.displayMetrics.density).toInt()
        val container = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(pad, pad, pad, pad)
            addView(ProgressBar(this@ShareReceiverActivity))
            addView(
                TextView(this@ShareReceiverActivity).apply {
                    text = "Checking video age…"
                    textSize = 16f
                    setPadding(pad / 2, 0, 0, 0)
                }
            )
        }
        activeDialog = AlertDialog.Builder(this)
            .setView(container)
            .setCancelable(true)
            .setOnCancelListener { finish() }
            .show()
    }

    private fun showSimpleError(title: String, message: String) {
        activeDialog = AlertDialog.Builder(this)
            .setTitle(title)
            .setMessage(message)
            .setPositiveButton("Close") { _, _ -> finish() }
            .setOnCancelListener { finish() }
            .show()
    }

    private fun showResultDialog(result: VideoAgeResult) {
        val fmt = DateTimeFormatter.ofLocalizedDate(FormatStyle.MEDIUM).withZone(ZoneId.systemDefault())
        val lines = buildList {
            add("${result.sourceLabel}: ${fmt.format(result.videoDate)}")
            add("Post Date: ${fmt.format(result.postDate)}")
            result.authorHandle?.let { add("@$it") }
            result.recycledNote()?.let { add(it) }
            result.communityNote?.let { add("\n📝 Community Note:\n$it") }
            result.webSignal?.let { signal ->
                when {
                    signal.summary.isNotBlank() -> add("\n🌐 Web Date Check:\n${signal.summary}")
                    signal.errorMessage != null -> add("\n🌐 Web Date Check Error:\n${signal.errorMessage}")
                }
            }
        }

        val builder = AlertDialog.Builder(this)
            .setTitle(result.badgeTitle())
            .setMessage(lines.joinToString("\n"))
            .setPositiveButton("Close") { _, _ -> finish() }
            .setOnCancelListener { finish() }

        // In v1 mode (when Web Search wasn't used) offer a manual Google Lens button if thumbUrl exists
        val thumb = result.thumbUrl
        if (!result.usedWebSearchMode && !thumb.isNullOrBlank()) {
            builder.setNeutralButton("Google Lens") { _, _ ->
                val encoded = URLEncoder.encode(thumb, "UTF-8")
                val lensUrl =
                    "https://lens.google.com/uploadbyurl?url=$encoded&q=when+was+this+video+originally+posted"
                startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(lensUrl)))
                finish()
            }
        }

        activeDialog = builder.show()
    }
}
