package com.oneguy.voiceassistant

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.MediaStore
import java.net.URLEncoder
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Turns a recognized speech string into a spoken reply and (optionally) a
 * side effect, such as launching another app or a system intent.
 */
class CommandProcessor(private val context: Context) {

    fun process(rawCommand: String): String {
        val command = rawCommand.trim().lowercase(Locale.getDefault())
        if (command.isEmpty()) {
            return "לא שמעתי כלום, נסה שוב."
        }

        return when {
            containsAny(command, "מה השעה", "השעה") -> tellTime()
            containsAny(command, "מה התאריך", "איזה תאריך", "התאריך") -> tellDate()
            containsAny(command, "פתח מצלמה", "צלם") -> launchApp(Intent(MediaStore.ACTION_IMAGE_CAPTURE), "פותח את המצלמה")
            containsAny(command, "פתח דפדפן", "פתח את הדפדפן") -> openUrl("https://www.google.com", "פותח את הדפדפן")
            containsAny(command, "פתח וואטסאפ", "פתח את הוואטסאפ") -> launchPackage("com.whatsapp", "פותח את וואטסאפ")
            containsAny(command, "נגן מוזיקה", "תנגן משהו") -> launchApp(Intent(MediaStore.INTENT_ACTION_MUSIC_PLAYER), "פותח נגן מוזיקה")
            containsAny(command, "התקשר", "חייג") -> launchApp(Intent(Intent.ACTION_DIAL), "פותח את החייגן")
            command.startsWith("חפש") -> webSearch(command.removePrefix("חפש לי").removePrefix("חפש").trim())
            containsAny(command, "מזג האוויר", "מזג אוויר") -> webSearch("מזג האוויר עכשיו")
            containsAny(command, "שלום", "היי", "מה נשמע") -> "היי! איך אפשר לעזור?"
            containsAny(command, "תודה") -> "בשמחה!"
            containsAny(command, "מי אתה", "מה שמך") -> "אני העוזר הקולי שלך, בהשראת סירי, בנוי במיוחד בשביל סמסונג."
            else -> webSearch(rawCommand.trim())
        }
    }

    private fun containsAny(command: String, vararg phrases: String): Boolean =
        phrases.any { command.contains(it) }

    private fun tellTime(): String {
        val format = SimpleDateFormat("HH:mm", Locale.getDefault())
        return "השעה עכשיו ${format.format(Date())}."
    }

    private fun tellDate(): String {
        val format = SimpleDateFormat("dd/MM/yyyy", Locale.getDefault())
        return "היום ${format.format(Date())}."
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
}
