"""Rule: when a research question is passed, every Coder prompt (first and retry) contains it and
the Critic's task text stays unchanged. Without one, the first prompt is the task text as before."""
from types import SimpleNamespace

import run_loop

prompts, critic_tasks = [], []
run_loop.generate_code = lambda p: prompts.append(p) or ("print(1)", {})
run_loop.run_code_in_sandbox = lambda c, timeout: {"exit_code": 0, "output": "1", "duration_seconds": 0.1}
run_loop.task_adherence_check = lambda task_description, code, output: (
    critic_tasks.append(task_description) or {"passed": len(critic_tasks) > 1, "reason": "r"})
spec = SimpleNamespace(task_description="TASK", compute_budget_seconds=60)

run_loop.run_with_self_correction(spec, research_question="QUESTION lambda = 10")
assert len(prompts) == 2 and all("QUESTION lambda = 10" in p for p in prompts), prompts
assert critic_tasks == ["TASK", "TASK"], critic_tasks

prompts.clear()
critic_tasks.clear()
run_loop.run_with_self_correction(spec)
assert prompts[0] == "TASK", prompts[0]
print("PASS")
