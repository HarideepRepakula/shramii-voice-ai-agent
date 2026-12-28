const $ = id => document.getElementById(id);
const terminal = stage => ["confirmed", "cancelled", "handoff"].includes(stage);
const names = {calling: "Calling Agent", confirm: "Detail Collection Agent",
  reschedule: "Detail Collection Agent", unavailable: "Calling Agent", handoff: "Human review"};
let active = null, visits = [], loading = false, turns = 0;
const labels = {1:"Confirm", 2:"Cancel", 3:"Move"};
for (const [i,h] of [12,25,40,21,33,16,9].entries()) {
  const bar = document.createElement("i");
  bar.style.setProperty("--h", h+"px");

  $("wave").append(bar);
}
for (const digit of "123456789*0#") {
  const key = document.createElement("button");
  key.textContent = digit;
  key.disabled = true;
  if (labels[digit]) {
    const small = document.createElement("small");
    small.textContent = labels[digit];
    key.append(small);
  }
  key.onclick = () => active?.key(digit);
  $("keys").append(key);
}

function notice(text="") {
  $("notice").hidden = !text;
  $("notice").textContent = text;
}
const levels = Array(7).fill(0);
function meter(level) {
  if (level == null) levels.fill(0);
  else {
    levels.shift();
    levels.push(Math.min(1, level * 12));
  }
  [...$("wave").children].forEach((bar,i)=>{
    bar.style.height = level == null ? "" : (5 + 48 * levels[i]) + "px";
  });
}
function show(mode, title, hint) {
  $("stage").dataset.mode = mode;
  if (mode !== "ended") delete $("stage").dataset.result;
  if (!["listening","recording"].includes(mode)) meter(null);
  $("status").textContent = title;
  $("hint").textContent = hint;
  $("end").disabled = $("mute").disabled = !active;
  $("start").disabled = !!active || loading || !$("visit").value;
  $("visit").disabled = !!active || loading;
  $("lang").disabled = !!active;
  $("mute").textContent = active?.muted ? "Unmute" : "Mute";
  $("mute").setAttribute("aria-pressed", String(!!active?.muted));
  for (const key of $("keys").children) key.disabled = !["listening","muted"].includes(mode);
}
function bubble(who, text) {
  const item = document.createElement("div");
  item.className = "message" + (who === "You" ? " you" : "");
  const label = document.createElement("b");
  label.textContent = who;
  const body = document.createElement("div");
  body.textContent = text;
  item.append(label,body);
  $("feed").append(item);
  $("feed").scrollTop = $("feed").scrollHeight;
  if (who === "You") $("count").textContent = ++turns + (turns === 1 ? " turn" : " turns");
}
function appointment(v) {
  $("start").textContent = v && !terminal(v.stage) && v.stage !== "calling"
    ? "Resume Call" : "Start Call";
  $("appointment").textContent = v ? [v.name,v.appliance,v.service_date,
    v.slot ? v.slot+" IST" : "Released",v.technician_id].filter(Boolean).join("   ·   ") : "No appointment selected";
}
function summary(v) {
  $("outcome").textContent = v.action ? "Decision · "+v.action.replaceAll("_"," ") : "";
  $("fields").replaceChildren();
  for (const [key,label] of Object.entries({issue:"Issue",landmark:"Landmark",preferred_slot:"Time"})) {
    if (!v.details?.[key]) continue;
    const term=document.createElement("dt"), value=document.createElement("dd");
    term.textContent=label;
    value.textContent=v.details[key];
    $("fields").append(term,value);
  }
  $("booking").dataset.stage = v.stage || "";
  $("agent").textContent = names[v.stage] || "Decision Agent";
  $("booking").textContent = v.stage === "handoff" ? "Review" :
    terminal(v.stage) ? v.stage : "Reserved";
  $("reason").textContent = (v.reason || "Waiting for the first reply.") +
    (v.source_id ? " · Source " + v.source_id : "") + (v.pending ? " · Audit sync pending" : "");
  $("json").textContent = JSON.stringify(v.details || {}, null, 2);
}
function clear() {
  $("feed").replaceChildren();
  $("count").textContent = "0 turns";
  $("duration").textContent = "00:00";
  turns = 0;
  notice();
  const selected=visits.find(v => v.id === $("visit").value);
  appointment(selected);
  summary(selected || {});
}
async function request(path, body, signal, timeout=30000) {
  const controller = new AbortController();
  const abort = () => controller.abort();
  signal?.addEventListener("abort",abort,{once:true});
  const timer = setTimeout(abort,timeout);
  try {
    const audio = body instanceof ArrayBuffer;
    const response = await fetch(path, {
      signal:controller.signal, cache:"no-store",
      ...(body === undefined ? {} : {method:"POST",
        headers:{"Content-Type":audio ? "application/octet-stream" : "application/json"},
        body:audio ? body : JSON.stringify(body)})
    });
    if (!response.ok) throw new Error("HTTP " + response.status);
    return await (path === "/speech/synthesize" ? response.arrayBuffer() : response.json());
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort",abort);
  }
}

async function load(keep=false) {
  loading = true;
  const prev = $("visit").value;
  $("visit").disabled = $("start").disabled = true;
  try {
    visits = await request("/visits",undefined,null,8000);
    $("visit").replaceChildren();
    for (const v of visits) {
      const option = new Option(v.customer_id+" · "+v.name+" · "+v.appliance+" · "+(v.slot||"Released")+
        (terminal(v.stage) ? " · "+v.stage : v.stage === "calling" ? "" : " · In progress"),v.id);
      option.disabled = v.do_not_call || terminal(v.stage);
      $("visit").add(option);
    }
    const available = [...$("visit").options].filter(o => !o.disabled);
    // Keep the transcript attached to its original customer after a terminal turn.
    const fresh = visits.find(v => v.stage === "calling" && !v.do_not_call);
    $("visit").value = keep && visits.some(v=>v.id===prev) ? prev : fresh?.id || available[0]?.value || "";
    if (!keep) clear();
    else appointment(visits.find(v=>v.id===prev));
    if (!available.length) notice("No open visits. Create a fresh demo in the dashboard and reload.");
  } catch {
    $("visit").replaceChildren();
    appointment(null);
    show("ended","Unable to load","Check the backend and refresh.");
    $("stage").dataset.result="error";
    notice("Visits unavailable. Check the backend and reload this page.");
  } finally {
    loading = false;
    $("visit").disabled = false;
    $("start").disabled = !$("visit").value || $("visit").selectedOptions[0].disabled;
  }
}

class Call {
  constructor() {
    this.id = $("visit").value;
    this.inputLanguage = $("lang").value;
    this.lang = this.inputLanguage === "mixed" ? "hi" : this.inputLanguage;
    this.abort = new AbortController();
    this.silences = this.failures = 0;
    this.muted = false;
    this.started = Date.now();
    this.clock = setInterval(() => {
      const t = Math.floor((Date.now()-this.started)/1000);
      $("duration").textContent = [Math.floor(t/60), t%60].map(n => String(n).padStart(2,"0")).join(":");
    }, 500);
  }
  get live() { return active === this; }
  get ready() { return ["listening","recording","muted"].includes(this.mode); }
  state(mode,title,hint) {
    this.mode = mode;
    show(mode,title,hint);
  }
  async begin() {
    this.state("starting","Connecting…","Allow microphone access to continue.");
    let message = "Use a current browser on localhost with microphone access.";
    try {
      if (!navigator.mediaDevices?.getUserMedia || !window.AudioWorkletNode) throw Error();
      this.ctx = new AudioContext();
      await Promise.race([this.ctx.resume(), new Promise((_,reject)=>setTimeout(reject,5000))]);
      if (!this.live) return;
      message = "Microphone unavailable. Allow access in site settings or use the manual simulator.";
      const stream = await navigator.mediaDevices.getUserMedia({audio:{
        echoCancellation:true, noiseSuppression:true, autoGainControl:true, channelCount:1
      }});
      if (!this.live) { stream.getTracks().forEach(t=>t.stop()); return; }
      this.track = stream.getAudioTracks()[0];
      this.track.enabled = false;
      this.track.onended = () => this.end("Microphone disconnected. Reconnect and start again.");
      this.source = this.ctx.createMediaStreamSource(stream);
      message = "Could not initialize audio. Reload or use the manual simulator.";
      await this.ctx.audioWorklet.addModule("/voice-assets/mic.js");
      if (!this.live) return;
      message = "Could not start this visit. Check the dashboard and choose an open appointment.";
      const first = await this.api("start",{});
      if (first.stage !== visits.find(v => v.id === this.id)?.stage) {
        this.end("Visit changed. Check the updated appointment before continuing.");
        return;
      }
      if (!this.live) return;
      this.version = first.demo_version;
      this.stage = first.stage;
      $("agent").textContent = names[first.stage] || "Decision Agent";
      await this.speak(first.reply,terminal(first.stage));
    } catch { this.end(message); }
  }
  api(route,body) {
    return request("/calls/"+encodeURIComponent(this.id)+"/"+route+"?voice_language="+this.lang,
      body,this.abort.signal,35000);
  }
  disconnect() {
    clearTimeout(this.watchdog);
    if (this.track) this.track.enabled = false;
    if (this.mic) {
      this.mic.port.onmessage = null;
      this.mic.port.postMessage("stop");
      this.source.disconnect();
      this.mic.disconnect();
      this.mic = null;
    }
  }
  end(error="") {
    if (!this.live) return;
    const uncertain = this.mode === "thinking";
    active = null;
    clearInterval(this.clock);
    this.abort.abort();
    this.disconnect();
    this.track?.stop();
    if (this.browserVoice) window.speechSynthesis.cancel();
    this.ctx?.close().catch(()=>{});
    if (error || uncertain) notice(error || "A turn was submitted. Check Agent Logs before restarting.");
    const outcome = error ? "error" : this.stage;
    $("stage").dataset.result = outcome || "ended";
    const title = {confirmed:"Appointment confirmed",cancelled:"Appointment cancelled",
      handoff:"Human handoff",error:"Call stopped"}[outcome];
    show("ended",title || "Call ended","Microphone released · Transcript retained");
    load(true);
  }
  toggle() {
    this.muted = !this.muted;
    if (this.ready) {
      this.disconnect();
      this.listen();
    } else {
      $("mute").textContent = this.muted ? "Unmute" : "Mute";
      $("mute").setAttribute("aria-pressed", String(this.muted));
    }
  }
  listen() {
    if (!this.live) return;
    if (this.muted) {
      this.state("muted","Microphone muted","Unmute to speak or use the keypad.");
      return;
    }
    if (this.ctx.state !== "running" || this.track.readyState !== "live") {
      this.end("Audio paused. Return to this tab and start again."); return;
    }
    const mic = this.mic = new AudioWorkletNode(this.ctx,"shramii-microphone");
    this.state("listening","Listening","Speak now. Pause briefly when you’re finished.");
    mic.onprocessorerror = () => { if (this.mic===mic) this.end("Microphone processing stopped."); };
    mic.port.onmessage = ({data}) => {
      if (!this.live || mic !== this.mic) return;
      if (data.event === "level") { meter(data.level); return; }
      if (data.event === "speech") {
        this.state("recording","Hearing you","Pause for a moment to send your reply.");
        return;
      }
      this.disconnect();
      if (data.event === "silence") {
        if (++this.silences >= 2) this.submit("", "No answer");
        else this.speak(this.lang==="hi" ? "क्या आप सुन रहे हैं? कृपया बोलें या अंक दबाएँ।" :
          "Are you there? Please speak or press a key.");
      } else if (data.event === "limit") {
        // Never submit a truncated instruction as a booking decision.
        this.retry("Please use a shorter reply.");
      } else this.transcribe(data.bytes);
    };
    // Speech can start at the end of 25 s of waiting and continue for 25 s.
    this.watchdog = setTimeout(()=>this.end("No audio frames. Check the microphone."),55000);
    this.track.enabled = true;
    this.source.connect(mic);
    mic.connect(this.ctx.destination);
  }
  key(digit) {
    if (!["listening","muted"].includes(this.mode)) return;
    this.disconnect();
    this.submit(digit,digit);
  }
  retry(message) {
    if (++this.failures >= 3) { this.end(message+" Try the manual simulator."); return; }
    notice(message);
    this.speak(this.lang==="hi" ? "कृपया छोटा जवाब फिर से बोलें।" : "Please repeat your reply briefly.");
  }
  async transcribe(bytes) {
    this.state("transcribing","Transcribing…","Microphone paused");
    try {
      const t = await request("/speech/transcribe?language="+this.inputLanguage,bytes,this.abort.signal);
      if (!this.live) return;
      if (!t.suggested_input?.trim()) throw Error();
      this.submit(t.text,t.text);
    } catch { if (this.live) this.retry("Could not transcribe this clip. No turn was sent."); }
  }
  async submit(text,display) {
    this.silences = this.failures = 0;
    notice();
    this.state("thinking","Thinking…","Checking your appointment");
    bubble("You",display);
    const body = {text,mode:"live",event_id:crypto.randomUUID(),
      expected_stage:this.stage, demo_version:this.version};
    try {
      const result = await this.api("turns",body);
      if (!this.live) return;
      this.stage = result.stage;
      summary(result);
      await this.speak(result.reply,terminal(result.stage));
    } catch (error) {
      // A timed-out request may already have committed. Never resubmit blindly.
      this.end(error.message==="HTTP 409" ? "Appointment changed or closed. Refresh before restarting." :
        "Turn interrupted. Check Agent Logs for the result before restarting.");
    }
  }
  async speak(text,last=false) {
    this.disconnect();
    this.state("speaking","Speaking","Microphone paused during the assistant’s reply");
    bubble("Shramii",text);
    try {
      const bytes = await request("/speech/synthesize",{text,language:this.lang},this.abort.signal,20000);
      if (!this.live) return;
      const buffer = await this.ctx.decodeAudioData(bytes);
      if (!this.live) return;
      await this.play(buffer);
    } catch {
      if (!this.live) return;
      notice("Azure audio unavailable. Using the browser voice.");
      try { await this.play(null,text); }
      catch { this.end("Playback failed. Read the transcript or use the manual simulator."); return; }
    }
    if (!this.live) return;
    if (last) { this.end(); return; }
    await new Promise(resolve=>setTimeout(resolve,350)); // allow speaker echo to decay
    if (this.live) this.listen();
  }
  play(buffer,text) {
    return new Promise((resolve,reject) => {
      const signal = this.abort.signal;
      let source, finished=false;
      const done = (error=false) => {
        if (finished) return;
        finished=true;
        clearTimeout(timer);
        signal.removeEventListener("abort",abort);
        if (error && source) {
          source.disconnect();
          try { source.stop(); } catch { /* source never started */ }
        }
        if (error && this.browserVoice) window.speechSynthesis.cancel();
        this.browserVoice = false;
        if (error) reject(Error("Playback stopped")); else resolve();
      };
      const abort = () => done(true);
      const timer = setTimeout(abort,buffer ? (buffer.duration+4)*1000 : 45000);
      signal.addEventListener("abort",abort,{once:true});
      try {
        if (buffer) {
          source = this.ctx.createBufferSource();
          source.buffer = buffer;
          source.connect(this.ctx.destination);
          source.onended = () => done();
          source.start();
        } else {
          const utterance = new SpeechSynthesisUtterance(text);
          utterance.lang = this.lang+"-IN";
          utterance.onend = () => done();
          utterance.onerror = abort;
          this.browserVoice = true;
          window.speechSynthesis.speak(utterance);
        }
      } catch { abort(); }
    });
  }
}

$("start").onclick = () => {
  if (active || loading || !$("visit").value) return;
  clear();
  active = new Call();
  active.begin();
};
$("end").onclick = () => active?.end();
$("mute").onclick = () => active?.toggle();
$("visit").onchange = () => {
  clear();
  show("idle","Ready to start","Allow microphone access when prompted.");
};
window.addEventListener("pagehide",()=>active?.end());
load();
