# Kepler

An experiment in autonomous ML research: given a research question, a local LLM plans a
small experiment, writes the code, runs it in a sandbox, and judges the result. This repo
is a working pipeline plus an honest benchmark of how often it can produce a result that
actually tests the question. Short answer so far: not yet, and the measurements below show why.

## Stack
Mac (Apple Silicon, no GPU), Python 3.11, a local `qwen2.5-coder:7b` through Ollama,
a Docker sandbox (`python:3.11-slim`, no network), Neo4j for a hypothesis graph, Ray in
local mode. Pinned dependencies are in `requirements.txt` (import check: `NOTES.md`).

## Pipeline
Planner (experiment spec) -> Coder (script) -> sandbox run -> Critic (sanity and task
adherence) with up to 3 retries -> Analyst (verdict with quoted evidence). Cost and token
tracking is wired into all five agents. The sandbox stops runaway output (repeated lines)
and, since December 2026, anything over 500,000 characters.

## Benchmark
Planted questions with known answers (`benchmark/planted_questions*.py`). Scoring rules
were committed before any v2 result was read (`benchmark/v2_scoring_rules.md`, with dated
amendments): a run only counts as MATCH or MISS if the experiment could actually test
the question (shared data and initial values, stated numbers present, enough printed values
to check convergence). Otherwise it is NOT COMPARABLE. The `verdict_match` field in the
results files is computed against the labels alone and is not used for scoring.

## Results so far (counts, not rates; n is tiny)
Five v2 runs: 17 question-runs, 8 reached a verdict, and all 8 were NOT COMPARABLE.
0 MATCH, 0 MISS. Causes (details in `NOTES.md`): the tuned control diverged, one value
printed per fit, a wrong gradient sign, different data or starting values per fit, a number
stated in the hypothesis (for example lambda = 10) missing from the task, and a 26 MB output
of which the Analyst saw only the capped head and tail (24,000 characters). The `zero_init_symmetry_01` question has had no verdict in
any of the v2 runs (the 7B model does not write a working two-layer network from plain lists).

## What was tried and did not work
Each test had its decision rule committed before it ran (see `tests/` and `NOTES.md`).
- Analyst verdict-wording change: failed its rule.
- Planner rule to state learning rates as numbers: 14/15 vs 11/15 concrete, needed 15.
- Planner rule for shared setup: 3/20 vs 0/20, needed +6.
- Coder rule for shared setup: 6/20 vs 2/20 violations on the first metric, but 7/20 vs
  5/20 on a metric extended after reading the scripts; not shown to help.
- Retry prompt wording: fixed a missing import 5/5 vs 1/5 in a controlled test; did not
  visibly help real benchmark failures.

## What worked
The sandbox output limit (decision rule and before/after in `NOTES.md`), the stored
Critic `passed` field, cost tracking, and the scoring discipline itself, which kept
runs that could not test the question from being counted as results.

## Limits
Seven-billion-parameter local model only; static code checks (no sandbox run) for several
tests; one rater and no agreement statistic (a human scoring of the Critic's verdicts was
set up and paused at 0 of 18 rows); the Director, literature agent, event bus and any
fine-tuning are not built.

## Layout
`agents/` agents, `execution/sandbox/` sandbox, `benchmark/` questions, scoring rules,
runs and logs, `tests/` tests and decision-rule experiments, `NOTES.md` the running log
with every correction.
