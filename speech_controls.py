"""Audio widgets for the existing simulator. No provider credentials reach the browser."""
import json
import re
from uuid import uuid4

import httpx
import streamlit as st
import streamlit.components.v1 as components

from app.replies import hindi_reply


def browser_player(text, language):
    # Never interpolate unescaped transcript text as executable HTML.
    payload = json.dumps(text).replace("<", "\\u003c")
    locale = "hi-IN" if language == "hi" else "en-IN"
    components.html("""
    <button id="play">▶ Play agent reply</button> <button id="stop">Stop</button>
    <span id="status" role="status"></span>
    <style>button{background:#304875;color:white;border:0;border-radius:8px;padding:10px;
    cursor:pointer}span{font:14px sans-serif;color:#304875}</style>
    <script>
    const engine=window.speechSynthesis, play=document.querySelector('#play'),
          info=document.querySelector('#status');
    if (!engine) {play.disabled=true;info.textContent='Browser speech unavailable.'}
    else {
      document.querySelector('#stop').onclick=()=>engine.cancel();
      play.onclick=()=>{
        engine.cancel();
        const msg=new SpeechSynthesisUtterance(""" + payload + """);
        msg.lang='""" + locale + """';
        const voices=engine.getVoices();
        const matches=voices.filter(x=>x.lang.startsWith(msg.lang.slice(0,2)));
        const v=matches.find(x=>x.localService && x.lang===msg.lang) ||
                matches.find(x=>x.localService) || matches.find(x=>x.lang===msg.lang) || matches[0];
        if (voices.length && !v) {info.textContent='Install a matching system voice or use Azure.';return}
        if(v) msg.voice=v;
        msg.onerror=e=>info.textContent='Playback unavailable ('+e.error+').';
        msg.onstart=()=>info.textContent='Playing';
        msg.onend=()=>info.textContent='';
        window.currentReply=msg;
        engine.speak(msg);
      };
      window.onpagehide=()=>engine.cancel();
    }
    </script>""", height=65)


def playback(client, config, reply):
    if not reply:
        return
    hi = hindi_reply(reply)
    language = "hi" if hi and st.checkbox("Hindi playback", value=bool(re.search("[ऀ-ॿ]", reply))) else "en"
    spoken = hi if language == "hi" else reply
    if language == "hi":
        st.text(spoken)
    options = ["Browser", "Azure"] if config["azure"] else ["Browser"]
    provider = st.radio("Voice provider", options, horizontal=True,
                        index=int(config["azure"] and not config["prefer_browser"]))
    if provider == "Azure":
        if st.button("Generate Azure audio"):
            try:
                r = client.post("/speech/synthesize", json={"text":spoken, "language":language})
                r.raise_for_status()
                st.session_state.player = (spoken, language, r.content)
            except httpx.HTTPError:
                st.warning("Azure unavailable. Try browser playback below.")
        audio = st.session_state.get("player")
        if audio and audio[:2] == (spoken, language):
            st.audio(audio[2], format="audio/mpeg")
            return
    st.caption("Browser playback depends on installed voices. Some voices use cloud services.")
    browser_player(spoken, language)


def recording(client, vid, event):
    st.caption("Fictional speech only. Transcribe sends this clip to Groq even in offline extraction mode. "
               "Review the text before sending it to the AI agent.")
    language = st.selectbox("Spoken language", ["mixed","auto","hi","en"],
                            format_func={"mixed":"Hindi + English", "auto":"Auto detect",
                                         "hi":"Hindi", "en":"English"}.get)
    source = st.radio("Audio source", ["Microphone","Upload"], horizontal=True)
    key = f"{vid}-{event}-{source}"
    if source == "Microphone":
        clip = st.audio_input("Record a customer reply", sample_rate=16000, key=key)
    else:
        clip = st.file_uploader("Audio file · 10 MiB maximum",
                                type=["wav","mp3","m4a","flac","ogg","webm"], max_upload_size=10, key=key)
    if not clip:
        return
    if clip.size > 10 * 1024 * 1024:
        st.warning("Choose a smaller file (10 MiB maximum).")
        return
    context = (key, clip.file_id, language)
    if st.button("Transcribe with Groq"):
        st.session_state.pop("transcript", None)
        try:
            with st.spinner("Transcribing…"):
                r = client.post("/speech/transcribe", params={"language":language},
                                content=clip.getvalue(), headers={"Content-Type":"application/octet-stream"})
                r.raise_for_status()
            st.session_state.transcript = (context, r.json(), str(uuid4()))
        except httpx.HTTPError:
            st.warning("Transcription failed. Try recording again or use text input.")
    saved = st.session_state.get("transcript")
    if saved and saved[0] == context:
        st.text("Whisper heard: " + saved[1]["text"])
        edited = st.text_area("Review before sending", saved[1]["suggested_input"],
                              key=saved[2], max_chars=1000)
        if st.button("Send reviewed reply", disabled=not edited.strip(), type="primary"):
            return edited.strip()
