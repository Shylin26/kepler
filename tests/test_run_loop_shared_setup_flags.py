import json
from types import SimpleNamespace
from unittest.mock import patch

import run_loop

spec = SimpleNamespace(task_description="t", compute_budget_seconds=60)
BAD = "import random\ndef fit():\n    return random.gauss(0, 1)\na = fit()\nb = fit()\n"
GOOD = "print('hi')\n"


def run(code):
    calls = []
    with patch.object(run_loop, "generate_code", lambda task: (code, {"total_tokens": 1})), \
         patch.object(run_loop, "run_code_in_sandbox", lambda c, timeout=30: calls.append(1) or {"exit_code": 0, "output": "hi\n", "duration_seconds": 0.1}), \
         patch.object(run_loop, "basic_sanity_check", lambda sr: {"passed": True, "reason": "ok"}), \
         patch.object(run_loop, "task_adherence_check", lambda **kw: {"passed": True, "reason": "ok"}):
        r = run_loop.run_with_self_correction(spec, max_attempts=1)
    return r["history"][0], len(calls)


h, n = run(BAD)
assert h["shared_setup_flags"] == [("fit", "random-in-function")] and n == 1, (h["shared_setup_flags"], n)
h, n = run(GOOD)
assert h["shared_setup_flags"] == [] and n == 1, (h["shared_setup_flags"], n)
json.dumps(h["shared_setup_flags"])
print("PASS: flags are recorded per attempt, [] for clean code, and the sandbox still runs (soft check)")
