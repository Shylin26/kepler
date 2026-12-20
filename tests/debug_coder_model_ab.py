"""Decision rule (committed before the first run): is a larger Coder model worth using?
OLD = qwen2.5-coder:7b, NEW = qwen2.5-coder:14b, same Coder prompt, 5 tasks x 3 scripts per arm
(15 per arm), sequential, each script run once in the real sandbox. Adopt the 14B for the Coder
only if NEW first-attempt exit-0 scripts >= OLD + 5 (out of 15) AND NEW shared-start violations
(tests/rescore_shared_setup_v2.py, imported unchanged) <= OLD violations. Sample size, tasks and
threshold delegated to Claude in session; chosen high on purpose because earlier prompt
experiments at n = 15-20 were within noise.
Limits: exit 0 is not a correct experiment; one temperature (0.7), one larger model; n = 15 per arm
detects only a large gap; the 14B is slower, so runtime is long; the Coder prompt asks num_ctx 32768,
which may raise memory use. Saves each script and result to disk as it goes.
Run from the repo root (needs Ollama with both models and Docker):
  python -m tests.debug_coder_model_ab --selftest
  caffeinate -i python -m tests.debug_coder_model_ab 2>&1 | tee tests/debug_coder_model_ab_run_$(date +%Y%m%dT%H%M%S).txt
"""
import json
import sys
import time

import agents.coder.coder_agent as ca
from execution.sandbox.executor import run_code_in_sandbox
from tests.debug_coder_shared_setup import TASKS as SETUP_TASKS
from tests.debug_coder_shared_setup_v2 import LR_TASK
from tests.rescore_shared_setup_v2 import check_v2

ZERO_INIT_TASK = ("Using only Python's standard library, simulate one epoch of training for a simple 2-layer "
                  "neural network with ReLU activation on a synthetic dataset. Initialize weights either to "
                  "small random values or all zeros, and propagate the loss through both initializations. "
                  "Print the final output (e.g., last layer activations) for comparison.")
TASKS = SETUP_TASKS + [("lr", LR_TASK), ("zero_init", ZERO_INIT_TASK)]
MODELS = [("OLD", "qwen2.5-coder:7b"), ("NEW", "qwen2.5-coder:14b")]
N = 3
OUT = "tests/debug_coder_model_ab_results.json"


def selftest():
    assert len(TASKS) == 5 and [m for _, m in MODELS] == ["qwen2.5-coder:7b", "qwen2.5-coder:14b"]
    assert check_v2("def f(:\n") is None
    print("selftest ok")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
        sys.exit(0)
    results = []
    for arm, model in MODELS:
        for name, task in TASKS:
            for i in range(N):
                t = time.monotonic()
                raw, cost = ca.generate_code(task, model=model)
                gen_s = time.monotonic() - t
                code = ca.strip_markdown_fences(raw)
                syn = ca.check_syntax(code)
                if syn["valid"]:
                    sb = run_code_in_sandbox(code, timeout=60)
                    exit_code, out_chars = sb["exit_code"], sb.get("output_chars_total", len(sb["output"]))
                else:
                    exit_code, out_chars = "syntax", 0
                viol = check_v2(code)
                row = {"arm": arm, "model": model, "task": name, "run": i + 1, "gen_seconds": round(gen_s, 1),
                       "exit_code": exit_code, "output_chars": out_chars,
                       "violation": None if viol is None else bool(viol), "code": code}
                results.append(row)
                json.dump(results, open(OUT, "w"), indent=1)
                print(f"{arm} {name} run {i+1}: gen {gen_s:.0f}s exit={exit_code} violation={row['violation']}", flush=True)
    summary = {}
    for arm, _ in MODELS:
        rows = [r for r in results if r["arm"] == arm]
        summary[arm] = (sum(r["exit_code"] == 0 for r in rows), sum(bool(r["violation"]) for r in rows), len(rows))
        print(f"=== {arm}: exit 0 {summary[arm][0]}/{summary[arm][2]} | shared-start violations {summary[arm][1]} ===")
    ok = summary["NEW"][0] >= summary["OLD"][0] + 5 and summary["NEW"][1] <= summary["OLD"][1]
    print("DECISION: adopt the 14B only if NEW exit 0 >= OLD + 5 AND NEW violations <= OLD violations")
    print("RESULT:", "ADOPT" if ok else "NOT ADOPTED", "(exit 0 is not a correct experiment; n = 15 per arm)")
