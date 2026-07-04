"""
agents/planner_agent.py
--------------------------
Agent 3: Scheduler / Planner.

Like the parser, this runs in AI mode or local/offline mode depending on
consent. The local mode is a genuine greedy bin-packing algorithm (not a
stub) so the app is fully usable with zero external calls.
"""

import json
from datetime import datetime, timedelta

from core.storage import log_audit

DAILY_CAP_HOURS = 5.0


class PlannerAgent:
    name = "PlannerAgent"

    def __init__(self, llm_model=None):
        self.llm_model = llm_model

    # -- AI MODE ------------------------------------------------------
    def _plan_with_ai(self, tasks: list) -> list:
        prompt = f"""
Given these tasks with deadlines and estimated hours: {json.dumps(tasks)}
Today's date is {datetime.now().strftime('%Y-%m-%d')}.

Create a realistic daily study schedule as a JSON array. Each entry should have:
- date (YYYY-MM-DD)
- tasks: array of {{ "title": string, "time_block": string (e.g. "4-6 PM"), "duration_hours": number }}

Rules:
- Never exceed {DAILY_CAP_HOURS} total hours of work per day
- Prioritize high-priority and near-deadline tasks first
- Spread work across available days before each deadline
- If a task cannot realistically fit before its deadline, still include it but do your best

Return ONLY valid JSON, no extra text, no markdown formatting, no explanations.
"""
        response = self.llm_model.generate_content(prompt)
        cleaned = response.text.strip().replace("```json", "").replace("```", "")
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            log_audit(self.name, "AI_PLAN_FAILED", "Falling back to local scheduler.")
            return self._plan_locally(tasks)

    # -- LOCAL / OFFLINE MODE: greedy bin-packing ------------------------
    def _plan_locally(self, tasks: list) -> list:
        today = datetime.now().date()
        priority_rank = {"high": 0, "medium": 1, "low": 2}

        # sort by (priority, deadline proximity)
        def sort_key(t):
            try:
                deadline = datetime.strptime(t["deadline"], "%Y-%m-%d").date()
            except (KeyError, ValueError):
                deadline = today + timedelta(days=14)
            return (priority_rank.get(t.get("priority", "medium"), 1), deadline)

        remaining = [
            {"title": t["title"], "hours_left": float(t.get("estimated_hours", 1)),
             "deadline": t.get("deadline"), "priority": t.get("priority", "medium")}
            for t in sorted(tasks, key=sort_key)
        ]

        schedule = {}
        day = today
        max_horizon = today + timedelta(days=30)

        while any(t["hours_left"] > 0 for t in remaining) and day <= max_horizon:
            day_hours_used = 0.0
            day_str = day.strftime("%Y-%m-%d")

            for t in remaining:
                if t["hours_left"] <= 0:
                    continue
                try:
                    deadline_date = datetime.strptime(t["deadline"], "%Y-%m-%d").date()
                except (TypeError, ValueError):
                    deadline_date = max_horizon
                if day > deadline_date:
                    continue  # skip if we've already passed the deadline (still shown as overloaded elsewhere)

                capacity_left = DAILY_CAP_HOURS - day_hours_used
                if capacity_left <= 0:
                    break

                block = min(t["hours_left"], capacity_left, 2.0)  # cap a single session at 2h for realism
                if block <= 0:
                    continue

                start_hour = 9 + int(day_hours_used)  # simple sequential time blocks starting 9 AM
                end_hour = start_hour + int(round(block))
                time_block = f"{start_hour % 24}-{end_hour % 24} "
                time_block += "AM" if end_hour < 12 else "PM"

                schedule.setdefault(day_str, []).append({
                    "title": t["title"],
                    "time_block": time_block,
                    "duration_hours": block,
                })

                t["hours_left"] -= block
                day_hours_used += block

            day += timedelta(days=1)

        return [{"date": d, "tasks": tasks_list} for d, tasks_list in sorted(schedule.items())]

    # -- PUBLIC ENTRY POINT ---------------------------------------------
    def run(self, tasks: list, ai_allowed: bool) -> list:
        if not tasks:
            return []
        if ai_allowed and self.llm_model is not None:
            log_audit(self.name, "PLAN_MODE", "AI mode (Gemini)")
            try:
                return self._plan_with_ai(tasks)
            except Exception as e:
                log_audit(self.name, "AI_PLAN_ERROR", str(e))
                return self._plan_locally(tasks)
        else:
            log_audit(self.name, "PLAN_MODE", "Local/offline mode (greedy bin-packing, no data left the device)")
            return self._plan_locally(tasks)
