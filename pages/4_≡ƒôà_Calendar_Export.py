import streamlit as st

from core.calendar_export import generate_ics
from core.storage import load_latest_record

st.set_page_config(page_title="Calendar Export", page_icon="📅")
st.title("📅 Calendar Export")
st.caption("Export your generated schedule as a standard .ics file — import it into Google Calendar, Outlook, or Apple Calendar.")

if st.session_state.get("encryption_key") is None:
    st.warning("Unlock your session on the Home page first.")
    st.stop()

schedule = st.session_state.get("last_schedule") or load_latest_record("schedule", st.session_state.encryption_key)

if not schedule:
    st.info("No schedule available yet. Run the concierge on the Home page first.")
    st.stop()

st.subheader("Preview")
for day in schedule:
    with st.container(border=True):
        st.markdown(f"**{day['date']}**")
        for t in day.get("tasks", []):
            st.write(f"- {t['title']} · {t['time_block']} · {t['duration_hours']}h")

ics_content = generate_ics(schedule)
st.download_button(
    label="⬇️ Download schedule.ics",
    data=ics_content,
    file_name="study_schedule.ics",
    mime="text/calendar",
)
