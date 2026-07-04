"""
agents/guardrail_agent.py
--------------------------
Agent 0: Guardrail / Safety Gate.

Every raw user message passes through this agent BEFORE any other agent
(or the LLM) sees it. It is deliberately the only agent that never calls
an LLM itself -- it must remain fast, deterministic, and impossible to
prompt-inject, since its entire job is to catch prompt injection.
"""

from core.security import sanitize_input
from core.storage import log_audit


class GuardrailAgent:
    name = "GuardrailAgent"

    def run(self, raw_text: str) -> dict:
        result = sanitize_input(raw_text)

        if result["blocked"]:
            log_audit(self.name, "BLOCKED_INPUT", "; ".join(result["warnings"]))
        elif result["warnings"]:
            log_audit(self.name, "SANITIZED_INPUT", "; ".join(result["warnings"]))
        else:
            log_audit(self.name, "PASSED_INPUT", "No issues detected.")

        return result
