"""Decision rule, committed before running. 10 retries per arm; NEW omits the failing code.
ADOPT only if NEW has >= 7 exit-0 scripts and NEW exit-0 - OLD exit-0 >= 4."""
import json
import re

from agents.coder.coder_agent import check_syntax, generate_code, strip_markdown_fences
from execution.sandbox.executor import run_code_in_sandbox
from run_loop import build_retry_prompt

with open("benchmark/results_20261229T133108Z.json") as f:
    saved = json.load(f)[0]
with open("benchmark/run_log_v2_20261229T185730.txt") as f:
    FAILED = re.search(r"--- CODE ---\n(.*?)\n--- SANDBOX RESULT ---", f.read(), re.S).group(1)
QUESTION = ("Does adding a large L2 penalty (lambda = 10) lower the final training MSE compared to "
            "no penalty, when fitting simple linear regression to the same data?")
task = f"{saved['planner_task_description']}\n\nOriginal research question (use every number it states):\n{QUESTION}"
old = build_retry_prompt(task, FAILED, saved["critic_history"][0]["reason"])
NEW = (f"{task}\n\nA previous script for this task failed with this error:\n"
       f"{saved['critic_history'][0]['reason']}\n\nWrite a new script that does not cause this error.")
ARMS = {"OLD": old, "NEW": NEW}

rows = []
for i in range(10):
    for arm, prompt in ARMS.items():
        code = strip_markdown_fences(generate_code(prompt)[0])
        exit_code = run_code_in_sandbox(code, timeout=60)["exit_code"] if check_syntax(code)["valid"] else 1
        same = code.strip() == FAILED.strip()
        rows.append({"arm": arm, "run": i + 1, "exit_code": exit_code, "same_as_failed": same, "code": code})
        print(arm, i + 1, "exit", exit_code, "same" if same else "changed", flush=True)
        with open("tests/debug_retry_without_code_results.json", "w") as f:
            json.dump(rows, f, indent=2)

ran = {a: sum(r["exit_code"] == 0 for r in rows if r["arm"] == a) for a in ARMS}
same = {a: sum(r["same_as_failed"] for r in rows if r["arm"] == a) for a in ARMS}
adopt = ran["NEW"] >= 7 and ran["NEW"] - ran["OLD"] >= 4
print("exit0:", ran, "same_as_failed:", same, "DECISION:", "ADOPT" if adopt else "REJECT")
