"""
core/security.py
-----------------
Handles all privacy & safety primitives for the Study Concierge:
  - Passphrase-derived encryption (Fernet / AES) for local storage
  - Consent management (per-category permissions)
  - Input sanitization & prompt-injection detection (Guardrail support)

Design principle: the UI/agents should never touch raw crypto or raw
consent dicts directly -- they go through this module so the security
logic lives in exactly one place.
"""

import base64
import hashlib
import re
from typing import Tuple, List

from cryptography.fernet import Fernet, InvalidToken

# ---------------------------------------------------------------------------
# Encryption
# ---------------------------------------------------------------------------

def derive_key(passphrase: str, salt: str = "study-concierge-static-salt") -> bytes:
    """
    Derive a Fernet-compatible key from a user passphrase using PBKDF2-HMAC.
    Using a static salt is fine for a hackathon MVP (single-user, local demo);
    a production version would use a random per-user salt stored alongside
    the encrypted blob.
    """
    raw = hashlib.pbkdf2_hmac(
        "sha256",
        passphrase.encode("utf-8"),
        salt.encode("utf-8"),
        390_000,
        dklen=32,
    )
    return base64.urlsafe_b64encode(raw)


def encrypt_text(plaintext: str, key: bytes) -> str:
    f = Fernet(key)
    token = f.encrypt(plaintext.encode("utf-8"))
    return token.decode("utf-8")


def decrypt_text(token: str, key: bytes) -> str:
    f = Fernet(key)
    try:
        return f.decrypt(token.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        raise ValueError("Could not decrypt data — wrong passphrase or corrupted data.")


# ---------------------------------------------------------------------------
# Consent Manager
# ---------------------------------------------------------------------------

DEFAULT_CONSENT = {
    "store_tasks": True,          # allow saving parsed tasks locally (encrypted)
    "store_schedule": True,       # allow saving generated schedule locally
    "ai_processing": True,        # allow sending text to the external LLM (Gemini)
    "analytics": True,            # allow computing/showing workload analytics
}

CONSENT_LABELS = {
    "store_tasks": "Store my task data (encrypted, on this device)",
    "store_schedule": "Store my generated schedule (encrypted, on this device)",
    "ai_processing": "Send my task text to the AI model (Gemini) for smarter parsing/planning",
    "analytics": "Use my data to generate workload analytics/dashboard",
}


class ConsentManager:
    """Simple in-memory + DB-backed consent store."""

    def __init__(self, consent_dict: dict = None):
        self.consent = dict(DEFAULT_CONSENT)
        if consent_dict:
            self.consent.update(consent_dict)

    def allows(self, category: str) -> bool:
        return self.consent.get(category, False)

    def set(self, category: str, value: bool):
        if category not in DEFAULT_CONSENT:
            raise ValueError(f"Unknown consent category: {category}")
        self.consent[category] = value

    def as_dict(self) -> dict:
        return dict(self.consent)


# ---------------------------------------------------------------------------
# Guardrail: input sanitization + prompt-injection detection
# ---------------------------------------------------------------------------

# Patterns that suggest an attempt to hijack the LLM's instructions rather
# than genuinely describe tasks/deadlines.
INJECTION_PATTERNS = [
    r"ignore (all|any|the) (previous|above|prior) instructions",
    r"disregard (all|any|the) (previous|above|prior) (instructions|rules)",
    r"you are now",
    r"system prompt",
    r"act as (an?|the) (?!student)",  # "act as an admin" etc, allow "act as a student" loosely
    r"reveal (your|the) (system|hidden) prompt",
    r"forget (everything|all) (you (know|were told)|instructions)",
    r"\bDAN\b",
    r"jailbreak",
    r"execute (this|the following) (code|command)",
    r"<\s*script",
]

PII_PATTERNS = {
    "email": r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+",
    "phone": r"\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3,5}\)?[-.\s]?\d{3,4}[-.\s]?\d{3,4}\b",
}


def scan_for_injection(text: str) -> List[str]:
    """Return a list of matched suspicious patterns (empty = clean)."""
    hits = []
    lowered = text.lower()
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, lowered):
            hits.append(pattern)
    return hits


def redact_pii(text: str) -> Tuple[str, List[str]]:
    """Redact emails/phone numbers before anything gets logged or sent out."""
    redacted = text
    found = []
    for label, pattern in PII_PATTERNS.items():
        if re.search(pattern, redacted):
            found.append(label)
            redacted = re.sub(pattern, f"[REDACTED_{label.upper()}]", redacted)
    return redacted, found


def sanitize_input(text: str) -> dict:
    """
    Full guardrail pass on raw user input.
    Returns a dict:
      {
        "clean_text": str,       # text safe to forward to downstream agents
        "blocked": bool,         # True if input should NOT be processed at all
        "warnings": [str, ...],  # human-readable warnings for the audit log / UI
      }
    """
    warnings = []

    injection_hits = scan_for_injection(text)
    if injection_hits:
        warnings.append(
            f"Blocked: input resembles a prompt-injection attempt ({len(injection_hits)} pattern(s) matched)."
        )
        return {"clean_text": "", "blocked": True, "warnings": warnings}

    redacted_text, pii_found = redact_pii(text)
    if pii_found:
        warnings.append(f"Redacted potential PII before further processing: {', '.join(pii_found)}")

    if len(text) > 4000:
        warnings.append("Input truncated to 4000 characters for safety.")
        redacted_text = redacted_text[:4000]

    return {"clean_text": redacted_text, "blocked": False, "warnings": warnings}
