"""THE ONLY FILE THAT TOUCHES MY REAL DATA.

JARVIS_DEMO controls everything:
  1 (default) -> invented fixtures under data/demo/, safe to screen-record.
  0           -> real folders from JARVIS_ROOTS, real inbox/calendar if configured.

Every other module gets its paths and fixtures through this file. Nobody
else reads JARVIS_DEMO, and nobody else hardcodes a real folder path.
"""
import json
import os

AGENT_DIR = os.path.dirname(os.path.abspath(__file__))
JARVIS_DIR = os.path.dirname(AGENT_DIR)

DEMO = os.environ.get("JARVIS_DEMO", "1") != "0"


def vault_roots():
    if DEMO:
        demo_dir = os.path.join(JARVIS_DIR, "data", "demo")
        return [os.path.join(demo_dir, "clients"), os.path.join(demo_dir, "notes")]
    raw = os.environ.get("JARVIS_ROOTS", "")
    return [p.strip() for p in raw.split(os.pathsep) if p.strip()]


def demo_inbox():
    path = os.path.join(JARVIS_DIR, "data", "demo", "inbox.json")
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return json.load(f)


def demo_calendar():
    path = os.path.join(JARVIS_DIR, "data", "demo", "calendar.json")
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return json.load(f)


def real_inbox():
    """Reads a real mailbox over IMAP if configured. Never sends anything."""
    host = os.environ.get("JARVIS_IMAP_HOST")
    user = os.environ.get("JARVIS_IMAP_USER")
    password = os.environ.get("JARVIS_IMAP_PASSWORD")
    if not (host and user and password):
        return None  # not configured -- caller must say so, not invent
    import imaplib
    import email
    from email.header import decode_header

    items = []
    try:
        conn = imaplib.IMAP4_SSL(host)
        conn.login(user, password)
        conn.select("INBOX", readonly=True)
        status, data = conn.search(None, "ALL")
        if status != "OK":
            return []
        ids = data[0].split()[-20:]
        for mid in reversed(ids):
            status, msg_data = conn.fetch(mid, "(FLAGS BODY.PEEK[HEADER])")
            if status != "OK" or not msg_data or not msg_data[0]:
                continue
            flags_raw, header_raw = msg_data[0][0], msg_data[0][1]
            msg = email.message_from_bytes(header_raw)
            subject, enc = decode_header(msg.get("Subject", ""))[0]
            if isinstance(subject, bytes):
                subject = subject.decode(enc or "utf-8", errors="ignore")
            items.append({
                "from": msg.get("From", ""),
                "subject": subject or "(no subject)",
                "preview": "",
                "unread": b"\\Seen" not in (flags_raw or b""),
            })
        conn.logout()
    except Exception:
        return None
    return items


def real_calendar():
    """Reads a real calendar from a configured .ics URL/path. Read-only."""
    url = os.environ.get("JARVIS_CALENDAR_ICS")
    if not url:
        return None
    try:
        if url.startswith("http://") or url.startswith("https://"):
            import urllib.request
            with urllib.request.urlopen(url, timeout=10) as resp:
                text = resp.read().decode("utf-8", errors="ignore")
        else:
            with open(url) as f:
                text = f.read()
    except Exception:
        return None

    events = []
    cur = {}
    for line in text.splitlines():
        line = line.strip()
        if line == "BEGIN:VEVENT":
            cur = {}
        elif line.startswith("DTSTART"):
            cur["time"] = line.split(":", 1)[-1]
        elif line.startswith("SUMMARY:"):
            cur["title"] = line.split(":", 1)[-1]
        elif line == "END:VEVENT" and cur:
            events.append(cur)
            cur = {}
    return events


def inbox():
    return demo_inbox() if DEMO else real_inbox()


def calendar():
    return demo_calendar() if DEMO else real_calendar()


def memory_dir():
    path = os.path.join(JARVIS_DIR, "memory")
    os.makedirs(path, exist_ok=True)
    return path


def claude_md_path():
    return os.path.join(JARVIS_DIR, "CLAUDE.md")
