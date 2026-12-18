"""Decision rule (committed before counting): extend the shared-setup metric of
tests/rescore_shared_setup.py (imported unchanged) with violation (c): two or more top-level
assignments to the same name whose right side calls random.* other than
sample/shuffle/choice/choices/randrange/randint/seed (e.g. theta = [random.random()] once per
condition). Reason: NEW batch run 1 (tests/debug_coder_shared_setup_v2_scripts_NEW.txt) repeats
the loop body at top level, draws theta twice, and passed the earlier check. Sanity gate: the
extended metric must flag that script and must reproduce the 8 hand labels of the earlier
metric, else VOID. Re-scores all 70 saved scripts (30 + 40) and lists every script where the
earlier and extended metrics disagree. Result is INFORMATIONAL (designed after reading
scripts; adoption needs a fresh run). Limits: static; names assigned in loops or functions
are not covered by (c); randint for initial values is missed.
Run from the repo root:
  python -m tests.rescore_shared_setup_v2 --selftest
  python -m tests.rescore_shared_setup_v2 2>&1 | tee tests/rescore_shared_setup_v2_run_$(date +%Y%m%dT%H%M%S).txt
"""
import ast
import re
import sys

from tests.rescore_shared_setup import check as check_v1, load, HAND, INDEX_FUNCS


def top_level_repeat_draws(code):
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None
    counts = {}
    for n in tree.body:
        if isinstance(n, ast.Assign):
            draws = any(isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)
                        and isinstance(c.func.value, ast.Name) and c.func.value.id == "random"
                        and c.func.attr not in INDEX_FUNCS for c in ast.walk(n.value))
            if draws:
                for t in n.targets:
                    if isinstance(t, ast.Name):
                        counts[t.id] = counts.get(t.id, 0) + 1
    return [name for name, k in counts.items() if k >= 2]


def check_v2(code):
    a = check_v1(code)
    if a is None:
        return None
    b = top_level_repeat_draws(code)
    return a + [(name, "repeated-top-level-draw") for name in b]


def selftest():
    two = "import random\ntheta = [random.random()]\nx = 1\ntheta = [random.random()]\n"
    assert check_v2(two) == [("theta", "repeated-top-level-draw")], check_v2(two)
    once = "import random\ntheta = [random.random()]\n"
    assert check_v2(once) == [], check_v2(once)
    idx = "import random\ni = random.sample(range(5), 2)\ni = random.sample(range(5), 2)\n"
    assert check_v2(idx) == [], check_v2(idx)
    assert check_v2("def f(:\n") is None
    new_v2 = load("tests/debug_coder_shared_setup_v2_scripts_NEW.txt")
    assert check_v2(new_v2[("NEW", "batch", 1)]), "gate: NEW batch run 1 must be flagged"
    new_v1 = load("tests/debug_coder_shared_setup_scripts_NEW.txt")
    bad = [(k, bool(check_v2(new_v1[k])), v) for k, v in HAND.items() if bool(check_v2(new_v1[k])) != v]
    assert not bad, ("extended metric disagrees with earlier hand labels", bad)
    print("selftest ok (synthetic cases, NEW batch run 1 flagged, 8 earlier hand labels kept)")


if __name__ == "__main__":
    selftest()
    if "--selftest" in sys.argv:
        sys.exit(0)
    files = [("test1", "OLD", "tests/debug_coder_shared_setup_scripts_OLD.txt"),
             ("test1", "NEW", "tests/debug_coder_shared_setup_scripts_NEW.txt"),
             ("test2", "OLD", "tests/debug_coder_shared_setup_v2_scripts_OLD.txt"),
             ("test2", "NEW", "tests/debug_coder_shared_setup_v2_scripts_NEW.txt")]
    total = 0
    for test, arm, path in files:
        scripts = load(path)
        old = new = syn = 0
        for key in sorted(scripts, key=lambda k: (k[1], k[2])):
            a, b = check_v1(scripts[key]), check_v2(scripts[key])
            total += 1
            if b is None:
                syn += 1
                print(f"{test} {key}: SYNTAX FAIL")
                continue
            old += bool(a)
            new += bool(b)
            if bool(a) != bool(b):
                print(f"{test} {key}: earlier={bool(a)} extended={bool(b)} {b}")
        print(f"=== {test} {arm}: scripts {len(scripts)} | earlier metric {old} | extended {new} | syntax failures {syn} ===")
    print("scripts scored:", total)
