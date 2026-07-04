"""
agents/workload_agent.py
--------------------------
Agent 2: Workload Analyzer.

Purely deterministic (no LLM) so its output is trustworthy and cheap to
compute. Looks at total estimated hours vs. total days available before
each deadline, and flags realistic overload situations the planner
should know about before it commits to a schedule.
"""

from datetime import datetime
from core.storage import log_audit

DAILY_CAP_HOURS = 5.0


class WorkloadAgent:
    name = "WorkloadAgent"

    def run(self, tasks: list) -> dict:
        today = datetime.now().date()
        total_hours = sum(t.get("estimated_hours", 0) for t in tasks)

        flagged = []
        for t in tasks:
            try:
                deadline = datetime.strptime(t["deadline"], "%Y-%m-%d").date()
            except (KeyError, ValueError):
                continue
            days_left = max((deadline - today).days, 0)
            available_hours = days_left * DAILY_CAP_HOURS
            if t.get("estimated_hours", 0) > available_hours:
                flagged.append({
                    "title": t["title"],
                    "needed_hours": t.get("estimated_hours", 0),
                    "available_hours": available_hours,
                    "days_left": days_left,
                })

        # detect same-day / tight clustering of high-priority deadlines
        deadline_counts = {}
        for t in tasks:
            d = t.get("deadline")
            if d:
                deadline_counts[d] = deadline_counts.get(d, 0) + 1
        clustered_days = {d: c for d, c in deadline_counts.items() if c >= 2}

        result = {
            "total_hours": total_hours,
            "daily_cap": DAILY_CAP_HOURS,
            "overloaded_tasks": flagged,
            "clustered_deadlines": clustered_days,
            "is_realistic": len(flagged) == 0,
        }

        summary = f"{total_hours}h total workload, {len(flagged)} overloaded task(s), {len(clustered_days)} clustered deadline day(s)."
        log_audit(self.name, "WORKLOAD_ANALYZED", summary)
        return result
