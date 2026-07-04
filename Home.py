"""
Home.py
--------
Main entry point for the Study Planner & Deadline Concierge (Secure Edition).

Run with:
    streamlit run Home.py
"""

import os
import streamlit as st

from core.security import ConsentManager, derive_key
from core.storage import init_db, load_consent, save_consent
from agents.orchestrator import Orchestrator

st.set_page_config(page_title="Study Concierge — Secure", page_icon="📚", layout="wide")
init_db()

# ---------------------------------------------------------------------------
# Session bootstrap: passphrase -> encryption key (never stored, only in
# memory for this session). This is what makes "your data is yours" a real
# technical claim rather than a slogan: without the passphrase, the SQLite
# file on disk is unreadable.
# ---------------------------------------------------------------------------

if "encryption_key" not in st.session_state:
    st.session_state.encryption_key = None
if "consent" not in st.session_state:
    saved = load_consent()
    st.session_state.consent = ConsentManager(saved if saved else None)
if "last_result" not in st.session_state:
    st.session_state.last_result = None

st.sidebar.title("🔐 Session")

if st.session_state.encryption_key is None:
    st.sidebar.info("Set a local passphrase to unlock encrypted storage for this session.")
    passphrase = st.sidebar.text_input("Passphrase", type="password", key="passphrase_input")
    if st.sidebar.button("Unlock / Create Session"):
        if len(passphrase) < 4:
            st.sidebar.error("Please use at least 4 characters.")
        else:
            st.session_state.encryption_key = derive_key(passphrase)
            st.sidebar.success("Session unlocked. Your data will be encrypted with this passphrase.")
            st.rerun()
    st.warning("👈 Set a passphrase in the sidebar to get started. Nothing is processed until you do.")
    st.stop()
else:
    st.sidebar.success("Session unlocked ✅")
    if st.sidebar.button("Lock session"):
        st.session_state.encryption_key = None
        st.rerun()

# ---------------------------------------------------------------------------
# LLM setup (only initialized if AI mode is allowed AND an API key exists)
# ---------------------------------------------------------------------------

def get_llm_model():
    if not st.session_state.consent.allows("ai_processing"):
        return None

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        try:
            api_key = st.secrets["GEMINI_API_KEY"]
        except Exception:
            api_key = None  # no secrets.toml file, or key not set — fall back to local mode

    if not api_key:
        return None
    try:
        import google.generativeai as genai
        genai.configure(api_key=api_key)
        return genai.GenerativeModel("gemini-2.0-flash")
    except Exception:
        return None


llm_model = get_llm_model()

st.sidebar.markdown("---")
st.sidebar.subheader("Mode")
if llm_model is not None:
    st.sidebar.success("🤖 AI Mode available (Gemini)")
else:
    st.sidebar.warning("🔒 Local-only Mode — no data leaves this device")
st.sidebar.caption("Change this under the Consent Center page.")

# ---------------------------------------------------------------------------
# Main UI
# ---------------------------------------------------------------------------

st.title("📚 Study Planner & Deadline Concierge")
st.caption("A safety-first, multi-agent personal assistant. Your data stays encrypted and under your control.")

with st.expander("ℹ️ How this works", expanded=False):
    st.markdown("""
    1. **Guardrail Agent** checks your input for prompt-injection attempts and strips PII before anything else happens.
    2. **Parser Agent** extracts structured tasks — using AI if you've consented, or a fully offline parser if not.
    3. **Workload Agent** deterministically flags unrealistic workloads and clustered deadlines.
    4. **Planner Agent** builds a day-by-day schedule — again AI or fully offline, your choice.
    5. **Reminder Agent** generates urgency-tagged reminders using simple date math (always local).
    6. Everything you choose to save is **encrypted** with your passphrase before touching disk.

    Visit **Consent Center** to control exactly what each agent is allowed to do,
    and **Audit Log** to see every action every agent has taken.
    """)

user_text = st.text_area(
    "Describe your tasks and deadlines",
    placeholder="e.g. I have 3 assignments due this week, an exam next Monday, and a project deadline Friday (needs about 10 hours)",
    height=120,
)

col1, col2 = st.columns([1, 5])
with col1:
    run_clicked = st.button("Run Concierge", type="primary")

if run_clicked:
    if not user_text.strip():
        st.error("Please describe your tasks first.")
    else:
        with st.spinner("Agents working..."):
            orchestrator = Orchestrator(llm_model=llm_model)
            result = orchestrator.run(
                user_text,
                consent=st.session_state.consent,
                encryption_key=st.session_state.encryption_key,
            )
        st.session_state.last_result = result

result = st.session_state.last_result

if result:
    if result["warnings"]:
        for w in result["warnings"]:
            st.warning(w)

    if result["blocked"]:
        st.error("🚫 Your input was blocked by the Guardrail Agent for safety reasons. Please rephrase your task description without special instructions to the assistant.")
    elif not result["tasks"]:
        st.info("No tasks could be extracted — try rephrasing with clearer deadlines.")
    else:
        tasks, workload, schedule, reminders = (
            result["tasks"], result["workload"], result["schedule"], result["reminders"]
        )

        st.subheader("📋 Extracted Tasks")
        st.table([
            {
                "Title": t["title"],
                "Deadline": t["deadline"],
                "Priority": t.get("priority", "medium"),
                "Est. Hours": t.get("estimated_hours", "-"),
            }
            for t in tasks
        ])

        if workload:
            st.subheader("⚖️ Workload Check")
            c1, c2, c3 = st.columns(3)
            c1.metric("Total Hours Needed", f"{workload['total_hours']:.1f}h")
            c2.metric("Overloaded Tasks", len(workload["overloaded_tasks"]))
            c3.metric("Clustered Deadline Days", len(workload["clustered_deadlines"]))
            if not workload["is_realistic"]:
                st.error("⚠️ Some tasks may not realistically fit before their deadline at a 5h/day cap:")
                for f in workload["overloaded_tasks"]:
                    st.write(f"- **{f['title']}**: needs {f['needed_hours']}h, only {f['available_hours']}h available ({f['days_left']} day(s) left)")

        st.subheader("📅 Your Schedule")
        if not schedule:
            st.info("No schedule could be generated.")
        for day in schedule:
            with st.container(border=True):
                st.markdown(f"**{day['date']}**")
                for t in day.get("tasks", []):
                    st.write(f"- {t['title']} · {t['time_block']} · {t['duration_hours']}h")

        st.subheader("🔔 Reminders")
        urgency_icon = {"critical": "🔴", "warning": "🟡", "info": "🔵", "overdue": "⚫"}
        for r in reminders:
            st.write(f"{urgency_icon.get(r['urgency'], '🔵')} {r['message']}")

        st.session_state["last_schedule"] = schedule  # used by Calendar Export page

st.markdown("---")
st.caption("Study Concierge — Secure Edition · All processing happens locally unless you explicitly opt into AI mode.")
