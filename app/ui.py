import streamlit as st
import json
import os
import time
from main import initialize_system

# -------------------------------------------------
# Page config
# -------------------------------------------------
st.set_page_config(
    page_title="RosterIQ Agent",
    page_icon="🏥",
    layout="wide"
)

# -------------------------------------------------
# CSS: Fixed Right Column & Chat Input
# -------------------------------------------------
st.markdown(
    """
    <style>
    /* Fix the Chat Input to the bottom */
    [data-testid="stChatInput"] {
        position: fixed;
        bottom: 20px;
        left: 5%;
        width: 60% !important;
        z-index: 1000;
    }

    /* Target the second column (Activity Panel) */
    [data-testid="column"]:nth-child(2) {
        position: fixed;
        right: 1rem;
        top: 5rem;
        width: 30% !important;
        height: 85vh;
        overflow-y: auto;
        background-color: #f8f9fa;
        padding: 20px;
        border-radius: 10px;
        border: 1px solid #ddd;
        z-index: 99;
    }

    /* Padding for the chat area */
    .chat-block {
        margin-bottom: 120px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# -------------------------------------------------
# Session state
# -------------------------------------------------
if "agent" not in st.session_state:
    st.session_state.agent = initialize_system()

if "messages" not in st.session_state:
    st.session_state.messages = []

if "activities" not in st.session_state:
    st.session_state.activities = []

if "report_path" not in st.session_state:
    st.session_state.report_path = None

agent = st.session_state.agent

# -------------------------------------------------
# Layout: Two Columns
# -------------------------------------------------
st.title("🏥 RosterIQ Intelligence Agent")

col_left, col_right = st.columns([0.65, 0.35])

# Permanent placeholder for activity in the right column
with col_right:
    activity_container = st.empty()

# -------------------------------------------------
# Activity renderer
# -------------------------------------------------
def render_activity():
    if "render_count" not in st.session_state:
        st.session_state.render_count = 0
    st.session_state.render_count += 1
    with activity_container.container():
        st.markdown("### ⚡ Agent Activity")

        if not st.session_state.activities:
            st.info("Agent actions will appear here.")
            return

        for event in st.session_state.activities:
            if event["type"] == "tool_call":
                with st.expander(f"🔧 Tool: {event['tool']}", expanded=True):
                    st.code(json.dumps(event["input"], indent=2), language="json")

            elif event["type"] == "chart_ready":
                # Full-color interactive chart saved as HTML — open in browser tab
                abs_path = os.path.abspath(event["path"])
                file_url = f"file://{abs_path}"
                with st.expander("📊 Chart Ready", expanded=True):
                    st.markdown(
                        f'🎨 [Open interactive chart in browser]({file_url})',
                        unsafe_allow_html=True,
                    )

            elif event["type"] == "tool_result":
                with st.expander(f"📦 Result: {event['tool']}", expanded=False):
                    res_str = str(event["result"])
                    if res_str.endswith(('.png', '.jpg', '.jpeg')):
                        st.image(res_str)
                    else:
                        st.text(res_str)
            
            elif event["type"] == "llm_response":
                with st.expander("🧠 LLM Logic", expanded=False):
                    try:
                        st.json(json.loads(event["content"]))
                    except:
                        st.text(event["content"])

        # THE DOWNLOAD BUTTON: Appears if a report path is found
        if st.session_state.report_path and os.path.exists(st.session_state.report_path):
            st.markdown("---")
            st.success("📝 **Report Ready**")
            with open(st.session_state.report_path, "rb") as f:
                st.download_button(
                    label="📥 Download PDF Report",
                    data=f,
                    file_name=os.path.basename(st.session_state.report_path),
                    mime="application/pdf",
                    use_container_width=True,
                    key=f"dl_report_{st.session_state.report_path}_{st.session_state.render_count}"
                )

# -------------------------------------------------
# Activity callback
# -------------------------------------------------
def activity_callback(event):
    st.session_state.activities.append(event)
    
    # Detect report generation in tool results
    if event["type"] == "tool_result":
        text = str(event["result"])
        if ".pdf" in text:
            # Look for the file path in backticks or raw string
            import re
            match = re.search(r'(/[^\s`]+\.pdf|reports/[^\s`]+\.pdf)', text)
            if match:
                st.session_state.report_path = match.group(0)
    
    render_activity()

# -------------------------------------------------
# Main Chat Area (Left)
# -------------------------------------------------
with col_left:
    st.markdown('<div class="chat-block">', unsafe_allow_html=True)
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
    st.markdown('</div>', unsafe_allow_html=True)

    # Quick Actions
    st.markdown("---")
    st.subheader("Quick Actions")
    q_cols = st.columns(2)
    quick_queries = ["Show stuck operations", "Generate PDF report for KS", "Triage health heatmap", "Run triage_stuck_ros"]
    
    user_query = None
    for i, q in enumerate(quick_queries):
        if q_cols[i % 2].button(q, use_container_width=True):
            user_query = q

# -------------------------------------------------
# Input and Execution logic
# -------------------------------------------------
typed_query = st.chat_input("Ask about pipeline health...")
if typed_query:
    user_query = typed_query

if user_query:
    # START AFRESH logic:
    # Clear both chat history and activity logs for a clean "new chat" feel
    st.session_state.messages = [] 
    st.session_state.activities = []
    st.session_state.report_path = None
    
    # Add new user message
    st.session_state.messages.append({"role": "user", "content": user_query})
    
    # Update UI before agent runs
    render_activity()

    with col_left:
        with st.chat_message("user"):
            st.markdown(user_query)
        
        with st.chat_message("assistant"):
            with st.spinner("Agent is working..."):
                answer = agent.handle_query(
                    user_query,
                    activity_callback=activity_callback
                )
                st.markdown(answer)
    
    st.session_state.messages.append({"role": "assistant", "content": answer})
    st.rerun()

render_activity()