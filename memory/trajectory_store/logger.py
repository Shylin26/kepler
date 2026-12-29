import json
import os
from datetime import datetime,timezone

def log_trajectory(research_question: str, spec, loop_result: dict, planner_cost: dict = None, analyst_cost: dict = None, director_costs: dict = None) -> str:
    os.makedirs("trajectories", exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    filename = f"trajectories/{timestamp}.json"
    record = {
        "timestamp_utc": timestamp,
        "research_question": research_question,
        "experiment_spec": spec.model_dump(),
        "success": loop_result["success"],
        "attempts_used": loop_result["attempts"],
        "final_code": loop_result["final_code"],
        "history": loop_result["history"],
        "total_sandbox_seconds": loop_result.get("total_sandbox_seconds", 0.0),
        "compute_budget_seconds": spec.compute_budget_seconds,
        "budget_exceeded": loop_result.get("budget_exceeded", False),
        "planner_cost": planner_cost,
        "analyst_cost": analyst_cost,
        "director_cost": director_costs,
    }
    with open(filename, "w") as f:
        json.dump(record, f, indent=2)

    return filename


