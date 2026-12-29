"""Decision rule, committed before running. 10 scripts per arm, same task text.
ADOPT only if NEW has >= 8 "ok" (stated_lambda), NEW ok - OLD ok >= 6,
and NEW exit-0 count >= OLD exit-0 count - 2."""
import json

from agents.coder.coder_agent import check_syntax, generate_code, strip_markdown_fences
from agents.coder.stated_numbers_check import check_stated_lambda
from execution.sandbox.executor import run_code_in_sandbox

with open("benchmark/results_20261229T121703Z.json") as f:
    TASK = json.load(f)[0]["planner_task_description"]
QUESTION = ("Does adding a large L2 penalty (lambda = 10) lower the final training MSE compared to "
            "no penalty, when fitting simple linear regression to the same data?")
ARMS = {"OLD": TASK,
        "NEW": f"{TASK}\n\nOriginal research question (use every number it states):\n{QUESTION}"}

rows = []
for i in range(10):
    for arm, prompt in ARMS.items():  # alternate arms so both see the same machine conditions
        code = strip_markdown_fences(generate_code(prompt)[0])
        exit_code = run_code_in_sandbox(code, timeout=60)["exit_code"] if check_syntax(code)["valid"] else 1
        flag = check_stated_lambda(QUESTION, code)
        rows.append({"arm": arm, "run": i + 1, "flag": flag, "exit_code": exit_code, "code": code})
        print(arm, i + 1, flag, exit_code, flush=True)
        with open("tests/debug_coder_research_question_results.json", "w") as f:
            json.dump(rows, f, indent=2)

ok = {a: sum(r["flag"] == "ok" for r in rows if r["arm"] == a) for a in ARMS}
ran = {a: sum(r["exit_code"] == 0 for r in rows if r["arm"] == a) for a in ARMS}
adopt = ok["NEW"] >= 8 and ok["NEW"] - ok["OLD"] >= 6 and ran["NEW"] >= ran["OLD"] - 2
print("ok:", ok, "exit0:", ran, "DECISION:", "ADOPT" if adopt else "REJECT")
