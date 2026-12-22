import json
import os
import tempfile
import time
from types import SimpleNamespace

from memory.trajectory_store.logger import log_trajectory

spec = SimpleNamespace(compute_budget_seconds=30, model_dump=lambda: {"task_description": "t"})
loop = {"success": True, "attempts": 1, "final_code": "print(1)", "history": []}
director = {"topic_area": {"total_tokens": 3}, "research_question": {"total_tokens": 7}}

cwd = os.getcwd()
with tempfile.TemporaryDirectory() as d:
    os.chdir(d)
    try:
        f1 = log_trajectory("q", spec, loop, planner_cost={"total_tokens": 9},
                            analyst_cost={"total_tokens": 5}, director_costs=director)
        rec1 = json.load(open(f1))
        time.sleep(1.1)
        f2 = log_trajectory("q", spec, loop)
        rec2 = json.load(open(f2))
    finally:
        os.chdir(cwd)

assert rec1["analyst_cost"] == {"total_tokens": 5} and rec1["director_cost"] == director, rec1
assert rec1["planner_cost"] == {"total_tokens": 9}, rec1
assert rec2["analyst_cost"] is None and rec2["director_cost"] is None and rec2["planner_cost"] is None, rec2
print("PASS: analyst and director costs are stored when given, None otherwise; planner cost unchanged")
