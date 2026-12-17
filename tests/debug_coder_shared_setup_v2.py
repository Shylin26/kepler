"""Decision rule (committed before the first run): fresh adoption test of the Coder
SHARED-SETUP rule under the refined metric (tests/rescore_shared_setup.py, imported unchanged).
4 tasks x 5 scripts per arm = 20 per arm. Adopt only if NEW violations <= OLD violations - 3
AND NEW syntax failures <= OLD + 1 AND the rule was inserted in all 20 NEW calls (else VOID).
Rule text, anchor and 3 of the 4 tasks are imported from tests/debug_coder_shared_setup.py;
the 4th task is an OLD-arm Planner plan from tests/debug_planner_lr.py's run. Sample size and
threshold delegated to Claude in session (judgment calls; the earlier 15-script samples gave a
gap of 3 under this metric, so this is not far above noise).
Limits: static metric (no sandbox run), a passing script may still be wrong elsewhere; one
model, temperature 0.7; four tasks; n=20 per arm.
Run from the repo root:
  python -m tests.debug_coder_shared_setup_v2 --selftest
  python -m tests.debug_coder_shared_setup_v2 2>&1 | tee tests/debug_coder_shared_setup_v2_run_$(date +%Y%m%dT%H%M%S).txt
"""
import sys
from unittest.mock import patch

import ollama
import agents.coder.coder_agent as ca
from tests.debug_coder_shared_setup import ANCHOR, RULE, TASKS as OLD_TASKS
from tests.rescore_shared_setup import check

LR_TASK = ("Using only Python's standard library, simulate 10 epochs of stochastic gradient descent "
           "(SGD) for a linear regression model trained on synthetic data once with a well-tuned "
           "learning rate and once with an extremely high learning rate. Print the average loss per "
           "epoch for both settings.")
TASKS = OLD_TASKS + [("lr", LR_TASK)]
N = 5


def probe_anchor():
    seen = []
    stub = lambda **kw: seen.append(kw["prompt"]) or {"response": "", "prompt_eval_count": 0, "eval_count": 0}
    with patch.object(ca.ollama, "generate", stub):
        ca.generate_code("probe")
    assert seen and seen[0].count(ANCHOR) == 1, "anchor not found exactly once in the Coder prompt"


def selftest():
    assert len(TASKS) == 4 and len(RULE) > 100
    probe_anchor()
    bad = "import random\ndef f():\n    return random.gauss(0, 1)\na = f()\nb = f()\n"
    assert check(bad) == [("f", "random-in-function")]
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
                r = check(code)
                if r is None:
                    st["syntax"] += 1
                    print(f"{label} {name} run {i+1}: SYNTAX FAIL", flush=True)
                else:
                    st["viol"] += bool(r)
                    st["by_task"][name] += bool(r)
                    print(f"{label} {name} run {i+1}: violation={bool(r)} {r}", flush=True)
                saved.append(f"##### {label} {name} run {i+1}\n{code}\n")
    open(f"tests/debug_coder_shared_setup_v2_scripts_{label}.txt", "w").write("\n".join(saved))
    print(f"=== {label}: violations {st['viol']}/{N*len(TASKS)} | syntax failures {st['syntax']} | by task {st['by_task']} ===\n", flush=True)
    return st


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
        sys.exit(0)
    probe_anchor()
    old = run_arm("OLD", "")
    new = run_arm("NEW", RULE)
    total = N * len(TASKS)
    print(f"rule inserted in {applied['n']} of {total} NEW calls")
    print("DECISION: adopt only if NEW violations <= OLD violations - 3 AND NEW syntax failures <= OLD + 1")
    print("OLD", old["viol"], old["syntax"], "NEW", new["viol"], new["syntax"])
    if applied["n"] != total:
        print("RESULT: VOID (rule not inserted in every NEW call)")
    else:
        ok = new["viol"] <= old["viol"] - 3 and new["syntax"] <= old["syntax"] + 1
        print("RESULT:", "ADOPT" if ok else "NOT ADOPTED")
