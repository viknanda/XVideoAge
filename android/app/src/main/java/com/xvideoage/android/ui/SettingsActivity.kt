package com.xvideoage.android.ui

import android.app.Activity
import android.os.Bundle
import android.text.InputType
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Switch
import android.widget.TextView
import android.widget.Toast
import com.xvideoage.android.core.Prefs

class SettingsActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val pad = (20 * resources.displayMetrics.density).toInt()
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad, pad, pad, pad)
        }

        val title = TextView(this).apply {
            text = "Video Age for X"
            textSize = 22f
            setPadding(0, 0, 0, pad / 2)
        }

        val howTo = TextView(this).apply {
            text = "In the X app, tap Share → Video Age on any post to see how old the embedded video really is.\n\n" +
                "• v1 mode (default, no API key): Snowflake + FxTwitter check with optional Google Lens browser button (sign in to Google in your browser for best results).\n" +
                "• v2 mode (optional Gemini key): Built-in Gemini + Google Search Grounding web date check inside the initial dialog. Requires a Google AI Studio key with Cloud Billing enabled; you are responsible for your own usage & cost management."
            textSize = 14f
            setPadding(0, 0, 0, pad)
        }

        val webToggle = Switch(this).apply {
            text = "Enable v2 Web Date Check (Gemini)"
            isChecked = Prefs.isWebCheckEnabled(this@SettingsActivity)
            setPadding(0, 0, 0, pad / 2)
        }

        val keyInput = EditText(this).apply {
            hint = "Optional Google AI Studio Gemini API Key"
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
            setText(Prefs.getGeminiApiKey(this@SettingsActivity).orEmpty())
        }

        val saveBtn = Button(this).apply {
            text = "Save Settings"
            setOnClickListener {
                Prefs.setWebCheckEnabled(this@SettingsActivity, webToggle.isChecked)
                Prefs.setGeminiApiKey(this@SettingsActivity, keyInput.text?.toString())
                Toast.makeText(this@SettingsActivity, "Saved", Toast.LENGTH_SHORT).show()
            }
        }

        val clearBtn = Button(this).apply {
            text = "Revert to v1 (Clear Key)"
            setOnClickListener {
                keyInput.setText("")
                webToggle.isChecked = false
                Prefs.setGeminiApiKey(this@SettingsActivity, null)
                Prefs.setWebCheckEnabled(this@SettingsActivity, false)
                Toast.makeText(this@SettingsActivity, "Reverted to v1 mode", Toast.LENGTH_SHORT).show()
            }
        }

        root.addView(title)
        root.addView(howTo)
        root.addView(webToggle)
        root.addView(keyInput)
        root.addView(saveBtn)
        root.addView(clearBtn)

        setContentView(ScrollView(this).apply { addView(root) })
    }
}
