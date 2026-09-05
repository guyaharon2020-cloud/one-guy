"""Folders -> searchable graph.

Walks a set of read-only root directories, indexes markdown/text/PDF files,
and turns [[wikilinks]] into graph edges. Nothing in this file ever writes
to an indexed root.
"""
import os
import re
import time
import zlib

WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:[|#][^\]]*)?\]\]")
MAX_FILE_BYTES = 2 * 1024 * 1024
SKIP_DIRS = {"node_modules", ".git", "__pycache__", ".DS_Store"}
TEXT_EXTS = {".md", ".markdown", ".txt"}
PDF_EXT = ".pdf"


def _slug_title(name: str) -> str:
    base = os.path.splitext(name)[0]
    return base.replace("-", " ").replace("_", " ").strip().lower()


def _extract_pdf_text(path: str) -> str:
    """Best-effort text extraction for simple, non-encrypted PDFs using only
    the standard library. Finds FlateDecode streams, inflates them, and pulls
    text out of Tj/TJ show-text operators. Falls back to '' on anything it
    can't handle -- filename-only indexing beats a stack trace.
    """
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError:
        return ""

    text_chunks = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw, re.DOTALL):
        chunk = m.group(1)
        try:
            data = zlib.decompress(chunk)
        except zlib.error:
            continue
        # Show-text operators: (literal) Tj / TJ arrays, and <hex> Tj
        for tm in re.finditer(rb"\((?:[^()\\]|\\.)*\)\s*Tj", data):
            s = tm.group(0)[1:-4]
            s = s.replace(rb"\(", b"(").replace(rb"\)", b")").replace(rb"\\", b"\\")
            text_chunks.append(s.decode("latin-1", errors="ignore"))
        for tm in re.finditer(rb"\[(.*?)\]\s*TJ", data, re.DOTALL):
            for pm in re.finditer(rb"\((?:[^()\\]|\\.)*\)", tm.group(1)):
                s = pm.group(0)[1:-1]
                s = s.replace(rb"\(", b"(").replace(rb"\)", b")").replace(rb"\\", b"\\")
                text_chunks.append(s.decode("latin-1", errors="ignore"))
    return " ".join(text_chunks)


class Note:
    __slots__ = ("id", "title", "path", "type", "body", "links", "mtime", "size", "readable")

    def __init__(self, id, title, path, type_, body, mtime, size, readable=True):
        self.id = id
        self.title = title
        self.path = path
        self.type = type_
        self.body = body
        self.links = []  # filled in after full index (list of note ids)
        self.mtime = mtime
        self.size = size
        self.readable = readable

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "path": self.path,
            "type": self.type,
            "excerpt": self.body[:280],
            "links": self.links,
            "degree": len(self.links),
        }


class Vault:
    def __init__(self, roots):
        self.roots = [r for r in roots if r]
        self.notes = {}  # id -> Note
        self.by_title = {}  # lowercase title -> id
        self.stats = {"counts_by_type": {}, "skipped": 0, "errors": 0}
        self.indexed_at = None

    def _root_type(self, root, filepath):
        rel = os.path.relpath(filepath, root)
        parts = rel.split(os.sep)
        return parts[0] if len(parts) > 1 else os.path.basename(root)

    def index(self):
        self.notes.clear()
        self.by_title.clear()
        self.stats = {"counts_by_type": {}, "skipped": 0, "errors": 0}

        for root in self.roots:
            if not os.path.isdir(root):
                self.stats["errors"] += 1
                continue
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
                for fname in filenames:
                    fpath = os.path.join(dirpath, fname)
                    ext = os.path.splitext(fname)[1].lower()
                    if ext not in TEXT_EXTS and ext != PDF_EXT:
                        continue
                    try:
                        size = os.path.getsize(fpath)
                    except OSError:
                        self.stats["errors"] += 1
                        continue
                    if size > MAX_FILE_BYTES:
                        self.stats["skipped"] += 1
                        continue

                    note_id = os.path.relpath(fpath, root).replace(os.sep, "/")
                    note_type = self._root_type(root, fpath)
                    readable = True
                    body = ""
                    try:
                        if ext == PDF_EXT:
                            body = _extract_pdf_text(fpath)
                            if not body:
                                readable = False
                        else:
                            with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                                body = f.read()
                    except OSError:
                        self.stats["errors"] += 1
                        readable = False

                    title = self._title_from(body, fname)
                    note = Note(
                        id=note_id, title=title, path=fpath, type_=note_type,
                        body=body, mtime=os.path.getmtime(fpath), size=size,
                        readable=readable,
                    )
                    self.notes[note_id] = note
                    self.by_title[title.lower()] = note_id
                    self.by_title.setdefault(_slug_title(fname), note_id)
                    self.stats["counts_by_type"][note_type] = (
                        self.stats["counts_by_type"].get(note_type, 0) + 1
                    )

        self._link_notes()
        self.indexed_at = time.time()
        return self.stats

    @staticmethod
    def _title_from(body, fname):
        m = re.match(r"\s*#\s+(.+)", body)
        if m:
            return m.group(1).strip()
        return os.path.splitext(fname)[0]

    def _link_notes(self):
        for note in self.notes.values():
            targets = set()
            for m in WIKILINK_RE.finditer(note.body):
                target_title = m.group(1).strip().lower()
                target_id = self.by_title.get(target_title) or self.by_title.get(_slug_title(target_title))
                if target_id and target_id != note.id:
                    targets.add(target_id)
            note.links = sorted(targets)

    def top_hubs(self, n=10):
        degree = {}
        for note in self.notes.values():
            degree[note.id] = degree.get(note.id, 0) + len(note.links)
            for t in note.links:
                degree[t] = degree.get(t, 0) + 1
        ranked = sorted(degree.items(), key=lambda kv: kv[1], reverse=True)
        return [(self.notes[nid].title, deg) for nid, deg in ranked[:n] if nid in self.notes]

    def graph_payload(self):
        degree = {nid: 0 for nid in self.notes}
        edges = []
        seen_edges = set()
        for note in self.notes.values():
            degree[note.id] += len(note.links)
            for t in note.links:
                if t in degree:
                    degree[t] += 1
                key = tuple(sorted((note.id, t)))
                if key not in seen_edges:
                    seen_edges.add(key)
                    edges.append({"source": note.id, "target": t})
        nodes = [
            {
                "id": n.id,
                "title": n.title,
                "type": n.type,
                "degree": degree.get(n.id, 0),
                "readable": n.readable,
            }
            for n in self.notes.values()
        ]
        return {"nodes": nodes, "edges": edges}

    def search(self, query, limit=8):
        q = query.lower().strip()
        if not q:
            return []
        terms = [t for t in re.split(r"\W+", q) if t]
        scored = []
        for note in self.notes.values():
            hay = (note.title + " " + note.body).lower()
            score = 0
            if q in hay:
                score += 5
            for t in terms:
                score += hay.count(t)
            if score > 0:
                scored.append((score, note))
        scored.sort(key=lambda sn: sn[0], reverse=True)
        return [note for _, note in scored[:limit]]

    def get(self, note_id):
        return self.notes.get(note_id)

    def shortest_path(self, id_a, id_b):
        if id_a not in self.notes or id_b not in self.notes:
            return None
        adj = {nid: set(n.links) for nid, n in self.notes.items()}
        for nid, n in self.notes.items():
            for t in n.links:
                adj.setdefault(t, set()).add(nid)
        from collections import deque
        seen = {id_a: None}
        q = deque([id_a])
        while q:
            cur = q.popleft()
            if cur == id_b:
                break
            for nxt in adj.get(cur, ()):
                if nxt not in seen:
                    seen[nxt] = cur
                    q.append(nxt)
        if id_b not in seen:
            return None
        path = [id_b]
        while path[-1] != id_a:
            path.append(seen[path[-1]])
        path.reverse()
        return path
