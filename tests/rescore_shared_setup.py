"""Decision rule (committed before counting): re-score the 30 saved scripts from
tests/debug_coder_shared_setup.py with a refined metric. Violation = a function with >= 2
call sites outside itself that (a) calls random.* other than sample/shuffle/choice/choices/
randrange/randint/seed (draws values, e.g. initial parameters), or (b) assigns to a subscript
of a module-level name that is not a parameter or local of the function (in-place mutation
that carries state across conditions). Sanity gate: the metric must reproduce Claude's hand
labels on the 8 NEW scripts read earlier, else VOID. Result is INFORMATIONAL: the metric was
designed after reading those scripts and this re-uses the same data, so adoption of the
Coder rule needs a fresh run under this metric. Threshold as before: NEW <= OLD - 4 and
NEW syntax failures <= OLD + 1. Limits: static call sites; randint used for initial values
is missed; .append/global mutation not caught; hand labels and metric are not independent.
Run from the repo root:
  python -m tests.rescore_shared_setup --selftest
  python -m tests.rescore_shared_setup 2>&1 | tee tests/rescore_shared_setup_run_$(date +%Y%m%dT%H%M%S).txt
"""
import ast
import re
import sys

INDEX_FUNCS = {"sample", "shuffle", "choice", "choices", "randrange", "randint", "seed"}
HAND = {("NEW", "batch", 1): False, ("NEW", "batch", 2): False, ("NEW", "batch", 5): True,
        ("NEW", "l2_penalty", 1): True, ("NEW", "l2_penalty", 2): False,
        ("NEW", "l2_penalty", 3): False, ("NEW", "l2_penalty", 4): False,
        ("NEW", "l2_penalty", 5): True}
N = 5
TASKS = ["l2_weight", "batch", "l2_penalty"]


def names_assigned(t):
    if isinstance(t, ast.Name):
        return {t.id}
    if isinstance(t, (ast.Tuple, ast.List)):
        return set().union(*[names_assigned(x) for x in t.elts]) if t.elts else set()
    return set()


def check(code):
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None
    module_names = set()
    for n in tree.body:
        if isinstance(n, ast.Assign):
            for t in n.targets:
                module_names |= names_assigned(t)
    found = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        inside = {id(n) for n in ast.walk(fn)}
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                 and n.func.id == fn.name and id(n) not in inside]
        if len(calls) < 2:
            continue
        local = {a.arg for a in fn.args.args + fn.args.kwonlyargs}
        for n in ast.walk(fn):
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    local |= names_assigned(t)
        if any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
               and isinstance(n.func.value, ast.Name) and n.func.value.id == "random"
               and n.func.attr not in INDEX_FUNCS for n in ast.walk(fn)):
            found.append((fn.name, "random-in-function"))
        for n in ast.walk(fn):
            targets = [n.target] if isinstance(n, ast.AugAssign) else (n.targets if isinstance(n, ast.Assign) else [])
            if any(isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name)
                   and t.value.id in module_names and t.value.id not in local for t in targets):
                found.append((fn.name, "module-level-mutation"))
                break
    return found


def load(path):
    parts = re.split(r"^##### (OLD|NEW) (\w+) run (\d+)\n", open(path).read(), flags=re.M)
    return {(parts[k], parts[k + 1], int(parts[k + 2])): parts[k + 3] for k in range(1, len(parts), 4)}


def selftest():
    two = "\na = f(1)\nb = f(2)\n"
    assert check("import random\ndef f(x):\n    return random.gauss(0, 1)" + two) == [("f", "random-in-function")]
    assert check("import random\ndef f(x):\n    return random.gauss(0, 1)\na = f(1)\n") == []
    assert check("import random\ndef f(n):\n    return random.sample(range(10), n)" + two) == []
    assert check("w = [0.0]\ndef f(x):\n    w[0] -= x" + two) == [("f", "module-level-mutation")]
    assert check("def f(w):\n    w[0] -= 1" + "\na = f([0])\nb = f([0])\n") == []
    assert check("w = [0.0]\ndef f(x):\n    w = [0.0]\n    w[0] -= x" + two) == []
    assert check("def f(:\n") is None
    scripts = load("tests/debug_coder_shared_setup_scripts_NEW.txt")
    bad = [(k, bool(check(scripts[k])), v) for k, v in HAND.items() if bool(check(scripts[k])) != v]
    assert not bad, ("metric disagrees with hand labels", bad)
    print("selftest ok (synthetic cases and 8 hand labels)")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
        sys.exit(0)
    selftest()
    from tests.debug_coder_shared_setup import violations as old_metric
    res = {}
    for arm in ("OLD", "NEW"):
        s = load(f"tests/debug_coder_shared_setup_scripts_{arm}.txt")
        assert len(s) == N * len(TASKS), (arm, len(s))
        viol = syn = old = 0
        by = {}
        for task in TASKS:
            by[task] = 0
            for i in range(1, N + 1):
                r = check(s[(arm, task, i)])
                o = old_metric(s[(arm, task, i)])
                old += bool(o)
                if r is None:
                    syn += 1
                    print(f"{arm} {task} run {i}: SYNTAX FAIL")
                    continue
                viol += bool(r)
                by[task] += bool(r)
                print(f"{arm} {task} run {i}: violation={bool(r)} {r} (old metric: {bool(o)})")
        res[arm] = (viol, syn)
        print(f"=== {arm}: new metric {viol}/15 | syntax failures {syn} | by task {by} | old metric {old}/15 ===\n")
    print("DECISION (informational): NEW <= OLD - 4 AND NEW syntax failures <= OLD + 1")
    ok = res["NEW"][0] <= res["OLD"][0] - 4 and res["NEW"][1] <= res["OLD"][1] + 1
    print("OLD", res["OLD"], "NEW", res["NEW"], "->", "WOULD ADOPT" if ok else "WOULD NOT ADOPT",
          "(a fresh run is needed before adoption either way)")
