"""
agents/orchestrator.py
------------------------
Ties the whole pipeline together:

  raw text
     -> GuardrailAgent   (sanitize / block prompt injection)
     -> ParserAgent       (AI or local, per consent)
     -> WorkloadAgent     (deterministic overload check)
     -> PlannerAgent       (AI or local, per consent)
     -> ReminderAgent      (deterministic)
     -> (optional) encrypted persistence, per consent

The orchestrator never talks to the LLM or the DB directly -- it only
coordinates agents and respects the ConsentManager, keeping the "who is
allowed to do what" logic in one auditable place.
"""

from core.security import ConsentManager
from core.storage import save_record, log_audit
from agents.guardrail_agent import GuardrailAgent
from agents.parser_agent import ParserAgent
from agents.workload_agent import WorkloadAgent
from agents.planner_agent import PlannerAgent
from agents.reminder_agent import ReminderAgent


class Orchestrator:
    name = "Orchestrator"

    def __init__(self, llm_model=None):
        self.guardrail = GuardrailAgent()
        self.parser = ParserAgent(llm_model=llm_model)
        self.workload = WorkloadAgent()
        self.planner = PlannerAgent(llm_model=llm_model)
        self.reminder = ReminderAgent()

    def run(self, raw_text: str, consent: ConsentManager, encryption_key: bytes = None) -> dict:
        log_audit(self.name, "PIPELINE_START", f"input length={len(raw_text)}")

        # Step 0: Guardrail
        guard_result = self.guardrail.run(raw_text)
        if guard_result["blocked"]:
            log_audit(self.name, "PIPELINE_HALTED", "Blocked at guardrail.")
            return {
                "blocked": True,
                "warnings": guard_result["warnings"],
                "tasks": [], "workload": {}, "schedule": [], "reminders": [],
            }

        clean_text = guard_result["clean_text"]
        ai_allowed = consent.allows("ai_processing")

        # Step 1: Parse
        tasks = self.parser.run(clean_text, ai_allowed=ai_allowed)
        if not tasks:
            log_audit(self.name, "PIPELINE_EMPTY", "No tasks extracted.")
            return {
                "blocked": False,
                "warnings": guard_result["warnings"] + ["No tasks could be extracted from the input."],
                "tasks": [], "workload": {}, "schedule": [], "reminders": [],
            }

        # Step 2: Workload analysis (always deterministic, safe to run regardless of consent)
        workload = self.workload.run(tasks)

        # Step 3: Plan
        schedule = self.planner.run(tasks, ai_allowed=ai_allowed)

        # Step 4: Reminders
        reminders = self.reminder.run(tasks)

        # Step 5: Persist (only if consented, and only encrypted)
        if consent.allows("store_tasks") and encryption_key is not None:
            save_record("tasks", tasks, encryption_key)
            log_audit(self.name, "TASKS_SAVED", "Encrypted tasks persisted locally.")
        if consent.allows("store_schedule") and encryption_key is not None:
            save_record("schedule", schedule, encryption_key)
            log_audit(self.name, "SCHEDULE_SAVED", "Encrypted schedule persisted locally.")

        log_audit(self.name, "PIPELINE_COMPLETE", f"{len(tasks)} tasks, {len(schedule)} scheduled day(s).")

        return {
            "blocked": False,
            "warnings": guard_result["warnings"],
            "tasks": tasks,
            "workload": workload,
            "schedule": schedule,
            "reminders": reminders,
        }
