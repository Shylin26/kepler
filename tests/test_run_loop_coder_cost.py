import json
from types import SimpleNamespace
from unittest.mock import patch

import run_loop

spec = SimpleNamespace(task_description="print hi", compute_budget_seconds=60)
costs = iter([{"total_tokens": 11}, {"total_tokens": 22}])
sanity = iter([{"passed": False, "reason": "boom"}, {"passed": True, "reason": "ok"}])

with patch.object(run_loop, "generate_code", lambda task: ("print('hi')", next(costs))), \
     patch.object(run_loop, "run_code_in_sandbox", lambda code, timeout=30: {"exit_code": 0, "output": "hi\n", "duration_seconds": 0.1}), \
     patch.object(run_loop, "basic_sanity_check", lambda sr: next(sanity)), \
     patch.object(run_loop, "task_adherence_check", lambda **kw: {"passed": True, "reason": "ok"}):
    result = run_loop.run_with_self_correction(spec, max_attempts=3)

h = result["history"]
assert len(h) == 2, len(h)
assert h[0]["coder_cost"] == {"total_tokens": 11} and h[1]["coder_cost"] == {"total_tokens": 22}, h
json.dumps(h)
print("PASS: Coder cost is stored per attempt and the history stays JSON-serializable")
