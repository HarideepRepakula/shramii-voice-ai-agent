"""Streamlit client for the local Shramii mock service."""
from zoneinfo import ZoneInfo
from datetime import date, datetime
from uuid import uuid4

import altair as alt
import httpx
import pandas as pd
import streamlit as st
from speech_controls import playback, recording

API = "http://127.0.0.1:8000"
TITLE = "Shramii Voice AI"
TRACE = "https://aws.smith.langchain.com/o/f22cfef1-21b8-4a0a-835d-6a99c71b3f02/projects/p/cccc9adf-d582-4d13-b3ef-154de296bed6/r/"
PAGES = ["Overview", "Call Simulator", "Voice Studio", "Technician Schedule", "Waiting List",
         "Human Handoffs", "Agent Logs", "Live Calls"]
COLORS = {"reserved": "#5264DA", "confirmed": "#058571", "cancelled": "#CD5360", "available": "#CCD6E6"}
CASES = [
    ("Invalid key", "C1", ["7"]),
    ("No answer", "C2", [""]),
    ("Availability changed", "C3", ["1", "Actually, I will not be home"]),
    ("Vague time", "C5", ["1", "Come sometime after lunch, maybe"]),
    ("Full slot", "C4", ["3", "washer leaks | Park | 09:00-11:00"]),
    ("Urgent hazard", "C6", ["1", "There is a burning smell"]),
    ("Unknown repair price", "C7", ["How much will the repair cost?"]),
    ("Do not call", "C8", ["Do not call me again"]),
]
st.set_page_config(page_title=TITLE, page_icon="🎙️", layout="wide")
st.html("""
<style>
[data-testid=stAppViewContainer], .stApp {background:#f5f6fb;color:#172947}
[data-testid=stHeader]{background:transparent}
.block-container{padding-top:3.6rem;max-width:1450px;padding-bottom:4rem}
[data-testid=stSidebar]{background:#111b39}
[data-testid=stSidebar] [data-testid=stMarkdownContainer] p,
[data-testid=stSidebar] h2,[data-testid=stSidebar] h3,
[data-testid=stSidebar] [data-testid=stCaptionContainer]{color:#e0e9ff}
[data-testid=stSidebar] [role=radiogroup] {gap:5px}
[data-testid=stSidebar] [role=radiogroup] label{padding:9px 13px;border-radius:9px;width:100%}
[data-testid=stSidebar] [role=radiogroup] label:has(input:checked){background:#4841c5}
[data-testid=stSidebar] [role=radiogroup] label:hover{background:#223961}
[data-testid=stVerticalBlockBorderWrapper], [data-testid=stMetric]{
 background:white;border-radius:14px;border:1px solid #e1e7f1;box-shadow:0 2px 5px #17294704}
[data-testid=stMetric]{padding:14px 18px;min-height:106px}
[data-testid=stMetricValue]{font-weight:650;letter-spacing:-1px}
[data-testid=stMetricLabel] p{font-size:14px;color:#475a75}
h1,h2,h3{letter-spacing:-.03em}h1{font-size:2rem}
[data-testid=stBaseButton-primary]{background:#4841c5;border-color:#4157ce}
[data-testid=stSidebar] button [data-testid=stMarkdownContainer] p{color:#132747}
.eyebrow{font:700 11px sans-serif;letter-spacing:1.7px;color:#4e60ce;margin:4px 0}
.brand{display:flex;align-items:center;gap:12px;color:white;font-size:20px;font-weight:700}
.mark{background:#5448dd;padding:6px 11px;border-radius:12px;font-weight:800;color:white}
[data-testid=stSidebarUserContent]{padding-top:1.2rem}
[data-testid=stSidebar] [role=radiogroup] label>div:first-child{position:absolute;opacity:0}
[data-testid=stSidebar] [role=radiogroup] label:focus-within,:focus-visible{outline:3px solid #877bff;outline-offset:2px}
[data-testid=stSidebar] [role=radiogroup] label{padding:8px 10px;transition:background .15s}
[data-testid=stSidebar] [role=radiogroup] label p{font-size:15px;font-weight:500}
[data-testid=stSidebar] hr{margin:0;border-color:#34405a}
[data-testid=stSidebar] [data-testid=stVerticalBlock]{gap:.65rem}
[data-testid=stMetricLabel] p{white-space:normal;line-height:1.25}
[data-testid=stMetricValue]{font-size:30px}
[data-testid=stMetric]{padding:16px}
[data-testid=stMain] h3{font-size:19px;color:#182545}
[data-testid=stMain] h1{padding:0 0 3px}
[data-testid=stMain] [role=progressbar] >div>div{background:#e6e9f7}
[data-testid=stMain] [role=progressbar] >div>div>div{background:#554bd8}
[data-testid=stMain] [data-testid=stLayoutWrapper]>[data-testid=stVerticalBlock]:has(>[data-testid=stElementContainer] [data-testid=stHeading] h3){background:white;border-radius:16px;border-color:#dfe4ef}
[data-testid=stSidebarUserContent]{padding-top:0}
[data-testid=stSidebar] [data-testid=stRadio] [role=radiogroup]{width:100%}
[data-testid=stSidebar] [role=radiogroup] label:has(input:checked):hover{background:#4841c5}
[data-testid=stAppDeployButton]{display:none}
.legend{display:flex;flex-wrap:wrap;gap:6px 12px;justify-content:center;font-size:13px;color:#394966}
.legend i{display:inline-block;width:9px;height:9px;margin-right:5px;border-radius:50%}
[data-testid=stMetricLabel] p{word-break:normal;overflow-wrap:normal;font-size:14px}
[data-testid=stMainBlockContainer]{padding-inline:clamp(18px,3vw,50px)}
[data-testid=stMainBlockContainer]>[data-testid=stVerticalBlock]{gap:.88rem}
[data-testid=stMain] [data-testid=stCaptionContainer] p{color:#52607a}
[data-testid=stMetric]{border-left:3px solid #827ae6}
[data-testid=stColumn]:nth-child(2) [data-testid=stMetric]{border-left-color:#149083}
[data-testid=stColumn]:nth-child(4) [data-testid=stMetric]{border-left-color:#ce5460}
@media(max-width:1240px){[data-testid=stMetric]{padding:10px 8px}[data-testid=stMetricLabel] p{font-size:13px}}
@media(max-width:1040px){
[data-testid=stHorizontalBlock]:has([data-testid=stMetric]){display:grid;grid-template-columns:repeat(auto-fit,minmax(115px,1fr));gap:10px}
[data-testid=stHorizontalBlock]:has([data-testid=stMetric]) [data-testid=stColumn]{width:100%;min-width:0}
}
@media(max-width:640px){
[data-testid=stHorizontalBlock]:has([data-testid=stMetric]){grid-template-columns:repeat(2,minmax(0,1fr))}
[data-testid=stHorizontalBlock]:has([data-testid=stMetric]) [data-testid=stColumn]:nth-child(5){grid-column:span 2}
}
.demo{font:700 11px/1.5 sans-serif;letter-spacing:1.3px;color:#a7e8d3;margin:6px 0}
.service{display:flex;justify-content:space-between;align-items:center;color:#e2e6ff;font-size:14px}
.service b{font-size:12px;font-weight:500}.up{color:#87ead1}.down{color:#ffca97}
[data-testid=stToolbar]{background:transparent}
@media(max-width:1100px){[data-testid=stMetric]{padding:10px 7px}.block-container{padding-inline:1.4rem}}
@media(max-width:640px){[data-testid=stMetric]{min-height:80px;display:block}
[data-testid=stMetricValue]{font-size:23px}.block-container{padding-inline:1rem}}
@media(prefers-reduced-motion:reduce){*{transition:none!important}}
[data-testid=stMain] .stCaptionContainer p,[data-testid=stMain] .stCaptionContainer{color:#53617b}
[data-testid=stMain] [data-testid=stExpander] details{background:white}
[data-testid=stMain] [data-testid=stExpander] summary:focus-visible{outline-offset:-3px}
[data-testid=stSidebar] [data-testid=stRadio] label{min-width:100%}
[data-testid=stSidebar] [data-testid=stRadio] div:has(>[role=radiogroup]){width:100%}
[data-testid=stSidebar] [data-testid=stSidebarHeader]{padding-bottom:0}
[data-testid=stSidebarHeader] button,[data-testid=stSidebarHeader] button span{color:white!important}
[data-testid=stSidebarHeader] button:hover{background:#304875}
[data-testid=stCaptionContainer]{opacity:1!important}
[data-testid=stSidebar] [data-testid=stCaptionContainer] p{color:#cad5ef}
</style>""")


@st.cache_resource
def client():
    return httpx.Client(base_url=API, timeout=35, trust_env=False)


def request(path, body=None):
    try:
        r = client().request("GET" if body is None else "POST", path, json=body)
        if r.is_success:
            return r.json()
        st.error(r.json()["detail"] if r.status_code in (404, 409, 422, 503) else "Service error.")
    except (httpx.HTTPError, ValueError):
        st.error("Cannot reach the API on port 8000. Check the backend and refresh.")
    st.stop()


def chat(logs):
    for e in logs:
        with st.chat_message("user"):
            st.text(e["text"] or "No answer")
        if e["reply"]:
            with st.chat_message("assistant"):
                st.text(e["reply"])


def evidence(e):
    with st.expander("Decision  ·  " + e["action"].replace("_", " ").title(), expanded=True):
        st.text(e["reason"])
        if e["promotion"]:
            st.text(e["promotion"]["reason"])
        if e["pending"]:
            st.warning("MongoDB delivery pending")
    with st.expander("Extracted JSON"):
        st.json(e["details"] or {})
    if e["source_id"]:
        with st.expander("Retrieved source  ·  " + e["source_id"], expanded=True):
            st.text(e["reply"].split("[" + e["source_id"] + "]")[0])


def architecture():
    with st.expander("System architecture · Conditional routing"):
        st.graphviz_chart("""
        digraph workflow {
          graph [bgcolor="transparent",ranksep=.35,nodesep=.26]
          node [shape=box style="rounded,filled" fillcolor="#eef0ff" color="#b6bce7" fontname="Arial" fontsize=12]
          edge [color="#66728b" fontname="Arial" fontsize=10]
          Voice -> "Groq Whisper" -> LangGraph
          "Text / keypad" -> LangGraph
          LangGraph -> "Calling Agent"
          LangGraph -> LangSmith [style=dashed label="tracing when enabled"]
          "Calling Agent" -> Details [label="repair details"]
          Details [label="Detail Collection Agent" ]
          Details -> "LangChain + Groq" [dir=both label="live extraction"]
          "Calling Agent" -> RAG [label="question"]
          Details -> RAG [label="question"]
          RAG [label="RAG · FAQs and prices"]
          "Calling Agent" -> Decision [label="menu / safety"]
          Details -> Decision
          RAG -> Decision
          Decision [label="Decision Agent" fillcolor="#d5f4eb"]
          Decision -> Handoff [label="review"]
          Handoff -> PostgreSQL
          Decision -> PostgreSQL [label="save turn"]
          PostgreSQL -> MongoDB [label="replayable events"]
          PostgreSQL -> Reply
          Reply -> "Azure Speech" [label="voice"]
        }""", width="stretch")
        st.caption("Each new reply starts another graph turn. PostgreSQL handles scheduling inside the transaction. Offline simulation uses deterministic extraction.")


def timestamp(value):
    return datetime.fromisoformat(value).astimezone(ZoneInfo("Asia/Kolkata")).strftime("%d %b · %H:%M IST")


def overview(stats, health):
    slots = request("/schedule")
    free = {s["technician_id"] for s in slots if s["status"] == "available"}
    visits = request("/visits")
    names = {v["id"]:v["name"] for v in visits}
    stats = dict(stats, free=len(free))
    for group in [
        [("Appointments","total"),("Confirmed","confirmed"),("Reserved","reserved"),
         ("Cancelled","cancelled"),("Rescheduled","rescheduled")],
        [("Available technicians","free"),("Available slots","available"),
         ("Waiting customers","waiting"),("Pending handoffs","handoffs")],
    ]:
        for col, (label, key) in zip(st.columns(len(group)), group):
            col.metric(label, stats[key])
    left, right = st.columns(2)
    with left.container(border=True):
        st.subheader("Appointment status")
        if stats["total"]:
            statuses = ["reserved","confirmed","cancelled"]
            df = pd.DataFrame({"Status":[s.title() for s in statuses], "Visits":[stats[s] for s in statuses]})
            chart = alt.Chart(df).mark_arc(innerRadius=49, outerRadius=69, padAngle=.025).encode(
                theta="Visits:Q", color=alt.Color("Status:N", scale=alt.Scale(
                    domain=list(df.Status), range=[COLORS[s] for s in statuses]),
                    legend=None),
                tooltip=["Status", "Visits"])
            label = alt.Chart(pd.DataFrame({"n":[stats["total"]]})).mark_text(
                fontSize=28, fontWeight=700, color="#162343").encode(text="n:Q")
            st.altair_chart((chart + label).properties(height=162), width="stretch")
            st.html('<div class="legend">' + "".join(
                f'<span><i style="background:{COLORS[key]}"></i>{key.title()} {stats[key]}</span>'
                for key in statuses) + "</div>")
            progress = stats["confirmed"] / stats["total"]
            st.progress(progress, text=f"{progress:.0%} confirmed · {stats['confirmed']} of {stats['total']} visits")
        else:
            st.info("No appointments scheduled.")
    with right.container(border=True):
        st.subheader("Technician workload")
        st.caption(f"{len(free)} of {stats['technicians']} technicians have an open slot.")
        for tech in dict.fromkeys(s["technician"] for s in slots):
            shifts = [s for s in slots if s["technician"] == tech]
            used = sum(s["status"] != "available" for s in shifts)
            st.progress(used / len(shifts), text=f"{tech}   ·   {used} of {len(shifts)} assigned")
        if not slots:
            st.info("No technician shifts available.")
    a, b = st.columns(2)
    with a.container(border=True):
        st.subheader("Recent agent activity")
        logs = request("/logs")
        if not logs:
            st.caption("No conversations yet. Start a simulation to see decisions.")
        for event in reversed(logs[-4:]):
            st.text(f"{names.get(event['visit_id'], 'Visit')}  ·  {event['action'].replace('_',' ').title()}")
            st.caption(timestamp(event["received_at"]) + "   ·   " + event["reason"])
    with b.container(border=True):
        st.subheader("Waiting list promotions")
        promotions(request("/waiting-list"), slots)
    st.subheader("Tomorrow’s visits")
    if visits:
        visits_table(visits)
    else:
        st.info("No visits for this date.")
    architecture()


def promotions(queue, slots):
    promoted = [w for w in queue if w["promoted_visit_id"]]
    if not promoted:
        st.info("No waiting customer has been promoted yet.")
    for w in promoted:
        shift = next((s for s in slots if s["visit_id"] == w["promoted_visit_id"]), None)
        st.badge("Promoted", color="green")
        st.text(w["name"] + " · " + w["appliance"])
        st.caption(f"{shift['technician']} · {shift['slot']}" if shift else "No current assignment")
        if w["reason"]:
            st.text(w["reason"])


def visits_table(visits):
    st.dataframe([{"Customer":v["name"],"Appliance":v["appliance"],"Slot":v["slot"] or "—",
                   "Technician":v["technician_id"] or "—","Status":v["status"].title(),
                   "Workflow":v["stage"].replace("_"," ").title()} for v in visits],
                 hide_index=True, width="stretch")


def schedule():
    slots = request("/schedule")
    if not slots:
        st.info("No shifts scheduled.")
    for tech in dict.fromkeys(s["technician"] for s in slots):
        group = [s for s in slots if s["technician"] == tech]
        with st.container(border=True):
            st.subheader(tech)
            st.caption(group[0]["technician_id"] + "   •   " + "  /  ".join(group[0]["skills"]))
            used = sum(s["status"] != "available" for s in group)
            st.progress(used / len(group), text=f"{used} assigned · {len(group)-used} available")
            for col, s in zip(st.columns(len(group)), group):
                col.write("**" + s["slot"] + "**")
                col.badge(s["status"].title(), color={"available":"gray","confirmed":"green","reserved":"blue"}[s["status"]])
                if s["customer"]:
                    col.text(s["customer"] + " · " + s["appliance"])
                    if s.get("issue"):
                        col.text(s["issue"])


def waiting():
    queue = request("/waiting-list")
    if not queue:
        st.info("No customers on the waiting list.")
        return
    st.caption("Eligible customers can take a matching released slot, in priority order.")
    st.dataframe([{"Priority":w["priority"],"Customer":w["name"],"Appliance":w["appliance"],
                   "Preferred time":w["preferred_slot"], "Eligible":w["eligible"],
                   "Status":w["status"].title()} for w in queue], width="stretch", hide_index=True)
    with st.container(border=True):
        st.subheader("Promotion history")
        promotions(queue, request("/schedule"))


def handoff_status(logs, urgent):
    if urgent:
        st.error("Safety escalation · Urgent review required")
    if logs:
        raised = next((e for e in reversed(logs) if e["handoff"]), logs[-1])
        st.caption("Pending review · Raised " + timestamp(raised["received_at"]))


def handoffs():
    queue = request("/handoffs")
    if not queue:
        st.success("No pending human reviews.")
        return
    history = request("/logs")
    for v in queue:
        logs = [e for e in history if e["visit_id"] == v["id"]]
        urgent = any(e["action"] == "urgent" for e in logs)
        with st.container(border=True):
            st.badge("Urgent · Safety" if urgent else "Pending review", color="red" if urgent else "orange")
            st.subheader(v["name"] + "  ·  " + v["appliance"])
            handoff_status(logs, urgent)
            st.text(v["reason"])
            if v["do_not_call"]:
                st.warning("Do not call — contact suppressed")
            with st.expander("Conversation context"):
                chat(logs)


def agent_logs():
    st.caption("Verified assignment traces · LangSmith workspace access required")
    a, b = st.columns(2)
    a.link_button("Successful confirmation ↗", TRACE + "ee1f9ca5-0ad2-4314-a673-ec62cb6eba60")
    b.link_button("Failed booking lookup ↗", TRACE + "56f32854-4b14-4ec0-b7e6-ed6c05b85bf6")
    logs = request("/logs")
    if not logs:
        st.info("Start a simulation to see MongoDB transcripts and decisions.")
        return
    names = {v["id"]:v["name"] for v in request("/visits")}
    nodes = {"calling":"Calling Agent", "details_agent":"Detail Collection Agent",
             "decision":"Decision Agent", "knowledge":"RAG", "handoff":"Human handoff"}
    def language(event):
        return (event.get("details") or {}).get("language") or "Unrecorded"

    a,b,c,d = st.columns(4)
    chosen = a.selectbox("Customer", ["All visits"] + list(names), format_func=lambda x:names.get(x,x))
    agent = b.selectbox("Agent", ["All"] + list(nodes), format_func=lambda x:nodes.get(x,x))
    action = c.selectbox("Decision", ["All"] + sorted({e["action"] for e in logs}))
    lang = d.selectbox("Extracted language", ["All"] + sorted({language(e) for e in logs}))
    matches = [e for e in reversed(logs) if chosen in ("All visits", e["visit_id"])
               and (agent == "All" or agent in e.get("route", []))
               and action in ("All",e["action"]) and lang in ("All",language(e))]
    if not matches:
        st.info("No matching turns. Try clearing a filter.")
    for e in matches:
        with st.expander(f"{names[e['visit_id']]}   ·   {e['action'].replace('_',' ').title()}   ·   {timestamp(e['received_at'])}"):
            st.caption("Event " + e["event_id"])
            st.badge("Stage · " + e["stage"].title())
            st.text(" → ".join(nodes.get(n,n) for n in e.get("route", [])) or "Route not recorded for this turn")
            if e.get("trace_id"):
                st.link_button("Open LangSmith run ↗", TRACE + e["trace_id"])
            st.caption("Original conversation")
            chat([e])
            st.caption("Normalized input")
            st.text(e.get("normalized_text") or e["text"] or "No answer")
            evidence(e)


def simulator():
    visits = {v["id"]:v for v in request("/visits")}
    if not visits:
        st.info("No appointments available for simulation.")
        return
    with st.expander("Guided demo  ·  8 assignment scenarios"):
        case = st.selectbox("Select a scenario", range(8), format_func=lambda i:f"{i+1}. {CASES[i][0]}")
        _, cid, steps = CASES[case]
        target = next(v for v in visits.values() if v["customer_id"] == cid)
        st.caption("Offline mock  •  " + target["name"] + "  •  " + (" → ".join(steps) or "No answer"))
        if st.button("Run scenario", type="primary"):
            if request("/logs?visit_id=" + target["id"]):
                st.warning("This customer already has a conversation. Reset the demo to replay.")
            else:
                st.session_state.visit = target["id"]
                st.session_state.mode = "Offline mock"
                request("/calls/" + target["id"] + "/start", {})
                for step in steps:
                    submit(target["id"], step, "offline")
                st.rerun()
    left, right = st.columns([1.35, 1])
    with left:
        vid = st.selectbox("Appointment", list(visits), key="visit",
                           format_func=lambda k:visits[k]["name"] + "  ·  " + visits[k]["appliance"])
    with right:
        mode = st.radio("Extraction mode", ["Offline mock","Live Groq"], key="mode", horizontal=True)
    v = visits[vid]
    local = mode == "Offline mock"
    logs = request("/logs?visit_id=" + vid)
    blocked = v["do_not_call"] or v["stage"] in ("handoff","cancelled")
    start = None if blocked else request("/calls/" + vid + "/start", {})
    speech = request("/speech/config")
    left, right = st.columns([1.6, 1])
    with right:
        with st.container(border=True):
            st.subheader("Visit details")
            st.write(f"**{v['name']}** · {v['appliance']}")
            st.caption(f"{v['slot'] or 'Released'}   •   {v['technician_id'] or 'Unassigned'}")
            agent = {"calling":"Calling Agent", "confirm":"Detail Collection Agent",
                     "reschedule":"Detail Collection Agent", "handoff":"Human review",
                     "unavailable":"Calling Agent"}.get(v["stage"],"Decision Agent")
            st.write(agent)
            st.badge(v["stage"].title(), color="orange" if blocked else "blue")
        if logs:
            evidence(logs[-1])
            if logs[-1]["action"] == "model_error":
                st.warning("Extraction failed. Switch to Offline mock and retry with the template.")
            if not logs[-1]["source_id"]:
                for e in reversed(logs):
                    if e["source_id"]:
                        st.caption("Earlier source · " + e["source_id"])
                        break
        with st.expander("Listen to AI agent", expanded=True):
            reply = logs[-1]["reply"] if logs else (start or {}).get("reply")
            if reply:
                playback(client(), speech, reply)
            else:
                st.caption("No spoken reply for this turn.")
    with left:
        if blocked:
            st.warning("Do not call · future contact suppressed" if v["do_not_call"] else "Automated conversation closed")
        with st.container(height=260, border=True):
            if not logs and start:
                with st.chat_message("assistant"):
                    st.write(start["reply"])
            chat(logs)
        if blocked:
            return
        msg = None
        for col, label, key in zip(st.columns(4), ["1 · Confirm","2 · Cancel","3 · Reschedule","No answer"], ["1","2","3",""]):
            if col.button(label, width="stretch"):
                msg = key
        typed = st.chat_input("Type in Hindi or English", max_chars=1000)
        with st.expander("Microphone or audio upload"):
            if speech["groq"]:
                reviewed = recording(client(), vid, logs[-1]["event_id"] if logs else "start")
                if reviewed:
                    msg = reviewed
            else:
                st.caption("Groq speech is unavailable. Use text input.")
        if local:
            st.caption("Offline details use problem | landmark | HH:MM-HH:MM. Menu, safety and FAQ text also work.")
        else:
            st.caption("Live Groq uses fictional Hindi or English replies. Do not enter personal information.")
        examples = ["What is the inspection fee?", "There is a burning smell", "Do not call me again"]
        if local:
            examples += ["No cooling | Rose Park | 09:00-11:00", "फ्रिज बंद है | मंदिर | 16:00-18:00"]
        else:
            examples += ["Fridge is warm near Rose Park, 9 to 11", "फ्रिज ठंडा नहीं करता, मंदिर के पास, सुबह 9 से 11"]
        picker, send = st.columns([2.5, 1], vertical_alignment="bottom")
        sample = picker.selectbox("Example replies", examples)
        if send.button("Send example", width="stretch"):
            msg = sample
        if typed:
            msg = typed
        if msg is not None:
            submit(vid, msg, "offline" if local else "live")
            st.rerun()


def voice_simulator():
    st.link_button("Launch Voice Studio ↗", API + "/voice", type="primary")
    st.info("Browser conversation with an AI assistant · Fictional visits only · No phone call")
    st.subheader("Manual voice simulator")
    visits = {v["id"]:v for v in request("/visits")}
    if not visits:
        st.info("No visits available.")
        return
    vid = st.selectbox("Voice appointment", list(visits),
                       format_func=lambda k: visits[k]["name"] + " · " + visits[k]["appliance"])
    v = visits[vid]
    logs = request("/logs?visit_id=" + vid)
    closed = v["stage"] in ("cancelled","handoff") or v["do_not_call"]
    config = request("/speech/config")
    left, right = st.columns([1.2,1])
    with left.container(border=True):
        st.subheader("Your microphone")
        if closed:
            st.warning("Contact stopped for this appointment")
        elif config["groq"]:
            reviewed = recording(client(),vid,logs[-1]["event_id"] if logs else "start")
            if reviewed:
                submit(vid,reviewed,"live")
                st.rerun()
        else:
            st.warning("Groq is unavailable. Use the offline Call Simulator.")
    with right.container(border=True):
        st.subheader("AI assistant")
        st.badge(v["status"].title())
        agent = {"calling":"Calling Agent","unavailable":"Calling Agent","handoff":"Human review",
                 "confirm":"Detail Collection Agent","reschedule":"Detail Collection Agent"}
        st.write(agent.get(v["stage"],"Decision Agent") + " · " + (v["slot"] or "Released"))
        reply = logs[-1]["reply"] if logs else "" if closed else request("/calls/"+vid+"/start",{})["reply"]
        st.text(reply)
        playback(client(),config,reply)
    if logs:
        evidence(logs[-1])
        st.subheader("Conversation history")
        chat(logs)


def live_calls():
    state = request("/phone/calls")
    if state["provider"] == "twilio":
        st.info("Twilio · Speech and keypad turns via Gather. Exotel is inactive.")
        if state["twilio_ready"]:
            st.success("Signed Gather callbacks enabled · Twilio Console originates the call")
        else:
            st.warning("Interactive callbacks locked. Check consent and test settings before a mobile test.")
    else:
        st.warning("Exotel · Test recipients only · Carrier charges may apply")
    if state["blockers"]:
        st.error("Dialing locked")
        for reason in state["blockers"]:
            st.caption("• " + reason)
    else:
        visits = {v["id"]:v for v in request("/visits") if v["stage"]=="calling" and not v["do_not_call"]}
        if visits:
            vid = st.selectbox("Fictional booking",list(visits),format_func=lambda k:visits[k]["name"])
            lang = st.radio("Opening language",["en","hi"],horizontal=True)
            confirm = st.checkbox("I have approval and verified consent for this specific mobile call")
            key = st.session_state.setdefault("dial_request", str(uuid4()))
            if st.button("Call verified test number", disabled=not confirm, type="primary"):
                request("/phone/calls",{"request_id":key,"visit_id":vid,"language":lang,
                                       "confirmation":"CALL VERIFIED TEST NUMBER"})
                del st.session_state.dial_request
                st.rerun()
    st.subheader("Provider activity")
    if not state["calls"]:
        st.info("No linked calls yet. Twilio history starts at the first authenticated Gather reply.")
        return
    history = request("/logs")
    for call in state["calls"]:
        with st.container(border=True):
            st.write(call["visit_id"] + " · " + datetime.fromtimestamp(call["created"]).isoformat(timespec="seconds"))
            st.badge(call["provider"].title()+" · "+call["status"])
            if call["provider"] == "twilio":
                st.caption(("Hindi" if call["language"]=="hi" else "English") +
                           (" · Dialogue ended" if call["dialog_closed"] else " · Waiting for input"))
            if call["error"]:
                st.error(call["error"])
            if call["technical_handoff"]:
                st.warning("Human review · Voice service interrupted")
            if state["provider"] == call["provider"] and st.button("Check provider status",key=call["id"]):
                request("/phone/calls/"+call["id"]+"/refresh",{})
                st.rerun()
            for event in history:
                if event["event_id"] in call["events"]:
                    if event["handoff"]:
                        st.warning("Human review · " + event["reason"])
                    spoken = next((t for t in call["turns"] if t["event"]==event["event_id"]),None)
                    if spoken:
                        st.caption(spoken["kind"].upper())
                    chat([dict(event,reply=spoken["reply"]) if spoken else event])
                    evidence(event)


def submit(visit, text, mode):
    # Keep the same event ID when retrying an interrupted HTTP request.
    key = (visit, text, mode)
    pending = st.session_state.setdefault("pending", {})
    body = {"event_id":pending.setdefault(key, str(uuid4())), "text":text, "mode":mode}
    request("/calls/" + visit + "/turns", body)
    del pending[key]


with st.sidebar:
    st.html('<div class="brand"><span class="mark">≋</span> Shramii Voice AI</div>')
    st.html('<div class="demo">● &nbsp; DEMO WORKSPACE</div>')
    st.divider()
    page = st.radio("Workspace", PAGES, label_visibility="collapsed")
    st.divider()
    health = request("/health")
    st.caption("SYSTEM HEALTH")
    for name,key,ok in [("PostgreSQL","postgres","Connected"),("MongoDB","mongodb","Connected"),
                        ("Groq","groq_configured","Configured"),("LangSmith","tracing_enabled","Enabled")]:
        status = ok if health[key] else "Unavailable"
        st.html(f'<div class="service"><span>{name}</span><b class="{"up" if health[key] else "down"}">{status}</b></div>')
    st.button("Refresh data", width="stretch")
    with st.popover("Reset demo", width="stretch"):
        st.write("Start fresh for all dashboard users. Previous mock records remain isolated.")
        agree = st.checkbox("I confirm a new mock dataset")
        if st.button("Create fresh demo", disabled=not agree):
            request("/demo/reset", {"confirmation":"RESET DEMO"})
            st.session_state.clear()
            st.rerun()

st.html('<div class="eyebrow">SERVICE OPERATIONS</div>')
st.title(page)
if not health["postgres"] or not health["mongodb"]:
    st.error("Database connection unavailable. Check PostgreSQL and MongoDB, then refresh.")
    st.stop()
stats = request("/stats")
st.caption("Tomorrow   •   " + date.fromisoformat(stats["service_date"]).strftime("%A, %d %B %Y") +
           "   •   India time   /   " + ("Mobile telephony" if page=="Live Calls" else
           "Browser voice" if page=="Voice Studio" else "Mock appointments"))
if page == PAGES[0]:
    overview(stats, health)
else:
    dict(zip(PAGES[1:], [simulator, voice_simulator, schedule, waiting, handoffs, agent_logs, live_calls]))[page]()
