"""Decision rule (committed before the first run): adopt the Coder SHARED-SETUP rule only if
NEW violations <= OLD violations - 4 (15 scripts per arm) AND NEW syntax failures <= OLD + 1
AND the rule was inserted in all 15 NEW calls (else VOID). A violation = a function that calls
random.* and has >= 2 call sites outside itself (static check; the run 4 pattern: random start
drawn inside a fit function called once per condition). Choices delegated to Claude in session.
Limits: static call sites, not runtime calls; a data generator called twice is also flagged; no
sandbox run, so a script avoiding the pattern may still be wrong in other ways; one model,
temperature 0.7, n=15 per arm.
Run from the repo root:
  python -m tests.debug_coder_shared_setup --selftest
  python -m tests.debug_coder_shared_setup 2>&1 | tee tests/debug_coder_shared_setup_run_$(date +%Y%m%dT%H%M%S).txt
"""
import ast
import sys
from unittest.mock import patch

import ollama
import agents.coder.coder_agent as ca

TASKS = [
    ("l2_weight", "Simulate 10 steps of gradient descent for a simple linear regression task with and without L2 regularization. Use synthetic data with one feature and one target variable. Initialize weights randomly and set a small learning rate. Print the magnitude of the weights at each step for both runs."),
    ("batch", "Using only Python's standard library, simulate 100 steps of gradient descent for a simple linear regression model using both batch sizes (4 and 64) with the same learning rate. Print the average loss per step for each batch size after 100 steps."),
    ("l2_penalty", "Using only Python's standard library, implement simple linear regression on synthetic data. Fit the model twice: once with an L2 penalty of lambda = 10 and once without any penalty. Print the final mean squared error (MSE) for both models."),
]
N = 5
ANCHOR = "- OUTPUT SIZE:"
RULE = ("- SHARED SETUP: if the script fits or runs more than one condition for comparison (for "
        "example with and without a penalty, or two learning rates), create the synthetic data AND "
        "the initial parameter values ONCE at the top level, before any condition runs, and pass "
        "the same values (copies) to every condition. Never draw random numbers inside the "
        "function that runs a condition.\n")


def violations(code):
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None
    funcs = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            if any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                   and isinstance(n.func.value, ast.Name) and n.func.value.id == "random"
                   for n in ast.walk(node)):
                funcs[node.name] = node
    bad = []
    for name, fn in funcs.items():
        inside = {id(n) for n in ast.walk(fn)}
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                 and n.func.id == name and id(n) not in inside]
        if len(calls) >= 2:
            bad.append(name)
    return bad


def selftest():
    bad = "import random\ndef fit(x, y):\n    w = random.uniform(-1, 1)\n    return w\na = fit(1, 2)\nb = fit(1, 2)\n"
    good = "import random\nw0 = random.uniform(-1, 1)\ndef fit(x, y, w):\n    return w\na = fit(1, 2, w0)\nb = fit(1, 2, w0)\n"
    once = "import random\ndef make():\n    return [random.random()]\nd = make()\n"
    assert violations(bad) == ["fit"], violations(bad)
    assert violations(good) == [], violations(good)
    assert violations(once) == [], violations(once)
    assert violations("def f(:\n") is None
    print("selftest ok")


applied = {"n": 0}


def run_arm(label, rule):
    real = ollama.generate

    def gen(**kw):
        if rule:
            new = kw["prompt"].replace(ANCHOR, rule + ANCHOR, 1)
            applied["n"] += new != kw["prompt"]
            kw["prompt"] = new
        return real(**kw)

    st = {"viol": 0, "syntax": 0, "by_task": {}}
    saved = []
    with patch.object(ca.ollama, "generate", gen):
        for name, task in TASKS:
            st["by_task"][name] = 0
            for i in range(N):
                raw, _ = ca.generate_code(task)
                code = ca.strip_markdown_fences(raw)
                v = violations(code)
                if v is None:
                    st["syntax"] += 1
                    print(f"{label} {name} run {i+1}: SYNTAX FAIL", flush=True)
                else:
                    st["viol"] += bool(v)
                    st["by_task"][name] += bool(v)
                    print(f"{label} {name} run {i+1}: violation={bool(v)} funcs={v}", flush=True)
                saved.append(f"##### {label} {name} run {i+1}\n{code}\n")
    open(f"tests/debug_coder_shared_setup_scripts_{label}.txt", "w").write("\n".join(saved))
    print(f"=== {label}: violations {st['viol']}/{N*len(TASKS)} | syntax failures {st['syntax']} | by task {st['by_task']} ===\n", flush=True)
    return st


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
        sys.exit(0)
    prompt_probe = []
    with patch.object(ca.ollama, "generate", lambda **kw: prompt_probe.append(kw["prompt"]) or {"response": "", "prompt_eval_count": 0, "eval_count": 0}):
        ca.generate_code("probe")
    assert prompt_probe and prompt_probe[0].count(ANCHOR) == 1, "anchor not found exactly once in the Coder prompt"
    old = run_arm("OLD", "")
    new = run_arm("NEW", RULE)
    total = N * len(TASKS)
    print(f"rule inserted in {applied['n']} of {total} NEW calls")
    print("DECISION: adopt only if NEW violations <= OLD violations - 4 AND NEW syntax failures <= OLD + 1")
    print("OLD", old["viol"], old["syntax"], "NEW", new["viol"], new["syntax"])
    if applied["n"] != total:
        print("RESULT: VOID (rule not inserted in every NEW call)")
    else:
        ok = new["viol"] <= old["viol"] - 4 and new["syntax"] <= old["syntax"] + 1
        print("RESULT:", "ADOPT" if ok else "NOT ADOPTED")
