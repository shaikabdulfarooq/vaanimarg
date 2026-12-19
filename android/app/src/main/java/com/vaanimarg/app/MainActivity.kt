package com.vaanimarg.app

import android.Manifest
import android.annotation.SuppressLint
import android.content.Intent
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationManager
import android.media.MediaPlayer
import android.os.Bundle
import android.speech.RecognizerIntent
import android.speech.tts.TextToSpeech
import android.util.Base64
import android.widget.Button
import android.widget.CheckBox
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import java.io.File
import java.util.Locale
import kotlin.concurrent.thread

class MainActivity : AppCompatActivity(), TextToSpeech.OnInitListener {

    private lateinit var statusText: TextView
    private lateinit var responseText: TextView
    private lateinit var gpsConsentCheckbox: CheckBox
    private lateinit var speakButton: Button
    private lateinit var replayButton: Button

    private val apiClient = VaaniMargApiClient()
    private var sessionId: String? = null
    private var lastReplyText: String =
        "Welcome to VaaniMarg! Which language would you like to speak? Please tell me your language."
    private var lastLangCode: String = "en"
    private var tts: TextToSpeech? = null
    private var ttsReady = false

    private val micPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) {
            launchVoiceRecognizer()
        } else {
            statusText.text = "Microphone permission is needed for voice input."
        }
    }

    private val gpsPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { perms ->
        val granted = perms[Manifest.permission.ACCESS_FINE_LOCATION] == true ||
            perms[Manifest.permission.ACCESS_COARSE_LOCATION] == true
        gpsConsentCheckbox.isChecked = granted
        statusText.text = if (granted) {
            "GPS enabled to help find your nearest bus stop."
        } else {
            "GPS permission denied. You can still speak your village or bus stand."
        }
    }

    private val speechResultLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        if (result.resultCode == RESULT_OK) {
            val matches = result.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)
            val spokenText = matches?.firstOrNull()?.trim().orEmpty()
            if (spokenText.isNotEmpty()) {
                sendSpokenTurn(spokenText)
            } else {
                statusText.text = "Could not hear clearly. Please tap Speak and try again."
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        statusText = findViewById(R.id.statusText)
        responseText = findViewById(R.id.responseText)
        gpsConsentCheckbox = findViewById(R.id.gpsConsentCheckbox)
        speakButton = findViewById(R.id.speakButton)
        replayButton = findViewById(R.id.replayButton)

        tts = TextToSpeech(this, this)

        gpsConsentCheckbox.setOnCheckedChangeListener { _, isChecked ->
            if (isChecked && !hasLocationPermission()) {
                gpsPermissionLauncher.launch(
                    arrayOf(
                        Manifest.permission.ACCESS_FINE_LOCATION,
                        Manifest.permission.ACCESS_COARSE_LOCATION
                    )
                )
            }
        }

        speakButton.setOnClickListener {
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO)
                == PackageManager.PERMISSION_GRANTED
            ) {
                launchVoiceRecognizer()
            } else {
                micPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
            }
        }

        replayButton.setOnClickListener {
            speakTextLocally(lastReplyText, lastLangCode)
        }
    }

    override fun onInit(status: Int) {
        ttsReady = (status == TextToSpeech.SUCCESS)
        if (ttsReady) {
            speakTextLocally(lastReplyText, "en")
        }
    }

    private fun hasLocationPermission(): Boolean {
        return ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_FINE_LOCATION) ==
            PackageManager.PERMISSION_GRANTED ||
            ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_COARSE_LOCATION) ==
            PackageManager.PERMISSION_GRANTED
    }

    @SuppressLint("MissingPermission")
    private fun getPermittedGpsCoordinates(): Pair<Double, Double>? {
        if (!gpsConsentCheckbox.isChecked || !hasLocationPermission()) return null
        val lm = getSystemService(LOCATION_SERVICE) as? LocationManager ?: return null
        val loc: Location? = lm.getLastKnownLocation(LocationManager.GPS_PROVIDER)
            ?: lm.getLastKnownLocation(LocationManager.NETWORK_PROVIDER)
        return loc?.let { Pair(it.latitude, it.longitude) }
    }

    private fun launchVoiceRecognizer() {
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, "${lastLangCode}-IN")
            putExtra(RecognizerIntent.EXTRA_PROMPT, "Speak now...")
        }
        speechResultLauncher.launch(intent)
    }

    private fun sendSpokenTurn(utterance: String) {
        statusText.text = "Heard: \"$utterance\". Finding guidance..."
        val gps = getPermittedGpsCoordinates()

        thread {
            try {
                val reply = apiClient.sendVoiceQuery(
                    sessionId = sessionId,
                    utterance = utterance,
                    gpsPermissionGranted = (gps != null),
                    latitude = gps?.first,
                    longitude = gps?.second
                )
                sessionId = reply.sessionId
                lastReplyText = reply.spokenReply
                lastLangCode = reply.ttsLanguageCode

                runOnUiThread {
                    statusText.text = "Language: ${reply.selectedLanguageCode ?: "detecting"} | Stage: ${reply.stage}"
                    responseText.text = reply.spokenReply
                    if (!reply.ttsAudioBase64.isNullOrBlank()) {
                        playBackendAudio(reply.ttsAudioBase64)
                    } else {
                        speakTextLocally(reply.spokenReply, reply.ttsLanguageCode)
                    }
                }
            } catch (e: Exception) {
                runOnUiThread {
                    statusText.text = "Connection error: ${e.message}"
                }
            }
        }
    }

    private fun playBackendAudio(base64Audio: String) {
        try {
            val bytes = Base64.decode(base64Audio, Base64.DEFAULT)
            val tmpFile = File.createTempFile("vaanimarg_reply_", ".mp3", cacheDir)
            tmpFile.writeBytes(bytes)
            MediaPlayer().apply {
                setDataSource(tmpFile.absolutePath)
                prepare()
                start()
                setOnCompletionListener {
                    release()
                    tmpFile.delete()
                }
            }
        } catch (_: Exception) {
            speakTextLocally(lastReplyText, lastLangCode)
        }
    }

    private fun speakTextLocally(text: String, languageCode: String) {
        if (!ttsReady) return
        tts?.language = Locale(languageCode, "IN")
        tts?.speak(text, TextToSpeech.QUEUE_FLUSH, null, "vaanimarg_utterance")
    }

    override fun onDestroy() {
        tts?.stop()
        tts?.shutdown()
        super.onDestroy()
    }
}
