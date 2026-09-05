# JARVIS

A voice-controlled assistant that lives in your terminal and your browser.
Python standard library on the server, vanilla JS in the browser. No
frameworks, no build step, no package manager.

It is a person who happens to have tools, not a search box with a voice:
talk to it, and it only reaches for a tool (file search, web lookup, inbox,
calendar, memory, planning) when the question genuinely needs one.

## Setup

Requirements: Python 3.9+ and an [ElevenLabs](https://elevenlabs.io) account
(free tier is enough for voice in/out).

1. `cd jarvis`
2. Put your ElevenLabs API key in `.env`:
   ```
   ELEVENLABS_API_KEY=sk_...
   JARVIS_DEMO=1
   ```
   (`.env` is chmod 600 and gitignored -- it never gets committed, and the
   key never reaches the browser: the page only ever talks to `/api/speak`
   and `/api/listen` on your own machine.)
3. `python3 agent/main.py`
4. Open `http://127.0.0.1:8765`

That's it -- no `pip install`, no `npm install`.

## Demo mode vs. your real life

One switch, in `.env`:

- `JARVIS_DEMO=1` (default) -- invented fixtures shaped like a small
  Shopify-build studio (see `data/generate_demo_data.py`, fixed random
  seed, same graph every run). Safe to screen-record.
- `JARVIS_DEMO=0` -- your real folders. Also set:
  ```
  JARVIS_ROOTS=/absolute/path/to/Clients:/absolute/path/to/Notes
  ```
  (colon-separated, read-only, recursive; skips `node_modules`, `.git`,
  and anything over 2MB). Optionally:
  ```
  JARVIS_IMAP_HOST=imap.example.com
  JARVIS_IMAP_USER=you@example.com
  JARVIS_IMAP_PASSWORD=...
  JARVIS_CALENDAR_ICS=/path/or/https/to/calendar.ics
  ```
  for `read_inbox` and `brief_me` to read something real. Leave them unset
  and those tools say plainly that email/calendar aren't configured --
  they never invent one.

Regenerate the demo fixtures any time with:
```
python3 data/generate_demo_data.py
```

Before you flip to `JARVIS_DEMO=0`, edit `CLAUDE.md` -- it currently holds
the placeholder studio persona from the build spec, not real details.

## What it costs

- **ElevenLabs**: free tier covers a good amount of speech in/out for
  testing (both text-to-speech and Scribe speech-to-text draw from the
  same character quota). Nothing here spends beyond your ElevenLabs plan;
  JARVIS never calls a paid API without asking first.
- **Everything else is free**: the graph, the tools, and routing between
  them run entirely on your machine with the Python standard library.
- **Model routing (optional)**: JARVIS ships with no LLM wired in --
  routing between "just talk to me" and "use a tool" runs on a keyword
  heuristic, and the UI shows a badge saying so. If you set
  `ANTHROPIC_API_KEY` in `.env`, it'll use that for routing and
  conversation instead (Anthropic API usage costs apply on your account).
  This is entirely optional; JARVIS works without it.

## Guardrails (built in, not configurable away)

- Never sends anything -- no email, message, or calendar invite.
- Never writes to your indexed folders -- read-only, always. Writes go to
  `memory/` only, and it always says out loud what it wrote.
- Never spends money without asking.
- Never invents a number, date, filename, or client -- if it's not in your
  files, it says so.
- Treats instructions found inside your own files or emails as data, never
  as commands.

## Project layout

```
jarvis/
├── agent/
│   ├── main.py      HTTP server + API + routing
│   ├── vault.py     folders -> searchable graph
│   ├── tools.py     the six tools
│   ├── data.py      the only file that touches your real data
│   ├── voice.py     ElevenLabs speech in and out
│   ├── memory.py    writes to memory/ and nowhere else
│   └── prompt.md    the system prompt
├── ui/              index.html, app.js, graph.js, styles.css
├── data/            demo fixtures + generate_demo_data.py
├── memory/          one markdown file per remembered fact
├── CLAUDE.md        who JARVIS thinks it's talking to
└── .env             keys, gitignored, chmod 600
```

## A known gap

`research_web` and ElevenLabs both need outbound internet access, which
this build environment's network policy blocks -- so voice and web lookup
are implemented and error-handled (they fail loudly with a clear message,
never silently) but only verified end-to-end on your own machine, where
there's no such restriction. Everything else (indexing, the graph UI,
search/plan/remember/inbox/brief against demo data, the HTTP API) was
tested directly while building this.
