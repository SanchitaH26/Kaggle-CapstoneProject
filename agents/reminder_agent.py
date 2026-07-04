"""
agents/reminder_agent.py
--------------------------
Agent 4: Reminder / Monitor.

Deterministic date math -- no LLM call, ever. This agent is intentionally
the simplest and most auditable, since reminders/escalations are the
kind of thing users need to be able to fully trust.
"""

from datetime import datetime
from core.storage import log_audit


class ReminderAgent:
    name = "ReminderAgent"

    def run(self, tasks: list) -> list:
        today = datetime.now().date()
        reminders = []

        for task in tasks:
            try:
                deadline = datetime.strptime(task["deadline"], "%Y-%m-%d").date()
            except (ValueError, KeyError):
                continue

            days_left = (deadline - today).days
            if days_left < 0:
                urgency = "overdue"
            elif days_left <= 1:
                urgency = "critical"
            elif days_left <= 3:
                urgency = "warning"
            else:
                urgency = "info"

            reminders.append({
                "task": task["title"],
                "days_left": days_left,
                "urgency": urgency,
                "message": f"'{task['title']}' — due in {days_left} day(s) — priority: {task.get('priority', 'medium')}",
            })

        critical_count = sum(1 for r in reminders if r["urgency"] in ("critical", "overdue"))
        log_audit(self.name, "REMINDERS_GENERATED", f"{len(reminders)} reminder(s), {critical_count} urgent.")
        return reminders
