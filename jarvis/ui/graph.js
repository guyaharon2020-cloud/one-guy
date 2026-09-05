// Force-directed graph on <canvas>. Spatial-grid repulsion keeps cost
// near-linear even with a couple thousand nodes (no SVG-per-node).
(function () {
  "use strict";

  const REPULSION = 2600;
  const SPRING_LEN = 90;
  const SPRING_K = 0.02;
  const CENTER_K = 0.0025;
  const DAMPING = 0.85;
  const CELL_SIZE = 140;
  const MIN_RADIUS = 6;
  const RADIUS_K = 3.2;
  const PULSE_INTERVAL_MS = 2600;

  const PALETTE = ["#4fd6c8", "#7c9cff", "#e2a25f", "#e2685f", "#b58af6", "#7fd67a", "#f2d24f"];

  function typeColor(type, cache) {
    if (!cache.has(type)) {
      cache.set(type, PALETTE[cache.size % PALETTE.length]);
    }
    return cache.get(type);
  }

  class Graph {
    constructor(canvas) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
      this.nodes = [];
      this.nodesById = new Map();
      this.edges = [];
      this.adjacency = new Map();
      this.typeColors = new Map();
      this.visibleTypes = null; // null = all visible

      this.zoom = 1;
      this.offsetX = 0;
      this.offsetY = 0;

      this.hoveredNode = null;
      this.focusedNode = null;
      this.shiftAnchor = null;
      this.pathIds = null;

      this.dragNode = null;
      this.dragging = false;
      this.panning = false;
      this.lastMouse = { x: 0, y: 0 };

      this._onFocus = null;
      this._onPath = null;

      this._bindEvents();
      this._resize();
      window.addEventListener("resize", () => this._resize());

      this._lastPulse = performance.now();
      this._pulses = [];

      requestAnimationFrame(this._tick.bind(this));
    }

    on(event, cb) {
      if (event === "focus") this._onFocus = cb;
      if (event === "path") this._onPath = cb;
    }

    setFilter(types) {
      this.visibleTypes = types;
    }

    setData(payload) {
      const prevPos = new Map();
      for (const n of this.nodes) prevPos.set(n.id, { x: n.x, y: n.y });

      this.nodes = payload.nodes.map((n, i) => {
        const angle = (i / payload.nodes.length) * Math.PI * 2;
        const prev = prevPos.get(n.id);
        return {
          id: n.id,
          title: n.title,
          type: n.type,
          degree: n.degree,
          readable: n.readable,
          x: prev ? prev.x : Math.cos(angle) * 200 + (Math.random() - 0.5) * 40,
          y: prev ? prev.y : Math.sin(angle) * 200 + (Math.random() - 0.5) * 40,
          vx: 0,
          vy: 0,
          radius: MIN_RADIUS + Math.sqrt(n.degree + 1) * RADIUS_K,
        };
      });
      this.nodesById = new Map(this.nodes.map((n) => [n.id, n]));
      this.edges = payload.edges.filter(
        (e) => this.nodesById.has(e.source) && this.nodesById.has(e.target)
      );
      this.adjacency = new Map();
      for (const n of this.nodes) this.adjacency.set(n.id, new Set());
      for (const e of this.edges) {
        this.adjacency.get(e.source).add(e.target);
        this.adjacency.get(e.target).add(e.source);
      }
    }

    focusNodeById(id) {
      this.focusedNode = this.nodesById.get(id) || null;
    }

    typeCounts() {
      const counts = {};
      for (const n of this.nodes) counts[n.type] = (counts[n.type] || 0) + 1;
      return counts;
    }

    _resize() {
      const dpr = window.devicePixelRatio || 1;
      this.canvas.width = window.innerWidth * dpr;
      this.canvas.height = window.innerHeight * dpr;
      this.canvas.style.width = window.innerWidth + "px";
      this.canvas.style.height = window.innerHeight + "px";
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      this.width = window.innerWidth;
      this.height = window.innerHeight;
    }

    _worldToScreen(x, y) {
      return {
        x: this.width / 2 + (x + this.offsetX) * this.zoom,
        y: this.height / 2 + (y + this.offsetY) * this.zoom,
      };
    }

    _screenToWorld(x, y) {
      return {
        x: (x - this.width / 2) / this.zoom - this.offsetX,
        y: (y - this.height / 2) / this.zoom - this.offsetY,
      };
    }

    _nodeAt(screenX, screenY) {
      const w = this._screenToWorld(screenX, screenY);
      let best = null;
      let bestDist = Infinity;
      for (const n of this.nodes) {
        const dx = n.x - w.x;
        const dy = n.y - w.y;
        const d = Math.sqrt(dx * dx + dy * dy);
        if (d <= n.radius + 4 && d < bestDist) {
          best = n;
          bestDist = d;
        }
      }
      return best;
    }

    _bindEvents() {
      const c = this.canvas;
      c.addEventListener("mousedown", (e) => {
        const node = this._nodeAt(e.offsetX, e.offsetY);
        if (node) {
          this.dragNode = node;
          this.dragging = true;
        } else {
          this.panning = true;
        }
        this.lastMouse = { x: e.offsetX, y: e.offsetY };
      });

      window.addEventListener("mousemove", (e) => {
        const rect = c.getBoundingClientRect();
        const x = e.clientX - rect.left;
        const y = e.clientY - rect.top;
        if (this.dragging && this.dragNode) {
          const w = this._screenToWorld(x, y);
          this.dragNode.x = w.x;
          this.dragNode.y = w.y;
          this.dragNode.vx = 0;
          this.dragNode.vy = 0;
        } else if (this.panning) {
          const dx = (x - this.lastMouse.x) / this.zoom;
          const dy = (y - this.lastMouse.y) / this.zoom;
          this.offsetX += dx;
          this.offsetY += dy;
        } else {
          this.hoveredNode = this._nodeAt(x, y);
          c.style.cursor = this.hoveredNode ? "pointer" : "grab";
        }
        this.lastMouse = { x, y };
      });

      window.addEventListener("mouseup", (e) => {
        if (this.dragging && this.dragNode && !this._moved) {
          this._handleClick(e);
        }
        this.dragging = false;
        this.dragNode = null;
        this.panning = false;
      });

      c.addEventListener("click", (e) => {
        if (this.dragNode) return;
        this._handleClick(e);
      });

      c.addEventListener(
        "wheel",
        (e) => {
          e.preventDefault();
          const before = this._screenToWorld(e.offsetX, e.offsetY);
          this.zoom = Math.max(0.15, Math.min(4, this.zoom * (e.deltaY < 0 ? 1.1 : 0.9)));
          const after = this._screenToWorld(e.offsetX, e.offsetY);
          this.offsetX += after.x - before.x;
          this.offsetY += after.y - before.y;
        },
        { passive: false }
      );
    }

    _handleClick(e) {
      const node = this._nodeAt(e.offsetX, e.offsetY);
      if (!node) return;
      if (e.shiftKey && this.focusedNode && this.focusedNode.id !== node.id) {
        this.shiftAnchor = this.focusedNode;
        if (this._onPath) this._onPath(this.shiftAnchor.id, node.id);
      } else {
        this.focusedNode = node;
        this.pathIds = null;
        if (this._onFocus) this._onFocus(node.id);
      }
    }

    setPath(ids) {
      this.pathIds = ids;
    }

    _simulate() {
      const grid = new Map();
      for (const n of this.nodes) {
        const cx = Math.floor(n.x / CELL_SIZE);
        const cy = Math.floor(n.y / CELL_SIZE);
        const key = cx + "," + cy;
        if (!grid.has(key)) grid.set(key, []);
        grid.get(key).push(n);
      }

      for (const n of this.nodes) {
        if (n === this.dragNode) continue;
        let fx = 0,
          fy = 0;
        const cx = Math.floor(n.x / CELL_SIZE);
        const cy = Math.floor(n.y / CELL_SIZE);
        for (let gx = cx - 1; gx <= cx + 1; gx++) {
          for (let gy = cy - 1; gy <= cy + 1; gy++) {
            const bucket = grid.get(gx + "," + gy);
            if (!bucket) continue;
            for (const other of bucket) {
              if (other === n) continue;
              const dx = n.x - other.x;
              const dy = n.y - other.y;
              const distSq = Math.max(dx * dx + dy * dy, 1);
              const dist = Math.sqrt(distSq);
              if (dist > CELL_SIZE * 1.5) continue;
              const force = REPULSION / distSq;
              fx += (dx / dist) * force;
              fy += (dy / dist) * force;
            }
          }
        }
        fx += -n.x * CENTER_K;
        fy += -n.y * CENTER_K;
        n.vx = (n.vx + fx) * DAMPING;
        n.vy = (n.vy + fy) * DAMPING;
      }

      for (const e of this.edges) {
        const a = this.nodesById.get(e.source);
        const b = this.nodesById.get(e.target);
        if (!a || !b) continue;
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const dist = Math.max(Math.sqrt(dx * dx + dy * dy), 1);
        const diff = (dist - SPRING_LEN) * SPRING_K;
        const fx = (dx / dist) * diff;
        const fy = (dy / dist) * diff;
        if (a !== this.dragNode) {
          a.vx += fx;
          a.vy += fy;
        }
        if (b !== this.dragNode) {
          b.vx -= fx;
          b.vy -= fy;
        }
      }

      for (const n of this.nodes) {
        if (n === this.dragNode) continue;
        n.x += n.vx;
        n.y += n.vy;
      }
    }

    _maybePulse(now) {
      if (now - this._lastPulse < PULSE_INTERVAL_MS || this.edges.length === 0) return;
      this._lastPulse = now;
      const e = this.edges[Math.floor(Math.random() * this.edges.length)];
      this._pulses.push({ edge: e, start: now, duration: 900 });
    }

    _tick(now) {
      this._simulate();
      this._maybePulse(now);
      this._pulses = this._pulses.filter((p) => now - p.start < p.duration);
      this._draw(now);
      requestAnimationFrame(this._tick.bind(this));
    }

    _isVisible(node) {
      return !this.visibleTypes || this.visibleTypes.has(node.type);
    }

    _draw(now) {
      const ctx = this.ctx;
      ctx.clearRect(0, 0, this.width, this.height);

      const hovered = this.hoveredNode;
      const focused = this.focusedNode;
      const litSet = new Set();
      if (hovered) {
        litSet.add(hovered.id);
        for (const nb of this.adjacency.get(hovered.id) || []) litSet.add(nb);
      }
      const pathSet = new Set(this.pathIds || []);
      const dimAll = (hovered && !pathSet.size) ? true : false;

      // edges
      for (const e of this.edges) {
        const a = this.nodesById.get(e.source);
        const b = this.nodesById.get(e.target);
        if (!a || !b || !this._isVisible(a) || !this._isVisible(b)) continue;
        const pa = this._worldToScreen(a.x, a.y);
        const pb = this._worldToScreen(b.x, b.y);
        const onPath = pathSet.has(a.id) && pathSet.has(b.id);
        const lit = litSet.has(a.id) && litSet.has(b.id);
        let alpha = 0.18;
        if (dimAll && !lit) alpha = 0.03;
        if (lit) alpha = 0.8;
        if (onPath) alpha = 1;
        ctx.strokeStyle = onPath ? "#4fd6c8" : "rgba(255,255,255," + alpha + ")";
        ctx.lineWidth = onPath ? 2.5 : 1;
        ctx.beginPath();
        ctx.moveTo(pa.x, pa.y);
        ctx.lineTo(pb.x, pb.y);
        ctx.stroke();
      }

      // idle pulses
      for (const p of this._pulses) {
        const a = this.nodesById.get(p.edge.source);
        const b = this.nodesById.get(p.edge.target);
        if (!a || !b) continue;
        const t = (now - p.start) / p.duration;
        const pa = this._worldToScreen(a.x, a.y);
        const pb = this._worldToScreen(b.x, b.y);
        const x = pa.x + (pb.x - pa.x) * t;
        const y = pa.y + (pb.y - pa.y) * t;
        ctx.fillStyle = "rgba(79,214,200," + (1 - t) + ")";
        ctx.beginPath();
        ctx.arc(x, y, 3, 0, Math.PI * 2);
        ctx.fill();
      }

      // nodes, most-connected first so labels/z-order favor hubs
      const ordered = [...this.nodes].filter(this._isVisible.bind(this)).sort((a, b) => a.degree - b.degree);
      const labelBoxes = [];
      for (const n of ordered) {
        const p = this._worldToScreen(n.x, n.y);
        const isHover = hovered === n;
        const isFocus = focused === n;
        const lit = litSet.has(n.id) || pathSet.has(n.id);
        let alpha = 1;
        if (dimAll && !lit) alpha = 0.1;
        const r = (n.radius + (isHover ? 3 : 0)) * this.zoom;

        ctx.globalAlpha = alpha;
        ctx.fillStyle = typeColor(n.type, this.typeColors);
        ctx.beginPath();
        ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
        ctx.fill();
        if (isFocus || pathSet.has(n.id)) {
          ctx.strokeStyle = "#ffffff";
          ctx.lineWidth = 2;
          ctx.stroke();
        }
        ctx.globalAlpha = 1;
      }

      // labels, collision-rejected, most-connected first
      ctx.font = "11px Inter, sans-serif";
      const byDegreeDesc = [...ordered].reverse();
      for (const n of byDegreeDesc) {
        if (!this._isVisible(n)) continue;
        const lit = litSet.has(n.id) || pathSet.has(n.id) || this.zoom > 1.1;
        if (dimAll && !lit) continue;
        const p = this._worldToScreen(n.x, n.y);
        const r = n.radius * this.zoom;
        const textW = ctx.measureText(n.title).width;
        const box = { x: p.x + r + 4, y: p.y - 6, w: textW, h: 12 };
        const collides = labelBoxes.some(
          (b) => box.x < b.x + b.w && box.x + box.w > b.x && box.y < b.y + b.h && box.y + box.h > b.y
        );
        if (collides) continue;
        labelBoxes.push(box);
        ctx.fillStyle = lit ? "#e6ebf0" : "rgba(230,235,240,0.55)";
        ctx.fillText(n.title, box.x, box.y + 10);
      }
    }
  }

  window.JarvisGraph = Graph;
})();
