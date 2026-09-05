package com.oneguy.voiceassistant

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/**
 * Falls back to Claude for anything CommandProcessor doesn't recognize
 * locally, so the assistant can answer open-ended questions instead of
 * just saying it doesn't understand.
 */
class AiAssistantClient(private val apiKey: String) {

    suspend fun ask(prompt: String): String = withContext(Dispatchers.IO) {
        if (apiKey.isBlank()) {
            return@withContext "לא הוגדר מפתח API, אדוני. יש להוסיף ANTHROPIC_API_KEY ל-local.properties או ל-secrets של הריפו."
        }

        try {
            val connection = (URL(ENDPOINT).openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                doOutput = true
                connectTimeout = 15_000
                readTimeout = 20_000
                setRequestProperty("content-type", "application/json")
                setRequestProperty("x-api-key", apiKey)
                setRequestProperty("anthropic-version", "2023-06-01")
            }

            val requestBody = JSONObject().apply {
                put("model", MODEL)
                put("max_tokens", 300)
                put("system", SYSTEM_PROMPT)
                put(
                    "messages",
                    JSONArray().put(
                        JSONObject().apply {
                            put("role", "user")
                            put("content", prompt)
                        }
                    )
                )
            }

            connection.outputStream.use { it.write(requestBody.toString().toByteArray(Charsets.UTF_8)) }

            val statusCode = connection.responseCode
            val responseStream = if (statusCode in 200..299) connection.inputStream else connection.errorStream
            val responseText = responseStream.bufferedReader(Charsets.UTF_8).use { it.readText() }

            if (statusCode !in 200..299) {
                return@withContext "השרת החזיר שגיאה (קוד $statusCode), אדוני."
            }

            val content = JSONObject(responseText)
                .getJSONArray("content")
                .getJSONObject(0)
                .getString("text")
            content.trim()
        } catch (e: Exception) {
            "לא הצלחתי להתחבר לרשת כרגע, אדוני."
        }
    }

    private companion object {
        const val ENDPOINT = "https://api.anthropic.com/v1/messages"
        const val MODEL = "claude-haiku-4-5-20251001"
        const val SYSTEM_PROMPT =
            "אתה עוזר קולי אישי בהשראת ג'רביס, רץ באפליקציית אנדרואיד על טלפון סמסונג. " +
                "ענה תמיד בעברית, בקצרה (משפט או שניים), בגוף ראשון, בנימוס ובפנייה 'אדוני'. " +
                "התשובה תוקרא בקול, אז הימנע מרשימות, כותרות או עיצוב טקסט."
    }
}
