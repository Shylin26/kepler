"""Decision rule (committed before wiring into run_loop): check_shared_setup must agree with check_v2
on every one of the 70 saved scripts from the two Coder shared-setup tests, return [] on clean code
and None on code that does not parse. Soft check: it records flags, it does not block."""
from agents.coder.shared_setup_check import check_shared_setup
from tests.rescore_shared_setup import load
from tests.rescore_shared_setup_v2 import check_v2

files = ["tests/debug_coder_shared_setup_scripts_OLD.txt", "tests/debug_coder_shared_setup_scripts_NEW.txt",
         "tests/debug_coder_shared_setup_v2_scripts_OLD.txt", "tests/debug_coder_shared_setup_v2_scripts_NEW.txt"]
total = flagged = 0
for path in files:
    for key, code in load(path).items():
        total += 1
        assert check_shared_setup(code) == check_v2(code), key
        flagged += bool(check_shared_setup(code))
assert total == 70, total
assert check_shared_setup("x = 1\nprint(x)\n") == []
assert check_shared_setup("def f(:\n") is None
two = "import random\ndef fit():\n    return random.gauss(0, 1)\na = fit()\nb = fit()\n"
assert check_shared_setup(two) == [("fit", "random-in-function")], check_shared_setup(two)
print(f"PASS: agrees with check_v2 on {total} saved scripts ({flagged} flagged); clean, syntax and random-in-function cases")
