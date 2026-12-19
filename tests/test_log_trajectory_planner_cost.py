import json
import os
import tempfile
from types import SimpleNamespace

from memory.trajectory_store.logger import log_trajectory

spec = SimpleNamespace(compute_budget_seconds=30, model_dump=lambda: {"task_description": "t"})
loop = {"success": True, "attempts": 1, "final_code": "print(1)", "history": [{"attempt": 1, "coder_cost": {"total_tokens": 5}}]}

cwd = os.getcwd()
with tempfile.TemporaryDirectory() as d:
    os.chdir(d)
    try:
        f1 = log_trajectory("q", spec, loop, planner_cost={"total_tokens": 9})
        rec1 = json.load(open(f1))
        f2 = log_trajectory("q", spec, loop)
        rec2 = json.load(open(f2))
    finally:
        os.chdir(cwd)

assert rec1["planner_cost"] == {"total_tokens": 9}, rec1
assert rec1["history"][0]["coder_cost"] == {"total_tokens": 5}, rec1
assert rec2["planner_cost"] is None, rec2
print("PASS: planner_cost is stored when given, None otherwise; Coder cost rides along in history")
