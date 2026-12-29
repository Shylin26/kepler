"""Rule: if the question states lambda = N, the code must bind a lambda-like name to N."""
from agents.coder.stated_numbers_check import check_stated_lambda

Q = "Does a large L2 penalty (lambda = 10) lower the training MSE?"
cases = [
    (Q, "lambda_ = 10", "ok"),
    (Q, "lam = 10.0", "ok"),
    (Q, "def fit(x, lam=0.0): pass\nfit(1, lam=10)", "ok"),
    (Q, "def fit(x, l2_lambda): pass\nfit(1, 10)", "ok"),
    (Q, "for lam in [0, 10]: pass", "ok"),
    (Q, "lambda_ = 0.1\nfor i in range(10): pass", "missing"),
    (Q, "epochs = 10", "missing"),
    ("Does batch size matter?", "lam = 10", "not_stated"),
    (Q, "def f(:", "unparsed"),
]
failed = [(code, want, check_stated_lambda(q, code))
          for q, code, want in cases if check_stated_lambda(q, code) != want]
assert not failed, failed
print("PASS")
