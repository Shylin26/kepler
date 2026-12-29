"""Rule: nan/inf lines (whole words) are a runaway after 15 repeats; any other identical
line only after 10,000 repeats."""
from execution.sandbox.executor import _check_for_runaway


def flagged(line, n):
    return _check_for_runaway("\n".join([line] * n))["runaway"]


cases = [
    ("loss = 0.0100", 15, False),
    ("loss = 0.0100", 1000, False),
    ("loss = 0.0100", 10000, True),
    ("loss: nan", 15, True),
    ("loss = inf", 15, True),
    ("loss = -inf", 15, True),
    ("info: inference step done", 15, False),
]
failed = [(line, n, want) for line, n, want in cases if flagged(line, n) != want]
assert not failed, failed
print("PASS")
