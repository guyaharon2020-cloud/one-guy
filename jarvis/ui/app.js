(function () {
  "use strict";

  // Tune this to change how long a pause has to be before a turn ends.
  const SILENCE_MS = 900;
  const LEVEL_POLL_MS = 80;
  const SPEECH_THRESHOLD = 0.06;

  const EXAMPLE_PROMPTS = [
    "What's the status of North Loom?",
    "Brief me.",
    "Plan my day.",
    "Remember that Petra & Finch launch moved to the 14th.",
    "How much did we quote Hollow & Oak?",
    "Read my inbox.",
  ];

  const sessionId = "local-" + Math.random().toString(36).slice(2, 10);

  const $ = (id) => document.getElementById(id);
  const graphCanvas = $("graph-canvas");
  const graph = new window.JarvisGraph(graphCanvas);

  const inspectorBody = $("inspector-body");
  const hubsList = $("hubs-list");
  const filtersBody = $("filters-body");
  const badgesEl = $("badges");
  const captionEl = $("caption");
  const cardPanel = $("card-panel");
  const bannerEl = $("banner");
  const askInput = $("ask-input");
  const examplePromptEl = $("example-prompt");
  const reactorState = $("reactor-state");
  const reactorArc = $("reactor-arc");
  const reactorCore = $("reactor-core");
  const levelBars = document.querySelectorAll("#level-bars .bar");

  const btnMic = $("btn-mic");
  const btnMute = $("btn-mute");
  const btnBrief = $("btn-brief");
  const btnPlan = $("btn-plan");
  const btnMemory = $("btn-memory");

  let state = "idle"; // idle | listening | thinking | speaking
  let muted = false;
  let currentAudio = null;
  let titleToId = new Map();

  function setState(next) {
    state = next;
    reactorState.textContent = next;
    reactorCore.setAttribute(
      "r",
      { idle: 28, listening: 34, thinking: 30, speaking: 32 }[next] || 28
    );
    document.body.dataset.state = next;
  }

  function showBanner(msg) {
    bannerEl.textContent = msg;
    bannerEl.classList.add("show");
  }
  function clearBanner() {
    bannerEl.classList.remove("show");
  }

  // ---------------------------------------------------------------------
  // Graph data + status
  // ---------------------------------------------------------------------
  function renderFilters() {
    const counts = graph.typeCounts();
    filtersBody.innerHTML = "";
    const active = new Set(Object.keys(counts));
    Object.entries(counts)
      .sort((a, b) => b[1] - a[1])
      .forEach(([type, count]) => {
        const label = document.createElement("label");
        label.innerHTML = `<span><input type="checkbox" checked data-type="${type}"> ${type}</span><span class="count">${count}</span>`;
        filtersBody.appendChild(label);
      });
    filtersBody.querySelectorAll("input[type=checkbox]").forEach((cb) => {
      cb.addEventListener("change", () => {
        if (cb.checked) active.add(cb.dataset.type);
        else active.delete(cb.dataset.type);
        graph.setFilter(new Set(active));
      });
    });
  }

  function renderInspectorFromNote(note) {
    inspectorBody.innerHTML = `
      <div class="note-title">${escapeHtml(note.title)}</div>
      <div class="note-type">${escapeHtml(note.type)}</div>
      <div class="note-body">${escapeHtml((note.body || note.excerpt || "").slice(0, 1200))}</div>
      <div class="note-path">${escapeHtml(note.id)}</div>
    `;
  }

  function escapeHtml(s) {
    return String(s || "").replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    }[c]));
  }

  async function loadGraph() {
    const resp = await fetch("/api/graph");
    const payload = await resp.json();
    graph.setData(payload);
    titleToId = new Map(payload.nodes.map((n) => [n.title, n.id]));
    renderFilters();
  }

  async function loadStatus() {
    const resp = await fetch("/api/status");
    const s = await resp.json();
    badgesEl.innerHTML = "";
    addBadge(s.voice_available ? "Voice: ready" : "Voice: unavailable (no ElevenLabs key)", s.voice_available);
    addBadge(s.model_available ? "Model: connected" : "Model: none (keyword routing)", s.model_available);
    addBadge(s.demo ? "Demo data" : "Live folders", true);
    if (!s.voice_available) showBanner("No ElevenLabs API key configured -- voice is off. Type instead.");

    hubsList.innerHTML = "";
    s.top_hubs.forEach(([title, deg]) => {
      const li = document.createElement("li");
      li.innerHTML = `<span>${escapeHtml(title)}</span><span class="deg">${deg}</span>`;
      li.addEventListener("click", () => {
        const id = titleToId.get(title);
        if (id) focusNodeAndShow(id);
      });
      hubsList.appendChild(li);
    });
  }

  function addBadge(text, ok) {
    const el = document.createElement("div");
    el.className = "badge " + (ok ? "ok" : "warn");
    el.textContent = text;
    badgesEl.appendChild(el);
  }

  async function focusNodeAndShow(id) {
    graph.focusNodeById(id);
    const resp = await fetch("/api/note?id=" + encodeURIComponent(id));
    if (resp.ok) renderInspectorFromNote(await resp.json());
  }

  graph.on("focus", focusNodeAndShow);
  graph.on("path", async (a, b) => {
    const resp = await fetch(`/api/path?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`);
    const { path } = await resp.json();
    graph.setPath(path);
  });

  // ---------------------------------------------------------------------
  // Card rendering
  // ---------------------------------------------------------------------
  function renderCard(tool, card) {
    if (!card) {
      cardPanel.classList.remove("show");
      return;
    }
    cardPanel.classList.add("show");
    let html = `<div class="tool-name">${escapeHtml(tool || "")}</div>`;
    if (card.results) {
      html += card.results
        .map(
          (r) => `<div class="card-item"><div class="t">${escapeHtml(r.title)}</div>
            <div class="m">${escapeHtml(r.id)}</div>
            <div>${escapeHtml((r.body || r.excerpt || "").slice(0, 300))}</div></div>`
        )
        .join("");
    } else if (card.items) {
      html += card.items
        .map((i, idx) => `<div class="card-item"><div class="t">${idx + 1}. ${escapeHtml(i.title)}</div>
            <div class="m">${escapeHtml(i.reason || "")}</div></div>`)
        .join("");
    } else if (card.calendar) {
      html += (card.calendar || [])
        .map((c) => `<div class="card-item"><div class="t">${escapeHtml(c.time || "")}</div>
            <div>${escapeHtml(c.title || "")}</div></div>`)
        .join("");
      html += (card.top_inbox || [])
        .map((i) => `<div class="card-item"><div class="t">${escapeHtml(i.subject)}</div>
            <div class="m">${escapeHtml(i.from)}</div></div>`)
        .join("");
    } else if (card.summary) {
      html += `<pre>${escapeHtml(card.summary)}</pre>`;
    } else if (card.content) {
      html += `<pre>${escapeHtml(card.content)}</pre>`;
    } else if (card.file) {
      html += `<pre>${escapeHtml(card.file)}\n\n${escapeHtml(card.content || "")}</pre>`;
    } else {
      html += `<pre>${escapeHtml(JSON.stringify(card, null, 2))}</pre>`;
    }
    cardPanel.innerHTML = html;
  }

  // ---------------------------------------------------------------------
  // Ask / speak / listen
  // ---------------------------------------------------------------------
  async function sendText(text) {
    if (!text.trim()) return;
    setState("thinking");
    captionEl.textContent = text;
    try {
      const resp = await fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, session_id: sessionId }),
      });
      const result = await resp.json();
      if (result.error && !result.speak) {
        showBanner("Error: " + result.error);
        setState("idle");
        return;
      }
      renderCard(result.tool, result.card);
      if (!result.model_available) {
        addBadgeOnce("Routing on keywords -- no model connected", false);
      }
      await speakAndPlay(result.speak);
    } catch (err) {
      showBanner("Couldn't reach JARVIS: " + err.message);
      setState("idle");
    }
  }

  function addBadgeOnce(text, ok) {
    if ([...badgesEl.children].some((b) => b.textContent === text)) return;
    addBadge(text, ok);
  }

  async function speakAndPlay(text) {
    captionEl.textContent = text;
    setState("speaking");
    try {
      const resp = await fetch("/api/speak", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({}));
        showBanner("Voice out failed: " + (err.error || resp.status));
        setState("idle");
        return;
      }
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      currentAudio = new Audio(url);
      currentAudio.addEventListener("ended", () => {
        setState("idle");
        currentAudio = null;
      });
      if (!muted) await currentAudio.play();
      else setState("idle");
    } catch (err) {
      showBanner("Voice out failed: " + err.message);
      setState("idle");
    }
  }

  function bargeIn() {
    if (currentAudio) {
      currentAudio.pause();
      currentAudio = null;
    }
    if (state === "speaking") setState("idle");
  }

  // ---------------------------------------------------------------------
  // Mic capture: MediaRecorder + AnalyserNode, silence-based turn end.
  // ---------------------------------------------------------------------
  let mediaStream = null;
  let mediaRecorder = null;
  let audioCtx = null;
  let analyser = null;
  let levelTimer = null;
  let recordedChunks = [];
  let hasSpoken = false;
  let silenceStart = null;
  let recording = false;

  async function startMic() {
    if (state === "speaking") bargeIn(); // mic must not listen to our own voice
    if (recording) return;
    try {
      mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      showBanner("Microphone blocked or unavailable: " + err.message);
      return;
    }
    clearBanner();
    audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    const source = audioCtx.createMediaStreamSource(mediaStream);
    analyser = audioCtx.createAnalyser();
    analyser.fftSize = 512;
    source.connect(analyser);

    recordedChunks = [];
    hasSpoken = false;
    silenceStart = null;
    recording = true;
    setState("listening");
    btnMic.classList.add("active");

    const mimeType = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "";
    mediaRecorder = new MediaRecorder(mediaStream, mimeType ? { mimeType } : undefined);
    mediaRecorder.ondataavailable = (e) => {
      if (e.data.size > 0) recordedChunks.push(e.data);
    };
    mediaRecorder.onstop = onRecordingStop;
    mediaRecorder.start();

    const data = new Uint8Array(analyser.frequencyBinCount);
    // setInterval, not requestAnimationFrame: rAF halts in a backgrounded
    // tab and the mic would silently stop noticing silence.
    levelTimer = setInterval(() => {
      analyser.getByteTimeDomainData(data);
      let sumSq = 0;
      for (let i = 0; i < data.length; i++) {
        const v = (data[i] - 128) / 128;
        sumSq += v * v;
      }
      const rms = Math.sqrt(sumSq / data.length);
      updateLevelBars(rms);

      const now = performance.now();
      if (rms > SPEECH_THRESHOLD) {
        hasSpoken = true;
        silenceStart = null;
      } else if (hasSpoken) {
        if (silenceStart === null) silenceStart = now;
        else if (now - silenceStart > SILENCE_MS) {
          stopMic();
        }
      }
    }, LEVEL_POLL_MS);
  }

  function updateLevelBars(rms) {
    const scaled = Math.min(1, rms * 4);
    levelBars.forEach((bar, i) => {
      const jitter = 0.6 + Math.random() * 0.4;
      bar.style.height = Math.max(10, scaled * 100 * jitter) + "%";
    });
  }

  function stopMic() {
    if (!recording) return;
    recording = false;
    clearInterval(levelTimer);
    levelTimer = null;
    btnMic.classList.remove("active");
    if (mediaRecorder && mediaRecorder.state !== "inactive") mediaRecorder.stop();
    if (mediaStream) mediaStream.getTracks().forEach((t) => t.stop());
    if (audioCtx) audioCtx.close();
  }

  async function onRecordingStop() {
    if (recordedChunks.length === 0) {
      setState("idle");
      return;
    }
    setState("thinking");
    const blob = new Blob(recordedChunks, { type: recordedChunks[0].type || "audio/webm" });
    try {
      const resp = await fetch("/api/listen", {
        method: "POST",
        headers: { "Content-Type": blob.type || "audio/webm" },
        body: blob,
      });
      const result = await resp.json();
      if (result.error) {
        showBanner("Transcription failed: " + result.error);
        setState("idle");
        return;
      }
      if (!result.text || !result.text.trim()) {
        setState("idle");
        return;
      }
      await sendText(result.text);
    } catch (err) {
      showBanner("Transcription failed: " + err.message);
      setState("idle");
    }
  }

  btnMic.addEventListener("click", () => {
    if (recording) stopMic();
    else startMic();
  });

  btnMute.addEventListener("click", () => {
    muted = !muted;
    btnMute.classList.toggle("mute-on", muted);
    if (muted) bargeIn();
  });

  document.addEventListener("keydown", (e) => {
    if (e.target === askInput) return;
    if (e.code === "Space") {
      e.preventDefault();
      if (recording) stopMic();
      else if (state === "speaking") bargeIn();
      else startMic();
    } else if (e.key === "Escape") {
      bargeIn();
      if (recording) stopMic();
    }
  });

  btnBrief.addEventListener("click", () => sendText("brief me"));
  btnPlan.addEventListener("click", () => sendText("plan my day"));
  btnMemory.addEventListener("click", async () => {
    const resp = await fetch("/api/memory");
    const { memories } = await resp.json();
    renderCard("memory", {
      items: memories.map((m) => ({ title: m.file, reason: m.body.split("\n").slice(2).join(" ").slice(0, 120) })),
    });
  });

  askInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      const text = askInput.value;
      askInput.value = "";
      sendText(text);
    }
  });

  // rotating example prompt
  let exampleIdx = 0;
  setInterval(() => {
    if (document.activeElement === askInput) return;
    examplePromptEl.textContent = "Try: “" + EXAMPLE_PROMPTS[exampleIdx] + "”";
    exampleIdx = (exampleIdx + 1) % EXAMPLE_PROMPTS.length;
  }, 4000);
  examplePromptEl.textContent = "Try: “" + EXAMPLE_PROMPTS[0] + "”";

  setState("idle");
  loadGraph().then(loadStatus).catch((err) => showBanner("Failed to load graph: " + err.message));
})();
