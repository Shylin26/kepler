"""Run the v2 planted questions through benchmark.run_benchmark.

Usage (from the repo root):
  python -m benchmark.run_v2 2>&1 | tee benchmark/run_log_v2_$(date +%Y%m%dT%H%M%S).txt
  python -m benchmark.run_v2 l2_penalty_train_mse_02   # one or more ids

Scoring follows benchmark/v2_scoring_rules.md.
"""
import sys
import benchmark.run_benchmark as rb
from benchmark.planted_questions_v2 import PLANTED_QUESTIONS_V2

ids = sys.argv[1:]
questions = [q for q in PLANTED_QUESTIONS_V2 if not ids or q.id in ids]
if not questions:
    sys.exit(f"no v2 question matches {ids}")
rb.PLANTED_QUESTIONS = questions
rb.run_benchmark()
