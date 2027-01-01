"""Rule: if the question states batch sizes, the code must bind batch-like names to all of them."""
from agents.coder.stated_numbers_check import check_stated_batch_size

Q = "Is the loss std lower with batch size 64 than with batch size 4?"
cases = [
    (Q, "for batch_size in [4, 64]: pass", "ok"),
    (Q, "batch_sizes = (4, 64)", "ok"),
    (Q, "def run(batch_size): pass\nrun(4)\nrun(64)", "ok"),
    (Q, "def run(x, batch_size=4): pass\nrun(1, batch_size=64)", "ok"),
    (Q, "for batch_size in [10, 100]: pass", "missing"),
    (Q, "batch_size = 64\nfor i in range(4): pass", "missing"),
    ("Does a large penalty help?", "batch_size = 4", "not_stated"),
    (Q, "def f(:", "unparsed"),
]
failed = [(code, want, check_stated_batch_size(q, code))
          for q, code, want in cases if check_stated_batch_size(q, code) != want]
assert not failed, failed
print("PASS")
