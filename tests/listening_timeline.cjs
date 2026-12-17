const assert = require("node:assert/strict");
const {
  destination,
  project,
  selectionRanges,
  fixed,
  gain,
  adjust,
} = require("../vc_eval/workbench/static/timeline.js");
const a = fixed(-180, [71000, 71000]);
assert.equal(project(a, 1, 12400), 12220);
assert.equal(project(a, 0, 12220), 12400);
assert.equal(project(a, 1, 150), null);
assert.equal(project(fixed(180, [71000, 71000]), 1, 71000), null);
const b = [
  [
    [100, 50],
    [200, 100],
    [300, 200],
  ],
  [
    [500, 500],
    [900, 850],
  ],
];
assert.equal(project(b, 0, 75), 150);
assert.equal(project(b, 1, 400), null);
const transfer = (i, t, offset) => destination(b, i, t, [950, 1000], offset);
assert.deepEqual(transfer(1, 150, -40), { ms: 75, kind: "mapped" });
assert.deepEqual(transfer(0, 400, -40), { ms: 440, kind: "estimate" });
assert.deepEqual(transfer(1, 440, -40), { ms: 400, kind: "estimate" });
assert.deepEqual(transfer(1, 400), { ms: 400, kind: "raw" });
assert.deepEqual(transfer(1, 10, -40), { ms: 10, kind: "before" });
assert.deepEqual(transfer(1, 990, -40), { ms: 950, kind: "end" });
assert.deepEqual(transfer(0, 940, -100), { ms: 1000, kind: "end" });
const mark = (track, ms) => ({ track, ms });
const pick = (track, start, end) => ({ start: mark(track, start), end: mark(track, end) });
const spans = (s, seg = b, offset = -40) => selectionRanges(seg, s, [950, 1000], offset);
const selection = Object.freeze(pick(1, 200, 600));
for (let i = 0; i < 100; i++) {
  assert.deepEqual(spans(selection).ranges, [
    [160, 560],
    [200, 600],
  ]);
  assert.deepEqual(spans(selection, a, -180).ranges, [
    [20, 420],
    [200, 600],
  ]);
}
assert.equal(spans(selection).kind, "estimate");
assert.equal(spans(pick(1, 200, 200)).ranges[0], null);
assert.equal(spans(pick(1, 250, 200)).ranges[1], null);
assert.deepEqual(spans(pick(1, 150, 300)).ranges, [
  [75, 200],
  [150, 300],
]);
const mixed = { start: mark(0, 75), end: mark(1, 300) };
assert.deepEqual(spans(mixed).ranges, [
  [75, 200],
  [150, 300],
]);
assert.equal(spans(mixed).kind, "mapped");
assert.deepEqual(spans({ start: mark(0, 75), end: mark(1, 520) }).ranges, [
  [75, 480],
  [115, 520],
]);
assert.deepEqual(spans(pick(0, 75, 950)).ranges, [
  [75, 950],
  [115, 990],
]);
assert.deepEqual(spans(pick(0, 75, 950), [], 120).ranges, [
  [75, 950],
  [0, 830],
]);
assert.deepEqual(spans(pick(1, 0, 20)).ranges, [null, [0, 20]]);
assert.deepEqual(spans(pick(1, 0, 1000)).ranges, [
  [0, 950],
  [0, 1000],
]);
assert.deepEqual(spans(pick(1, 0, 1000)).trimmed, [true, false]);
assert.equal(selectionRanges([], selection, [950, 1000]).kind, "raw");
assert.deepEqual(selectionRanges([], selection, [950, 1000]).ranges, [
  [200, 600],
  [200, 600],
]);
assert.deepEqual(spans(pick(0, 100, 200), fixed(0, [950, 1000]), 0).ranges, [
  [100, 200],
  [100, 200],
]);

for (const delta of [10, -10, 50, -50, 100, -100]) assert.equal(adjust(-180, delta), -180 + delta);
assert.equal(adjust(50, 0), 0);
const levels = {
  readings: [
    { lufs: -19, peak: -3 },
    { lufs: -25, peak: -0.2 },
  ],
  active: [-15, -10],
};
assert.deepEqual(gain("raw"), [0, 0]);
assert.deepEqual(gain("global", levels), [-6.8, -0.8]);
assert.deepEqual(gain("active", levels), [0, -5]);
assert.deepEqual(gain("manual", levels, [6, 6]), [2, 0]);
assert.equal(gain("active", { ...levels, active: null }), null);
assert.equal(gain("global", { ...levels, readings: [{ lufs: null, peak: -9 }, levels.readings[1]] }), null);
console.log("Native projections, selections and monitoring gain OK");

const { wavSource, clipFrames, wavClip } = require("../vc_eval/workbench/static/transport.js");
async function checkClips() {
  const fmt = Buffer.alloc(16);
  [3, 2, 44100, 44100 * 8, 8, 32].forEach((n, i) => {
    const off = [0, 2, 4, 8, 12, 14][i];
    fmt.writeUIntLE(n, off, i === 2 || i === 3 ? 4 : 2);
  });
  const samples = Buffer.alloc(44100 * 8);
  for (let i = 0; i < 44100; i++) {
    samples.writeFloatLE(i / 44100, 8 * i);
    samples.writeFloatLE(-i / 44100, 8 * i + 4);
  }
  const le = (n) => {
    const b = Buffer.alloc(4);
    b.writeUInt32LE(n);
    return b;
  };
  const body = Buffer.concat([
    Buffer.from("WAVEfmt "),
    le(16),
    fmt,
    Buffer.from("JUNK"),
    le(3),
    Buffer.from("abc0data"),
    le(samples.length),
    samples,
  ]);
  const blob = new Blob(["RIFF", le(body.length), body]);
  const source = await wavSource(blob);
  assert.equal(source.frames, 44100);
  assert.equal(clipFrames(source, null), null);
  assert.equal(clipFrames(source, [7, 7]), null);
  assert.equal(clipFrames(source, [7, 5]), null);
  assert.deepEqual(clipFrames(source, [23, 1000.2]), [1014, 44100]);
  const frames = clipFrames(source, [23, 428]);
  assert.deepEqual(frames, [1014, 18875]);
  const out = wavClip(source, frames);
  const parsed = await wavSource(out);
  assert.equal(parsed.frames, 18875 - 1014);
  assert.equal(parsed.rate, 44100);
  assert.equal(parsed.stride, 8);
  assert.deepEqual(Buffer.from(await parsed.samples.arrayBuffer()), samples.subarray(1014 * 8, 18875 * 8));
  assert.equal(await wavSource(blob.slice(0, blob.size - 1)), null);
  assert.equal(await wavSource(new Blob(["invalid"])), null);
  console.log("Stereo 44.1 kHz WAV clipping and boundary checks OK");
}
checkClips().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
