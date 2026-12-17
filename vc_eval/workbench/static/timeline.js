"use strict";
// UI track indices are dry=0 and output=1. Server anchors are [output, dry].
const Timeline = (() => {
  const clamp = (t, d) => Math.min(d, Math.max(0, t));
  function fixed(offset, [dry, out]) {
    const a = Math.max(0, -offset),
      b = Math.min(out, dry - offset);
    return a >= b
      ? []
      : [
          [
            [a, a + offset],
            [b, b + offset],
          ],
        ];
  }
  const adjust = (delta, step) => (step ? delta + step : 0);
  function segment(segments, track, t) {
    const axis = 1 - track;
    return segments.find((s) => t >= s[0][axis] && t <= s.at(-1)[axis]);
  }
  function project(segments, track, t) {
    const s = segment(segments, track, t);
    if (!s) return null;
    let a = 0,
      b = s.length - 1;
    const axis = 1 - track;
    while (b - a > 1) {
      const m = (a + b) >> 1;
      if (s[m][axis] > t) b = m;
      else a = m;
    }
    return s[a][track] + ((s[b][track] - s[a][track]) * (t - s[a][axis])) / (s[b][axis] - s[a][axis]);
  }
  // Point navigation can fall back to the same time before the other track starts.
  function destination(segments, track, t, durations, offset) {
    const end = durations[1 - track];
    const exact = project(segments, track, t);
    const estimate = t + (track ? offset : -offset);
    const fallback = Number.isFinite(offset) && estimate >= 0;
    const ms = exact ?? (fallback ? estimate : t);
    if (ms >= end - 0.5) return { ms: end, kind: "end" };
    if (exact === null && Number.isFinite(offset) && estimate < 0) return { ms, kind: "before" };
    return { ms, kind: exact !== null ? "mapped" : fallback ? "estimate" : "raw" };
  }
  function span(track, start, end) {
    return { start: { track, ms: start }, end: { track, ms: end } };
  }
  // Keep native marks independent. Both endpoints must share the same
  // trusted segment, or the whole selection uses one constant shift.
  function selectionRanges(segments, selection, durations, offset, explicit = false) {
    const ranges = [null, null],
      trimmed = [false, false],
      dashed = [false, false];
    if (!selection) return { ranges, trimmed, dashed };
    const { start, end } = selection;
    const marks = [start, end];
    const s = segment(segments, start.track, start.ms);
    const trusted = s && s === segment(segments, end.track, end.ms);
    const kind = trusted || explicit ? "mapped" : Number.isFinite(offset) ? "estimate" : "raw";
    for (const i of [0, 1]) {
      const native = marks.map(({ track, ms }) => {
        if (track === i) return ms;
        if (trusted) return project(segments, track, ms);
        if (kind !== "mapped") dashed[i] = true;
        return ms + (track ? 1 : -1) * (offset ?? 0);
      });
      const [a, b] = native.map((t) => clamp(t, durations[i]));
      if (b > a) ranges[i] = [a, b];
      trimmed[i] = a !== native[0] || b !== native[1];
    }
    return { ranges, trimmed, dashed, kind };
  }
  // Playback only. Keep the global estimate where possible. At a gap edge
  // the estimate can fall behind the last anchor or ahead of the next.
  // Reserve a positive slope to avoid mapping an interval onto the exact
  // end of a loop. Never use this estimate for acoustic measurements.
  function reviewPoint(segments, track, t, offset) {
    const exact = project(segments, track, t);
    if (exact !== null) return exact;
    let left, right;
    const axis = 1 - track;
    for (const s of segments) {
      if (t < s[0][axis]) {
        right = s[0];
        break;
      }
      left = s.at(-1);
    }
    // Symmetric slope limits make reverse switches invert the estimate.
    const ratio = left && right ? (right[track]-left[track]) / (right[axis]-left[axis]) : 1;
    const min = Math.min(.5, ratio), max = Math.max(2, ratio);
    const lo = Math.max(left ? left[track] + (t-left[axis])*min : -Infinity,
                        right ? right[track] + (t-right[axis])*max : -Infinity);
    const hi = Math.min(right ? right[track] + (t-right[axis])*min : Infinity,
                        left ? left[track] + (t-left[axis])*max : Infinity);
    return Math.max(lo, Math.min(hi, t + (track ? 1 : -1)*(offset ?? 0)));
  }
  // Review windows are anchored in output time. Preserve every reliable
  // local match in the window, including those near a gap at either edge.
  // Only missing edges use the approximate shift. A1 manual marks are unchanged.
  function reviewRanges(segments, selection, durations, offset, explicit) {
    const pair = selectionRanges(segments, selection, durations, offset, explicit);
    if (pair.kind === "mapped" || !segments.length) return pair;
    const edge = t => reviewPoint(segments, 1, t, offset);
    const a = edge(selection.start.ms), b = edge(selection.end.ms);
    pair.trimmed[0] = a < 0 || b > durations[0];
    const left = clamp(a, durations[0]), right = clamp(b, durations[0]);
    pair.ranges[0] = left < right ? [left,right] : null;
    return pair;
  }
  function gain(mode, data, manual) {
    if (mode === "raw") return [0, 0];
    if (!data || !data.readings.every((r) => Number.isFinite(r.peak))) return null;
    const limits = data.readings.map((r) => -1 - r.peak);
    if (mode === "manual") return manual.map((g, i) => Math.min(g, Math.max(0, limits[i])));
    const levels = mode === "active" ? data.active : data.readings.map((r) => r.lufs);
    if (!levels?.every(Number.isFinite)) return null;
    const delta = levels.map((x) => Math.min(...levels) - x);
    const protect = Math.max(0, ...delta.map((g, i) => g - limits[i]));
    return delta.map((g) => g - protect);
  }
  function time(ms) {
    if (!Number.isFinite(ms)) return "—";
    const n = Math.round(ms);
    return (
      Math.floor(n / 60000) +
      ":" +
      String(Math.floor(n / 1000) % 60).padStart(2, "0") +
      "." +
      String(n % 1000).padStart(3, "0")
    );
  }
  // A shared native-time viewport. Projections highlight positions without warping either track.
  class View {
    constructor(canvas, colors, onSelect) {
      this.canvas = canvas;
      this.colors = colors;
      this.span = this.total = 1;
      this.left = 0;
      this.tracks = [];
      this.durations = [];
      this.onSelect = onSelect;
      const point = (e) =>
        this.left +
        clamp((e.clientX - canvas.getBoundingClientRect().left) / canvas.clientWidth, 1) * this.span;
      canvas.onpointerdown = (e) => {
        if (e.button !== 0 || !this.durations.length || this.drag) return;
        canvas.focus({ preventScroll: true });
        const track = Number(e.clientY - canvas.getBoundingClientRect().top > canvas.clientHeight / 2);
        if (point(e) > this.durations[track]) return;
        canvas.setPointerCapture(e.pointerId);
        this.drag = { track, start: point(e), end: point(e), x: e.clientX, id: e.pointerId };
      };
      canvas.onpointermove = (e) => {
        if (this.drag?.id === e.pointerId) this.drag.end = clamp(point(e), this.durations[this.drag.track]);
      };
      canvas.onpointercancel = () => (this.drag = null);
      canvas.onpointerup = (e) => {
        const d = this.drag;
        if (!d || d.id !== e.pointerId) return;
        this.drag = null;
        const pair = [d.start, clamp(point(e), this.durations[d.track])]
          .sort((a, b) => a - b)
          .map(Math.round);
        this.onSelect(d.track, pair[0], Math.abs(d.x - e.clientX) > 3 ? pair[1] : null);
      };
    }
    reset(durations) {
      this.durations = durations;
      this.left = 0;
      this.tracks = [];
      this.drag = null;
      this.total = this.span = Math.max(1, ...durations);
    }
    zoom(factor, t) {
      this.span = Math.min(this.total, Math.max(500, this.span * factor));
      this.left = clamp(t - this.span / 2, this.total - this.span);
    }
    draw(track, ms, segments, linked, otherMs, events = [], annotations = []) {
      const c = this.canvas,
        w = c.clientWidth,
        h = c.clientHeight;
      if (!w || !h) return;
      const ratio = window.devicePixelRatio || 1;
      if (c.width !== Math.round(w * ratio) || c.height !== Math.round(h * ratio)) {
        c.width = Math.round(w * ratio);
        c.height = Math.round(h * ratio);
      }
      const g = c.getContext("2d");
      g.setTransform(ratio, 0, 0, ratio, 0, 0);
      g.clearRect(0, 0, w, h);
      if (!this.drag && (ms < this.left || ms >= this.left + this.span))
        this.left = clamp(ms - this.span * 0.15, this.total - this.span);
      const toX = (t) => ((t - this.left) * w) / this.span;
      const ticks = Math.max(2, Math.floor(w / 100));
      for (let j = 0; j < ticks; j++) {
        const x = (j * w) / ticks;
        g.fillStyle = "#e1e5ef";
        g.fillRect(x, 20, 1, h - 20);
        g.fillStyle = "#657089";
        g.font = "11px Consolas,monospace";
        g.fillText(time(this.left + (j * this.span) / ticks), x + 4, 14);
      }
      for (const i of [0, 1]) {
        const top = (i * h) / 2 + 22,
          height = h / 2 - 26,
          y = top + height / 2,
          col = this.colors[i];
        g.fillStyle = col + (i === track ? "12" : "06");
        g.fillRect(0, top, w, height);
        g.fillStyle = col + "60";
        g.fillRect(0, y, Math.min(w, toX(this.durations[i])), 1);
        const range = linked.ranges[i];
        const levels = this.tracks[i]?.levels;
        if (levels) {
          const px = this.span / w,
            { step, values } = levels.filter((l) => l.step <= px).at(-1) || levels[0];
          g.fillStyle = col;
          const scale = (height * 0.45) / Math.max(1, ...levels.at(-1).values.map(Math.abs));
          for (
            let j = Math.floor(this.left / step);
            j < values.length / 2 && j * step <= this.left + this.span;
            j++
          ) {
            g.fillRect(
              toX(j * step),
              y - values[j * 2 + 1] * scale,
              Math.max(1, step / px),
              Math.max(1, (values[j * 2 + 1] - values[j * 2]) * scale)
            );
          }
        }
        if (range) {
          const x = toX(range[0]),
            width = toX(range[1]) - x;
          const dashed = linked.dashed[i];
          g.save();
          // Keep the outline readable even over dense, full-height waveforms.
          g.fillStyle = col + (dashed ? "20" : "40");
          g.fillRect(x, top, width, height);
          if (dashed) g.setLineDash([5, 4]);
          g.strokeStyle = "#ffffffbb";
          g.lineWidth = 3;
          g.strokeRect(x, top, width, height - 3);
          g.strokeStyle = i ? "#263cb6" : "#00534e";
          g.lineWidth = 1.5;
          g.strokeRect(x, top, width, height - 3);
          g.restore();
        }
        for (const s of segments) {
          g.fillStyle = col + "88";
          g.fillRect(toX(s[0][1 - i]), top + height - 2, toX(s.at(-1)[1 - i]) - toX(s[0][1 - i]), 2);
        }
        // Original event positions, distinct from the padded listening range.
        // Mark only the analysed track, never an estimated dry-track event.
        if (i === 1) for (const ev of events) {
          if (ev.track !== "output") continue;
          const x = toX(ev.start), width = Math.max(3, toX(ev.end ?? ev.start) - x);
          if (x + width < 0 || x > w) continue;
          g.fillStyle = ["#b32b37", "#b65b06", "#3455bc"][ev.level];
          g.fillRect(x, top, width, 5);
          g.fillRect(x, top, 1, height - 3);
        }
        // Human marks use their native track only. The bottom stripe is
        // separate from the detector at the top and the alignment baseline.
        for (const m of annotations) {
          if (m.track !== (i ? "output" : "dry")) continue;
          const x = toX(m.start), width = Math.max(4, toX(m.end ?? m.start) - x);
          if (x + width < 0 || x > w) continue;
          g.fillStyle = "#fff";
          g.fillRect(x - 1, top + height - 12, width + 2, 8);
          g.fillStyle = "#8a32b5";
          g.fillRect(x, top + height - 11, width, 6);
        }
        const t = i === track ? ms : otherMs;
        if (t !== null) {
          g.fillStyle = i === track ? "#18254a" : col;
          g.fillRect(toX(t), top - 4, i === track ? 2 : 1, height + 6);
        }
      }
    }
  }
  function groupEvents(rows, duration, pad, references, kind, level = "") {
    // Fallback when native integer-ms duration has not arrived yet.
    const lower = Math.floor(duration);
    duration = duration - lower === .5 && lower % 2 === 0 ? lower : Math.round(duration);
    const groups = [];
    const sorted = rows.filter(r => (references || r.level !== 2) && (!kind || r.kind === kind)
      && (level === "" || r.level === Number(level)))
      .sort((x,y) => x.start - y.start || x.id.localeCompare(y.id));
    for (const r of sorted) {
      const a = Math.max(0, r.start - pad), b = Math.min(duration, (r.end ?? r.start) + pad);
      if (a >= b) continue;
      const last = groups.at(-1);
      if (last && last.track === r.track && a < last.b && Math.max(last.b, b) - last.a <= 10000) {
        last.b = Math.max(last.b, b);
        last.rows.push(r);
        last.level = Math.min(r.level, last.level);
      } else groups.push({a, b, track:r.track, level:r.level, rows:[r]});
    }
    return groups;
  }
  return { groupEvents, reviewPoint, reviewRanges, fixed, adjust, destination, project, span, selectionRanges, clamp, time, gain, View };
})();
if (typeof module !== "undefined") module.exports = Timeline;
