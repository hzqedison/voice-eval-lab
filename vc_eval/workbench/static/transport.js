"use strict";

// The two verified playback blobs are already WAV. Read only the header and
// slice interleaved frames directly, without resampling through AudioContext.
async function wavSource(blob) {
  const view = new DataView(await blob.slice(0, 65536).arrayBuffer());
  const u16 = (i) => view.getUint16(i, true);
  const u32 = (i) => view.getUint32(i, true);
  const id = (i) => view.getUint32(i);
  if (view.byteLength < 44 || id(0) !== 0x52494646 || id(8) !== 0x57415645) return null; // RIFF WAVE
  let fmt;
  for (let i = 12; i + 8 <= view.byteLength; ) {
    const size = u32(i + 4),
      start = i + 8;
    if (start + size > blob.size) return null;
    if (id(i) === 0x666d7420) {
      // fmt
      if (size < 16 || start + 16 > view.byteLength) return null;
      const type = u16(start),
        channels = u16(start + 2),
        rate = u32(start + 4);
      const stride = u16(start + 12),
        bits = u16(start + 14);
      if (
        !((type === 1 && [16, 24, 32].includes(bits)) || (type === 3 && bits === 32)) ||
        ![1, 2].includes(channels) ||
        ![44100, 48000].includes(rate) ||
        stride !== (channels * bits) / 8 ||
        u32(start + 8) !== rate * stride
      )
        return null;
      fmt = { type, rate, stride, bytes: blob.slice(start, start + 16) };
    } else if (id(i) === 0x64617461) {
      // data
      if (!fmt || !size || size % fmt.stride) return null;
      return { ...fmt, samples: blob.slice(start, start + size), frames: size / fmt.stride };
    }
    i = start + size + (size % 2);
  }
  return null;
}

function clipFrames(source, range) {
  if (!source || !range) return null;
  const [a, b] = range.map((t) => Math.min(source.frames, Math.round((t * source.rate) / 1000)));
  return a >= 0 && b > a ? [a, b] : null;
}

function wavClip(source, [a, b]) {
  const { type, stride, bytes, samples } = source;
  const data = samples.slice(a * stride, b * stride);
  const pad = new Uint8Array(data.size % 2);
  const le = (n) => {
    const v = new DataView(new ArrayBuffer(4));
    v.setUint32(0, n, true);
    return v.buffer;
  };
  // IEEE float needs a WAVEFORMATEX extension size and a fresh fact sample count.
  const fmt = type === 3 ? [le(18), bytes, new Uint8Array(2), "fact", le(4), le(b - a)] : [le(16), bytes];
  const body = new Blob(["WAVEfmt ", ...fmt, "data", le(data.size), data, pad]);
  return new Blob(["RIFF", le(body.size), body], { type: "audio/wav" });
}

if (typeof module !== "undefined") module.exports = { wavSource, clipFrames, wavClip };

class ListeningTransport {
  constructor(signal, onEvent) {
    this.signal = signal;
    this.event = onEvent;
    this.media = [new Audio(), new Audio()];
    this.urls = [];
    this.atEnd = [false, false];
    this.gains = [0, 0];
    this.rate = 1;
    this.track = 1;
    this.sequence = 0;
    this.playing = this.busy = false;
    signal.addEventListener("abort", () => this.dispose(), { once: true });
  }
  async load(blobs) {
    this.signal.throwIfAborted();
    const sources = Promise.all(blobs.map((blob) => wavSource(blob).catch(() => null)));
    await Promise.all(
      this.media.map(
        (el, i) =>
          new Promise((resolve, reject) => {
            const signal = this.signal;
            signal.addEventListener("abort", () => reject(signal.reason), { once: true });
            el.preload = "auto";
            el.preservesPitch = true;
            el.onloadedmetadata = () => {
              if (Number.isFinite(el.duration) && el.duration > 0) resolve();
              else reject(Error("无效的音频时长"));
            };
            el.onerror = () => {
              if (signal.aborted) return;
              this.stop();
              this.event("decode", "音频解码失败，请重试或返回报告");
              reject(Error("音频解码失败"));
            };
            el.onended = () => {
              if (this.track === i && this.playing && !this.busy && el.ended) this.boundary(true);
            };
            el.src = this.urls[i] = URL.createObjectURL(blobs[i]);
          })
      )
    );
    const clips = await sources;
    this.signal.throwIfAborted();
    this.clips = clips;
    this.durations = this.media.map((el) => el.duration * 1000);
  }
  position(track) {
    return this.atEnd[track] ? this.durations[track] : this.media[track].currentTime * 1000;
  }
  get ms() {
    return this.position(this.track);
  }
  setup() {
    if (!this.context) {
      this.context = new AudioContext();
      this.nodes = this.media.map((el, i) => {
        const gain = this.context.createGain();
        gain.gain.value = 0;
        this.context.createMediaElementSource(el).connect(gain).connect(this.context.destination);
        return gain;
      });
    }
    return this.context.resume();
  }
  volume(i, value) {
    if (!this.nodes) return;
    const param = this.nodes[i].gain,
      t = this.context.currentTime;
    param.cancelScheduledValues(t);
    param.setValueAtTime(param.value, t);
    param.linearRampToValueAtTime(value, t + 0.006);
  }
  setGain(values) {
    this.gains = values;
    if (this.playing && !this.media[this.track].paused)
      this.volume(this.track, 10 ** (values[this.track] / 20));
  }
  stop(keep = -1) {
    ++this.sequence;
    clearTimeout(this.handoff);
    clearTimeout(this.timer);
    this.seek?.abort();
    this.playing = this.busy = false;
    this.media.forEach((el, i) => {
      if (i !== keep) {
        this.volume(i, 0);
        el.pause();
      }
    });
  }
  async move(track, ms, play = this.playing) {
    if (this.signal.aborted) return;
    const el = this.media[track],
      previous = this.track;
    const end = ms >= el.duration * 1000 - 0.5;
    // Let the current source cover a short PCM seek. Never keep it running
    // through a stalled seek, explicit pause, track disposal or loop boundary.
    const fade =
      play &&
      this.playing &&
      !this.busy &&
      !end &&
      previous !== track &&
      !this.media[previous].paused &&
      (!this.loop || this.loop[1] - ms > 50 * this.rate);
    this.stop(fade ? previous : -1);
    const seq = this.sequence;
    if (fade)
      this.handoff = setTimeout(() => {
        if (seq !== this.sequence) return;
        this.volume(previous, 0);
        this.media[previous].pause();
      }, 35);
    this.track = track;
    // Calling play at the upper boundary would silently restart the clip.
    // Some MP3 demuxers fail seeking exactly to EOF on a freshly loaded blob.
    // EOF is an exclusive boundary, with no sample to decode.
    this.atEnd[track] = end;
    if (this.atEnd[track]) {
      this.event("paused");
      return;
    }
    this.busy = true;
    this.playing = play;
    const seek = (this.seek = new AbortController());
    let deadline;
    try {
      const ready = play ? this.setup() : Promise.resolve();
      const t = Timeline.clamp(ms, el.duration * 1000) / 1000;
      el.playbackRate = this.rate;
      if (Math.abs(el.currentTime - t) > 0.0005) el.currentTime = t;
      // A paused seek updates currentTime synchronously. At EOF Chrome can defer
      // seeked until playback resumes. Only a handoff to audible playback must wait.
      const settled =
        !play || !el.seeking
          ? Promise.resolve()
          : new Promise((resolve, reject) => {
              el.addEventListener("seeked", resolve, { once: true, signal: seek.signal });
              seek.signal.addEventListener("abort", () => reject(seek.signal.reason), { once: true });
            });
      const timeout = new Promise((_, reject) => {
        deadline = setTimeout(() => reject(Error("定位超时")), 5000);
      });
      await Promise.race([Promise.all([ready, settled]), timeout]);
      if (seq !== this.sequence) return;
      if (play) {
        await Promise.race([el.play(), timeout]);
        if (seq !== this.sequence) return;
        this.volume(track, 10 ** (this.gains[track] / 20));
        if (fade) {
          this.volume(previous, 0);
          await new Promise((resolve) => setTimeout(resolve, 9));
          if (seq !== this.sequence) return;
          clearTimeout(this.handoff);
          this.media[previous].pause();
        }
      }
      if (seq !== this.sequence) return;
      this.busy = false;
      this.event(play ? "playing" : "paused");
      this.boundary(el.ended);
    } catch (e) {
      if (seq === this.sequence) {
        this.stop();
        this.event("error", "未能播放或定位，请点击播放重试");
      }
    } finally {
      clearTimeout(deadline);
    }
  }
  boundary(ended = false) {
    clearTimeout(this.timer);
    if (this.busy || !this.playing) return;
    if (this.once && !this.loop) {
      const end = this.once[1];
      if (ended || this.ms >= end) {
        this.move(this.track, end, false);
        return;
      }
      const seq = this.sequence;
      this.timer = setTimeout(() => {
        if (seq === this.sequence) this.boundary();
      }, Math.max(4, Math.min(100, (end - this.ms) / this.rate)));
    } else if (this.loop) {
      const [a, b] = this.loop;
      if (ended || this.ms >= b || this.ms < a - 2) {
        this.move(this.track, a, true);
        return;
      }
      this.timer = setTimeout(() => this.boundary(), Math.max(4, Math.min(100, (b - this.ms) / this.rate)));
    } else if (ended) {
      this.stop();
      this.event("ended");
    }
  }
  dispose() {
    this.clips = [];
    this.stop();
    for (const el of this.media) {
      el.onended = el.onerror = el.onloadedmetadata = null;
      el.removeAttribute("src");
      el.load();
    }
    this.nodes?.forEach((n) => n.disconnect());
    this.context?.close();
    this.urls.forEach((url) => URL.revokeObjectURL(url));
  }
}
