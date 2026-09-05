"""Writes to memory/ and nowhere else.

One dated markdown file per remembered fact. Never touches an indexed
vault root, never silent -- every write returns the exact text that was
written so the caller can say it out loud.
"""
import datetime
import os
import re

import data


def _slug(text, maxlen=40):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:maxlen] or "note"


def remember(fact: str):
    fact = fact.strip()
    if not fact:
        raise ValueError("nothing to remember")
    now = datetime.datetime.now()
    stamp = now.strftime("%Y-%m-%d-%H%M%S")
    fname = f"{stamp}-{_slug(fact)}.md"
    path = os.path.join(data.memory_dir(), fname)
    content = f"# Remembered {now.strftime('%Y-%m-%d %H:%M')}\n\n{fact}\n"
    with open(path, "w") as f:
        f.write(content)
    return {"path": os.path.relpath(path, data.JARVIS_DIR), "content": content, "fact": fact}


def list_memories():
    d = data.memory_dir()
    out = []
    for fname in sorted(os.listdir(d), reverse=True):
        if not fname.endswith(".md"):
            continue
        with open(os.path.join(d, fname)) as f:
            body = f.read()
        out.append({"file": fname, "body": body})
    return out
