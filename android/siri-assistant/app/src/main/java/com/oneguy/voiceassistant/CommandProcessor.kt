package com.oneguy.voiceassistant

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.BatteryManager
import android.os.Build
import android.provider.MediaStore
import java.net.URLEncoder
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Turns a recognized speech string into a Jarvis-style spoken reply and
 * (optionally) a side effect, such as launching another app or a system
 * intent. Returns null when the phrase doesn't match any local command,
 * so the caller can fall back to the AI assistant instead of a web search.
 */
class CommandProcessor(private val context: Context) {

    private val reminders = mutableListOf<String>()

    private val jokes = listOf(
        "יש לי בדיחה על אלגוריתמים, אבל היא כנראה תיקח קצת זמן להסתדר.",
        "אני הייתי מספר בדיחה על ענן, אבל היא קצת מעורפלת.",
        "אדוני, למה המתכנת שנא את הטבע? יותר מדי באגים."
    )

    fun process(rawCommand: String): String? {
        val command = rawCommand.trim().lowercase(Locale.getDefault())
        if (command.isEmpty()) {
            return "לא קלטתי אף מילה, אדוני. נסה שוב."
        }

        val calcResult = calculate(command)

        return when {
            containsAny(command, "מה השעה", "השעה") -> tellTime()
            containsAny(command, "מה התאריך", "איזה תאריך", "התאריך") -> tellDate()
            containsAny(command, "כמה סוללה", "מצב סוללה", "אחוז סוללה") -> tellBattery()
            containsAny(command, "מה המכשיר", "איזה מכשיר", "מי אתה", "מה שמך") -> introduceSelf()
            containsAny(command, "ספר לי בדיחה", "תגיד בדיחה", "בדיחה") -> jokes.random()
            command.startsWith("תזכיר לי") -> addReminder(command.removePrefix("תזכיר לי").trim())
            containsAny(command, "מה התזכורות שלי", "אילו תזכורות יש לי") -> listReminders()
            containsAny(command, "פתח מצלמה", "צלם") -> launchApp(Intent(MediaStore.ACTION_IMAGE_CAPTURE), "פותח את המצלמה, אדוני")
            containsAny(command, "פתח דפדפן", "פתח את הדפדפן") -> openUrl("https://www.google.com", "פותח את הדפדפן")
            containsAny(command, "פתח וואטסאפ", "פתח את הוואטסאפ") -> launchPackage("com.whatsapp", "פותח את וואטסאפ")
            containsAny(command, "נגן מוזיקה", "תנגן משהו") -> launchApp(Intent(MediaStore.INTENT_ACTION_MUSIC_PLAYER), "פותח נגן מוזיקה")
            containsAny(command, "התקשר", "חייג") -> launchApp(Intent(Intent.ACTION_DIAL), "פותח את החייגן")
            command.startsWith("חפש") -> webSearch(command.removePrefix("חפש לי").removePrefix("חפש").trim())
            calcResult != null -> calcResult
            containsAny(command, "שלום", "היי", "אהלן", "מה נשמע", "מה קורה", "מה המצב", "בוקר טוב", "צהריים טובים", "ערב טוב", "לילה טוב") ->
                "שלום אדוני, איך אוכל לסייע?"
            containsAny(command, "תודה") -> "תמיד לשירותך, אדוני."
            else -> null
        }
    }

    private fun containsAny(command: String, vararg phrases: String): Boolean =
        phrases.any { command.contains(it) }

    private fun tellTime(): String {
        val format = SimpleDateFormat("HH:mm", Locale.getDefault())
        return "השעה עכשיו ${format.format(Date())}, אדוני."
    }

    private fun tellDate(): String {
        val format = SimpleDateFormat("dd/MM/yyyy", Locale.getDefault())
        return "היום ${format.format(Date())}."
    }

    private fun tellBattery(): String {
        val batteryManager = context.getSystemService(Context.BATTERY_SERVICE) as? BatteryManager
        val level = batteryManager?.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY) ?: -1
        return if (level in 0..100) {
            "רמת הסוללה עומדת על $level אחוז, אדוני."
        } else {
            "לא הצלחתי לקרוא את מצב הסוללה כרגע."
        }
    }

    private fun introduceSelf(): String =
        "אני העוזר האישי שלך, בהשראת ג'רביס, רץ על ${Build.MANUFACTURER} ${Build.MODEL}."

    private fun addReminder(text: String): String {
        if (text.isBlank()) {
            return "מה תרצה שאזכיר לך?"
        }
        reminders.add(text)
        return "נרשם, אדוני. אזכיר לך: \"$text\"."
    }

    private fun listReminders(): String {
        if (reminders.isEmpty()) {
            return "אין לך תזכורות פתוחות כרגע, אדוני."
        }
        return "התזכורות שלך: " + reminders.joinToString("; ")
    }

    private fun launchApp(intent: Intent, reply: String): String {
        return try {
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            context.startActivity(intent)
            reply
        } catch (e: ActivityNotFoundException) {
            "לא נמצאה אפליקציה מתאימה לפעולה הזו."
        }
    }

    private fun launchPackage(packageName: String, reply: String): String {
        val intent = context.packageManager.getLaunchIntentForPackage(packageName)
        return if (intent != null) {
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            context.startActivity(intent)
            reply
        } else {
            "האפליקציה לא מותקנת במכשיר."
        }
    }

    private fun openUrl(url: String, reply: String): String =
        launchApp(Intent(Intent.ACTION_VIEW, Uri.parse(url)), reply)

    private fun webSearch(query: String): String {
        if (query.isBlank()) {
            return "מה תרצה שאחפש?"
        }
        val encoded = URLEncoder.encode(query, "UTF-8")
        return openUrl("https://www.google.com/search?q=$encoded", "מחפש \"$query\"...")
    }

    /**
     * Handles simple arithmetic said out loud, e.g. "כמה זה 12 ועוד 5".
     * Returns null when the command doesn't match an arithmetic pattern,
     * so the caller can fall through to other handlers.
     */
    private fun calculate(command: String): String? {
        val pattern = Regex("(-?\\d+(?:\\.\\d+)?)\\s*(ועוד|פלוס|\\+|פחות|מינוס|-|כפול|\\*|חלקי|/)\\s*(-?\\d+(?:\\.\\d+)?)")
        val match = pattern.find(command) ?: return null
        val (leftText, opText, rightText) = match.destructured
        val left = leftText.toDoubleOrNull() ?: return null
        val right = rightText.toDoubleOrNull() ?: return null

        val result = when (opText) {
            "ועוד", "פלוס", "+" -> left + right
            "פחות", "מינוס", "-" -> left - right
            "כפול", "*" -> left * right
            "חלקי", "/" -> if (right != 0.0) left / right else return "אי אפשר לחלק באפס, אדוני."
            else -> return null
        }

        val formatted = if (result == result.toLong().toDouble()) result.toLong().toString() else result.toString()
        return "התוצאה היא $formatted, אדוני."
    }
}
