"""Build the blinded Critic scoring sheet (see benchmark/critic_scoring_rubric.md).
Run from the repo root: python -m benchmark.make_critic_sheet
"""
import ast, json, os, random, re
from agents.output_utils import cap_output

LOGS = [
    ("run1", "benchmark/run_log_v2_20261110T161503.txt"),
    ("run2", "benchmark/run_log_v2_20261110T163543.txt"),
    ("run3", "benchmark/run_log_v2_20261110T172828.txt"),
    ("run4", "benchmark/run_log_v2_20261213T183535.txt"),  # full local log, not the trimmed copy
]
OUT = os.path.expanduser("~/kepler_critic_scoring")
SEED = 20261214


def between(text, start, end):
    i = text.index(start) + len(start)
    return text[i:text.index(end, i)].strip("\n")


def line_after(block, marker):
    return block.split(marker, 1)[1].split("\n", 1)[0]


rows = []
for run, path in LOGS:
    text = open(path).read()
    for q in text.split("=== PLANTED QUESTION: ")[1:]:
        qid = q.split(" ", 1)[0]
        task = between(q, "Task description:", "Expected outcome:").strip()
        parts = re.split(r"\n=== Attempt (\d+) ===\n", q)
        for k in range(1, len(parts), 2):
            attempt, block = int(parts[k]), parts[k + 1]
            verdict = ast.literal_eval(line_after(block, "--- CRITIC VERDICT ---\n"))
            if verdict["reason"].startswith("Non-zero exit code"):
                continue
            code = between(block, "--- CODE ---\n", "\n--- SANDBOX RESULT ---")
            sandbox = ast.literal_eval(line_after(block, "--- SANDBOX RESULT ---\n"))
            rows.append({"run": run, "question": qid, "attempt": attempt, "task": task,
                         "code": code, "output": cap_output(sandbox.get("output", "")),
                         "passed": bool(verdict["passed"]), "reason": verdict["reason"]})

assert len(rows) == 18, f"expected 18 adherence verdicts, got {len(rows)}"
random.Random(SEED).shuffle(rows)
os.makedirs(OUT, exist_ok=True)

with open(os.path.join(OUT, "critic_sheet.md"), "w") as f:
    f.write("# Critic scoring sheet (blind)\n\nFill in A and B for every row. Do not open critic_key.json until done.\n\n")
    for n, r in enumerate(rows, 1):
        f.write(f"## Row {n}\n\n### Task\n\n{r['task']}\n\n### Code\n\n~~~~python\n{r['code']}\n~~~~\n\n")
        f.write(f"### Output (capped at 24000 chars)\n\n~~~~\n{r['output']}\n~~~~\n\n")
        f.write("A (ADHERES / DOES NOT ADHERE / UNCLEAR): \n\nB (FLAW / NO FLAW / UNCLEAR): \n\nNotes: \n\n---\n\n")

key = [{"row": n, **{k: r[k] for k in ("run", "question", "attempt", "passed", "reason")}}
       for n, r in enumerate(rows, 1)]
json.dump(key, open(os.path.join(OUT, "critic_key.json"), "w"), indent=2)
print("rows:", len(rows), "| written to", OUT)
