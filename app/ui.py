"""
ui.py — RosterIQ Streamlit Frontend
Run via:  python main.py --ui
      or: streamlit run app/ui.py
"""

import sys
import os
import logging
import queue
import time
import re
from datetime import datetime

# ── Path fix so imports work when launched from any cwd ──────────────────────
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import streamlit as st

# ── Page config (must be first Streamlit call) ────────────────────────────────
st.set_page_config(
    page_title="RosterIQ",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@300;400;500;600&family=DM+Mono:wght@400;500&family=Syne:wght@700;800&display=swap');

:root {
    --navy:       #0D1B2A;
    --navy-mid:   #1A2E42;
    --navy-light: #243B55;
    --teal:       #00C9A7;
    --teal-dim:   #00A88A;
    --amber:      #FFB347;
    --red:        #FF6B6B;
    --green:      #6BCB77;
    --surface:    #131F2E;
    --surface2:   #1C2D3F;
    --border:     rgba(0,201,167,0.15);
    --text:       #E8EDF2;
    --muted:      #7A9BB5;
    --font:       'DM Sans', sans-serif;
    --mono:       'DM Mono', monospace;
    --head:       'Syne', sans-serif;
}

html, body, [class*="css"] { font-family: var(--font) !important; color: var(--text) !important; }
.stApp { background: var(--navy) !important; }
#MainMenu, footer, header { display: none !important; }
.block-container { padding: 1.5rem 2rem 4rem !important; max-width: 100% !important; }

/* Sidebar */
[data-testid="stSidebar"] {
    background: var(--surface) !important;
    border-right: 1px solid var(--border) !important;
}
[data-testid="stSidebar"] .block-container { padding: 1.5rem 1rem !important; }

/* Header */
.riq-header {
    display: flex; align-items: center; gap: 14px;
    padding: 18px 24px;
    background: linear-gradient(135deg, var(--navy-mid) 0%, var(--surface) 100%);
    border: 1px solid var(--border); border-radius: 14px;
    margin-bottom: 24px; position: relative; overflow: hidden;
}
.riq-header::before {
    content: ''; position: absolute; top: -40px; right: -40px;
    width: 180px; height: 180px;
    background: radial-gradient(circle, rgba(0,201,167,0.07) 0%, transparent 70%);
    pointer-events: none;
}
.riq-logo { font-family: var(--head); font-size: 26px; font-weight: 800; color: var(--teal) !important; letter-spacing: -0.5px; }
.riq-logo span { color: var(--text) !important; }
.riq-sub { font-size: 11px; color: var(--muted) !important; letter-spacing: 0.5px; margin-top: 2px; }
.pulse { width: 8px; height: 8px; background: var(--teal); border-radius: 50%;
         box-shadow: 0 0 8px var(--teal); animation: pulse 2s infinite; margin-left: auto; }
@keyframes pulse {
    0%,100% { opacity:1; box-shadow: 0 0 8px var(--teal); }
    50%      { opacity:.5; box-shadow: 0 0 18px var(--teal); }
}

/* Messages */
.msg-wrap { margin-bottom: 20px; animation: fadeUp .3s ease; }
@keyframes fadeUp { from { opacity:0; transform:translateY(6px);} to { opacity:1; transform:none; } }
.msg-meta { display:flex; align-items:center; gap:8px; margin-bottom:6px; }
.avatar { width:30px; height:30px; border-radius:50%; display:flex; align-items:center; justify-content:center; font-size:13px; flex-shrink:0; }
.av-user  { background: var(--navy-light); }
.av-agent { background: linear-gradient(135deg, var(--teal-dim), var(--teal)); }
.msg-name { font-size:12px; font-weight:600; color: var(--muted) !important; }
.msg-time { font-size:10px; color: var(--muted) !important; font-family: var(--mono); margin-left:auto; }
.bubble {
    padding: 12px 16px; border-radius: 12px;
    line-height: 1.7; font-size: 14px; word-break: break-word;
}
.b-user  { background: var(--surface2); border: 1px solid rgba(255,255,255,0.06); border-top-left-radius:4px; }
.b-agent { background: linear-gradient(135deg, rgba(0,201,167,0.05), rgba(13,27,42,0.9));
           border: 1px solid var(--border); border-top-left-radius:4px; }

/* Thinking */
.thinking { display:flex; align-items:center; gap:10px; margin-bottom:20px; }
.dots { display:flex; gap:4px; padding:12px 16px; background:var(--surface2);
        border:1px solid var(--border); border-radius:10px; }
.dots span { width:7px; height:7px; border-radius:50%; background:var(--teal); animation: db 1.2s infinite; }
.dots span:nth-child(2) { animation-delay:.2s; }
.dots span:nth-child(3) { animation-delay:.4s; }
@keyframes db { 0%,80%,100%{transform:scale(.6);opacity:.4;} 40%{transform:scale(1);opacity:1;} }

/* Input */
.stTextInput input {
    background: var(--surface2) !important; border: 1px solid var(--border) !important;
    border-radius: 10px !important; color: var(--text) !important;
    font-family: var(--font) !important; font-size: 14px !important;
    padding: 10px 14px !important; transition: border-color .2s;
}
.stTextInput input:focus { border-color: var(--teal) !important; box-shadow: 0 0 0 2px rgba(0,201,167,.15) !important; outline:none !important; }

/* Buttons */
.stButton > button {
    background: linear-gradient(135deg, var(--teal-dim), var(--teal)) !important;
    color: var(--navy) !important; border: none !important; border-radius: 10px !important;
    font-weight: 600 !important; font-family: var(--font) !important;
    font-size: 13px !important; transition: all .2s !important;
}
.stButton > button:hover { transform: translateY(-1px) !important; box-shadow: 0 4px 16px rgba(0,201,167,.35) !important; }

/* Sidebar labels */
.s-label {
    font-family: var(--head); font-size: 10px; font-weight: 700;
    letter-spacing: 1.5px; text-transform: uppercase; color: var(--teal) !important;
    margin: 18px 0 8px; padding-bottom: 5px; border-bottom: 1px solid var(--border);
}

/* Stat card */
.scard { background:var(--surface2); border:1px solid var(--border); border-radius:10px; padding:12px 14px; margin-bottom:6px; }
.slabel { font-size:10px; color:var(--muted) !important; text-transform:uppercase; letter-spacing:.8px; margin-bottom:3px; }
.svalue { font-family:var(--head); font-size:20px; font-weight:700; color:var(--teal) !important; line-height:1; }
.ssub   { font-size:10px; color:var(--muted) !important; margin-top:2px; }

/* Log viewer */
.logbox {
    background: #07111A; border:1px solid rgba(0,201,167,.1); border-radius:10px;
    padding:12px; font-family:var(--mono); font-size:11px; line-height:1.75;
    height:340px; overflow-y:auto; white-space:pre-wrap; word-break:break-all;
}
.li  { color:#7A9BB5; }
.ld  { color:#4A6A85; }
.lw  { color:var(--amber); }
.le  { color:var(--red); }

/* Misc */
.badge { display:inline-block; padding:2px 9px; border-radius:10px; font-size:10px; font-weight:600; letter-spacing:.4px; text-transform:uppercase; }
.bt { background:rgba(0,201,167,.12); color:var(--teal) !important; }
.ba { background:rgba(255,179,71,.12); color:var(--amber) !important; }
.br { background:rgba(255,107,107,.12); color:var(--red) !important; }

[data-testid="stExpander"] { background:var(--surface2) !important; border:1px solid var(--border) !important; border-radius:10px !important; }
[data-testid="stExpander"] summary { font-size:13px !important; color:var(--muted) !important; }
hr { border-color:var(--border) !important; }
::-webkit-scrollbar { width:5px; height:5px; }
::-webkit-scrollbar-track { background:transparent; }
::-webkit-scrollbar-thumb { background:var(--navy-light); border-radius:4px; }
::-webkit-scrollbar-thumb:hover { background:var(--teal-dim); }

.pdf-bar { background:rgba(0,201,167,.06); border:1px solid rgba(0,201,167,.2); border-radius:10px; padding:10px 14px; display:flex; align-items:center; gap:10px; margin-top:8px; font-size:13px; }
</style>
""", unsafe_allow_html=True)


# ── Log capture ───────────────────────────────────────────────────────────────

class _QueueHandler(logging.Handler):
    def __init__(self, q):
        super().__init__()
        self.q = q
    def emit(self, record):
        try:
            self.q.put_nowait(self.format(record))
        except Exception:
            pass


def _setup_logs():
    if "log_queue" not in st.session_state:
        q = queue.Queue(maxsize=600)
        h = _QueueHandler(q)
        h.setFormatter(logging.Formatter("[%(levelname)s] %(name)s:%(lineno)d | %(message)s"))
        logging.getLogger().addHandler(h)
        st.session_state.log_queue = q
        st.session_state.log_lines = []


def _drain():
    q = st.session_state.get("log_queue")
    if not q:
        return
    while True:
        try:
            line = q.get_nowait()
            st.session_state.log_lines.append(line)
            if len(st.session_state.log_lines) > 500:
                st.session_state.log_lines = st.session_state.log_lines[-500:]
        except queue.Empty:
            break


def _colorize(line):
    esc = line.replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
    if   "[ERROR]"   in line: return f'<span class="le">{esc}</span>'
    elif "[WARNING]" in line: return f'<span class="lw">{esc}</span>'
    elif "[DEBUG]"   in line: return f'<span class="ld">{esc}</span>'
    else:                      return f'<span class="li">{esc}</span>'


# ── Agent loader ──────────────────────────────────────────────────────────────

@st.cache_resource(show_spinner=False)
def _load_agent():
    try:
        from app.main import initialize_system
        return initialize_system(), None
    except Exception as e:
        return None, str(e)


# ── Session init ──────────────────────────────────────────────────────────────

def _init():
    for k, v in {
        "agent":      None,
        "init_err":   None,
        "messages":   [],
        "thinking":   False,
        "show_logs":  False,
        "log_lines":  [],
    }.items():
        if k not in st.session_state:
            st.session_state[k] = v


# ── PDF extractor ─────────────────────────────────────────────────────────────

def _find_pdf(response: str):
    matches = re.findall(r'[A-Za-z]:[\\\/][^\s\n"\']+\.pdf|\/[^\s\n"\']+\.pdf', response)
    for m in matches:
        if os.path.exists(m):
            return m
    d = os.path.join(ROOT, "reports")
    if os.path.isdir(d):
        pdfs = sorted(
            [os.path.join(d, f) for f in os.listdir(d) if f.endswith(".pdf")],
            key=os.path.getmtime, reverse=True
        )
        if pdfs and (time.time() - os.path.getmtime(pdfs[0])) < 30:
            return pdfs[0]
    return None


# ── Quick actions ─────────────────────────────────────────────────────────────

QUICK = [
    ("🔴 Stuck ROs",        "Show all stuck roster operations"),
    ("📊 Market Trends",    "Show market success rate trend chart"),
    ("🗺️ Health Heatmap",   "Generate pipeline health heatmap"),
    ("🔄 Retry Analysis",   "Run retry effectiveness analysis"),
    ("📋 KS Report",        "Generate a pipeline health report for KS"),
    ("📄 PDF Export",       "Generate a PDF report for KS"),
    ("⚠️ Anomalies",        "Show duration anomalies with threshold 2.0"),
    ("🔍 Failed ROs",       "Show all failed roster operations"),
    ("🌐 Validation Error", "What does Complete Validation Failure mean?"),
    ("🏥 MercyOne Lookup",  "Tell me about MercyOne Medical Group and their pipeline status"),
]


# ── Sidebar ───────────────────────────────────────────────────────────────────

def _sidebar():
    with st.sidebar:
        st.markdown("""
        <div style="text-align:center;padding:6px 0 20px;">
            <div style="font-family:'Syne',sans-serif;font-size:30px;font-weight:800;
                        color:#00C9A7;letter-spacing:-1px;">
                Roster<span style="color:#E8EDF2;">IQ</span>
            </div>
            <div style="font-size:11px;color:#7A9BB5;margin-top:3px;letter-spacing:.5px;">
                Pipeline Intelligence
            </div>
        </div>""", unsafe_allow_html=True)

        # Stats
        st.markdown('<div class="s-label">Session</div>', unsafe_allow_html=True)
        u = len([m for m in st.session_state.messages if m["role"] == "user"])
        a = len([m for m in st.session_state.messages if m["role"] == "agent"])
        c1, c2 = st.columns(2)
        with c1:
            st.markdown(f'<div class="scard"><div class="slabel">Queries</div><div class="svalue">{u}</div></div>', unsafe_allow_html=True)
        with c2:
            st.markdown(f'<div class="scard"><div class="slabel">Replies</div><div class="svalue">{a}</div></div>', unsafe_allow_html=True)

        # Status
        st.markdown('<div class="s-label">Agent</div>', unsafe_allow_html=True)
        if st.session_state.agent:
            st.markdown('<div style="display:flex;align-items:center;gap:8px;padding:6px 0;">'
                        '<div style="width:8px;height:8px;background:#6BCB77;border-radius:50%;box-shadow:0 0 8px #6BCB77;"></div>'
                        '<span style="font-size:13px;color:#6BCB77;font-weight:500;">Online</span></div>', unsafe_allow_html=True)
        elif st.session_state.init_err:
            st.markdown('<div style="display:flex;align-items:center;gap:8px;padding:6px 0;">'
                        '<div style="width:8px;height:8px;background:#FF6B6B;border-radius:50%;"></div>'
                        '<span style="font-size:12px;color:#FF6B6B;">Init failed</span></div>', unsafe_allow_html=True)
            st.markdown(f'<div style="font-size:10px;color:#7A9BB5;word-break:break-word;padding:4px 0;">'
                        f'{str(st.session_state.init_err)[:100]}</div>', unsafe_allow_html=True)
        else:
            st.markdown('<div style="display:flex;align-items:center;gap:8px;padding:6px 0;">'
                        '<div style="width:8px;height:8px;background:#FFB347;border-radius:50%;"></div>'
                        '<span style="font-size:13px;color:#FFB347;">Loading...</span></div>', unsafe_allow_html=True)

        # Quick actions
        st.markdown('<div class="s-label">Quick Actions</div>', unsafe_allow_html=True)
        for label, query in QUICK:
            if st.button(label, key=f"qa_{label}", use_container_width=True):
                st.session_state["_pending"] = query
                st.rerun()

        # Tools reference
        st.markdown('<div class="s-label">Tools</div>', unsafe_allow_html=True)
        for icon, name, desc in [
            ("🔍","query_data","Filter & aggregate"),
            ("📊","visualize","Charts & heatmaps"),
            ("🌐","web_search","Regulatory lookup"),
            ("⚙️","run_procedure","Pre-built workflows"),
            ("📋","generate_report","Markdown report"),
            ("📄","generate_report_pdf","PDF export"),
            ("🔀","transform","Reshape data"),
            ("✏️","update_procedure","Refine procedures"),
        ]:
            st.markdown(f"""
            <div style="display:flex;gap:8px;align-items:flex-start;
                        padding:5px 0;border-bottom:1px solid rgba(255,255,255,.03);">
                <span style="font-size:13px;margin-top:1px;">{icon}</span>
                <div>
                    <div style="font-size:11px;font-weight:500;font-family:'DM Mono',monospace;color:#E8EDF2;">{name}</div>
                    <div style="font-size:10px;color:#7A9BB5;">{desc}</div>
                </div>
            </div>""", unsafe_allow_html=True)

        # Diagnostics
        st.markdown('<div class="s-label">Diagnostics</div>', unsafe_allow_html=True)
        st.session_state.show_logs = st.toggle(
            "Live logs", value=st.session_state.show_logs, key="log_tog"
        )

        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("🗑️ Clear conversation", use_container_width=True, key="clr"):
            st.session_state.messages  = []
            st.session_state.log_lines = []
            st.rerun()


# ── Message renderer ──────────────────────────────────────────────────────────

def _render_msg(msg):
    role    = msg["role"]
    content = msg["content"]
    ts      = msg.get("time", "")

    if role == "user":
        st.markdown(f"""
        <div class="msg-wrap" style="padding-left:10%;">
            <div class="msg-meta" style="flex-direction:row-reverse;">
                <div class="avatar av-user">👤</div>
                <span class="msg-name">You</span>
                <span class="msg-time">{ts}</span>
            </div>
            <div class="bubble b-user">{content}</div>
        </div>""", unsafe_allow_html=True)

    elif role == "agent":
        st.markdown(f"""
        <div class="msg-wrap" style="padding-right:5%;">
            <div class="msg-meta">
                <div class="avatar av-agent">🏥</div>
                <span class="msg-name">RosterIQ</span>
                <span class="msg-time">{ts}</span>
            </div>
        </div>""", unsafe_allow_html=True)

        # Render markdown content inside a styled container
        with st.container():
            st.markdown('<div class="bubble b-agent">', unsafe_allow_html=True)
            st.markdown(content)
            st.markdown('</div>', unsafe_allow_html=True)

        # PDF download button
        pdf = msg.get("pdf_path")
        if pdf and os.path.exists(pdf):
            with open(pdf, "rb") as f:
                pdf_bytes = f.read()
            st.markdown("""
            <div class="pdf-bar">
                <span style="font-size:18px;">📄</span>
                <span style="color:#7A9BB5;">PDF report ready —</span>
            </div>""", unsafe_allow_html=True)
            st.download_button(
                "⬇️  Download PDF Report",
                data=pdf_bytes,
                file_name=os.path.basename(pdf),
                mime="application/pdf",
                key=f"dl_{abs(hash(pdf))}",
            )

    elif role == "system":
        st.markdown(f"""
        <div style="text-align:center;padding:5px;font-size:11px;
                    color:#7A9BB5;font-family:'DM Mono',monospace;">
            — {content} —
        </div>""", unsafe_allow_html=True)


def _render_thinking():
    st.markdown("""
    <div class="thinking">
        <div class="avatar av-agent">🏥</div>
        <div class="dots"><span></span><span></span><span></span></div>
        <span style="font-size:12px;color:#7A9BB5;">Analysing pipeline data...</span>
    </div>""", unsafe_allow_html=True)


# ── Log panel ─────────────────────────────────────────────────────────────────

def _log_panel():
    _drain()
    lines = st.session_state.log_lines

    st.markdown("""
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px;">
        <div style="font-family:'Syne',sans-serif;font-size:13px;font-weight:700;
                    color:#00C9A7;letter-spacing:.5px;">LIVE LOGS</div>
    </div>""", unsafe_allow_html=True)

    if not lines:
        st.markdown('<div class="logbox" style="color:#4A6A85;font-style:italic;">'
                    'No logs yet. Submit a query to see agent activity.\n</div>',
                    unsafe_allow_html=True)
    else:
        html = "\n".join(_colorize(l) for l in lines[-150:])
        st.markdown(f'<div class="logbox">{html}</div>', unsafe_allow_html=True)

    c1, c2 = st.columns(2)
    with c1:
        if st.button("🔄 Refresh", key="lr", use_container_width=True):
            st.rerun()
    with c2:
        if st.button("🗑️ Clear", key="lc", use_container_width=True):
            st.session_state.log_lines = []
            st.rerun()


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    _init()
    _setup_logs()

    # Load agent once
    if st.session_state.agent is None and st.session_state.init_err is None:
        with st.spinner("Initialising RosterIQ…"):
            agent, err = _load_agent()
            if err:
                st.session_state.init_err = err
            else:
                st.session_state.agent = agent

    _sidebar()

    # ── Header ──
    st.markdown("""
    <div class="riq-header">
        <div>
            <div class="riq-logo">Roster<span>IQ</span></div>
            <div class="riq-sub">Provider Roster Pipeline Intelligence Agent</div>
        </div>
        <div style="display:flex;gap:8px;margin-left:auto;align-items:center;">
            <span class="badge bt">AI Agent</span>
            <span class="badge ba">Healthcare Ops</span>
            <div class="pulse"></div>
        </div>
    </div>""", unsafe_allow_html=True)

    # ── Init error ──
    if st.session_state.init_err:
        st.error(f"⚠️ Agent initialisation failed: {st.session_state.init_err}")
        st.info("Check your `.env` for TAVILY_API_KEY and LLM keys, and that data CSVs are present.")
        return

    # ── Layout: chat | logs ──
    if st.session_state.show_logs:
        chat_col, log_col = st.columns([3, 2], gap="large")
    else:
        chat_col = st.container()
        log_col  = None

    with chat_col:
        # Welcome screen
        if not st.session_state.messages:
            st.markdown("""
            <div style="text-align:center;padding:52px 20px 36px;">
                <div style="font-size:52px;margin-bottom:14px;">🏥</div>
                <div style="font-family:'Syne',sans-serif;font-size:24px;font-weight:800;
                            color:#E8EDF2;margin-bottom:10px;">
                    Welcome to RosterIQ
                </div>
                <div style="font-size:14px;color:#7A9BB5;max-width:500px;
                            margin:0 auto;line-height:1.7;">
                    Your AI-powered provider roster pipeline intelligence agent.
                    Ask about stuck ROs, market health, compliance context,
                    duration anomalies — or request a full report.
                </div>
            </div>""", unsafe_allow_html=True)

            # Suggestion grid
            cols = st.columns(4)
            for i, (label, query) in enumerate([
                ("🔴 Stuck ROs",      "Show all stuck roster operations"),
                ("📊 Market Health",  "Run market health report"),
                ("📋 KS Report",      "Generate a pipeline health report for KS"),
                ("🔍 Failed ROs",     "Show all failed roster operations"),
                ("📄 PDF Export",     "Generate a PDF report for KS"),
                ("🔄 Retry Lift",     "Show retry lift chart"),
                ("⚠️ Anomalies",      "Show duration anomalies with threshold 1.5"),
                ("🌐 Compliance",     "What does Complete Validation Failure mean?"),
            ]):
                with cols[i % 4]:
                    if st.button(label, key=f"sug_{i}", use_container_width=True):
                        st.session_state["_pending"] = query
                        st.rerun()

        # Conversation
        for msg in st.session_state.messages:
            _render_msg(msg)

        if st.session_state.thinking:
            _render_thinking()

    if log_col:
        with log_col:
            _log_panel()

    # ── Input form ──
    st.markdown("<br>", unsafe_allow_html=True)
    with st.form("chat_form", clear_on_submit=True):
        ci, cb = st.columns([11, 1], gap="small")
        with ci:
            user_input = st.text_input(
                "q", label_visibility="collapsed",
                placeholder="Ask about pipeline health, stuck ROs, markets, reports…",
                key="chat_in",
            )
        with cb:
            submitted = st.form_submit_button("→", use_container_width=True)

    # Pending from sidebar / welcome chips
    pending = st.session_state.pop("_pending", None)
    if pending:
        user_input = pending
        submitted  = True

    # Enqueue user message
    if submitted and user_input and user_input.strip():
        st.session_state.messages.append({
            "role":    "user",
            "content": user_input.strip(),
            "time":    datetime.now().strftime("%H:%M"),
        })
        st.session_state.thinking = True
        st.rerun()

    # Run agent when in thinking state
    if st.session_state.thinking and st.session_state.messages:
        last = next((m for m in reversed(st.session_state.messages) if m["role"] == "user"), None)
        if last:
            try:
                response = st.session_state.agent.handle_query(last["content"])
            except Exception as e:
                response = f"⚠️ **Agent error:** `{e}`"

            pdf_path = _find_pdf(response)
            st.session_state.messages.append({
                "role":     "agent",
                "content":  response,
                "time":     datetime.now().strftime("%H:%M"),
                "pdf_path": pdf_path,
            })

        st.session_state.thinking = False
        _drain()
        st.rerun()


if __name__ == "__main__":
    main()