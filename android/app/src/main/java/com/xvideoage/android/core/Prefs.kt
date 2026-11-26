package com.xvideoage.android.core

import android.content.Context

object Prefs {
    private const val PREFS_NAME = "xvideoage_prefs"
    private const val KEY_GEMINI_API_KEY = "gemini_api_key"
    private const val KEY_WEB_CHECK_ENABLED = "web_check_enabled"

    fun getGeminiApiKey(context: Context): String? =
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .getString(KEY_GEMINI_API_KEY, null)
            ?.trim()
            ?.takeIf { it.isNotEmpty() }

    fun setGeminiApiKey(context: Context, key: String?) {
        val cleaned = key?.trim().orEmpty()
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putString(KEY_GEMINI_API_KEY, cleaned)
            .apply()
    }

    fun isWebCheckEnabled(context: Context): Boolean =
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .getBoolean(KEY_WEB_CHECK_ENABLED, true)

    fun setWebCheckEnabled(context: Context, enabled: Boolean) {
        context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
            .edit()
            .putBoolean(KEY_WEB_CHECK_ENABLED, enabled)
            .apply()
    }
}
