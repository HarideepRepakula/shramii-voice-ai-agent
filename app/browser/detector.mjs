// Energy detector. Time comes from captured samples, independent of UI frame rate.
export class Detector {
  constructor(rate) {
    this.rate = rate;
    this.frames = [];
    this.talking = false;
    this.noise = .003;
    this.loud = this.quiet = this.seconds = 0;
  }
  push(frame) {
    let sum = 0;
    for (const sample of frame) sum += sample * sample;
    const level = this.level = Math.sqrt(sum / frame.length);
    const dt = frame.length / this.rate;
    this.seconds += dt;
    this.frames.push(frame);
    if (!this.talking) {
      if (this.frames.length > 18) this.frames.shift(); // 360 ms including onset
      if (level > Math.max(.012, this.noise * 3)) this.loud += dt;
      else {
        this.loud = Math.max(0, this.loud - 2 * dt);
        this.noise = .95 * this.noise + .05 * level;
      }
      if (this.loud >= .09) {
        this.talking = true;
        this.seconds = 0;
        return "speech";
      }
      if (this.seconds >= 25) return "silence";
    } else {
      this.quiet = level < Math.max(.008, this.noise * 2) ? this.quiet + dt : 0;
      if (this.quiet >= 1.15) return "complete";
      if (this.seconds >= 25) return "limit";
    }
  }
}

export function wav(frames, rate) {
  const samples = frames.reduce((n, frame) => n + frame.length, 0);
  const bytes = new ArrayBuffer(44 + samples * 2);
  const view = new DataView(bytes);
  const chars = (i, s) => [...s].forEach((c, j) => view.setUint8(i+j, c.charCodeAt(0)));
  const u32 = (i, n) => view.setUint32(i, n, true);
  const u16 = (i, n) => view.setUint16(i, n, true);
  chars(0, "RIFF"); u32(4, bytes.byteLength - 8); chars(8, "WAVEfmt ");
  u32(16, 16); u16(20, 1); u16(22, 1); u32(24, rate); u32(28, rate*2);
  u16(32, 2); u16(34, 16); chars(36, "data"); u32(40, samples*2);
  let i = 44;
  for (const frame of frames) for (const sample of frame) {
    view.setInt16(i, Math.max(-1, Math.min(1, sample)) * 32767, true);
    i += 2;
  }
  return bytes;
}
