import {Detector, wav} from "./detector.mjs";

class Microphone extends AudioWorkletProcessor {
  constructor() {
    super();
    this.detector = new Detector(sampleRate);
    this.frame = new Float32Array(Math.round(sampleRate / 50));
    this.framesSeen = 0;
    this.index = 0;
    this.port.onmessage = () => { this.stopped = true; };
  }
  process(inputs) {
    if (this.stopped) return false;
    const data = inputs[0][0];
    if (!data) return true;
    for (const sample of data) {
      this.frame[this.index++] = sample;
      if (this.index < this.frame.length) continue;
      const event = this.detector.push(this.frame);
      this.frame = new Float32Array(this.frame.length);
      this.index = 0;
      if (!event) {
        if (++this.framesSeen % 4 === 0)
          this.port.postMessage({event:"level", level:this.detector.level});
        continue;
      }
      if (event === "complete") {
        const bytes = wav(this.detector.frames, sampleRate);
        this.port.postMessage({event, bytes}, [bytes]);
      } else this.port.postMessage({event});
      if (event !== "speech") return false;
    }
    return true; // The output remains silent. Never route mic audio to speakers.
  }
}
registerProcessor("shramii-microphone", Microphone);
