import {test} from "node:test";
import assert from "node:assert/strict";
import {Detector, wav} from "../app/browser/detector.mjs";

function feed(d, frames, level) {
  for (let i=0; i<frames; i++) {
    const event = d.push(new Float32Array(d.rate/50).fill(level));
    if (event) return event;
  }
}
test("ambient noise and a click time out without a speech event",()=>{
  const d = new Detector(48000);
  assert.equal(feed(d,10,.003),undefined);
  assert.equal(feed(d,1,.12),undefined);
  assert.equal(feed(d,1200,.002),undefined);
  assert.equal(feed(d,41,.002),"silence");
  assert.ok(d.frames.length <= 18);
});
test("onset, short pause, speech continuation and automatic WAV",()=>{
  const d = new Detector(16000);
  feed(d,50,0);
  assert.equal(feed(d,6,.07),"speech");
  assert.equal(feed(d,35,0),undefined);
  feed(d,12,.04);
  assert.equal(feed(d,55,.001),undefined);
  assert.equal(feed(d,4,.001),"complete");
  const data = Buffer.from(wav(d.frames,d.rate));
  assert.equal(data.toString("ascii",0,4),"RIFF");
  assert.equal(data.readUInt32LE(24),d.rate);
  assert.equal(data.readUInt32LE(40),data.length-44);
});
test("continuous noise cannot create an unlimited upload",()=>{
  const d = new Detector(48000);
  assert.equal(feed(d,10,.2),"speech");
  assert.equal(feed(d,1260,.2),"limit");
});
