"""Rule: if one of three tasks raises, all three are still logged (trajectory and graph),
the crashed one with success False."""
from types import SimpleNamespace

import run_loop

ok = {"success": True, "attempts": 1, "final_code": "", "history": [{"sandbox_result": {"output": "x"}}]}


def fake_get(x):
    if isinstance(x, list):
        return [fake_get(i) for i in x]
    if x == 1:
        raise RuntimeError("task crashed")
    return ok


refs = iter(range(3))
run_loop.ray = SimpleNamespace(is_initialized=lambda: True, get=fake_get)
run_loop.run_with_self_correction_remote = SimpleNamespace(remote=lambda *a: next(refs))
run_loop.analyze_result = lambda *a: {"verdict": "v", "reasoning": "r"}
logged, graphed = [], []
run_loop.log_trajectory = lambda q, spec, result, **kw: logged.append(result["success"]) or "p"
run_loop.log_run_to_graph = lambda **kw: graphed.append(kw["success"]) or "id"

spec = SimpleNamespace(hypothesis="h", expected_outcome="e")
run_loop.run_multiple_experiments([spec] * 3, "hid", "q")
assert logged == [True, False, True], logged
assert graphed == [True, False, True], graphed
print("PASS")
