"""Rule: each critic_history entry records stated_lambda, judged against the research question,
even when the Planner's task description drops the number."""
import glob
import json
import os
import tempfile
from types import SimpleNamespace

import benchmark.run_benchmark as rb

pq = SimpleNamespace(id="q", mechanism="m", ground_truth_verdict="refutes",
                     research_question="Does an L2 penalty (lambda = 10) lower training MSE?")
spec = SimpleNamespace(hypothesis="h", expected_outcome="e", task_description="fit with a penalty")
history = [{"code": c, "verdict": {"passed": p, "reason": "r"}, "sandbox_result": {"output": "x"}}
           for c, p in (("lam = 0.1", False), ("lam = 10", True))]

rb.PLANTED_QUESTIONS = [pq]
rb.plan_experiment = lambda q: (spec, {})
rb.run_with_self_correction = lambda s, max_attempts, **kw: {"success": True, "attempts": 2, "history": history}
rb.analyze_result = lambda *a: {"verdict": "refutes", "reasoning": "r"}

os.chdir(tempfile.mkdtemp())
os.mkdir("benchmark")
rb.run_benchmark()
saved = json.load(open(glob.glob("benchmark/results_*.json")[0]))
got = [a.get("stated_lambda") for a in saved[0]["critic_history"]]
assert got == ["missing", "ok"], got
print("PASS")
