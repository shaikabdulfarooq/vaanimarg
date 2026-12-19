package com.vaanimarg.app

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.concurrent.TimeUnit

data class AndroidVoiceReply(
    val sessionId: String,
    val stage: String,
    val selectedLanguageCode: String?,
    val spokenReply: String,
    val ttsLanguageCode: String,
    val ttsAudioBase64: String?
)

/**
 * HTTP client communicating ONLY with the VaaniMarg FastAPI backend.
 * External API keys (Gemini, Bhashini, Geographical API, Exotel) stay on the backend.
 */
class VaaniMargApiClient(
    private val baseUrl: String = BuildConfig.VAANIMARG_BASE_URL
) {
    private val client = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .readTimeout(25, TimeUnit.SECONDS)
        .build()

    private val jsonMediaType = "application/json; charset=utf-8".toMediaType()

    fun sendVoiceQuery(
        sessionId: String?,
        utterance: String,
        gpsPermissionGranted: Boolean,
        latitude: Double?,
        longitude: Double?
    ): AndroidVoiceReply {
        val payload = JSONObject().apply {
            if (!sessionId.isNullOrBlank()) put("session_id", sessionId)
            put("utterance", utterance)
            put("gps_permission_granted", gpsPermissionGranted)
            if (gpsPermissionGranted && latitude != null && longitude != null) {
                put("latitude", latitude)
                put("longitude", longitude)
            }
            put("include_tts_audio", true)
        }

        val request = Request.Builder()
            .url("${baseUrl.trimEnd('/')}/api/v1/android/voice-query")
            .post(payload.toString().toRequestBody(jsonMediaType))
            .build()

        client.newCall(request).execute().use { response ->
            val raw = response.body?.string() ?: "{}"
            if (!response.isSuccessful) {
                throw IllegalStateException("Backend error ${response.code}: $raw")
            }
            val obj = JSONObject(raw)
            return AndroidVoiceReply(
                sessionId = obj.getString("session_id"),
                stage = obj.getString("stage"),
                selectedLanguageCode = obj.optString("selected_language_code").ifBlank { null },
                spokenReply = obj.getString("spoken_reply"),
                ttsLanguageCode = obj.optString("tts_language_code", "en"),
                ttsAudioBase64 = obj.optString("tts_audio_base64").ifBlank { null }
            )
        }
    }
}
