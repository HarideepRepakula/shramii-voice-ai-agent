// Run against the local web page. Fake mic and in-memory API doubles only.
import {spawn} from "node:child_process";
import {existsSync, readFileSync, mkdtempSync, writeFileSync, rmSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {setTimeout as wait} from "node:timers/promises";
import {wav} from "../app/browser/detector.mjs";

const chrome = process.env.CHROME_BIN || "C:/Program Files/Google/Chrome/Application/chrome.exe";
if (!existsSync(chrome)) throw Error("Set CHROME_BIN to a Chromium browser executable");
const profile = mkdtempSync(join(tmpdir(),"shramii-chrome-"));
const child = spawn(chrome,["--headless=new","--no-first-run","--disable-background-networking",
  "--mute-audio","--use-fake-device-for-media-stream","--remote-debugging-port=0",
  "--user-data-dir="+profile,"--window-size=1350,990","about:blank"],{windowsHide:true,stdio:"ignore"});
let ws;
try {
  const file = join(profile,"DevToolsActivePort");
  for (let i=0;i<150 && !existsSync(file);i++) await wait(100);
  const port = Number(readFileSync(file,"utf8").split("\n")[0]);
  const pages = await fetch("http://127.0.0.1:"+port+"/json/list").then(r=>r.json());
  ws = new WebSocket(pages.find(p=>p.type==="page").webSocketDebuggerUrl);
  await new Promise(resolve=>ws.onopen=resolve);
  let id=0;
  const callbacks=new Map();
  ws.onmessage=({data})=>{
    const message=JSON.parse(data);
    if (message.id) {
      callbacks.get(message.id)?.(message.result);
      callbacks.delete(message.id);
    }
  };
  function send(method,params={}) {
    return new Promise(resolve=>{
      callbacks.set(++id,resolve);
      ws.send(JSON.stringify({method,params,id}));
    });
  }
  async function evaluate(expression) {
    const r=await send("Runtime.evaluate",{expression,awaitPromise:true,returnByValue:true,userGesture:true});
    if (r.exceptionDetails) throw Error(r.exceptionDetails.exception?.description);
    return r.result.value;
  }
  const audio=Buffer.from(wav([new Float32Array(3200).fill(.01)],16000)).toString("base64");
  function mocks(audio) {
    const $=id=>document.getElementById(id);
    const test=window.test={turns:[],tts:0,uploads:0,mode:"normal"};
    test.detail="My refrigerator is not cooling I live near Rose Park Please come between 9 and 11 in the morning.";
    const native=window.fetch;
    navigator.mediaDevices.getUserMedia=async()=>{
      if (test.mode==="deny") throw Error("denied");
      const ctx=test.context=new AudioContext();
      await ctx.resume();
      const dest=ctx.createMediaStreamDestination();
      const tone=ctx.createOscillator();
      test.gain=ctx.createGain();
      test.gain.gain.value=0;
      tone.connect(test.gain).connect(dest);
      tone.start();
      test.track=dest.stream.getAudioTracks()[0];
      return dest.stream;
    };
    window.fetch=async(url,init={})=>{
      if (url==="/visits") return Response.json([
        {id:"partial",customer_id:"C2",stage:"confirm",name:"Test",appliance:"washer"},
        {id:"mock",customer_id:"C1",stage:"calling",
        name:"Mira Rao",appliance:"fridge",slot:"09:00-11:00"}]);
      if (url.includes("/start?")) return Response.json({reply:"AI demo",stage:"calling",demo_version:"test-version"});
      if (url.startsWith("/speech/synthesize")) {
        test.voiceLanguage=JSON.parse(init.body).language;
        if (test.track.enabled) throw Error("mic during playback");
        test.tts++;
        if (test.mode==="tts") throw Error("provider down");
        return new Response(Uint8Array.from(atob(audio), c=>c.charCodeAt(0)));
      }
      if (url.startsWith("/speech/transcribe")) {
        test.inputLanguage=new URL(url,location.href).searchParams.get("language");
        test.uploads++;
        if (test.track.enabled || init.body.byteLength<1000) throw Error("capture error");
        if (test.mode==="stt") return new Response("",{status:503});
        if (test.mode==="reminder") return Response.json({text:test.detail,suggested_input:test.detail});
        return Response.json({text:"One",suggested_input:"1"});
      }
      if (url.includes("/turns?")) {
        const body=JSON.parse(init.body);
        test.turns.push(body);
        if (body.text===test.detail) return Response.json({action:"confirmed",stage:"confirmed",
          reply:"Confirmed for 09:00-11:00",reason:"Slot available"});
        if (test.mode==="network") throw Error("offline");
        if (test.mode==="slow") await new Promise(r=>setTimeout(r,600));
        const done=body.text==="2" || body.text==="";
        return Response.json({action:done?"cancelled":"confirm",stage:done?"cancelled":"confirm",
          reply:done?"Goodbye":"Share details",reason:"Test decision"});
      }
      if (url.startsWith("/voice-assets/")) return native(url,init);
      throw Error("Unexpected request");
    };
    test.click=id=>$(id).click();
    test.key=n=>$("keys").children[n-1].click();
    test.modeIs=m=>$("stage").dataset.mode===m;
    test.until=async(fn,ms=6500)=>{
      const end=Date.now()+ms;
      while(!fn()){
        if(Date.now()>end) throw Error("Timeout at "+$("status").textContent+" "+$("notice").textContent);
        await new Promise(r=>setTimeout(r,30));
      }
    };
  }
  await send("Page.enable");
  await send("Page.addScriptToEvaluateOnNewDocument",{source:"("+mocks+")("+JSON.stringify(audio)+")"});
  await send("Page.navigate",{url:"http://127.0.0.1:8000/voice"});
  await wait(800);
  await evaluate("test.until(()=>!document.getElementById('start').disabled)");
  if (process.env.VOICE_SCREENSHOT) {
    const r=await send("Page.captureScreenshot",{format:"png"});
    writeFileSync(process.env.VOICE_SCREENSHOT,Buffer.from(r.data,"base64"));
  }
  async function run() {
    const t=window.test, {click,key,modeIs,until}=t;
    const delay=ms=>new Promise(r=>setTimeout(r,ms));
    function check(value,label) {if(!value) throw Error(label);}
    async function start(mode="normal"){
      t.mode=mode;
      await until(()=>!document.getElementById("start").disabled);
      click("start");
      if(mode!=="deny") await until(()=>modeIs("listening"));
    }
    async function talk(){
      t.gain.gain.value=.18;
      await until(()=>modeIs("recording"));
      check(document.querySelector("#wave i:last-child").style.height !== "", "mic level");
      t.gain.gain.value=0;
    }
    const visit=document.getElementById("visit");
    check(visit.value==="mock","fresh appointment preferred");
    visit.value="partial";
    visit.dispatchEvent(new Event("change"));
    check(document.getElementById("start").textContent==="Resume Call","explicit resume");
    visit.value="mock";
    visit.dispatchEvent(new Event("change"));
    await start();
    check(t.track.enabled && t.tts===1 && !t.turns.length,"greeting waits for input");
    click("mute");
    check(!t.track.enabled && modeIs("muted"),"mute");
    click("mute");
    await talk();
    await until(()=>modeIs("speaking"));
    check(!t.track.enabled && t.uploads===1 && t.turns[0].text==="One","raw voice turn");
    await until(()=>modeIs("listening"));
    document.querySelector(".keypad summary").click();
    check(document.querySelector("#keys button").offsetWidth > 0,"expand keypad");
    key(2); key(2);
    await until(()=>modeIs("ended"));
    check(t.turns.length===2 && t.track.readyState==="ended" && t.tts===3,"DTMF duplicate or terminal");
    await start("deny");
    await until(()=>modeIs("ended"));
    check(document.getElementById("notice").textContent.includes("Microphone"),"permission denial");
    await start("stt");
    await talk();
    await until(()=>modeIs("listening"));
    check(t.uploads===2 && t.turns.length===2,"STT failure recovery");
    t.mode="network"; key(1);
    await until(()=>modeIs("ended"));
    check(t.track.readyState==="ended" && t.turns.length===3,"uncertain turn");
    await start("slow");
    key(1); click("end");
    await delay(900);
    check(modeIs("ended") && t.track.readyState==="ended","late response");
    Object.defineProperty(window,"speechSynthesis",{value:{
      speak(u){t.fallback=true;setTimeout(()=>u.onend(),80);},cancel(){}
    }});
    await start("tts");
    check(t.fallback && t.track.enabled,"TTS fallback");
    click("end");
    await start();
    await until(()=>modeIs("ended"),62000);
    check(t.turns.at(-1).text==="" && t.turns.length===5,"two silence windows");
    document.getElementById("lang").value="mixed";
    await start("reminder");
    key(1);
    await until(()=>modeIs("listening"));
    const began=performance.now();
    await until(()=>document.getElementById("feed").textContent.includes("क्या आप सुन रहे हैं"),33000);
    await until(()=>modeIs("listening"));
    check(performance.now()-began>=24000 && t.turns.length===6,"reminder timing and no empty event");
    check(document.getElementById("agent").textContent==="Detail Collection Agent","lost detail stage");
    await talk();
    await until(()=>modeIs("ended"));
    const last=t.turns.at(-1);
    check(t.inputLanguage==="mixed" && t.voiceLanguage==="hi","Hinglish input and Hindi playback");
    check(t.turns.length===7 && last.text===t.detail && last.expected_stage==="confirm" &&
      last.demo_version==="test-version" && document.getElementById("booking").textContent==="confirmed",
      "confirmation after silence reminder");
    return "PASS: greeting, capture, silence, playback, continuation, DTMF, mute, duplicates, end, permission, STT, network, TTS fallback";
  }
  console.log(await evaluate("("+run+")()"));
} finally {
  if (ws?.readyState===1) ws.send(JSON.stringify({id:5000,method:"Browser.close"}));
  await wait(500);
  ws?.close();
  if(child.exitCode===null) child.kill();
  if(child.exitCode!==null) rmSync(profile,{recursive:true,force:true,maxRetries:3});
}
