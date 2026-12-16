"""Decision rule (committed before the first run): adopt the SHARED-SETUP rule only if
NEW fully-concrete plans >= OLD fully-concrete plans + 6 (out of 20 per arm) AND NEW
parse failures <= OLD parse failures + 1, AND the rule was inserted in all 20 NEW calls.
A plan is fully concrete if its task_description (a) says the conditions use the same
data, (b) says they use the same initial/starting values, and (c) contains every number
that appears in the research question. Choices delegated to Claude in session.
Limits: regex on text, not on generated code; bundles two changes (shared setup and
stated numbers); n=20 per arm, one model; a spec saying "same" does not prove the
Coder's code does it. Test B (code level) is separate and not part of this decision.
Run from the repo root:
  python -m tests.debug_planner_shared_setup --selftest     (no Ollama)
  python -m tests.debug_planner_shared_setup 2>&1 | tee tests/debug_planner_shared_setup_run_$(date +%Y%m%dT%H%M%S).txt
"""
import re
import sys
from unittest.mock import patch

import ollama
import agents.planner.planner_agent as pa
from benchmark.planted_questions_v2 import PLANTED_QUESTIONS_V2

IDS = ["lr_divergence_01", "l2_weight_shrinkage_01", "batch_size_loss_std_02", "l2_penalty_train_mse_02"]
QUESTIONS = [(q.id, q.research_question) for q in PLANTED_QUESTIONS_V2 if q.id in IDS]
N = 5
WINDOW = 60

RULE = ("SHARED-SETUP RULE: if the experiment compares two or more conditions (for example with "
        "and without a penalty, two learning rates, two batch sizes), the task_description must "
        "state that every condition uses the same synthetic data and the same initial parameter "
        "values, and must say how the initial values are set (for example all zeros, or one fixed "
        "list created once). State every number from the research question explicitly (for "
        "example lambda = 10, batch size 4 and 64).")

NUM = re.compile(r"(?<![\w.])\d+(?:\.\d+)?")
SAME = re.compile(r"\b(?:same|identical|shared|common)\b", re.I)
INIT = re.compile(r"initial|starting|\binit", re.I)
DATA = re.compile(r"\bdata(?:set)?\b|\bsamples?\b", re.I)


def near(text, anchor, target):
    for m in anchor.finditer(text):
        if target.search(text[max(0, m.start() - WINDOW): m.end() + WINDOW]):
            return True
    return False


def has_shared_init(text):
    return near(text, SAME, INIT)


def has_shared_data(text):
    return near(text, SAME, DATA)


def numbers(text):
    return {float(n) for n in NUM.findall(text)}


def numbers_stated(text, question):
    return numbers(question) <= numbers(text)


def selftest():
    q = "Does a penalty (lambda = 10) lower MSE with L2?"
    assert has_shared_init("Both fits start from the same initial weights, all zeros.")
    assert not has_shared_init("Fit the model with and without a penalty.")
    assert has_shared_data("Use the same synthetic data for both runs.")
    assert not has_shared_data("Generate synthetic data for each epoch.")
    assert numbers_stated("Fit with lambda = 10 and without.", q)
    assert not numbers_stated("Fit with and without a penalty.", q)
    assert numbers_stated("anything", "No digits here")
    assert numbers_stated("rates 0.01 and 1.0 (100x)", "learning rate 100x higher")
    print("selftest ok")


applied = {"n": 0}


def run_arm(label, rule):
    real = ollama.generate

    def gen(**kw):
        if rule:
            new = kw["prompt"].replace("Research question:", rule + "\n\nResearch question:", 1)
            applied["n"] += new != kw["prompt"]
            kw["prompt"] = new
        return real(**kw)

    st = {"concrete": 0, "init": 0, "data": 0, "nums": 0, "fails": 0, "by_q": {}}
    with patch.object(pa.ollama, "generate", gen):
        for qid, q in QUESTIONS:
            st["by_q"][qid] = 0
            for i in range(N):
                try:
                    spec, _ = pa.plan_experiment(q)
                except Exception as e:
                    st["fails"] += 1
                    print(f"{label} {qid} run {i+1}: PARSE FAIL ({type(e).__name__})", flush=True)
                    continue
                t = spec.task_description
                a, b, c = has_shared_init(t), has_shared_data(t), numbers_stated(t, q)
                ok = a and b and c
                st["init"] += a
                st["data"] += b
                st["nums"] += c
                st["concrete"] += ok
                st["by_q"][qid] += ok
                print(f"{label} {qid} run {i+1}: init={a} data={b} nums={c} concrete={ok}", flush=True)
                if i == 0:
                    print("    TASK:", t[:500].replace("\n", " "), flush=True)
    total = N * len(QUESTIONS)
    print(f"=== {label}: concrete {st['concrete']}/{total} | init {st['init']} data {st['data']} "
          f"nums {st['nums']} | parse failures {st['fails']} | by question {st['by_q']} ===\n", flush=True)
    return st


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
        sys.exit(0)
    assert len(QUESTIONS) == 4, "expected 4 paired v2 questions"
    old = run_arm("OLD", "")
    new = run_arm("NEW", RULE)
    total = N * len(QUESTIONS)
    print(f"rule inserted in {applied['n']} of {total} NEW calls")
    print("DECISION: adopt only if NEW concrete >= OLD concrete + 6 AND NEW parse failures <= OLD + 1")
    print("OLD", old["concrete"], old["fails"], "NEW", new["concrete"], new["fails"])
    if applied["n"] != total:
        print("RESULT: VOID (rule not inserted in every NEW call)")
    else:
        ok = new["concrete"] >= old["concrete"] + 6 and new["fails"] <= old["fails"] + 1
        print("RESULT:", "ADOPT" if ok else "NOT ADOPTED")
