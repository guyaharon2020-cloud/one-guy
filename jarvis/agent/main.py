#!/usr/bin/env python3
"""JARVIS -- HTTP server + API. Python standard library only.

Run: python3 agent/main.py [--port 8765]
"""
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

AGENT_DIR = os.path.dirname(os.path.abspath(__file__))
JARVIS_DIR = os.path.dirname(AGENT_DIR)
UI_DIR = os.path.join(JARVIS_DIR, "ui")


def _load_env(path):
    if not os.path.exists(path):
        return
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


_load_env(os.path.join(JARVIS_DIR, ".env"))

sys.path.insert(0, AGENT_DIR)
import data          # noqa: E402
import memory as memory_mod  # noqa: E402
import tools          # noqa: E402
import vault as vault_mod    # noqa: E402
import voice          # noqa: E402

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "").strip()
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-5")

VAULT = vault_mod.Vault(data.vault_roots())
VAULT_LOCK = threading.Lock()
CONVERSATIONS = {}  # session_id -> list of {"role", "text", "tool", "card"}
CONV_LOCK = threading.Lock()
MAX_TURNS = 10


def reindex():
    with VAULT_LOCK:
        stats = VAULT.index()
    return stats


def _print_index_report(stats):
    print(f"[jarvis] indexed {sum(stats['counts_by_type'].values())} notes "
          f"from {len(data.vault_roots())} root(s)")
    for t, c in sorted(stats["counts_by_type"].items()):
        print(f"  - {t}: {c}")
    if stats["skipped"]:
        print(f"  ({stats['skipped']} files skipped, over 2MB)")
    if stats["errors"]:
        print(f"  ({stats['errors']} errors -- missing/unreadable roots)")
    with VAULT_LOCK:
        hubs = VAULT.top_hubs()
    print("  top hubs:", ", ".join(f"{title} ({deg})" for title, deg in hubs) or "(none)")


# ---------------------------------------------------------------------------
# Routing: decide conversation vs. tool. Works with or without a model.
# ---------------------------------------------------------------------------

GREETING_RE = re.compile(
    r"^(hi|hey|hello|yo|sup|what'?s up|how are you|can you hear me|are you (there|awake)|"
    r"good (morning|afternoon|evening)|thanks|thank you|cheers|ok(ay)?|cool|nice|great|"
    r"why\??|what about.*|what do you think.*)\s*[.!?]*$",
    re.IGNORECASE,
)

TOOL_PATTERNS = [
    ("remember", re.compile(r"^(remember|note)( that| this)?[:\s]", re.IGNORECASE)),
    ("brief_me", re.compile(r"\b(brief me|morning brief|what'?s (my|on) (day|today)|catch me up)\b", re.IGNORECASE)),
    ("plan_day", re.compile(r"\b(plan (my|the) day|what should i (do|work on)|priorities|top priorities)\b", re.IGNORECASE)),
    ("read_inbox", re.compile(r"\b(inbox|email|unread|who (emailed|wrote|messaged))\b", re.IGNORECASE)),
    ("research_web", re.compile(r"\b(look up|search the web|how much (does|is|do)|what does .* cost|google)\b", re.IGNORECASE)),
    ("search_brain", re.compile(r"\b(find|search|what is|what'?s|how much (did|was)|when did|who is|status of|tell me about)\b", re.IGNORECASE)),
]

FOLLOWUP_RE = re.compile(r"^(why\??|what about|and\?*|go on|elaborate|more|the (first|second|third) one)", re.IGNORECASE)

CANNED_REPLIES = {
    "greeting": ["Here.", "Yep, listening.", "Go ahead."],
    "thanks": ["Sure.", "Noted."],
    "unknown": ["Not sure -- ask me something about your files, inbox, or day."],
}
_reply_counter = {"i": 0}


def _canned(kind):
    options = CANNED_REPLIES.get(kind, CANNED_REPLIES["unknown"])
    _reply_counter["i"] += 1
    return options[_reply_counter["i"] % len(options)]


def _heuristic_route(text, history):
    stripped = text.strip()
    if not stripped:
        return {"kind": "conversation", "reply": "Didn't catch that."}

    if FOLLOWUP_RE.match(stripped) and history:
        last = history[-1]
        if last.get("tool"):
            return {"kind": "tool", "tool": last["tool"], "arg": last.get("arg", "")}
        return {"kind": "conversation", "reply": _elaborate(last)}

    if GREETING_RE.match(stripped):
        kind = "thanks" if re.search(r"thank", stripped, re.IGNORECASE) else "greeting"
        return {"kind": "conversation", "reply": _canned(kind)}

    for tool_name, pattern in TOOL_PATTERNS:
        if pattern.search(stripped):
            return {"kind": "tool", "tool": tool_name, "arg": stripped}

    with VAULT_LOCK:
        hits = VAULT.search(stripped, limit=1)
    if hits:
        return {"kind": "tool", "tool": "search_brain", "arg": stripped}

    return {"kind": "conversation", "reply": _canned("unknown")}


def _elaborate(last_turn):
    card = last_turn.get("card") or {}
    tool = last_turn.get("tool")
    if tool == "search_brain":
        results = card.get("results", [])
        if len(results) > 1:
            second = results[1]
            return f"Second match was {second['title']} ({second['id']})."
    return "Nothing more specific than what I already said."


def _call_anthropic_router(text, history):
    """Optional: if ANTHROPIC_API_KEY is set, ask the model to route.
    Falls back to the heuristic router on any failure."""
    if not ANTHROPIC_API_KEY:
        return None
    tool_names = [n for n, _ in TOOL_PATTERNS]
    sys_prompt = (
        "You route a voice assistant's turns. Reply with strict JSON only: "
        '{"kind":"conversation","reply":"..."} or '
        '{"kind":"tool","tool":"<name>","arg":"<text to pass the tool>"}. '
        f"Valid tool names: {tool_names}. "
        "Only choose a tool when the request genuinely needs file search, web "
        "lookup, inbox, calendar, planning, or remembering a fact. Greetings "
        "and small talk are always kind=conversation, short and dry, no "
        "preamble, never 'Absolutely' or 'Great question'."
    )
    messages = [{"role": "user", "content": text}]
    payload = json.dumps({
        "model": ANTHROPIC_MODEL,
        "max_tokens": 200,
        "system": sys_prompt,
        "messages": messages,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=payload, method="POST",
        headers={
            "x-api-key": ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        raw = body["content"][0]["text"]
        return json.loads(raw)
    except Exception:
        return None


def model_available():
    return bool(ANTHROPIC_API_KEY)


def route_and_run(session_id, text):
    with CONV_LOCK:
        history = list(CONVERSATIONS.get(session_id, []))

    routed = _call_anthropic_router(text, history)
    used_model = routed is not None
    if routed is None:
        routed = _heuristic_route(text, history)

    if routed["kind"] == "conversation":
        result = {"speak": routed["reply"], "card": None, "tool": None}
    else:
        tool_name = routed["tool"]
        arg = routed.get("arg", text)
        with VAULT_LOCK:
            if tool_name == "search_brain":
                out = tools.search_brain(VAULT, arg)
            elif tool_name == "research_web":
                out = tools.research_web(VAULT, arg)
            elif tool_name == "read_inbox":
                out = tools.read_inbox(VAULT)
            elif tool_name == "brief_me":
                out = tools.brief_me(VAULT)
            elif tool_name == "remember":
                fact = re.sub(r"^(remember|note)( that| this)?[:\s]*", "", arg, flags=re.IGNORECASE)
                out = tools.remember(VAULT, fact)
            elif tool_name == "plan_day":
                out = tools.plan_day(VAULT)
            else:
                out = {"speak": "Don't have that tool.", "card": None}
        result = {"speak": out["speak"], "card": out.get("card"), "tool": tool_name, "arg": arg}

    result["model_used"] = used_model
    result["model_available"] = model_available()

    with CONV_LOCK:
        conv = CONVERSATIONS.setdefault(session_id, [])
        conv.append({"role": "user", "text": text})
        conv.append({"role": "assistant", "text": result["speak"], "tool": result.get("tool"),
                     "arg": result.get("arg"), "card": result.get("card")})
        CONVERSATIONS[session_id] = conv[-MAX_TURNS * 2:]

    return result


# ---------------------------------------------------------------------------
# HTTP server
# ---------------------------------------------------------------------------

STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".svg": "image/svg+xml",
}


class Handler(BaseHTTPRequestHandler):
    server_version = "JARVIS/1.0"

    def log_message(self, fmt, *args):
        sys.stderr.write("[jarvis] " + (fmt % args) + "\n")

    def _send_json(self, payload, status=200):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, body, content_type, status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self):
        length = int(self.headers.get("Content-Length", 0))
        return self.rfile.read(length) if length else b""

    def _serve_static(self, path):
        if path == "/":
            path = "/index.html"
        fs_path = os.path.normpath(os.path.join(UI_DIR, path.lstrip("/")))
        if not fs_path.startswith(UI_DIR) or not os.path.isfile(fs_path):
            self._send_json({"error": "not found"}, 404)
            return
        ext = os.path.splitext(fs_path)[1]
        ctype = STATIC_TYPES.get(ext, "application/octet-stream")
        with open(fs_path, "rb") as f:
            self._send_bytes(f.read(), ctype)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path, qs = parsed.path, urllib.parse.parse_qs(parsed.query)

        if path == "/api/graph":
            with VAULT_LOCK:
                payload = VAULT.graph_payload()
            self._send_json(payload)
        elif path == "/api/note":
            note_id = (qs.get("id") or [""])[0]
            with VAULT_LOCK:
                note = VAULT.get(note_id)
            if not note:
                self._send_json({"error": "not found"}, 404)
            else:
                self._send_json({**note.to_dict(), "body": note.body})
        elif path == "/api/path":
            a, b = (qs.get("a") or [""])[0], (qs.get("b") or [""])[0]
            with VAULT_LOCK:
                path_ids = VAULT.shortest_path(a, b)
            self._send_json({"path": path_ids})
        elif path == "/api/status":
            with VAULT_LOCK:
                note_count = len(VAULT.notes)
                hubs = VAULT.top_hubs(5)
            self._send_json({
                "demo": data.DEMO,
                "voice_available": voice.available(),
                "model_available": model_available(),
                "note_count": note_count,
                "top_hubs": hubs,
                "roots": data.vault_roots(),
            })
        elif path == "/api/memory":
            self._send_json({"memories": memory_mod.list_memories()})
        elif path == "/api/reindex":
            stats = reindex()
            self._send_json({"stats": stats})
        else:
            self._serve_static(path)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/ask":
            try:
                payload = json.loads(self._read_body() or b"{}")
            except json.JSONDecodeError:
                self._send_json({"error": "bad json"}, 400)
                return
            text = (payload.get("text") or "").strip()
            session_id = payload.get("session_id", "default")
            if not text:
                self._send_json({"error": "empty text"}, 400)
                return
            try:
                result = route_and_run(session_id, text)
                self._send_json(result)
            except Exception as e:
                self._send_json({"error": str(e), "speak": "Something broke on that one.", "card": None}, 500)

        elif path == "/api/speak":
            try:
                payload = json.loads(self._read_body() or b"{}")
            except json.JSONDecodeError:
                self._send_json({"error": "bad json"}, 400)
                return
            text = (payload.get("text") or "").strip()
            if not text:
                self._send_json({"error": "empty text"}, 400)
                return
            try:
                audio = voice.speak(text)
                self._send_bytes(audio, "audio/mpeg")
            except voice.VoiceError as e:
                self._send_json({"error": str(e)}, 502)

        elif path == "/api/listen":
            content_type = self.headers.get("Content-Type", "audio/webm")
            audio_bytes = self._read_body()
            if not audio_bytes:
                self._send_json({"error": "empty audio"}, 400)
                return
            try:
                transcript = voice.listen(audio_bytes, content_type)
                self._send_json({"text": transcript})
            except voice.VoiceError as e:
                self._send_json({"error": str(e)}, 502)

        else:
            self._send_json({"error": "not found"}, 404)


def main():
    port = 8765
    if "--port" in sys.argv:
        port = int(sys.argv[sys.argv.index("--port") + 1])

    stats = reindex()
    _print_index_report(stats)

    if not voice.available():
        print("[jarvis] WARNING: no ELEVENLABS_API_KEY set -- voice in/out will fail loudly, not silently.")
    if not model_available():
        print("[jarvis] No ANTHROPIC_API_KEY set -- routing falls back to keyword heuristics "
              "(badge shown in UI). Conversation replies are canned, not model-generated.")
    print(f"[jarvis] demo mode: {'ON' if data.DEMO else 'OFF (real folders)'}")

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"[jarvis] listening on http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[jarvis] shutting down")


if __name__ == "__main__":
    main()
