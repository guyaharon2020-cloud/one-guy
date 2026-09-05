package com.oneguy.voiceassistant

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import android.speech.RecognizerIntent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import com.oneguy.voiceassistant.databinding.ActivityMainBinding
import kotlinx.coroutines.launch
import java.util.Locale
import android.speech.tts.TextToSpeech

class MainActivity : AppCompatActivity() {

    private lateinit var binding: ActivityMainBinding
    private lateinit var commandProcessor: CommandProcessor
    private lateinit var aiAssistantClient: AiAssistantClient
    private var textToSpeech: TextToSpeech? = null

    private val requestMicPermission =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
            if (granted) {
                startListening()
            } else {
                appendLine(getString(R.string.permission_denied))
            }
        }

    private val speechRecognizerLauncher =
        registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
            binding.statusText.text = getString(R.string.hint_tap_to_talk)
            val spokenText = result.data
                ?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)
                ?.firstOrNull()
            if (!spokenText.isNullOrBlank()) {
                handleUserSpeech(spokenText)
            }
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)

        commandProcessor = CommandProcessor(applicationContext)
        aiAssistantClient = AiAssistantClient(BuildConfig.ANTHROPIC_API_KEY)
        textToSpeech = TextToSpeech(this) { status ->
            if (status == TextToSpeech.SUCCESS) {
                val result = textToSpeech?.setLanguage(Locale.forLanguageTag("he-IL"))
                if (result == TextToSpeech.LANG_MISSING_DATA || result == TextToSpeech.LANG_NOT_SUPPORTED) {
                    textToSpeech?.setLanguage(Locale.getDefault())
                }
            }
        }

        binding.versionText.text = "v${BuildConfig.VERSION_NAME}"
        binding.micButton.setOnClickListener { onMicTapped() }
    }

    private fun onMicTapped() {
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO)
            == PackageManager.PERMISSION_GRANTED
        ) {
            startListening()
        } else {
            requestMicPermission.launch(Manifest.permission.RECORD_AUDIO)
        }
    }

    private fun startListening() {
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, "he-IL")
            putExtra(RecognizerIntent.EXTRA_PROMPT, getString(R.string.listening))
        }
        try {
            binding.statusText.text = getString(R.string.listening)
            speechRecognizerLauncher.launch(intent)
        } catch (e: Exception) {
            appendLine(getString(R.string.speech_not_available))
            binding.statusText.text = getString(R.string.hint_tap_to_talk)
        }
    }

    private fun handleUserSpeech(spokenText: String) {
        appendLine("🗣️ $spokenText")
        val localReply = commandProcessor.process(spokenText)
        if (localReply != null) {
            appendLine("🤖 $localReply")
            speak(localReply)
            return
        }

        binding.statusText.text = getString(R.string.thinking)
        lifecycleScope.launch {
            val aiReply = aiAssistantClient.ask(spokenText)
            binding.statusText.text = getString(R.string.hint_tap_to_talk)
            appendLine("🤖 $aiReply")
            speak(aiReply)
        }
    }

    private fun speak(text: String) {
        textToSpeech?.speak(text, TextToSpeech.QUEUE_FLUSH, null, null)
    }

    private fun appendLine(line: String) {
        binding.conversationText.append("\n\n$line")
        binding.conversationScroll.post {
            binding.conversationScroll.fullScroll(android.view.View.FOCUS_DOWN)
        }
    }

    override fun onDestroy() {
        textToSpeech?.stop()
        textToSpeech?.shutdown()
        super.onDestroy()
    }
}
