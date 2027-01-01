# Kepler

> **Status: research prototype.** Results so far are negative: no benchmark run has produced a comparable verdict (see Results). The measurement and scoring infrastructure is the main output so far.

An experiment in autonomous ML research: given a research question, a local LLM plans a
small experiment, writes the code, runs it in a sandbox, and judges the result. This repo
is a working pipeline plus an honest benchmark of how often it can produce a result that
actually tests the question. Short answer so far: not yet, and the measurements below show why.

## Quick start
Try the static checks in a minute. No model, database or running Docker needed:
```
git clone https://github.com/Shylin26/kepler.git && cd kepler
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m tests.test_stated_lambda_check
```

For the full pipeline see [Reproduce](#reproduce). To help, read [CONTRIBUTING.md](CONTRIBUTING.md).
Security notes are in [SECURITY.md](SECURITY.md). MIT [license](LICENSE).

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
Seven v2 runs: 19 question-runs, 9 reached a verdict, and all 9 were NOT COMPARABLE.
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

## Architecture

```mermaid
flowchart LR
    D[Director<br/>proposes topic and question] --> P[Planner<br/>ExperimentSpec]
    P --> C[Coder<br/>Python script]
    C --> S[Sandbox<br/>Docker, no network]
    S --> K[Critic<br/>sanity + adherence]
    K -- fail, up to 3 attempts --> C
    K -- pass --> A[Analyst<br/>verdict + quoted evidence]
```

The benchmark runner skips the Director: each planted question is fixed, so it starts at
the Planner. Runs are logged to `trajectories/` as JSON, and hypotheses and runs to Neo4j.

| Component | Where | What it does |
|---|---|---|
| Planner | `agents/planner/`, `schemas/experiment_spec.py` | Turns a question into a structured `ExperimentSpec` (Pydantic); returns the spec and its LLM cost |
| Coder | `agents/coder/` | Writes a standard-library Python script; `run_loop.py` retries with the failure reason |
| Sandbox | `execution/sandbox/` | Docker, no network, 512 MB, half a CPU, timeout; kills repeated-line runaways (exit -2) and output over 500,000 characters (exit -3) |
| Critic | `agents/critic/` | Rule-based sanity check, then an LLM task-adherence check; does not check methodology |
| Analyst | `agents/analyst/` | Verdict with verbatim supporting quotes, plus direction and scope flags |
| Director | `director/` | Proposes a topic area and the next research question |
| Memory | `memory/` | Neo4j hypothesis graph with embedding-based de-duplication, trajectory logger, LLM cost helper |
| Benchmark | `benchmark/` | Planted questions, scoring rules, runners, results and logs |

Output shown to the Critic and Analyst is capped at 24,000 characters (head and tail) by
`agents/output_utils.py`.

### Not built
The original design called for these; none exist in this repo yet: an Experimenter agent,
an experiment DAG and stopping policy, a literature agent, MCP tool servers, an event bus,
Postgres and a vector store, microVM sandboxes, a fine-tuning pipeline, a tracing stack and
a Kubernetes deployment. Methodology checks live in the offline scoring rules
(`benchmark/v2_scoring_rules.md`), not in the Critic.

## Process
How the work is run, because it shaped what the numbers mean:
- Decision rules and thresholds are committed before a test is run. Tests that missed their
  bar are recorded as not adopted; the threshold is not changed afterwards.
- Scoring rules for the benchmark were written before any v2 result was read. Later changes are
  dated amendments at the bottom of `benchmark/v2_scoring_rules.md`; earlier text is not edited.
- `NOTES.md` is append-only. Mistakes (including commits that claimed a change they did not
  contain, and counts that were later withdrawn) are corrected by new entries.
- Edits go through: backup, scripted replace with an anchor check, `git diff`, test, then
  commit, with each step verified from real terminal output before moving on.
- Some thresholds and design choices were delegated to an AI assistant during sessions; the
  NOTES entries say so where it happened.

## Reproduce
Prerequisites: Python 3.11, Docker, and Ollama with the model pulled
(`ollama pull qwen2.5-coder:7b`). Neo4j 5 runs in a Docker container named `kepler-neo4j`
(create it once with `docker run -d --name kepler-neo4j -p 127.0.0.1:7474:7474 -p 127.0.0.1:7687:7687 -e NEO4J_AUTH=neo4j/keplerpassword neo4j:5`, later `docker start kepler-neo4j`); the graph client connects to `bolt://localhost:7687`.
The graph client reads `NEO4J_URI`, `NEO4J_USER` and `NEO4J_PASSWORD` from the environment; the defaults match the local development container.

```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Run one or more v2 benchmark questions and keep the log (the run also writes
`benchmark/results_<timestamp>.json`):

```
python -m benchmark.run_v2 l2_penalty_train_mse_02 2>&1 | tee benchmark/run_log_v2_$(date +%Y%m%dT%H%M%S).txt
```

Question ids are in `benchmark/planted_questions_v2.py`. With no id the runner runs all five,
which takes about an hour on the local 7B. Score the result by hand against
`benchmark/v2_scoring_rules.md` (and its amendments), reading the scoring text from the run
log when the output was capped, not from `verdict_match`. Scripts that re-score saved
generated code or check the sandbox limit are in `tests/`; run them from the repo root with
`python -m tests.<name>`.

## Layout
`agents/` agents, `execution/sandbox/` sandbox, `benchmark/` questions, scoring rules,
runs and logs, `tests/` tests and decision-rule experiments, `NOTES.md` the running log
with every correction.
