"""Rule: no new attempt starts once total sandbox time exceeds compute_budget_seconds."""
from types import SimpleNamespace

import run_loop

run_loop.generate_code = lambda p: ("print(1)", {})
run_loop.run_code_in_sandbox = lambda c, timeout: {"exit_code": 0, "output": "1", "duration_seconds": 0.6}
run_loop.task_adherence_check = lambda **kw: {"passed": False, "reason": "r"}


def run(budget):
    spec = SimpleNamespace(task_description="t", compute_budget_seconds=budget)
    return run_loop.run_with_self_correction(spec, max_attempts=3)


over = run(1)
assert (over["attempts"], len(over["history"]), over["budget_exceeded"], over["success"]) == (2, 2, True, False), over
under = run(60)
assert (under["attempts"], under["budget_exceeded"]) == (3, False), under
print("PASS")
