import streamlit as st
from core.security import ConsentManager, CONSENT_LABELS, DEFAULT_CONSENT
from core.storage import save_consent, log_audit

st.set_page_config(page_title="Consent Center", page_icon="🔐")
st.title("🔐 Consent Center")
st.caption("These toggles are not cosmetic — the agents check them before every action.")

if "consent" not in st.session_state:
    st.session_state.consent = ConsentManager()

consent: ConsentManager = st.session_state.consent

st.info(
    "Turning off **AI processing** switches Parser and Planner agents into fully "
    "offline mode — your text never leaves this device. Everything still works, "
    "just with a simpler (regex/rule-based) extraction algorithm instead of an LLM."
)

changed = False
for category, label in CONSENT_LABELS.items():
    current = consent.allows(category)
    new_value = st.toggle(label, value=current, key=f"consent_{category}")
    if new_value != current:
        consent.set(category, new_value)
        changed = True

if changed:
    save_consent(consent.as_dict())
    log_audit("ConsentManager", "CONSENT_UPDATED", str(consent.as_dict()))
    st.success("Preferences saved.")
    st.rerun()

st.markdown("---")
st.subheader("Current settings")
st.json(consent.as_dict())

st.markdown("---")
if st.button("Reset to defaults"):
    st.session_state.consent = ConsentManager(dict(DEFAULT_CONSENT))
    save_consent(DEFAULT_CONSENT)
    log_audit("ConsentManager", "CONSENT_RESET", "Reset to defaults.")
    st.rerun()
