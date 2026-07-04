import pandas as pd
import streamlit as st

from core.security import ConsentManager
from core.storage import load_latest_record

st.set_page_config(page_title="Dashboard", page_icon="📊")
st.title("📊 Workload Dashboard")

if "consent" not in st.session_state:
    st.session_state.consent = ConsentManager()
consent: ConsentManager = st.session_state.consent

if not consent.allows("analytics"):
    st.warning("Analytics are disabled in your Consent Center settings. Enable 'analytics' to view this page.")
    st.stop()

if st.session_state.get("encryption_key") is None:
    st.warning("Unlock your session on the Home page first.")
    st.stop()

tasks = load_latest_record("tasks", st.session_state.encryption_key)
schedule = load_latest_record("schedule", st.session_state.encryption_key)

if not tasks:
    st.info("No saved task data yet — run the concierge on the Home page first (and make sure 'store_tasks' consent is on).")
    st.stop()

df = pd.DataFrame(tasks)

st.subheader("Hours by Priority")
if "priority" in df.columns and "estimated_hours" in df.columns:
    by_priority = df.groupby("priority")["estimated_hours"].sum()
    st.bar_chart(by_priority)

st.subheader("Tasks by Deadline")
if "deadline" in df.columns:
    by_deadline = df.groupby("deadline").size().rename("task_count")
    st.bar_chart(by_deadline)

if schedule:
    st.subheader("Scheduled Hours per Day")
    day_hours = {
        day["date"]: sum(t.get("duration_hours", 0) for t in day.get("tasks", []))
        for day in schedule
    }
    st.bar_chart(pd.Series(day_hours, name="hours"))

st.subheader("Raw Task Table")
st.dataframe(df)
