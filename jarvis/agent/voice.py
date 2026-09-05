"""ElevenLabs speech in and out. The API key lives here and in main.py's
process environment only -- it never reaches the browser. The page posts
text to /api/speak and audio to /api/listen; this module does the actual
HTTPS calls with urllib (standard library only).
"""
import json
import os
import urllib.error
import urllib.request
import uuid

API_BASE = "https://api.elevenlabs.io"
DEFAULT_VOICE_ID = os.environ.get("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM")  # "Rachel", ElevenLabs' default demo voice
TTS_MODEL = os.environ.get("ELEVENLABS_TTS_MODEL", "eleven_turbo_v2_5")
STT_MODEL = "scribe_v1"


class VoiceError(Exception):
    pass


def _api_key():
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not key:
        raise VoiceError("no ElevenLabs API key configured (set ELEVENLABS_API_KEY in .env)")
    return key


def speak(text: str) -> bytes:
    """Text -> mp3 bytes via ElevenLabs TTS."""
    key = _api_key()
    url = f"{API_BASE}/v1/text-to-speech/{DEFAULT_VOICE_ID}"
    payload = json.dumps({
        "text": text,
        "model_id": TTS_MODEL,
        "voice_settings": {"stability": 0.5, "similarity_boost": 0.75},
    }).encode("utf-8")
    req = urllib.request.Request(url, data=payload, method="POST", headers={
        "xi-api-key": key,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="ignore")
        raise VoiceError(f"ElevenLabs TTS failed ({e.code}): {body[:300]}")
    except urllib.error.URLError as e:
        raise VoiceError(f"ElevenLabs TTS unreachable: {e.reason}")


def listen(audio_bytes: bytes, content_type: str = "audio/webm") -> str:
    """Audio bytes -> transcript via ElevenLabs Scribe."""
    key = _api_key()
    url = f"{API_BASE}/v1/speech-to-text"
    boundary = uuid.uuid4().hex
    ext = "webm" if "webm" in content_type else ("wav" if "wav" in content_type else "ogg")

    def field(name, value):
        return (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n"
        ).encode("utf-8")

    body = b""
    body += field("model_id", STT_MODEL)
    body += (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="audio.{ext}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode("utf-8")
    body += audio_bytes
    body += f"\r\n--{boundary}--\r\n".encode("utf-8")

    req = urllib.request.Request(url, data=body, method="POST", headers={
        "xi-api-key": key,
        "Content-Type": f"multipart/form-data; boundary={boundary}",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("text", "")
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        raise VoiceError(f"ElevenLabs Scribe failed ({e.code}): {err_body[:300]}")
    except urllib.error.URLError as e:
        raise VoiceError(f"ElevenLabs Scribe unreachable: {e.reason}")


def available() -> bool:
    return bool(os.environ.get("ELEVENLABS_API_KEY", "").strip())
