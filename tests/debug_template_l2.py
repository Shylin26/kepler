"""Template run for l2_penalty_train_mse_02. Rule committed before running.
The harness fixes data, initial values, lambda=10, learning rate and steps. The model writes only step().
A run is comparable if step() passes the gradient check and both fits pass C2-C4 (v2 scoring rules).
Verdicts come from the Analyst. ADOPT the template if >= 5 of 10 runs are comparable."""
import ast
import json
import re

from agents.analyst.analyst_agent import analyze_result
from agents.coder.coder_agent import generate_code, strip_markdown_fences
from execution.sandbox.executor import run_code_in_sandbox

TASK = ("Write only a Python function step(w, b, xs, ys, lam, lr) that does one gradient descent update of "
        "the objective mean((w*x + b - y)**2) + lam * w**2 (b is not penalized) and returns the tuple (w, b). "
        "Standard library only. No other code, no prints, no example usage.")
HYPOTHESIS = "Adding a large L2 penalty (lambda = 10) lowers the final training MSE compared to no penalty."
EXPECTED = "The final training MSE with lambda = 10 is lower than without the penalty."

HARNESS = """
import random
random.seed(42)
xs = [random.uniform(-1, 1) for _ in range(100)]
ys = [2 * x + 3 + random.gauss(0, 0.5) for x in xs]

def _true_step(w, b, lam, lr):
    e = [w * x + b - y for x, y in zip(xs, ys)]
    return (w - lr * (2 * sum(a * x for a, x in zip(e, xs)) / len(xs) + 2 * lam * w),
            b - lr * 2 * sum(e) / len(xs))

for point in ((0.0, 0.0, 0), (1.5, -2.0, 10), (-3.0, 4.0, 10)):
    w, b, lam = point
    got, want = step(w, b, list(xs), list(ys), lam, 0.05), _true_step(w, b, lam, 0.05)
    if max(abs(got[0] - want[0]), abs(got[1] - want[1])) > 1e-6:
        print("STEP_WRONG")
        raise SystemExit(0)

for name, lam in (("no penalty", 0), ("lambda = 10", 10)):
    w, b = 0.0, 0.0
    for i in range(2001):
        if i in (0, 10, 100, 1000, 2000):
            mse = sum((w * x + b - y) ** 2 for x, y in zip(xs, ys)) / len(xs)
            print(f"{name} | step {i} | training MSE {mse:.6f}")
        w, b = step(w, b, list(xs), list(ys), lam, 0.05)
"""


def only_step(code):
    """Keep imports and the step function; drop anything else the model added."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None
    keep = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))
            or (isinstance(n, ast.FunctionDef) and n.name == "step")]
    if not any(isinstance(n, ast.FunctionDef) for n in keep):
        return None
    return ast.unparse(ast.Module(body=keep, type_ignores=[]))


def converged(losses):
    return (len(losses) == 5 and losses[-1] < losses[0]
            and abs(losses[-1] - losses[-2]) <= max(0.01 * losses[-2], 1e-6))


rows = []
for i in range(10):
    code = strip_markdown_fences(generate_code(TASK)[0])
    fn = only_step(code)
    result = run_code_in_sandbox(fn + "\n" + HARNESS, timeout=60) if fn else {"exit_code": 1, "output": "no step()"}
    out = result["output"]
    fits = [[float(v) for v in re.findall(rf"^{name} \| step \d+ \| training MSE ([\d.]+)$", out, re.M)]
            for name in ("no penalty", "lambda = 10")]
    comparable = result["exit_code"] == 0 and all(converged(f) for f in fits)
    verdict = analyze_result(HYPOTHESIS, EXPECTED, out)["verdict"] if comparable else None
    rows.append({"run": i + 1, "comparable": comparable, "verdict": verdict, "code": code, "output": out})
    print(i + 1, "comparable" if comparable else "NOT COMPARABLE", verdict, flush=True)
    with open("tests/debug_template_l2_results.json", "w") as f:
        json.dump(rows, f, indent=2)

n = sum(r["comparable"] for r in rows)
match = sum(r["verdict"] == "refutes" for r in rows)
print("comparable:", n, "MATCH:", match, "MISS:", n - match, "DECISION:", "ADOPT" if n >= 5 else "REJECT")
