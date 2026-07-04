import pandas as pd
import streamlit as st

from core.storage import get_audit_log

st.set_page_config(page_title="Audit Log", page_icon="📜")
st.title("📜 Audit Log")
st.caption("Every action every agent has taken, in plain text. Nothing here is encrypted — it's meant to be fully transparent to you.")

rows = get_audit_log(limit=300)

if not rows:
    st.info("No actions logged yet — use the concierge on the Home page.")
else:
    df = pd.DataFrame(rows, columns=["Timestamp (UTC)", "Agent", "Action", "Details"])
    st.dataframe(df, use_container_width=True, height=600)

    with st.expander("Filter by agent"):
        agents = sorted(df["Agent"].unique())
        chosen = st.multiselect("Agents", agents, default=agents)
        st.dataframe(df[df["Agent"].isin(chosen)], use_container_width=True)
