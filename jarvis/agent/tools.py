"""The six tools JARVIS can reach for. Every tool returns exactly two
things: `speak` (one or two sentences, said out loud) and `card` (the
detail, rendered on screen). Never the same text in both.

Tools only read. Nothing here sends anything, writes to an indexed vault
root, or spends money.
"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request

import data
import memory as memory_mod

MONEY_RE = re.compile(r"[£$€]\s?[\d][\d,]*(?:\.\d+)?\s?(?:k|K)?")


def _fmt_files(notes):
    return ", ".join(f"{n.title} ({n.id})" for n in notes)


def search_brain(vault, query: str):
    hits = vault.search(query, limit=5)
    if not hits:
        return {
            "speak": f"Nothing in your files matches \"{query}\".",
            "card": {"tool": "search_brain", "query": query, "results": []},
        }
    top = hits[0]
    if len(hits) == 1:
        speak = f"From {top.title}: {top.body.strip().splitlines()[-1][:180] if top.body.strip() else top.title}. Source: {top.id}."
    else:
        speak = f"Found it across {len(hits)} files -- mainly {top.title}. Sources: {_fmt_files(hits)}."
    return {
        "speak": speak,
        "card": {
            "tool": "search_brain",
            "query": query,
            "results": [n.to_dict() | {"body": n.body} for n in hits],
        },
    }


def _wikipedia_summary(query):
    url = "https://en.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(query.replace(" ", "_"))
    req = urllib.request.Request(url, headers={"User-Agent": "jarvis-assistant/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            return payload.get("extract", "")
    except (urllib.error.HTTPError, urllib.error.URLError, ValueError):
        return None


def _duckduckgo_answer(query):
    url = "https://api.duckduckgo.com/?" + urllib.parse.urlencode({
        "q": query, "format": "json", "no_html": 1, "skip_disambig": 1,
    })
    req = urllib.request.Request(url, headers={"User-Agent": "jarvis-assistant/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            return payload.get("AbstractText") or payload.get("Answer") or ""
    except (urllib.error.HTTPError, urllib.error.URLError, ValueError):
        return None


def research_web(vault, query: str):
    summary = _wikipedia_summary(query) or _duckduckgo_answer(query)
    if not summary:
        return {
            "speak": "Couldn't reach the web for that one -- no summary came back.",
            "card": {"tool": "research_web", "query": query, "summary": None, "sources": []},
        }

    money_matches = MONEY_RE.findall(summary)
    pricing_notes = vault.search("pricing", limit=3) or vault.search("retainer", limit=3)
    landed = None
    if money_matches and pricing_notes:
        web_number = money_matches[0]
        landed = (
            f"That's {web_number} against your own numbers in {pricing_notes[0].title} -- "
            f"worth checking your margin before you quote off it."
        )
    speak = summary.strip().split(". ")[0]
    if len(speak) > 220:
        speak = speak[:217] + "..."
    if landed:
        speak = speak + " " + landed
    return {
        "speak": speak,
        "card": {
            "tool": "research_web",
            "query": query,
            "summary": summary,
            "landed_on": landed,
            "related_files": [n.id for n in pricing_notes],
        },
    }


def read_inbox(vault, limit: int = 10):
    items = data.inbox()
    if items is None:
        return {
            "speak": "Email isn't configured -- I have nowhere real to read from.",
            "card": {"tool": "read_inbox", "configured": False, "items": []},
        }
    items = items[:limit]
    enriched = []
    for it in items:
        sender_name = re.sub(r"<.*?>", "", it.get("from", "")).strip()
        known = vault.search(sender_name, limit=1) if sender_name else []
        enriched.append({**it, "known_from_files": [n.title for n in known]})

    unread = [it for it in enriched if it.get("unread")]
    if not enriched:
        speak = "Inbox is empty."
    else:
        known_count = sum(1 for it in enriched if it["known_from_files"])
        speak = (
            f"{len(unread)} unread. Top one: {enriched[0]['from'].split('<')[0].strip()} "
            f"about \"{enriched[0]['subject']}\". "
            f"{known_count} of these are people already in your files."
        )
    return {"speak": speak, "card": {"tool": "read_inbox", "configured": True, "items": enriched}}


def brief_me(vault):
    cal = data.calendar()
    inbox_result = read_inbox(vault, limit=20)
    inbox_items = inbox_result["card"]["items"]
    unread_count = sum(1 for it in inbox_items if it.get("unread"))

    slipped = []
    for note in vault.notes.values():
        if "follow" in note.title.lower() or "follow" in note.id.lower():
            slipped.append(note.title)

    if cal is None:
        cal_line = "no calendar configured"
        cal_items = []
    else:
        cal_items = cal
        cal_line = f"{len(cal_items)} on the calendar" if cal_items else "nothing on the calendar"

    speak = f"{cal_line}, {unread_count} unread."
    if slipped:
        speak += f" And {slipped[0]} needs a look."

    return {
        "speak": speak,
        "card": {
            "tool": "brief_me",
            "calendar": cal_items,
            "unread_count": unread_count,
            "top_inbox": inbox_items[:3],
            "follow_ups": slipped,
        },
    }


def remember(vault, fact: str):
    result = memory_mod.remember(fact)
    return {
        "speak": f"Wrote it down: \"{result['fact']}\".",
        "card": {"tool": "remember", "file": result["path"], "content": result["content"]},
    }


def _extract_value(note):
    matches = MONEY_RE.findall(note.body)
    total = 0
    for m in matches:
        num = re.sub(r"[£$€,\s]", "", m)
        mult = 1000 if num.lower().endswith("k") else 1
        num = num.rstrip("kK")
        try:
            total += float(num) * mult
        except ValueError:
            continue
    return total


def plan_day(vault):
    candidates = []
    for note in vault.notes.values():
        if note.type != "clients":
            continue
        value = _extract_value(note)
        is_active = "paused" not in note.body.lower()
        candidates.append((value if is_active else value * 0.3, note))

    for note in vault.notes.values():
        if "follow" in note.id.lower():
            candidates.append((0, note))

    candidates.sort(key=lambda vn: vn[0], reverse=True)
    top = candidates[:5]

    items = []
    for value, note in top:
        items.append({
            "title": note.title,
            "id": note.id,
            "reason": "highest active value" if value > 0 else "follow-up pending",
            "value_estimate": value,
        })

    if not items:
        speak = "Nothing to plan -- no client files indexed yet."
    else:
        names = ", ".join(i["title"] for i in items[:3])
        speak = f"Five things, led by {items[0]['title']}. After that: {names}."

    return {"speak": speak, "card": {"tool": "plan_day", "items": items}}
