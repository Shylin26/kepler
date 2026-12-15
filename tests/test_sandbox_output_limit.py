"""Decision rule (committed before the executor change): the sandbox must stop a
script whose output exceeds 500,000 chars, return exit_code -3 with the output cut
to head 50,000 + tail 50,000 chars, and leave normal and repeated-line behavior
unchanged. Adopt the change only if all 4 cases PASS.
Run from the repo root: python -m tests.test_sandbox_output_limit
Before the change, P1 and P4 are expected to FAIL; P2 and P3 must PASS, or the
test itself is wrong."""
import time
from execution.sandbox.executor import run_code_in_sandbox

KEEP = 100_000   # returned output after a size kill: head 50k + tail 50k
SLACK = 500      # room for the marker line

CASES = [
    ("P1 million distinct lines", "for i in range(1000000):\n    print('step', i, 'loss', i * 0.5)\n", -3),
    ("P2 500 normal lines", "for i in range(500):\n    print('line', i)\n", 0),
    ("P3 same line repeated", "while True:\n    print('same line')\n", -2),
    ("P4 one 2M-char burst then exit", "print('y' * 2000000)\n", -3),
]

fails = 0
for name, code, want in CASES:
    t = time.monotonic()
    r = run_code_in_sandbox(code, timeout=30)
    secs = time.monotonic() - t
    out = r["output"]
    ok = r["exit_code"] == want
    if want == -3:
        ok = ok and secs < 10 and len(out) <= KEEP + SLACK
    if want == 0:
        ok = ok and "line 499" in out
    fails += not ok
    print(f"{name}: exit={r['exit_code']} (want {want}) chars={len(out)} secs={secs:.1f} -> {'PASS' if ok else 'FAIL'}", flush=True)
print("DECISION: adopt only if all 4 PASS; failing cases:", fails)
