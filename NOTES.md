# Kepler — Known Limitations & Open Issues

## LLM-as-judge inconsistency in task_adherence_check (found Day 1)

The `task_adherence_check` Critic layer gives **different verdicts on the same
underlying behavior** depending on the run:

- It correctly rejected a "silent task-cheat" (changing `-` to `+` in a divisor
  to dodge a division-by-zero) in one run.
- It then approved the *exact same kind of cheat* in a later run.
- Separately, it once rejected a *correct* graceful-error-handling attempt,
  giving a technically-true-but-irrelevant reason (pointing out the division
  is zero, when the task explicitly wanted that zero-division to be caught
  and reported).

Root cause: a single LLM judge call is stochastic and doesn't reliably apply
a consistent standard across runs, especially on a small 7B local model.

### Why this matters
This is not a bug to "just fix" — it's the central unsolved problem this whole
project is built around (see design doc, Section 12: Evaluation Methodology,
and Section 17: Failure Modes — "Reward hacking the Critic"). A Critic that
can be gamed, or that flip-flops on the same input, cannot be trusted as a
ground-truth signal for fine-tuning later (Milestone 5) — it would teach the
Coder Agent inconsistent lessons about what counts as "success."

### Real fix (deferred to Milestone 4 — Verification & Eval Harness)
- Sample the judge multiple times per verdict and use majority vote, not a
  single call.
- Build the "planted-answer" benchmark (Section 12) so judge behavior can be
  measured against known-correct verdicts, not just eyeballed.
- Periodically hand-check a sample of judge verdicts against my own judgment
  (inter-rater reliability), the same way the MT-Bench paper validates its
  LLM judges against human preference.
- Consider a stricter judge prompt that explicitly separates "did an error
  occur" from "was the error handled as instructed" — cheap partial mitigation,
  not a full fix.

### Status: open, deferred intentionally. Not blocking further milestones,
but must be revisited before any fine-tuning happens on Critic-labeled data.


## 2026-08-08 — Grounding check over-rejects real quotes (formatting-sensitive)

Stress-tested check_grounding() (added today, see analyst_agent.py) with
synthetic but realistic variants of a real output line -- not hallucinations,
just formatting differences an LLM plausibly introduces when copying:

  exact match (control)               -> grounded=True
  trailing period added               -> grounded=False
  line-break normalized to space      -> grounded=False
  number reformatted (0.570)          -> grounded=False
  trailing % added                    -> grounded=False
  extra whitespace collapsed          -> grounded=False

Why it matters: check_grounding() uses strict `quote_clean in output`
substring containment. This means it will downgrade genuinely correct,
real evidence to "inconclusive" any time the LLM's copy isn't byte-exact
-- which based on this test is most of the time, not rarely. The fix we
shipped today for the hallucination bug (#11) risks trading a rare false
positive (invented quote) for a common false negative (real quote,
rejected). Not yet measured how often this fires in live runs -- next
step is running this against real Analyst outputs, not just synthetic
cases.

Real fix is probably NOT more string-munging (strip trailing punctuation,
normalize whitespace, etc.) added ad hoc -- that's a losing game against
open-ended reformatting. Worth discussing: fuzzy/normalized match with a
documented normalization spec (lowercase, collapse whitespace, strip
terminal punctuation only) vs. a small edit-distance tolerance vs.
requiring the LLM to quote a full line/sentence instead of an arbitrary
span. Filed as issue -- see below.


## 2026-08-08 — Fixed grounding over-rejection (see #12)

Added _normalize_for_grounding() to check_grounding(): lowercase, collapse
all whitespace/newlines to a single space, strip a small explicit set of
trailing punctuation (. , %) from the quote before substring comparison.

Re-ran tests/test_grounding_batchA.py after the fix:

  exact match (control)               -> grounded=True
  trailing period added               -> grounded=True   (was False)
  line-break normalized to space      -> grounded=True   (was False)
  number reformatted (0.570)          -> grounded=False  (unchanged, on purpose)
  trailing % added                    -> grounded=True   (was False)
  extra whitespace collapsed          -> grounded=True   (was False)

Deliberately left numeric-formatting differences (0.57 vs 0.570) as
NOT grounded. Normalizing numbers risks masking a real discrepancy
between what the LLM claims and what the output actually says --
chose to keep failing safe (reject real evidence) over failing open
(let numeric fuzziness through). This is a live tradeoff, not settled --
worth revisiting if it turns out to reject a meaningful fraction of
real Analyst outputs once we run against live data instead of synthetic
cases.

Re-ran the original hallucination-check smoke test (agents/analyst/analyst_agent.py
__main__ block) after the fix -- verdict/grounding unchanged, confirms
normalization didn't loosen the check enough to let a fabricated quote
through.

Still TODO: check_grounding() proves a quote is real, not that it
supports the claimed verdict (see #12 discussion) -- this is Batch B,
not yet run.


## 2026-08-08 — Batch B: grounded quote, wrong verdict (real bug, see new issue)

Tested whether a correctly-grounded (verbatim, real) quote guarantees a
correct verdict. It does not. Ran the same B1 case (tests/test_grounding_batchB.py,
adversarial robustness example, real answer is "refutes": 0.89 < 0.91) 5 times:

  run 1: refutes  (correct)
  run 2: supports (WRONG -- same exact quote as the others, "0.89 compared
                    to 0.91" reasoned as "higher"/"more robust" -- simple
                    comparison error, not a fabrication)
  run 3: refutes  (correct)
  run 4: refutes  (correct)
  run 5: refutes  (correct)

check_grounding() passed run 2 without complaint -- the quote IS real and
verbatim, identical to the quote used in the 4 correct runs. This confirms
the gap flagged when #11 was left open: grounding proves a quote is real,
not that the reasoning built on it is sound. A backwards numeric comparison
slips through completely undetected by the current pipeline.

Sample size is small (n=5, one case) -- not claiming a rate, just confirming
the failure mode exists and is reproducible in kind. Next: run more trials
and/or more distinct cases to get a sense of frequency before deciding how
urgent a fix is.

check_grounding() cannot catch this by design -- it's a substring check,
not a logic check. Would need something structurally different: e.g. a
secondary self-consistency pass, extracting the compared numbers
programmatically and checking the verdict direction matches, or a second
LLM pass specifically asked to verify the arithmetic/comparison in the
reasoning against the quote.

## 2026-08-08 (cont.) — B2: cherry-picking confirms same failure class as #13

Added B2 to tests/test_grounding_batchB.py: multi-seed data (5 seeds,
4/5 show new_optimizer worse than baseline, mean confirms refutes).
5 trials: 4/5 reasonable (refutes/inconclusive, cited the mean). 1/5
cherry-picked Seed 3 alone (real quote, passes check_grounding) and
generalized to "consistently... across all seeds" -- false.

Combined with B1 (10 trials, 7 correct/3 wrong), same underlying bug
confirmed via a second, distinct mechanism. Filed as a comment on #13
rather than a new issue -- same root cause (grounded quote != sound
reasoning), just a second manifestation. Rough combined rate ~4/15
(~27%) wrong across both scenarios -- small-n, not rigorous, but high
enough to not dismiss as a fluke.

Not fixed today. Directions discussed in #13 (programmatic comparison
extraction, second verification pass, majority-vote sampling) apply
to both mechanisms since the root cause is the same. Good next-session
starting point: given how central this is to Milestone 4 (the whole
benchmark's value depends on trusting Analyst verdicts), this probably
deserves being tackled properly rather than patched further."

## 2026-08-09 — Fixed double sandbox execution in run_with_self_correction

Found while starting on budget/cost tracking: run_with_self_correction had
an unconditional `sandbox_result = run_code_in_sandbox(...)` call sitting
right after the if/else that was supposed to choose between a syntax-check
failure and a real sandbox run. Two real consequences:

1. The syntax-check skip never actually worked -- even on invalid code,
   the sandbox still ran afterward and silently overwrote the syntax
   failure result.
2. Every successful attempt ran the generated code in the sandbox TWICE --
   doubling real compute cost per attempt for no reason.

Deleted the duplicate line. Added tests/test_run_loop_sandbox_calls.py
(mocks generate_code/run_code_in_sandbox/basic_sanity_check to isolate
control flow) confirming: syntax failure -> 0 sandbox calls (was
previously 1, defeating the skip); valid syntax -> 1 sandbox call
(was previously 2).

Relevant context: this was caught specifically because we were about to
build cost/budget tracking on top of this function -- would have been
tracking double the real cost per attempt if we hadn't caught it first.

## 2026-08-09 — Cost/duration tracking wired end-to-end

Added real wall-clock duration tracking, from the sandbox up through the
knowledge graph:

- execution/sandbox/executor.py: run_code_in_sandbox now measures actual
  container run time (time.monotonic(), around container.wait()) and
  returns it as duration_seconds. Verified against a real Docker call
  with a deliberate time.sleep(2) -- measured 2.289s, plausible.
- run_loop.py: run_with_self_correction sums duration_seconds across all
  attempts into total_sandbox_seconds (uses .get(..., 0) since a
  syntax-check-failure attempt never touches the sandbox and has no
  duration_seconds key at all).
- memory/trajectory_store/logger.py: persists total_sandbox_seconds and
  the original compute_budget_seconds side by side in the trajectory JSON.
- memory/knowledge_graph/graph_client.py: log_run_to_graph gained a new
  total_sandbox_seconds parameter (default 0.0, backward compatible),
  written onto the Run node so it's queryable directly from Cypher.

Verified end-to-end with a real python run_loop.py pipeline run (Director
-> Planner -> 3x Ray-parallel experiments -> graph). Confirmed via Cypher
query against the exact Run node IDs from that run:
  Run :46 -- 3 attempts, failed -- 0.767s
  Run :47 -- 3 attempts, failed -- 2.405s
  Run :48 -- 3 attempts, failed -- 1.015s

Minor note for future self: first verification attempt gave false NULLs
-- turned out to be two separate causes, not one. (1) queried before the
new pipeline run had actually executed, so pulled pre-fix nodes. (2) even
after re-running, ORDER BY elementId(r) DESC sorts elementId as a STRING,
not numerically -- so it surfaced old single/double-digit-suffix nodes
instead of the new ones. Fixed by querying exact known IDs instead of
trusting sort order. Worth remembering for any future Neo4j debugging:
elementId is not safe to sort on numerically.

Still not done: nothing currently compares total_sandbox_seconds against
spec.compute_budget_seconds to flag/act on overruns -- this only tracks
spend, doesn't enforce or alert on it yet. Also doesn't yet track LLM
API/token cost, only sandbox wall-clock time. Both reasonable next steps
if we come back to budget tracking.


## 2026-08-11 — budget_exceeded flag added (tracking, not enforcement)

Investigated whether compute_budget_seconds is a per-attempt or total
budget. Turns out it's passed as the Docker timeout on EVERY attempt in
run_with_self_correction -- so a 3-attempt retry loop can legitimately
use up to 3x the nominal budget in total sandbox time, with nothing
flagging it. Per-attempt overrun can't actually happen (Docker's own
container.wait(timeout=...) kills it), but total-loop overrun was
completely invisible until today.

Decided (with human) not to change the semantics or add enforcement yet
-- real trajectory data from 6 runs showed budget usage well under 100%
(1-37%) in every real case so far, so there's no evidence yet that this
is an active problem, just an unguarded gap. Chose to make it visible
first: added budget_exceeded (bool) to run_with_self_correction's return
dict, computed as total_sandbox_seconds > spec.compute_budget_seconds,
printed as a warning and persisted through trajectory JSON + Neo4j Run
node (same pattern as total_sandbox_seconds).

Also discovered ExperimentSpec.compute_budget_seconds is validated as
int, not float (Pydantic rejects fractional budgets) -- minimum
granularity is 1 second.

Verified with a real forcing test (tests/test_budget_exceeded_flag.py):
mocked Coder (fixed code with a real 0.5s sleep) and Critic (forced
failure, exhausts all 3 attempts) but NOT the sandbox itself -- real
Docker calls. 3 attempts x ~0.55-0.65s genuine duration summed to
1.73-1.79s against a 1s budget -- correctly flagged budget_exceeded=True,
confirmed via the WARNING print and the return dict.

Still not done: nothing stops or alters behavior when budget_exceeded
is True -- purely observational for now. Also still missing: LLM/token
cost tracking (separate from sandbox time). See issue for both.


## 2026-08-12 — check_numeric_direction() added to Analyst (partial #13 fix)

Built a narrow heuristic to catch the exact failure pattern found in #13's
B1 stress test: reasoning that cites two numbers with a directional word
(higher/lower/more/less/etc.) where the claimed direction contradicts the
actual arithmetic. Deliberately NOT a general logic checker -- doesn't
touch cherry-picking (B2) and can't resolve reasoning that uses both
direction-word types in the same sentence (confirmed this limitation is
real, not hypothetical -- tested directly against the self-contradictory
run from the original B1 batch, correctly returns checked=False,
"ambiguous, skipping" rather than a false catch).

Validated against real reasoning strings from yesterday's B1 stress test
before wiring into analyze_result: 5/5 correct (caught the one known-bad
run, zero false positives on the four good ones).

Integration: flag-only, same philosophy as budget_exceeded from earlier
this week -- does NOT override the verdict. direction_check is now a
field in analyze_result()'s return dict (checked/consistent/reason).
Deliberately chose not to match check_grounding's auto-downgrade pattern,
since this is a heuristic with known blind spots (n=6 validated cases is
small), not a deterministic substring check -- didn't want to risk a new
failure mode (false-positive downgrades) while fixing an old one.

Real mid-session mistake worth recording: first implementation attempt
used the auto-downgrade pattern despite deciding against it -- an earlier
draft got pasted into the file and the revised flag-only version never
actually replaced it. Caught because the live re-test showed
direction_check missing entirely from every real output; grep'd the file
directly instead of assuming the edit had landed, found the stale
downgrade-style code still present, fixed it properly, re-verified.
Lesson: always grep/view the actual file state after an edit before
re-running an expensive test batch, don't assume the edit instructions
were applied correctly just because they were sent.

Still not done: still doesn't catch cherry-picking (B2), still don't have
a large-n false-positive rate for check_numeric_direction on real (not
synthetic) Analyst outputs across varied hypotheses -- only tested on the
adversarial-training example so far. Good next step: run this against a
wider variety of real experiment outputs before considering whether to
someday move it from flag-only to enforcement."


## 2026-08-12 (cont.) — confirmed second blind spot in check_numeric_direction

Tested check_numeric_direction() against real B2 cherry-picking reasoning
("consistently reaches target loss in fewer steps... across all seeds" --
the false generalization from yesterday's B2 run 3). Result: checked=False,
"Fewer than 2 numbers found in reasoning" -- confirmed, cherry-picked
generalizations often cite NO numbers at all, so there's nothing for this
heuristic to even attempt to check.

This is a distinct blind spot from the mixed-direction-language one found
earlier today -- not the same limitation restated. Two known gaps now:
(1) reasoning using both higher/lower-type words in one sentence -> ambiguous,
skipped. (2) reasoning with a false claim but zero cited numbers -> nothing
to check at all. #13's B2 mechanism (cherry-picking) remains fully uncaught
by anything shipped so far -- would need something structurally different,
e.g. checking whether the quote represents the full/majority of relevant
data points rather than one favorable outlier.

## 2026-08-12 (cont.) — check_generalization_scope() added (B2 mechanism, #13)

Built check_generalization_scope(reasoning, quote, output): flags when
reasoning uses universal language (consistently/across all/every case/
etc.) but the quoted evidence is only 1 of several structurally similar
lines in the real output (matches lines by replacing all numbers with a
placeholder and comparing templates -- works for any repeated-per-sample
output format, not hardcoded to seeds).

Tested against real B2 data (tests/test_generalization_scope.py):
- Real cherry-pick (Seed 3 of 5, "consistently...across all seeds") ->
  correctly flagged, possible_cherry_pick=True, sibling_count=5.
- Honest run (cites the Mean line, no universal language) -> correctly
  not flagged (nothing to check).
- Adversarial control: a TRUE universal claim, but only the Mean line
  quoted -> correctly returned checked=False, "no structurally similar
  siblings" -- because Mean has no template-siblings among the Seed
  lines. This is a real, explainable scope limit (the check has no
  opinion on summary-statistic-only citations), not a bug.

Wired into analyze_result() as a flag only (generalization_check field),
same philosophy as direction_check and budget_exceeded -- does not
override the verdict.

Real mid-session mistakes, caught before committing (worth recording,
this is the second time in two days this exact class of mistake
happened -- pattern worth noting for next time):
1. Test file was missing its import line entirely (copy/paste gap) --
   caused a confusing NameError instead of an ImportError. Diagnosed by
   testing the import in isolation rather than assuming the function
   was broken.
2. The wiring edit landed OUTSIDE analyze_result's try/except entirely
   (after the except block), with broken indentation -- unreachable,
   and should have been a SyntaxError. Diagnosed with grep + sed to see
   real file content, confirmed with ast.parse before running anything
   expensive, then replaced the whole broken region cleanly in one shot
   instead of patching further.

Lesson reinforced: multi-line pasted edits into an existing function are
fragile via this workflow -- worth grep/sed-confirming the actual file
state immediately after any such edit, every time, not just when
something looks wrong afterward.

Still not done: check_generalization_scope only catches cherry-picking
when there ARE multiple structurally similar lines to compare against
and universal language is used -- doesn't help when the false claim is
phrased without universal words, or when the output format doesn't have
repeated structurally-identical lines. #13 can probably be considered
"reasonably mitigated for the two mechanisms we found" at this point,
not "solved" -- no general guarantee against Analyst reasoning errors.

## 2026-08-12 (cont.) — edge-case coverage for check_generalization_scope

Added empty-input edge cases to tests/test_generalization_scope.py:
empty reasoning+quote, and universal language with no quote at all.
Both behave correctly -- no crashes, checked=False with a sensible
reason each time (no universal language found / no quote to compare
against). No further action needed, just closing the gap between this
function and check_numeric_direction, which already had equivalent
edge-case coverage.

## 2026-08-13 — confirmed check_generalization_scope generalizes across output formats

Tested check_generalization_scope against epoch-based logs ("Epoch N:
loss=X") instead of the original seed-based format it was built
against -- different label word, different metric name, same
structural shape (5 similar lines). Correctly flagged a cherry-picked
epoch cited with universal language, correctly stayed silent on an
honest non-universal claim. Confirms the digit-templating approach
generalizes structurally rather than being accidentally tuned to the
one example (Seed-N) it was designed against.


## 2026-08-13 (cont.) — key finding: generalization flag can't tell true from false

Tested whether check_generalization_scope distinguishes a TRUE universal
claim (all 5 seeds genuinely agree, new_optimizer faster in every one)
from a FALSE one (the original B2 bug, 4/5 seeds actually disagree) when
both only cite one seed as evidence. Result: IDENTICAL output in both
cases -- possible_cherry_pick=True, same reason text, same sibling_count.

This confirms precisely what the function actually measures: citation
completeness (did the Analyst demonstrate checking all comparable data),
NOT correctness of the claim itself. It would have caught the real B2
bug, but it will equally flag perfectly true conclusions that just
didn't cite every line. Important for any future decision about
enforcement -- auto-downgrading on this flag would penalize correct
reasoning about as often as incorrect reasoning. Reinforces the earlier
decision to keep this (and direction_check, budget_exceeded) flag-only.

Also: while consolidating all of today's test cases into one clean file
(after several rounds of malformed edits -- see below), found and fixed
a real bug in the test harness itself: the epoch-based test cases were
being evaluated against real_output (the seed data) instead of
epoch_output, meaning the earlier "epoch generalizes across formats"
result, while directionally correct in its conclusion, was actually
being computed against the wrong data the whole time. Re-ran after the
fix -- same correct result, but now actually testing what it claims to
test.

Process note: several edits today went in with literal placeholder text
("...existing cases...") mistakenly typed in verbatim instead of the
real content it stood in for -- caused repeated SyntaxErrors. Fixed by
abandoning incremental patches and writing one complete, correct file
in a single pass instead. Lesson: for multi-section file edits via this
workflow, a full-file rewrite is often safer than several sequential
partial edits, especially once a file has drifted from a known-good
state."

## 2026-08-14 — real-world confirmation: check_grounding caught a live digit transcription error

During a real python run_loop.py pipeline run, the Analyst produced this
reasoning: "The momentum method shows a higher error and more erratic
convergence compared to vanilla gradient descent," quoting:
  "Step 2 (Momentum): theta_0 = 1.9278508718468521, theta_1 = ..."

The REAL sandbox output for that line was:
  "Step 2 (Momentum): theta_0 = 0.9278508718468521, theta_1 = ..."

Single leading-digit transcription error (0 -> 1), everything else
identical. check_grounding correctly rejected this as not grounded
(even after #12's normalization fix, since normalization deliberately
never touches numeric digits) and downgraded the verdict to
inconclusive.

This is the first live, non-synthetic confirmation of check_grounding
working as intended, and it specifically validates the #12 decision to
NOT normalize numeric formatting -- a looser numeric-normalization
scheme could plausibly have treated 1.927... and 0.927... as "close
enough" and let a real transcription error through as grounded.

Also confirmed (not a bug): direction_check and generalization_check
never ran on this response, since check_grounding's early-return on
failure happens before either check executes in analyze_result(). No
point checking the direction/scope of an already-fabricated quote --
correct short-circuit behavior."

## 2026-08-20 (cont.) — confirmed direction_check and generalization_check work together

Tested check_numeric_direction and check_generalization_scope against a
single reasoning string designed to trip both (backwards comparison +
cherry-picked universal claim). Both fired independently and correctly,
no interference between them. See tests/test_checks_together.py.

Also added a permanent regression test (tests/test_grounding_real_world_case.py)
locking in the real digit-transcription bug caught live today during an
actual pipeline run (1.927... misquoted for 0.927...) -- first live,
non-synthetic confirmation that check_grounding works as intended, and
specific validation of the earlier #12 decision not to normalize numeric
formatting.

Stepping away from Kepler for a bit to focus on internship interview
prep. Nothing left in a broken state -- #13 has real, honest, tested
progress (both known mechanisms mitigated, limits clearly documented),
all commits pushed, NOTES.md current.

## 2026-08-20 (cont. 2) — stress-tested check_syntax() edge cases

Tested check_syntax() (Coder agent, used in run_loop.py's retry loop)
against two previously-untested edge cases it could plausibly choke on:
null bytes in source code, and deeply nested parentheses (5000 levels).
Both handled gracefully -- CPython's compile() raises SyntaxError for
both cases (not ValueError/RecursionError as guessed going in), and
check_syntax's existing `except SyntaxError` correctly catches both.
No uncaught crash risk found from these two cases specifically.

Not proof no input can crash it -- just rules out the two most
plausible-looking edge cases. See tests/test_check_syntax.py.

Stepping away from Kepler to focus on internship interview prep.
Nothing left broken or half-done -- see previous NOTES entry today for
full status.


## 2026-08-20 (cont. 3) — first organic budget_exceeded, and a real runaway-cost case

Added total_sandbox_seconds/budget_exceeded to run_multiple_experiments'
final console summary (previously tracked but invisible without opening
a trajectory file or querying Neo4j directly).

Immediately surfaced a real, organic budget_exceeded=True in an actual
(non-forced) pipeline run -- first time seen outside a deliberate test.
Variation 2 used 180.50s of sandbox time across 3 attempts (vs a 60s
nominal budget per the earlier real-data sample). Looking at the actual
output: the code diverged to NaN early (repeated "Slope: nan, Intercept:
nan" hundreds of times) and kept looping for the rest of each attempt's
timeout without erroring out or stopping early -- across all 3 retries,
never recovering.

This is a real instance of the "runaway cost" failure mode flagged in
the original design doc (Section 17) -- not a bug in our pipeline, but
exactly the kind of case compute_budget_seconds exists to guard against.
Confirms today's console-visibility feature has real, immediate practical
value: this would have been invisible before, buried in a trajectory
file nobody was looking at.

Worth a future look: could the sandbox/Critic detect NaN-looping earlier
and fail fast instead of burning the full timeout 3 times over? Not
tackled today, just flagged as a real, evidenced case worth considering
later."

## 2026-08-20 (cont. 4) — parking lot for next small sessions

Kepler is in a clean, fully-committed state. Prioritizing internship
interview prep for now, but keeping a short list of small, bounded
next steps so future sessions don't need to re-derive context:

- Look into the NaN-looping runaway-cost case found today (Variation 2,
  180.50s) -- could the Critic or sandbox detect a NaN-loop early and
  fail fast instead of burning the full budget 3x over?
- LLM/token cost tracking (separate from sandbox wall-clock time) --
  still untouched, flagged back when total_sandbox_seconds was added.
- Semantic hypothesis dedup (#5) -- reworded duplicate questions still
  create separate graph nodes; earlier prompt-level fix attempt didn't
  work reliably.
- Milestone 4 planted-answer benchmark -- the actual next big piece,
  bigger scope than a single small session, worth a dedicated block
  of time rather than squeezing in.
- Chase down the GitHub contributions graph issue (never resolved --
  commits/dates/branch all checked out fine, cause still unknown).

Pick one when there's a spare 20-30 min. No pressure to do all, or any,
before getting back to real work here."


## 2026-08-25 — LLM cost tracking added (Coder only, proof of concept); real finding about Ollama concurrency

Built extract_llm_cost() (memory/trajectory_store/llm_cost.py): pulls
total_duration, load_duration, prompt_eval_count, eval_count from
Ollama's raw generate() response -- metadata that was always available
but previously discarded entirely (only response["response"], the text,
was ever used). Separates one-time model-load cost from real inference
cost, same reasoning as separating container overhead from sandbox
execution time earlier.

Wired into ONLY the Coder agent's generate_code() as a scoped proof of
concept -- deliberately not touching Critic/Planner/Director/Analyst's
generate() calls yet (5 more call sites, left for a future session).
generate_code() now returns (code, cost) instead of just code;
run_loop.py's one call site updated to unpack and print it. Not yet
threaded into the trajectory logger or Neo4j graph -- just computed and
printed to console for now.

Verified with a real standalone call (1.7s inference, 7.9s cold-start
load, correctly separated) and a real pipeline run.

REAL FINDING: during the real pipeline run (3 parallel Ray-wrapped
experiments), total_duration_seconds for individual generate_code()
calls climbed steadily across the run -- 92s, then 153s, 221s, 262s,
269s, 282s -- even though each is a single, independent LLM call, not
a cumulative sum we're computing. Token counts stayed modest throughout
(a few hundred to ~1200 tokens per call, nothing unusual). This strongly
suggests the local Ollama server is serializing/queuing concurrent
requests from the 3 parallel Ray workers rather than truly running them
in parallel -- meaning real parallelism exists at the Ray/sandbox layer
(confirmed earlier when Ray was first integrated) but NOT at the LLM
inference layer, which is a shared bottleneck. This was completely
invisible before today -- nothing previously measured or reported
individual LLM call duration at all.

Worth investigating in a future session: does Ollama support genuine
concurrent request handling (e.g. multiple model instances, batching),
or is single-instance serialization an inherent limit of this local
setup? Relevant to Milestone 2's distributed-execution claims -- the
current setup may not actually parallelize the most expensive part of
each experiment cycle.

Still not done: 5 more ollama.generate() call sites (Critic, Planner,
Director x2, Analyst) not yet instrumented. Cost not yet persisted to
trajectory JSON or Neo4j -- console-only for now."

## 2026-08-25 (cont.) — Ollama concurrency: contention, not clean serialization or parallelism

Directly tested the concurrency hypothesis from today's LLM cost tracking
finding (real pipeline run showed generate_code() durations climbing
92s->282s across concurrent Ray workers). Isolated test
(tests/test_ollama_concurrency.py): 3 sequential vs 3 concurrent
generate() calls, same prompt, model pre-warmed to remove load_duration
noise.

Sequential: 4.14s, 7.77s, 4.76s -- total 16.67s.
Concurrent: 4.67s, 12.47s, 8.57s -- total wall-clock 12.48s.

More nuanced than a clean serialized-vs-parallel answer:
- Real overlap DID happen -- concurrent total (12.48s) is ~25% less
  than sequential total (16.67s), so it's not fully serialized.
- But individual call latency increased substantially under concurrent
  load (one call took 12.47s vs a ~5.6s sequential average) -- not
  clean parallelism either, where all 3 would finish close together
  near a single call's duration.
- Signature is CPU/memory resource contention on a single local
  machine, not clean request queuing or true parallel execution.

This is a smaller, cleaner, more isolated signal than the real pipeline
run's much larger slowdown (up to 282s per call) -- the pipeline number
is likely compounded by additional load beyond just concurrent LLM
calls: 3 Ray workers, 3 concurrent Docker sandbox containers, and Ray's
own overhead, all competing on the same machine simultaneously. Today's
test isolates just the LLM-concurrency piece and shows a real but more
moderate effect on its own.

Relevant to Milestone 2 distributed-execution claims: true multi-machine
or multi-GPU-worker scaling would likely need each worker to hit its
own Ollama instance/model, not share one local server, to avoid this
contention -- worth keeping in mind for Milestone 2's "not needed yet
on this Mac" scoping if/when moving beyond local single-machine testing."

## 2026-08-25 (cont. 2) — LLM cost tracking extended to Critic (task_adherence_check)

Second of 6 ollama.generate() call sites now instrumented with
extract_llm_cost() (after Coder's generate_code() earlier today).
task_adherence_check already returned a dict, so llm_cost was added as
a new key rather than changing the return type -- no call-site changes
needed in run_loop.py, existing verdict["passed"]/verdict["reason"]
usage unaffected. Added to both the success and parse-failure return
paths, since a parse failure still represents a real LLM call that
should be counted.

Verified with a real standalone call: total_duration_seconds=20.833,
correctly split into load (10.318s, cold start) and inference (10.515s).

Remaining call sites not yet instrumented: Planner (plan_experiment),
Director (propose_topic_area, propose_next_research_question), Analyst
(analyze_result). Cost still not persisted to trajectory JSON or Neo4j --
console/return-value only for now across both instrumented agents."

## 2026-08-30 — CRITICAL FINDING: Ollama silently front-truncates prompts at 4096 tokens

While extending LLM cost tracking to Critic/Director, noticed a suspicious
prompt_eval_count=4096 on a Critic call for a run with a very large
(NaN-looping) sandbox output. Investigated directly:

- `ollama show qwen2.5-coder:7b` confirms the MODEL supports up to 32768
  tokens of context -- but none of our ollama.generate() calls anywhere
  in the codebase pass num_ctx, so Ollama silently uses its own runtime
  default, which is 4096 here (confirmed empirically, not from docs).
- Built a 3000-line synthetic prompt (tests/test_context_window_truncation.py,
  tests/test_context_window_truncation2.py) and asked about a data point
  near the END vs near the START of the prompt.
  - Asked about data point 2999 (near the end): correctly answered 20993.
  - Asked about data point 5 (near the start): WRONG, answered 10 instead
    of 35.
- CONFIRMED: Ollama front-truncates -- drops the BEGINNING of an
  over-length prompt, keeps the tail. prompt_eval_count was capped at
  4096 in both tests regardless of the true prompt length.

WHY THIS MATTERS A LOT: every prompt in this codebase puts task_description/
hypothesis/expected_outcome FIRST, then code, then the actual sandbox
output LAST (see critic_agent.py's task_adherence_check, analyst_agent.py's
analyze_result). For any run with a large enough output -- exactly the
"runaway/NaN-looping" case found earlier today, or any experiment with a
long training log -- the ORIGINAL TASK DESCRIPTION could get silently
dropped from the prompt entirely, while the (possibly garbage) tail output
survives. This means the Critic or Analyst could genuinely be judging code
against a task it can no longer see at all, with zero indication this
happened -- a more fundamental failure mode than anything caught in #12/#13,
since it's not a reasoning error, it's missing input.

Not yet measured: how often real pipeline runs actually exceed 4096
tokens (the earlier 10,000-line NaN output almost certainly did; most
smaller successful runs probably don't). Not yet fixed -- see filed
issue for possible directions (raise num_ctx explicitly, truncate/
summarize sandbox output before it reaches the prompt, reorder prompts
so critical instructions are least likely to be dropped, or detect and
warn when a call is likely near/over the limit)."

## 2026-08-30 (cont.) — refined finding: truncation confirmed fixable, not a recall failure

Follow-up to the earlier truncation finding. Tested whether raising
num_ctx actually fixes recall of early prompt content, or whether large
contexts cause genuine model recall failure even without truncation.

- 3000-line prompt (~21,000 tokens), num_ctx=16384: prompt_eval_count
  correctly used the full 16384 (confirms num_ctx works, no longer
  capped at the old 4096 default) -- but the prompt itself still
  exceeded 16384, so partial truncation remained. Early-item recall
  test (Data point 5) still failed (answered 15, not 35).
- 300-line prompt (~4000 tokens), num_ctx=16384: prompt fits entirely
  within the window (prompt_eval_count=3975, well under 16384). Same
  early-item recall test now CORRECTLY answered 35.

CONCLUSION: this is a genuine, fixable truncation/configuration issue,
not a deeper long-context recall problem. Raising num_ctx high enough
to actually cover the real prompt length resolves it. The earlier
partial-fix result was because 16384 wasn't high enough for that
specific 21,000-token test prompt -- not evidence the fix doesn't work.

Next step: raise num_ctx in the actual ollama.generate() calls across
the codebase (Coder, Critic, Planner, Director, Analyst) -- probably to
something close to the model's real ceiling (32768) rather than a
number picked to match one test case, since real experiment outputs vary
unpredictably in size."


## [date] — Fixed Ollama context-truncation for Coder's generate_code()

**What broke (was still exposed):** Coder's generate_code() call didn't pass
num_ctx, same as the original Critic bug (#16). On self-correction retries
(attempts 2-3 in run_with_self_correction), the prompt is rebuilt as
task_description + previous failed code + Critic's failure reason — with
task_description first. Under Ollama's ~4096 default, a long retry prompt
could silently drop the original task, same failure shape as Critic.

**Why it matters:** Retry prompts grow with real generated code + Critic
reasoning text, which can plausibly exceed 4096 tokens — meaning Coder could
silently start "fixing" a lost task on later attempts without any visible error.

**The fix:** Added num_ctx=32768 to the options dict in generate_code()'s
ollama.generate() call (agents/coder/coder_agent.py, line 28).

**Verification:** New test tests/test_context_window_truncation_coder.py —
planted a marker instruction at the start of task_description, padded the
prompt to 14,287 tokens (well over the old 4096 default) with simulated
retry-context filler, confirmed via real ollama.generate() call that the
marker was correctly followed in valid, syntax-checked generated code.
Not a synthetic assumption — genuinely exercised the truncation-prone path.

**Remaining:** 4 of 6 call sites still need num_ctx=32768: Planner's
plan_experiment(), Director's propose_topic_area() and
propose_next_research_question(), Analyst's analyze_result(). Tracked in #16.


## [11 September 2026] — Fixed Ollama context-truncation for Director's propose_topic_area() and propose_next_research_question()

**What broke (was still exposed):** Neither Director call site passed any
options dict to ollama.generate() at all -- both ran on Ollama's ~4096
default. Both prompts put instructions/constraints first and an accumulating
list last (covered_list for topic areas, existing_list for hypotheses).

**Why it matters, and how this differs from Coder/Critic:** Coder and
Critic's growth is bounded (max 3 retry attempts per experiment). Director's
lists are pulled from the FULL Neo4j history with no LIMIT/cap -- they grow
for the entire lifetime of the project. This is a longer-horizon, unbounded
version of the same risk. Filed as a separate issue (see below) since
num_ctx=32768 caps today's problem but not this project's future growth.

**The fix:** Added options={"num_ctx": 32768} to both ollama.generate() calls
in director/director_agent.py (propose_topic_area line 38,
propose_next_research_question line 64).

**Verification:** New test tests/test_context_window_truncation_director.py.
Planted a distinctive, plausible topic area ("learning rate scheduling") at
the very START of a synthetic 1200-line covered-list, padded to 12,264
tokens (well over the old 4096 default). Confirmed via real ollama.generate()
call that the model correctly avoided re-proposing it, instead proposing a
genuinely different topic ("Batch normalization in neural networks"). One
test covers both functions since they share an identical prompt shape.
**Caveat, stated honestly:** this evidence is suggestive, not airtight --
the model choosing a different topic could theoretically happen by chance
rather than true recall of the planted entry. Weaker proof than Coder's
marker-instruction test, but the best available given the task's open-ended
nature.

**Remaining:** 2 of 6 call sites still need num_ctx=32768: Analyst's
analyze_result() and Planner's plan_experiment() (deferred separately due
to its ExperimentSpec return-type complication). Tracked in #16.
## [5 October 2026] — Fixed Ollama context-truncation for Analyst's analyze_result()

**What broke (was still exposed):** No options dict at all (same as
Director before its fix) -- ran on Ollama's ~4096 default. Highest-risk
call site of the six: hypothesis/expected_outcome come first, but output
(completely unbounded -- could be a verbose or NaN-looping runaway script)
comes last, right before instructions.

**Why it matters more here than elsewhere:** If truncation dropped the
hypothesis while output survived, the Analyst could still produce a verdict
grounded in a real, verbatim quote from output -- passing check_grounding()
-- while having judged against a hypothesis it never actually saw. A
subtler, more dangerous failure than wrong code, since existing safety
checks wouldn't catch it.

**The fix:** Added options={"num_ctx": 32768} to the ollama.generate() call
in agents/analyst/analyst_agent.py (line 36).

**Verification:** New test tests/test_context_window_truncation_analyst.py.
Verified with a real call at 31,556 prompt tokens (near the 32768 ceiling
itself, ~8x the old default) that a real hypothesis and a real result line
survived and produced a correct, numerically precise "refutes" verdict with
an exact supporting quote, independently corroborated by direction_check.
First test attempt failed -- but due to a test design flaw (filler output
formed its own convincing fake decreasing-loss trend, competing narratively
with the real result line), not a truncation regression. Caught and fixed
before drawing any conclusion, by switching to inert, non-narrative filler.

**Status: 5 of 6 call sites now fixed (Critic, Coder, Director x2, Analyst).
Remaining: Planner's plan_experiment() -- deliberately deferred, more
invasive fix due to its Pydantic ExperimentSpec return type used broadly
via spec.model_dump() and in a list comprehension in run_loop.py's __main__.**

## [5 October 2026] — Added num_ctx=32768 to Planner's plan_experiment() (6/6 call sites now fixed)

**What broke (was still exposed):** No options dict, same pattern as
Director/Analyst before their fixes. Added for consistency.

**Different from the other five:** This prompt has no unbounded growth
mechanism -- no retry history, no accumulating list, no unbounded output
field. research_question and the static example ExperimentSpec JSON keep
the prompt naturally short. No realistic scenario exists where this prompt
would exceed even the old ~4096 default. Padding it artificially to "prove"
the fix would have tested a scenario that can't occur in practice, so the
test here checks something different: that the fix is inert (doesn't break
normal operation), not that it prevents truncation under load.

**The fix:** Added options={"num_ctx": 32768} to the ollama.generate() call
in agents/planner/planner_agent.py.

**Verification:** New test tests/test_planner_num_ctx_regression.py.
Confirmed plan_experiment() still returns a valid, correctly-typed
ExperimentSpec (task_description, hypothesis, compute_budget_seconds as
positive int, etc.) with num_ctx=32768 set.

**Separately observed, deliberately NOT fixed here:** plan_experiment()'s
manual JSON extraction (raw.index("{") / raw.rindex("}")) is fragile --
breaks silently or raises an unhandled ValueError if the model adds
preamble/trailing text or returns unparseable output. Out of scope for the
truncation fix. Worth its own issue.

**Status: All 6 of 6 ollama.generate() call sites now have num_ctx=32768.
Issue #16 can be closed.**

## [5 October 2026 ] — Threaded LLM cost tracking through Planner's plan_experiment()

**The decision, finally made:** plan_experiment() now returns
(ExperimentSpec, cost) tuple, matching Coder/Director's pattern -- chosen
over adding llm_cost as a schema field (would conflate two concerns) or
leaving it print-only (inconsistent with the other four agents).

**Real blast radius, confirmed via grep (not assumed):** only two real
project call sites touch ExperimentSpec.model_dump() or plan_experiment()
in pipeline code -- memory/trajectory_store/logger.py and run_loop.py's
list comprehension. Much smaller than the original recap implied ("used
broadly"). Only run_loop.py needed editing: unpacked planner_results into
parallel specs/planner_costs lists, keeping specs as plain ExperimentSpec
objects so log_trajectory() and run_multiple_experiments() needed zero
changes.

**Status:** planner_costs is captured and printed per-variation, not yet
persisted into trajectory JSON or the graph -- deliberately deferred,
same discipline as the original decision itself.

**Verification:** full real pipeline run (python -m run_loop) -- Director,
Planner x3, Ray-parallelized Coder/Critic/sandbox loops, log_trajectory()
and log_run_to_graph() all completed successfully for all 3 variations.
Confirms specs remained real objects throughout, never became tuples
downstream. 1 of 3 variations succeeded, 2 failed after 3 attempts (real
Coder bug, unrelated to this change) -- Analyst correctly downgraded one
verdict to inconclusive via check_grounding(). Noted but not investigated:
one Critic call took 424s, likely Ollama contention from 3 parallel Ray
workers (consistent with the earlier documented concurrency finding), not
a regression.

**Status: All 5 agents (Coder, Critic, Director x2, Analyst, Planner) now
have LLM cost tracking wired in and verified.**

## [6 October 2026] — Real semantic hypothesis dedup (issue #5), not a prompt-level hack

**The problem:** find_or_create_hypothesis() only ever did exact-text
matching -- a single character difference, rewording, or rephrasing
created a duplicate Hypothesis node. A previous prompt-level LLM attempt
at semantic dedup was tried earlier and didn't work reliably (per original
project notes) -- deliberately did NOT retry that same approach without
understanding why it failed.

**The real fix:** sentence-transformers (all-MiniLM-L6-v2, 384-dim, ~80MB,
CPU-only, already installed in the venv) + cosine similarity, genuinely
semantic, not lexical overlap. find_or_create_hypothesis() now:
1. Checks exact-text match first (fast-path, free correctness).
2. Falls back to semantic similarity against existing hypotheses that have
   a stored embedding -- threshold=0.75 (a judgment call, see below).
3. New hypotheses get their embedding computed once and stored on the
   Hypothesis node, so future comparisons don't need to re-embed them.

**Threshold choice:** 0.75, based on one real calibration check before
building: a genuinely reworded, same-meaning pair scored 0.81; a
genuinely different-topic pair scored 0.30. Wide gap, but this is a
starting point from one data point, not empirically tuned against a
broad real dataset -- may need adjusting as more real data accumulates.

**Real scope boundary, not an oversight:** pre-existing Hypothesis nodes
(created before this feature) have no stored embedding and are correctly
excluded from semantic matching -- they're invisible to dedup until
backfilled. Confirmed 5 such old nodes exist in the graph (topic_area=None,
predate the topic_area field entirely). Left as-is, not deleted -- real
historical data, harmless, doesn't block or contaminate the new feature.
Backfilling them is a separate, deliberate follow-up, not done here.

**Verification:** tests/test_semantic_hypothesis_dedup.py, against real
Neo4j + real embeddings, no mocking. Confirmed: exact-text duplicate
caught via fast-path; a genuinely reworded hypothesis (0.81 similarity)
correctly matched as duplicate; a genuinely different hypothesis (L1 vs
L2 regularization, unrelated to batch size) correctly NOT matched.

**Real bug caught during development:** initial test runs collided with
hardcoded hypothesis text reused as a fixture earlier in today's session
-- caused false matches against stale, embedding-less nodes, not a flaw
in the dedup logic itself. Root-caused properly (traced through exact-match
fast-path behavior on contaminated data) before fixing, rather than
guessing. Fixed by tagging test

## [6 October 2026] — First real Milestone 4 benchmark run: 3/5 planted questions correct

**What ran:** all 5 planted questions (benchmark/planted_questions.py) through
the full real pipeline (Director skipped -- question fixed -- straight into
Planner -> Coder/sandbox/Critic retry loop -> Analyst). Results saved to
benchmark/results_20261006T113451Z.json.

**Score: 3/5 verdict matches.**
- lr_divergence_01 (learning_rate): MATCH -- correctly supports.
- l2_weight_shrinkage_01 (regularization): MISS -- Analyst downgraded to
  inconclusive.
- batch_size_gradient_variance_01 (batch_size): MISS -- Analyst downgraded
  to inconclusive.
- epochs_always_improve_01 (training_dynamics, deliberately FALSE hypothesis):
  MATCH -- correctly refuted. Real positive signal: the pipeline doesn't just
  rubber-stamp hypotheses, it can discriminate and push back on an overclaim.
- zero_init_symmetry_01 (weight_initialization): MATCH -- correctly supports.

**Root cause of both misses, same cause for both -- NOT faulty reasoning:**
In both cases, Analyst's actual reasoning was correct and well-supported by
the real numbers (e.g. batch_size case correctly identified more fluctuation
in the small-batch loss curve vs. less in the large-batch curve, the right
conclusion). But check_grounding() downgraded both to inconclusive because
the supporting_quote (a multi-line block of output) didn't match verbatim
after _normalize_for_grounding()'s narrow whitespace/punctuation handling --
likely a formatting mismatch (line breaks, spacing) the current normalization
doesn't account for. This is a correct-conclusion-discarded-by-overstrict-
grounding failure, the inverse of issue #13's original "grounded but wrong"
problem. Updating #13 with this as new, concrete, reproducible evidence
rather than filing as a separate issue -- same underlying mechanism (the gap
between what counts as "the same" text) just manifesting as a false negative
instead of a false positive this time.

**Non-reproduced near-miss, worth noting honestly:** an earlier isolated
test run of lr_divergence_01 hit a real OverflowError when Coder's code
tried to square an astronomically large (already-diverged) loss value --
this full run's Coder-generated code happened not to trigger it (LLM
generation is non-deterministic, different code was written). NOT fixed,
just didn't recur this time -- the underlying weakness (no numerical
overflow handling for extreme divergence cases) is still real.

**What this means for Milestone 4:** this is real, if early, evidence the
pipeline can perform genuine small-scale ML research and reach correct
conclusions on established facts -- not just appear functional. The 2
misses are valuable, specific, actionable findings about check_grounding(),
not evidence of a broken research process. Benchmark did its job: surfaced
a real, previously-undiscovered-in-this-form weakness with reproducible
evidence, rather than a vague "sometimes it's wrong."

**Not yet done:** human review of planner_sound and critic_correct
dimensions for all 5 questions (JSON fields left null, per the deliberate
mechanical/human-judgment split in the runner design). Fixing
check_grounding()'s normalization is a separate, deliberate follow-up --
not patched here.
## [10 october 2026] -- CORRECTION to the first benchmark entry: root cause of the 2 misses

**What the earlier entry got wrong:** it attributed both misses to
check_grounding() failing on multi-line quote normalization. That was an
unverified guess made from truncated error messages. It is wrong.

**What was actually checked:**
- A reconstructed multi-line quote passed _normalize_for_grounding() fine
  (newlines collapse to spaces on both sides). No normalization gap found.
- Added "rejected_quote" to the grounding-downgrade return in
  analyze_result() and replayed the real batch-size sandbox output 5 times
  (tests/debug_batch_quote.py). 3/5 runs were rejected, 2/5 accepted.
- All 3 rejected quotes were SPLICES: the model joined excerpts from the
  small-batch and large-batch sections into one "quote", skipping the
  "Training with large batch size (1024):" header (or joining Epoch 5 lines
  from two places). That text is not contiguous in the output, so the
  grounding check was correct to reject it.
- The 2 accepted runs quoted one contiguous block and reached "supports".

**batch_size_gradient_variance_01:** root cause is the prompt asking for ONE
verbatim substring when the comparison needs evidence from two places. The
original benchmark miss is consistent with this but its exact quote was not
saved, so it is not proven for that specific run.

**l2_weight_shrinkage_01:** separate cause. The quote was the literal word
"inconclusive": the Analyst declined to quote. Planner's task (print weight
magnitude for 100 iterations x 2 models) produced output that is hard to
quote. Not a grounding bug.

**Not the fix:** loosening _normalize_for_grounding(). It would stop
catching spliced (fabricated) quotes, which is what the check exists for.

**Planned fix:** let the Analyst return multiple supporting_quotes, each
grounded independently; any ungrounded quote still downgrades. Keep
supporting_quote for backward compatibility. Needs a test where a spliced
quote must still be rejected.

**Kept:** "rejected_quote" in the downgrade return (diagnostic).


## [13 October 2026] -- Analyst: multi-quote grounding, generalization-check fix, dedent catch

**Background:** the first benchmark entry blamed two misses on multi-line
normalization (corrected in the entry above). Replays showed the real cause
for batch_size_gradient_variance_01: the model spliced excerpts from two
output sections into one "quote", which the substring check correctly
rejected. The prompt asked for one quote where the comparison needed two.

**Changes (agents/analyst/analyst_agent.py):**
- Prompt and parser now use supporting_quotes (a list), each a contiguous
  substring. supporting_quote is still returned (first quote) for
  backward compatibility.
- check_grounding_multi() grounds each quote independently; one bad quote
  fails the set, so splices are still rejected (unit-tested).
- One pair of wrapping quote characters is stripped before grounding. The
  model sometimes wrapped quotes in literal "..." and got rejected.
- An honest "inconclusive" with no quotes is no longer treated as a
  grounding failure (the l2_weight_shrinkage_01 case, where the model put
  the word "inconclusive" in the quote field).
- check_generalization_scope() now takes all quotes and counts coverage of
  sibling lines, fixing a false "cites 1 of 10" warning I introduced when
  adding multi-quote support (issue #20, closed).

**Evidence, with caveats:** replaying the batch-size output, rejected quotes
went from 3/5 before to 1/15 after, and the one remaining rejection was the
wrapped-quote format, now handled. Correct "supports" verdicts were 2/5
before and roughly 13/20 after, but samples are small and batches swung
widely (1/5, 4/5, 3/5, 5/5), so no accuracy gain is claimed. The benchmark
itself has not been re-run since these changes.

**Near-misses caught in review, not by tests:**
- A edit deleted the final return of check_grounding_multi (returned None).
- A mis-indented call put generalization_check inside the direction-check
  if-block, which would have raised UnboundLocalError whenever the
  direction check did not fire. Unit tests of the helpers passed anyway.
  Added tests/test_analyze_result_flow.py (stubbed LLM, end to end) to
  guard this class of bug.

**Still open:** #13 now has two more grounded-but-wrong cases (a "similar
losses" refutes where the numbers differ ~10x, and a supports whose
reasoning said "inconsistent with the hypothesis"); no check catches them.
#21: the direction check reads batch-size/LR labels as result values and
produced false warnings in about 3 of 5 replay runs.

## [13 October 2026] -- #21: direction-check label fix took two attempts

**Problem:** check_numeric_direction() compared the first two numbers in the
reasoning, which were often labels (batch sizes 1024 and 32) rather than
losses. Replays of the batch-size output gave false warnings in 3/5 runs.

**Attempt 1 (b4991ab):** skip numbers that directly follow label words
(batch size, LR, seed, epoch...). Unit tests passed. Live replay still
showed false warnings in 2/5 runs, from two causes my tests did not cover:
- parenthesized labels, as in "batch size (1024)", were not skipped
- "smaller batch size" was read as a lower-direction claim about the numbers

**Attempt 2 (9b905fb):** allow "(" after label words, and strip phrases like
"smaller batch size" before searching for direction words. Added tests for
both cases. Live replay: 0/5 warnings.

**Lesson:** hand-written unit-test sentences missed what real model output
contained, twice (this and the dedent bug). Replaying real output is part
of verifying a heuristic, not an optional extra.

**Caveats:** one 5-run batch is weak evidence. Label-word list is finite. A
value directly after a label word is skipped, so the check can go silent
(missed warning, never a changed verdict; the check is flag-only).

**Not caught, unexplained:** in the last replay, one run said "consistently
lower" while citing 4 of 10 lines and did not trigger the cherry-pick
check. Not debugged.
## [13 October 2026] -- CORRECTION: benchmark scores and the "pipeline discriminates" claim

**Two runs, not one:** on Oct 13 two benchmark runs overlapped and both
wrote to benchmark/run_log_after_analyst_fixes.txt, so that log interleaves
them. Use the results_*.json files, not the log, to attribute outcomes.

**Verdict matches across three full runs:** 3/5 (Oct 6), 1/5, 1/5. Of 15
question-runs, 5 hit sandbox failure before the Analyst. Q2, Q3 and Q4
changed outcome between runs on the same question. No accuracy rate is
claimed; one run per question is mostly noise.

**Withdrawn:** the first benchmark entry's claim that the pipeline
discriminates, based on epochs_always_improve_01 being refuted.
- That run's code computed yi - prediction and then subtracted the gradient
  (gradient ascent). Loss rose because of a bug; the match was probably
  accidental. Both later runs said "supports".
- The question is ill-posed: with a stable learning rate, training loss does
  fall with more epochs, and "refutes" depends on an instability the
  question never states.
- Other first-run matches were also doubtful: Q5's network had a single
  output layer so the symmetry argument did not apply (and the Analyst's
  reasoning contradicted its verdict); Q1's tuned learning rate also diverged.

**Causes seen so far:** OverflowError on diverging experiments (Q1),
list-vs-numpy errors such as '.dot' on lists (Q5, from the log, run not
identified), and Critic retry feedback cut to 200 characters, which drops
the exception line at the end of a traceback.

**Next:** keep the tail of tracebacks in Critic feedback (tested), rewrite
Q4 as a v2 and keep v1 on record, and score with a stricter rubric: a pass
needs both a sound experiment and a matching verdict.

## [13 October 2026] -- Addendum: fourth full benchmark run

Four full runs now: 3/5, 1/5, 1/5, 0/5 verdict matches. The fourth
(results_20261013T112616Z.json, log run_log_20261013T163212.txt) had 4 of 5
sandbox failures. No attempt was killed by the runaway detector, and no
other benchmark process was running. The failures were Coder bugs
(OverflowError, NameError, list-comprehension errors). Critic feedback keeps
only 200 characters of output, so Coder often could not see the exception
line. Not shown to be the cause of the failures. Numbers are not an
accuracy rate.

## [21 october 2026] -- Retry feedback, retry prompt, output cap: what was measured

**Retry prompt (85bf874):** on a controlled missing-import failure, the old
wording fixed it in 1/5 runs under real sandbox execution, the new wording
in 5/5. One failure type, synthetic code. The real Q1/Q5 rerun showed no
benefit; Q5 moved NameError -> IndexError -> TypeError but kept failing.

**Failure recount:** of 13 failed question-runs, 11 were crashes/no output
and 2 were Critic LLM rejections (last attempt only). The runner's
coder_sandbox_valid includes the Critic verdict, so the name is misleading.

**Q1 as an experiment:** on Oct 17 the "tuned" learning rate also diverged
(to ~5e36), so the experiment never showed a contrast and the Analyst's
refutes was defensible. On Oct 19 the tuned run converged but the high-LR
run crashed with OverflowError, and the retry loop treats that as failure.

**Critic prompt overflow (030be1e):** Critic prompt_tokens was exactly 32768
on all three Oct 17 attempts (44 KB outputs). After capping shown output at
12000 chars (head+tail), one Critic call used 11924 tokens. Consistent with
overflow, one sample, not proof.

**Analyst:** fabricated a quote with wrong values on Oct 19; grounding
rejected it correctly.

**Open:** Planner should bound printed output and pick a converging LR;
retry feedback for divergence experiments (catch OverflowError, don't
weaken the experiment) is untested; runner should rename the field and save
the final sandbox output; the git-stash check that
test_critic_error_feedback fails on the old code is still unconfirmed. No
benchmark accuracy rate is claimed.

## [22 october 2026] -- Addendum: Q1 attempt analysis, cap sizing, Analyst tests

**Commit history:** 92c7dbc's message says the Critic/Analyst output cap
was raised to 24000 chars. That commit contains only three debug scripts;
the cap change is in the following commit.

**Q1 attempts (Oct 19):** the high learning rate (101*0.01) was identical
in all three attempts, so the "WRONG" retry wording did not make Coder
weaken the experiment. Attempts 1 and 2 were nearly the same code and both
overflowed. Attempt 3 changed steps from 1000 to 100, which ends the
high-LR run near 2e290, just under the float limit (reproduced locally).
Its output showed a good contrast: tuned run converged, high-LR run diverged.
The Analyst called it inconclusive with a fabricated quote (grounding
rejected it correctly).

**Cap sizing:** digit-heavy output costs about 1 token per character
(17,082 chars = 16,473 prompt tokens on the real Q1 output). The 12000
cap was cutting an output that fit in the window. In a controlled test of
the Analyst on that output: capped at 12000, 8/10 runs were downgraded for
bad quotes; uncapped, 0/10. Cap raised to 24000 (judgment call, ~24K tokens
worst case). The Oct 17 Critic reading of exactly 32768 tokens fits a
~44 KB output overflowing the window, but that case was not reproduced.

**Analyst verdicts on that output (n=10 per arm, one input):** uncapped
gave refutes 10/10 even though its reasoning described the 0.01 run
converging and the 1.01 run diverging, i.e. the verdict label contradicted
the reasoning. A clamped-number variant gave 10/10 refutes, then 4 refutes /
1 supports / 5 inconclusive on a repeat, so batch-to-batch swing is large.
Number length was not the cause of the verdict flip.

**Schema test (n=6 per case, my own truth labels):** asking "does the output
match the expected outcome? yes/no/unclear" and mapping to the verdict in
code gave supports 5/6 on Q1 (old prompt: 0/6), 6/6 on a clear refutes case
(same as old), but 2/6 wrong verdicts on an irrelevant-output case that the
old prompt got 6/6. Not adopted. Needs more cases, especially inconclusive
ones, before touching production.

**Open:** same list as above, plus the Q1 experiment's second run starts
from already-trained parameters (not a clean comparison).

## [22 october 2026] -- Correction: where the cap change landed

The addendum above says the cap raise was "in the following commit". Not
true for 92c7dbc or c9a9f76: both described it without containing it (the
edits were never applied before those commits ran). The real change is the
commit after c9a9f76. Verified there: cap 24000, and a 43,580-char
digit-heavy output gave 23,664 Critic prompt tokens (11,986 at the old
cap). Process fix: edit, show the diff, then commit, never in one step.

## [24 october 2026] -- Analyst verdict wording (rejected) and Coder output rule (kept)

**Analyst schema test v2 (labels and decision rule committed before running,
c0428d3):** asking "does the output match the expected outcome? yes/no/unclear"
and mapping to the verdict in code vs the current prompt, 10 hand-written cases,
5 runs each. Old: 44/50 overall (inconclusive cases 16/20). New: 37/50 overall
(inconclusive cases 7/20). Decision rule (adopt only if overall +10 points and
inconclusive drop <= 10 points) failed on both counts, so the new wording is
NOT adopted. It answered yes/no when the output had no relevant information.
The earlier Q1 gain (0/6 -> 5/6) does not hold up as a general fix. Limits:
short clean outputs, one model, 5 runs per case, a few debatable labels
(mixed_seeds).

**Coder output rule (decision rule committed in 9ee7063):** Q1's old runs
printed per-sample arrays (outputs of 22 KB, 145 KB, 3.3 MB; digit-heavy text
costs about 1 token per char). Appending a rule (under 40 lines / 4000 chars,
no per-sample lists, stop at 1e100 and print 'diverged') gave 7/8 runs exit 0
under 24,000 chars vs 4/8 for the old prompt. Put into the Coder's Rules
block: 6/8 (rule: keep if >= 6/8). Median output 976 chars vs 2,472. Kept.

**Caveats:** one task, 8 runs per arm. Run 1 ignored the rule. Run 3 passed
the count but had no converging run (both runs diverged), so the count does
not show the experiment tests the hypothesis; the Planner spec says "well-tuned"
without a number. The rule's 40-line limit may conflict with tasks like Q2
(weight magnitude at each of 100 iterations); not yet checked in a benchmark
run. The runaway detector did not catch a 3.3 MB output because its lines
differed (it only flags the same line repeated).

## [11 december 2026] -- v2 scoring rules, three v2 runs, Oct 25 findings

**Scoring rules, committed before any v2 output was read:**
benchmark/v2_scoring_rules.md (82df7b2). Amendment 1 (13e571c): when
final_sandbox_output hits its 5000-char cap, the scoring text is the SANDBOX
RESULT of the last passing attempt in the run log (checked: that line held
7210 chars for l2_weight_shrinkage_01, run 3). "Passing" means passed: True in
the log's CRITIC VERDICT line. The verdict_match fields in the v2 results files
are NOT used: they were computed against the labels set before the rules.
The five truth labels in the rules file are still my own and not confirmed.

**v2 decision (a0fe802):** batch_size_gradient_variance_01 and
epochs_always_improve_01 were replaced by batch_size_loss_std_02 and
l2_penalty_train_mse_02, because epochs_always_improve_01 had an ill-posed
ground truth (see the Oct 25 correction above).

**Three v2 runs (results_20261110T110541Z, T115825Z, T125643Z; committed in
fae908c with their logs):** 15 question-runs, 7 reached a verdict, 8 did not
(zero_init_symmetry_01 in all 3 runs; batch in runs 1 and 3; l2_penalty in
runs 1 and 2; lr_divergence in run 3). Under the committed rules: 0 MATCH,
0 MISS, 7 NOT COMPARABLE. These are counts from files, n is tiny, no rate is
claimed. From the logs: 40 Critic-stage attempts, 7 passed, 33 failed. Of the
33, 23 were crashes ("Non-zero exit code") and 10 were Critic-LLM rejections
(run 2: 3, run 3: 7, run 1: 0); no runaway kills or no-output failures.

**Why each verdict-producing run is NOT COMPARABLE (read from the code and
the log, not re-run):**
- run 1 lr_divergence_01: the "well-tuned" run (lr 0.01) itself diverges (loss
  rises every epoch); rates are 0.01 vs 100, not 100x.
- run 1 l2_weight_shrinkage_01: one weight printed per fit (2.932 vs 3.017),
  gap about 2.8%, under the 5% rule.
- run 2 lr_divergence_01: predictions printed, no loss; x and y drawn from one
  running random stream, so the two fits see different data.
- run 2 l2_weight_shrinkage_01: update has the wrong sign (errors = y - pred,
  then weight - lr * gradient), so both fits diverge to about -2e8.
- run 2 batch_size_loss_std_02: the loss is computed on all 1000 samples, not
  the minibatch; printed every 10th step with only the std printed; w and b
  initialised differently per fit; loss still falling.
- run 3 l2_weight_shrinkage_01: w is set once before both loops, so the L2 fit
  starts from the trained weights; gap about 0.3% (my arithmetic from sum x^2
  and lambda 0.1; the printed tail showed 1.007 vs 1.004).
- run 3 l2_penalty_train_mse_02: one MSE per fit (0.009111, 0.3435); theta is
  re-drawn randomly inside each call, so inits differ.
In 7 of 7 the experiment could not test the question, whatever the Analyst
said. This says nothing about Analyst accuracy.

**Corrections:**
- tests/debug_failures.py labels every reason that does not start with a crash
  or kill phrase as CRITIC-LLM-REJECTION, including passes, because it never
  reads passed; it also prints only the last 260 chars. Critic counts I gave
  from it earlier today are withdrawn, as is a "0 verdicts out of 10"
  tally. The log's passed field is the source for Critic outcomes.

**Examples (not rates; I have not seen the Critic prompt):**
- Critic passed code its own reason calls faulty (run 2, l2_weight_shrinkage_01:
  "diverges due to numerical instability, a guaranteed error condition").
- Critic passed code that never resets the weights between fits (run 3, same
  question).
- Analyst said "refutes" while its reasoning says the L2 weights are smaller
  (run 3, l2_weight_shrinkage_01): another #13 example, on a run that is not
  comparable anyway.
- The Coder put the L2 penalty inside the per-sample gradient in two runs
  (run 3 l2_penalty, run 1 l2_weight), which makes the effective penalty much
  larger than the stated lambda.
- The Oct 24 caveat about the 40-line rule and 100-iteration tasks: run 3
  l2_weight_shrinkage_01 printed about 200 lines. Whether the rule was in the
  Coder prompt for that run is not verified here.

**Oct 25 findings (from my session brief; not re-checked today):** three full
v1 runs reached a verdict 2/5, 3/5, 0/5 (matches 1, 1, 0); at that point 11 of
13 failures were Coder crashes, not Critic rejections. Coder single-attempt
exit-0 on the Oct 25 specs: 8-9 of 15, per task 0/6 (zero_init) to 5/6
(epochs). Coder output-size rule A/B: 9/15 vs 8/15 exit-0 with vs without it,
neutral, kept.

**Open:** v1 batch run 20261025T113158Z not read (Analyst misread or cap?);
the fresh-venv import check for c0a0570 not finished; truth labels not
confirmed; zero_init stays reported separately. Decision pending: report the
NOT COMPARABLE count as a pipeline result, or change the Planner to ask for
losses at intervals (needs its own test, rule committed first).

## [13 december 2026] -- v1 batch run 20261025T113158Z read: capped output kept both curves

**Question:** was the Oct 25 batch_size_gradient_variance_01 "inconclusive"
(truth: supports) an Analyst misread, or a cut of the large-batch curve by the
cap? Log run_log_20261025T160623.txt is paired with
results_20261025T113158Z.json (the log names it on line 720).

**Evidence:** the output was 726,312 chars, 10,000 lines per batch size;
"batch size 10" first appears at char 358,571. cap_output keeps the first and
last 12,000 chars. Applying it to the logged output gave 24,037 chars with 346
"batch size 2" lines (steps 0-346, head) and 325 "batch size 10" lines (steps
about 9675-9999, tail). The Analyst's reasoning says the output has only a
batch size 10 curve and "lacks any information" about batch size 2.

**Reading:** that claim is false for the capped text, so this looks like a
misread, not a cap cut. Separately, the capped text compares early training
(batch 2) with late training (batch 10), so even a correct reading had a
weak comparison. I did not confirm the Analyst prompt's exact input beyond
the cap_output call.

**Probable cause of the huge output (hypothesis):** per-step printing for
10,000 steps; this run predates the Coder output-size rule.

## [13 december 2026] -- Confirmation: the Analyst applies cap_output (v1 batch read)

The 13 december entry's conclusion (Analyst misread, not a cap cut) assumed the
Analyst receives cap_output(output). Checked in analyst_agent.py: line 11 sets
shown_output = cap_output(output), and the prompt interpolates {shown_output}
under "Actual experiment output:". git log for agents/output_utils.py and
agents/analyst/analyst_agent.py: the newest commit is fb3ef6d (22 oct, cap
24000), before the 25 oct run, so no later commit changed either file. Not
excluded: uncommitted edits in the working tree on 25 oct (git log cannot show
them). The conclusion stands.

Hypothesis, not tested: the capped text has a marker line "[... 702312
characters omitted ...]" between a batch size 2 head and a batch size 10 tail,
and the model may have read the batch size 2 block as missing because of it.

## [13 december 2026] -- Import check for requirements.txt (c0a0570) completed

c0a0570 says "Verified in a fresh venv", but the original import check was
interrupted before printing. Rerun on 13 december 2026 in /tmp/kepler-check
(Python 3.11.15): pip freeze shows docker 7.2.0, neo4j 6.2.0, ollama 0.6.2,
pydantic 2.13.4, ray 2.56.1 and sentence-transformers 6.1.0, the same pins as
requirements.txt. Importing docker, neo4j, ollama, pydantic, ray and
sentence_transformers printed "imports ok" (42.7 s wall, 5.08 s user CPU; a
torch redirects warning on macOS is not an error). This shows the pinned
packages import. It does not show that the pipeline runs on them, and this
entry does not record how the venv was created. The first attempt failed
because /tmp/kepler-check did not exist.

## [13 december 2026] -- debug_failures.py fixed: PASSED (inferred) label

The 11 december entry says tests/debug_failures.py labels approvals as
CRITIC-LLM-REJECTION because it never reads passed. Fixed in fc0bd0c: the last
attempt of a question with loop_success True is labeled "PASSED (inferred)".
It is inferred because the results JSON critic_history entries hold only
attempt and reason (checked over every benchmark/results_*.json); the passed
field exists only in the run logs. Process note: the commit was made before the
count check below, against my rule of testing first.
Check over the three v2 results files: 23 CRASH, 10 CRITIC-LLM-REJECTION, 7
PASSED (inferred), 40 attempts, matching the counts from the run logs. On the
three Oct 25 files (results_20261025T113158Z, T115826Z, T121757Z) the number of
PASSED (inferred) labels equals the number of questions with loop_success True:
2 and 2, 3 and 3, 0 and 0. The 0 and 0 file has no passing question, so it only
shows that no passes are invented. The inference is verified on these six files
only; no other results file was checked. A real fix would store passed in the
runner's critic_history; not done.

## [13 december 2026] -- Truth labels confirmed (Amendment 2); NOT COMPARABLE handling decided

The 11 december entry says the five truth labels were not confirmed. Amendment 2
in benchmark/v2_scoring_rules.md (0083d1a) confirms all five as written and adds
one rule: if both the tuned and the 100x lr_divergence_01 runs converge, the run
is NOT COMPARABLE. It applies to runs read from that date on; no v2 run was
re-scored.

Decision on NOT COMPARABLE experiments (delegated to Claude in session, recorded
here): (a) for now. The count is reported as a pipeline result: in the three v2
runs, 7 of 7 verdicts were NOT COMPARABLE, 0 MATCH, 0 MISS (n tiny, a count and
not a rate). Candidate (b), not started: change the Planner to ask for losses
at intervals and for matching inits. Per the usual process the decision rule,
including how many extra comparable specs count as an improvement, is written
and committed before any run. The (a) count is the baseline for it.

## [13 december 2026] -- Issue #22: critic_history omits the Critic passed field

Filed #22: benchmark/run_benchmark.py lines 77-80 build critic_history entries
with only attempt and reason, dropping the Critic's passed field (the run logs
print it on every CRITIC VERDICT line). tests/debug_failures.py (fc0bd0c)
infers PASSED from loop_success meanwhile. The issue was created twice by
mistake (#22 and #23, 38 seconds apart, identical bodies); #23 closed as a
duplicate. Cause of the double filing not determined. No code changed yet: the
one-line fix, adding "passed" to the entry, is next, with a stubbed check that
the last entry's passed equals loop_success before any commit.

## [13 december 2026] -- How the v2 runs were launched is not recorded in the repo

benchmark/run_benchmark.py imports only the v1 PLANTED_QUESTIONS, and no .py file
in the repo references PLANTED_QUESTIONS_V2 except its own definition. The three
v2 runs (results_20261110T110541Z, T115825Z, T125643Z) ran the v2 questions, so
they were started some other way. The zsh history has a one-off command from an
earlier run (python -c importing benchmark.run_benchmark as rb, assigning a
filtered list to rb.PLANTED_QUESTIONS, calling rb.run_benchmark(), tee to
run_log_q1q5_*), which shows the runner reads a module-level list that can be
reassigned. It has no command that launched the v2 runs. The v2 launch method is
unrecovered, so those runs cannot be repeated from the repo as it stands.
Fix: a committed v2 runner (next).

## [14 december 2026] -- v2 run 4 (l2_penalty_train_mse_02 only, via benchmark/run_v2.py): NOT COMPARABLE

results_20261213T190154Z.json; full log run_log_v2_20261213T183535.txt is 26.6 MB
(85 lines; line 63, the sandbox result, is 26,629,668 chars) and is kept local, not
committed; a trimmed copy (_trimmed.txt, first and last 5000 chars of that line)
is committed. Analyst verdict inconclusive vs label refutes; scored NOT COMPARABLE
under section 4: the code uses lambda 0.1 (not 10) and each fit draws its own
w and b (C1).

Output: 100 fits in 50 pairs of 10,000 printed epochs (about 1,000,100 lines, 25.6M
chars), no nan/inf; in 50/50 pairs both fits end below their start; in 50/50 the
penalized final MSE is at least 1.05x the unpenalized one, 0 lower. The data agree
with the label's direction but the run is not comparable by the rules.

cap_output gave 24,039 chars with 1 "Without L2" header and 0 "With L2" headers. The
Analyst's reasoning says the final MSEs are "very close"; the log shows otherwise in
50/50 pairs. Hypothesis, only header counts checked: it never saw a labeled
penalized fit.

Planner spec (read from the results file): the task description omits lambda = 10,
which the hypothesis states, and asks for synthetic data "for each epoch" while the
question says same data. The failure to be comparable starts at the Planner, plus
Coder choices (lambda 0.1, 10,000 inner epochs; who chose those is not shown).
The runaway detector did not flag the 1M-line output (epoch numbers differ per
line). Whether the Coder output rule was in this prompt: not checked.

critic_history now stores passed (f472ebc): [True] with loop_success True. No real
False seen yet, so #22 stays open.

Running count over four v2 runs (16 question-runs, run 4 one question): 8 reached a
verdict, all 8 NOT COMPARABLE, 0 MATCH, 0 MISS. Counts, not rates.

## [14 december 2026] -- Planner learning-rate rule test (tests/debug_planner_lr.py): NOT adopted

Log: tests/debug_planner_lr_run_20261214T004500.txt (tee of the run).

Decision rule committed before the run: adopt only if NEW concrete >= OLD concrete
+ 4 and NEW parse failures <= OLD + 1. Result: OLD 11/15 concrete, NEW 14/15, parse
failures 0 and 0. NEW needed 15/15, so the rule is NOT adopted; the threshold is
not changed after seeing the result.

By question (5 samples each): q1 OLD 2/5, NEW 5/5; heldout_small_lr 5/5 and 5/5;
heldout_10x 4/5 and 4/5. The whole gain is in q1, where OLD gave the rates in words
in 3 of 5 plans; the held-out questions were already concrete in OLD (9 of 10), so
this may be a ceiling effect, which n=5 cannot separate from no generalization.

Limits: "concrete" means two numbers within 80 chars after a learning-rate keyword; it
does not check the stated multiple. The one NEW q1 task text printed (run 1) uses
0.01 and 100, which is 10,000x, not the question's 100x; TASK text prints only for
run 1 of each question, so the other ratios were not read. Whether the replacement
of "Research question:" in the Planner prompt took effect was not checked before
the run (only indirect evidence: q1 2/5 to 5/5, "e.g." wording). One run, one
model, n=15 per arm. Covers learning rates only; the lambda omission in v2 run 4
is not tested here. Any further attempt needs a new rule committed first,
including a check of the stated multiple.

## [14 december 2026] -- Planner rule test: prompt anchor confirmed

The previous entry said it was not checked whether the replacement of
"Research question:" in the Planner prompt took effect. grep finds that string at
agents/planner/planner_agent.py line 34, so the NEW arm's rule had an anchor to
attach to. Not checked: that the patched ollama.generate is the call
plan_experiment actually makes, or the final prompt text. The result stays
"not adopted" (14/15 vs the 15 needed).

## [14 december 2026] -- Critic scoring set up (blinded sheet generated, scoring pending)

Plan for human scoring of the Critic's adherence verdicts (the design doc's
reliability step; planner_sound_human_judgment and critic_correct_human_judgment
are still None in every results file). Rubric: benchmark/critic_scoring_rubric.md
(e7c7df3), Amendment 1 sample count (1a86b26), Amendment 2 setup (9647a4a, setup
choices delegated to Claude in session), generator benchmark/make_critic_sheet.py
(d89f75f), all committed before the sheet was generated.

Sample: 18 adherence verdicts (8 passed, 10 rejected) in the four v2 run logs.
Sheet: ~/kepler_critic_scoring/critic_sheet.md, 18 rows shuffled with seed
20261214, no verdicts shown; key in critic_key.json in the same folder, chmod 000
until scoring is finished. Both are outside the repo and are committed together
after scoring. One rater, no agreement statistic. Blinding is imperfect: some
Critic reasons were read earlier in the session.

Status: sheet generated, scoring not started.

## [15 december 2026] -- Critic scoring paused (0 of 18 rows scored)

The blinded Critic scoring (benchmark/critic_scoring_rubric.md, generator
benchmark/make_critic_sheet.py) is paused by my decision. At the last check the
sheet ~/kepler_critic_scoring/critic_sheet.md was unchanged (175070 bytes, 01:14
timestamp, every A and B line blank), so 0 of 18 rows are scored. The key
critic_key.json was last seen chmod 000 and has not been opened. A helper
~/kepler_critic_scoring/fill_row.py (not in git) writes labels into a row and
refuses to overwrite one that already has an A label.

Why paused: the chat walk-through of row 1 was not working for me. Nothing
was scored, so no result is claimed. Options on resume: score a smaller sample
chosen by a rule written before looking at any verdict (a new rubric
Amendment), score all 18 alone in a later session, or have Claude score as a
labeled non-human, non-blind second rater in a separate file.

## [15 december 2026] -- v2 run 5 (zero_init_symmetry_01 only); #22 closed

results_20261215T101918Z.json and run_log_v2_20261215T154228.txt (dd67687), run via
python -m benchmark.run_v2 zero_init_symmetry_01. No verdict: three Coder attempts,
all crashing with TypeError: bad operand type for unary -: 'list' (line 36, then 37
twice). From the code: target comes from y = [[0], [1], [1], [0]], so -target negates
a list; the retries kept it (another #6 example). Not tested: the fix, or the other
problems visible in that code (math.log of a ReLU output that can be 0, the sum over
a single number in d_hidden). The Planner task says "one epoch" and "either small
random values or all zeros"; the code uses max_iterations 10000 and only small random
weights, so it never ran a zero-init arm.

critic_history now stores passed: [False, False, False] with loop_success False here,
and [True] with True in run 4 (results_20261213T190154Z.json). No None values, last
entry equals loop_success in both. #22 closed with that comment; debug_failures.py
keeps its inference for old files. Two files, four attempts.

zero_init_symmetry_01 has now had no verdict in 4 of 4 v2 runs (section 5 of the
scoring rules reports it separately). Counts over the five v2 runs: 17 question-runs,
8 reached a verdict, all NOT COMPARABLE, 0 MATCH, 0 MISS. Counts, not rates.

## [15 december 2026] -- Sandbox output-size limit (exit code -3), adopted by its decision rule

Why: v2 run 4 printed 25.6M chars (1,000,100 lines that differ by epoch number) in
14 s and the runaway detector (same line repeated) did not fire.

Rule committed before the change (3a5447f, tests/test_sandbox_output_limit.py):
adopt only if all 4 cases pass. Baseline (c0ecae9): P1 million distinct lines exit
0, 25,666,670 chars, 9.5 s; P2 500 normal lines exit 0, 4,390 chars; P3 same line
repeated exit -2, 4,417,126 chars; P4 one 2M-char burst exit 0, 2,000,001 chars
(P1 and P4 FAIL, P2 and P3 PASS, as predicted). Change (02e3cf3): MAX_OUTPUT_CHARS
500,000; above it the container is killed, exit code -3, and the returned output is
cut to the first and last 50,000 chars; the Critic gives a size-specific reason for
-3; the repeated-line check still runs first. After (21848d9): P1 exit -3, 100,088
chars, 1.4 s; P2 unchanged; P3 exit -2, 4,725,816 chars; P4 exit -3, 100,096 chars,
0.7 s. All 4 PASS, so adopted. The older sandbox tests (runaway detection,
basic_sanity_check runaway, duration) passed after the change; only their last lines
were read.

Critic -3 branch: checked by hand, then covered by
tests/test_basic_sanity_check_output_limit.py (ab521a1). debug_failures.py got an
OUTPUT-SIZE-KILL label; no real -3 input exists yet.

Limits: the -2 runaway path is still not capped (P3 returned 4.7 MB). Scripts that
print slowly or stay just under 500,000 chars were not tested. Docker's log file
grows until the next 0.5 s poll. This stops one failure mode; it does not make
experiments comparable (shared inits, numbers missing from the spec, and too few
printed values are separate). The limit of 500,000 is a judgment call, not tuned.

## [16 december 2026] -- Planner shared-setup rule test: NOT adopted (3 vs 0, needed +6)

tests/debug_planner_shared_setup.py (rule committed before the run; thresholds and
bundling delegated to Claude in session). 4 paired v2 questions, 5 plans per question
per arm. Result: OLD 0/20 fully concrete, NEW 3/20, parse failures 0 and 0; the rule
was inserted in 20 of 20 NEW calls. Needed NEW >= OLD + 6, so NOT adopted; threshold
unchanged.

Components (of 20): shared initial values OLD 0, NEW 5; shared data OLD 1, NEW 3;
numbers from the question stated OLD 17, NEW 16. By question (NEW): lr_divergence 1,
l2_weight_shrinkage 0, batch_size 2, l2_penalty 0; OLD 0 everywhere.

Reading: OLD almost never states a shared setup (0/20 initial values), consistent with
the C1 failures in v2 runs 1-4; the rule raised it to 5/20, a small effect. Limits:
regex on text; only run 1 of each question was printed, so the other plans were not
read; the numbers check is vacuous for l2_weight_shrinkage (its question has no
number), which inflates both arms; a spec saying "same" does not prove the Coder's
code does it; one model, n=20 per arm. Not tested: moving the instruction into the
Planner example or the Coder prompt, or enforcing shared inits mechanically (Test B).

## [16 december 2026] -- Coder shared-setup rule test: NOT adopted (5 vs 7 violations, needed <= 3)

tests/debug_coder_shared_setup.py (rule committed before the run; threshold and design
delegated to Claude in session). Three task texts copied from the printed OLD Planner
plans of the previous test, 5 generated scripts per task per arm, no sandbox. Metric:
static AST check, violation = a function that calls random.* and has >= 2 call sites
outside itself. Result: OLD 7/15 violations (1 syntax failure), NEW 5/15 (0 syntax
failures); rule inserted in 15/15 NEW calls. Needed NEW <= OLD - 4 (<= 3), so NOT
adopted; threshold unchanged.

By task (OLD, NEW): l2_weight 2, 0; batch 2, 3; l2_penalty 3, 2. Reading: baseline of
about half the scripts drawing a random start inside a function called more than once
matches the v2 C1 failures; the rule helped on l2_weight only (5 scripts) and did not
help on batch; 7 vs 5 of 15 is within sampling noise. Limits: static call sites, not
runtime; a function that draws minibatch indices with random is flagged even if the
initial values are shared, so the batch numbers may overcount (flagged batch scripts
not read yet); a script avoiding the pattern may still be wrong; one model,
temperature 0.7, n=15 per arm. Generated scripts are in
tests/debug_coder_shared_setup_scripts_OLD.txt and _NEW.txt. Not tested: sampling
minibatch indices separately from initial values in the metric, or enforcing shared
initial values mechanically in the benchmark.

## [17 december 2026] -- Coder shared-setup test: flagged batch scripts read (metric overcounts)

Read the three flagged NEW batch scripts (runs 1, 2, 5 in
tests/debug_coder_shared_setup_scripts_NEW.txt). Runs 1 and 2 create data and
initial parameters once at the top level and pass copies or reset from them; the only
random call inside the flagged function is random.sample for minibatch indices, so
the flag is a false positive for the shared-start defect. Run 5 is a real violation of
a different kind: w and b are module-level lists mutated in place and never reset, so
batch size 64 starts from the weights left by batch size 4 (the metric flagged it
because of random.sample, not because of this; it would miss this pattern otherwise).
Also read from the l2_penalty scripts printed alongside: runs 1 and 5 draw theta with
random.gauss inside a function called twice (true violations); runs 2-4 share the
start. So the batch counts (OLD 2, NEW 3) do not measure the defect. The test verdict
(NOT ADOPTED, NEW 5 vs OLD 7) stands under the committed rule; the metric needs a new
rule (exclude index sampling; add in-place mutation of module-level parameters) and a
re-score of the saved scripts before it is used again. Not done. Other defects
noticed by eye and not run: swapped gradient terms in l2_penalty run 3, returned loss
before the last update in run 4.

## [17 december 2026] -- Shared-setup scripts re-scored with a refined metric (informational)

tests/rescore_shared_setup.py (a210609, rule committed before counting). Re-scores the 30
saved scripts from tests/debug_coder_shared_setup.py with a refined static metric:
violation = function with >= 2 outside call sites that draws random values other than
index sampling, or mutates a module-level name by subscript. Sanity gate passed
before counting (reproduces my 8 hand labels on the NEW scripts I had read). Result: OLD
6/15 (1 syntax failure), NEW 3/15 (0 syntax failures); old metric gave 7 and 5.
By task (OLD, NEW): l2_weight 2, 0; batch 1, 1; l2_penalty 3, 2. The informational
line says NEW <= OLD - 4 is not met (gap 3). NEW batch runs 1 and 2 are clean now
(index sampling only); batch run 5 remains (in-place mutation). OLD batch run 5 flipped
from flagged to clean; not read. Limits: metric designed after reading some of the data,
so this re-uses the same data and is not an adoption test (a fresh run under the new
metric is needed); static call sites only; randint for initial values and
append/global mutation are missed; one model, temperature 0.7, n=15 per arm.

## [17 december 2026] -- Coder shared-setup rule, fresh test under the refined metric: ADOPT by its rule (2 vs 6)

tests/debug_coder_shared_setup_v2.py (rule committed before the run; sample size and
threshold delegated to Claude in session). 4 tasks x 5 scripts per arm, metric imported
unchanged from tests/rescore_shared_setup.py. The 4th task (lr) is an OLD-arm Planner
plan; the other three are the previous test's tasks. Result: OLD 6/20 violations, NEW
2/20, syntax failures 0 and 0; rule inserted in 20/20 NEW calls. Needed NEW <= OLD - 3,
so ADOPT by the committed rule.

By task (OLD, NEW): l2_weight 0, 0; batch 2, 0; l2_penalty 2, 2; lr 2, 0. Reading: the
gain is in batch and lr; l2_penalty, where the defect first showed, did not change. The
margin is one script past the threshold, and earlier tests (7 vs 5 and 6 vs 3 on the
saved scripts) did not clear theirs, so this is suggestive, not established. Limits:
static metric (no sandbox run, passing scripts may still be wrong), one model at
temperature 0.7, three of four tasks reused, n=20 per arm. Scripts in
tests/debug_coder_shared_setup_v2_scripts_OLD.txt and _NEW.txt; clean NEW batch and lr
scripts not read yet. The Coder prompt in agents/coder/coder_agent.py is NOT changed
yet: the rule exists only in the test.

Follow-up on the earlier re-score entry: OLD batch run 5 (flipped from flagged to clean
by the refined metric) was read and is clean on the shared-start question: data made once at
top level, w and b set locally per call, random used only for index sampling. It has other
defects not tested by the metric (batch size 64 branch indexes a list with a list;
divides by batch_size with 100 samples), not run.

## [18 december 2026] -- Coder shared-setup: two NEW scripts read; adoption held, metric misses repeated top-level draws

Read NEW batch run 1 and NEW lr run 1 from tests/debug_coder_shared_setup_v2_scripts_NEW.txt
(the entry above said clean NEW scripts were not read yet). lr run 1 is clean: data made
once, each condition gets w_init = [0.1] * n, sgd builds new w lists; random.shuffle only
changes visiting order (consumes random numbers, so the two conditions see different
orders). batch run 1 is NOT clean though the metric passes it: data is shared, but
theta = [random.random()] appears twice at top level, once per batch size, so the two
conditions start from different values. The metric only looks inside functions called
>= 2 times, and this script has no such function (it repeats the loop body), so it is
invisible to the check. Consequence: part of NEW's 2/20 may be scripts that avoid helper
functions, not scripts that share starts; the same could hold for OLD. Only two NEW
scripts were read, so how common this is is unknown. The ADOPT by the committed rule
stands as a record, but adoption into agents/coder/coder_agent.py is HELD: the prompt is
unchanged. Plan: extend the metric (two or more top-level assignments of the same name
from a non-index random call), commit that rule before counting, re-score the 70 saved
scripts (30 + 40), and read the disagreements. Existing Coder prompt test for the output
rule: tests/test_coder_prompt_output_rule.py (not read); a shared-setup prompt test
would follow its style.

## [18 december 2026] -- Extended shared-setup metric: the 6 vs 2 result does not hold (7 vs 5)

tests/rescore_shared_setup_v2.py (84d2289, rule committed before counting) extends the
earlier metric with: two or more top-level assignments to the same name whose right side
calls random.* other than index sampling. Sanity gate passed (flags NEW batch run 1, keeps
the 8 earlier hand labels). Re-scored 70 saved scripts. Violations, earlier metric vs
extended: test 1 OLD 6 vs 7, NEW 3 vs 4; test 2 OLD 6 vs 7, NEW 2 vs 5. Under the extended
metric test 2 reads OLD 7, NEW 5, which would not meet the committed NEW <= OLD - 3 bar
that it met on the earlier metric (6 vs 2). Newly flagged: test 2 NEW batch run 1 (theta
drawn twice), l2_weight runs 4 and 5 (weights, w drawn twice at top level), OLD l2_weight
run 5; test 1 OLD l2_weight run 3 and NEW l2_weight run 1 (w and b). Reading: the NEW
arm had more scripts that repeat code at top level instead of using a helper function,
which the earlier metric could not see. The Coder shared-setup rule is therefore NOT shown
to reduce the defect: the earlier ADOPT stands as a record, adoption into
agents/coder/coder_agent.py stays held, and the prompt is unchanged. The defect itself is
common in OLD (6-7 of 15-20 scripts). Informational only (metric designed after reading
scripts); a fresh run under the extended metric would be the adoption test. Limits: static;
l2_weight runs 4 and 5 flags were not read [update here if read]; randint for initial
values and loop-level draws are not covered; one model, temperature 0.7.

## [18 december 2026] -- Decision: honest-limitations write-up next (delegated to Claude in session)

Chosen next step: a README that reports what was measured, including the failures,
instead of a third attempt at the paired-fit defect. Reasons: two prompt-level fixes
did not clear their committed bars under the refined metrics (Planner 3 vs 0 of 20,
needed +6; Coder 6 vs 2 on the earlier metric but 7 vs 5 on the extended one);
the benchmark has 0 MATCH and 0 MISS across the v2 runs, all verdict-producing runs
NOT COMPARABLE; sessions are short and internship prep has priority.
Deferred, not tried: a pre-sandbox gate that checks generated code for the shared-start
patterns; a larger Coder model; the paused Critic scoring (0 of 18 rows). Coder
prompt in agents/coder/coder_agent.py unchanged.

## [19 december 2026] -- graph_client: Neo4j settings read from the environment

memory/knowledge_graph/graph_client.py had the Neo4j URI, user and password as string
literals in a public repo. They now come from NEO4J_URI, NEO4J_USER and NEO4J_PASSWORD
with the old values as defaults, so nothing changes for the local container. This makes
the credentials configurable; it does not remove the default password from the file, and
the old literal remains in earlier commits (history was not rewritten; it is a local dev
container password). Checked: tests/test_graph_client_config.py (config lines in
isolation, defaults and overrides) and one real query returning [{'ok': 1}] with the
defaults. Not checked: a real connection with a non-default password. A first attempt
at this check ran in /tmp/kepler-clone (a throwaway clone) and tested the old code; it
was discarded and redone in the real repo.

## [19 december 2026] -- Correction: the clone attempt was pushed, not discarded

The previous entry says the first attempt at the graph_client change, run in
/tmp/kepler-clone, was discarded. GitHub shows it was pushed: commit 7225489 (same
message, same two files, empty diff against the redone local commit e931212). The
local copy was dropped as a duplicate by git pull --rebase after the push was rejected
(fetch first). Result: one graph_client commit in history, content as described there.
Cause of the push from the clone not confirmed (the clone's origin is this repo).

## [19 december 2026] -- Coder LLM cost now stored per attempt; stale test fixed

run_loop.py (039e8e8): history entries now carry "coder_cost" (the dict from generate_code),
so log_trajectory stores the Coder cost per attempt through history. Planner costs are
still only printed. Covered by tests/test_run_loop_coder_cost.py (stubbed model, sandbox
and Critic). Process note: the commit was made before running the existing
tests/test_run_loop_sandbox_calls.py, against my rule. That test was already failing at
29f42bb (ValueError: too many values to unpack): its stubs return a bare string while
generate_code has returned (code, cost) since ae268c3. Stubs fixed in a separate commit.
A sweep of 8 other tests passed (output utils, retry prompt, Coder prompt output rule,
prompt cap, Critic runaway, Critic output limit, graph config, Coder cost). Tests not run:
the context-window tests, sandbox duration and runaway detection, others in tests/.
Not checked: whether log_run_to_graph reads history in a way the new key could affect.

## [19 december 2026] -- Planner LLM cost now persisted in the trajectory record

502b460: log_trajectory takes an optional planner_cost and writes it as "planner_cost" (None
when not given); run_multiple_experiments takes an optional planner_costs list and passes
planner_costs[i] with each spec; the __main__ block passes planner_costs. Existing callers
unchanged (only one call site each, found by grep over *.py). Tests, all run before the
commit: tests/test_log_trajectory_planner_cost.py (new, passed), test_run_loop_coder_cost,
test_run_loop_sandbox_calls (both passed). Not run: python -m run_loop end to end (needs
Ollama, Docker, Neo4j and Ray together), so the Ray path with the new history key and the new
argument is unexercised. #15 now has a comment with what is stored and what is not (Analyst
and Director costs, budget enforcement).

## [20 december 2026] -- End-to-end run_loop check: Coder and Planner costs stored

Real run of python -m run_loop (Director, 3 Planner variations, Ray, 3 loops). The three new
trajectory files (20261219T132608Z, T132610Z, T132641Z) each hold a planner_cost dict that matches
the printed Planner cost for that variation (626, 630, 617 tokens), and coder_cost on every attempt
([True, True, True], [True, True, True], [True, True]). Outcomes: variations 1 and 2 failed after 3
attempts (TypeError and NameError crashes; variation 2 repeated the same len() error on attempts 1
and 3, variation 1 repeated 'float' object is not iterable on attempts 2 and 3: issue #6);
variation 3 passed on attempt 2 and the Analyst said supports with a cherry-picking warning (2 of
10 similar data points quoted); not scored against any rule, and the script is weak evidence. Coder
calls took 124-451 s each with three loops sharing one Ollama server. Three hypothesis/run nodes
were added to the real Neo4j graph (ids ...:81 to ...:84). The stub-only caveat in the 502b460
entry is now resolved for these three runs; Analyst and Director costs are still not stored.

## [21 december 2026] -- Coder model A/B (7B vs 14B): stopped, result void; 14B unusable on this laptop

tests/debug_coder_model_ab.py (rule committed in 8185f93 before running): 5 tasks x 3 scripts per
arm, 7B vs qwen2.5-coder:14b, each script run once in the sandbox. Stopped by me after the 7B arm
(15 scripts) and the first 3 of 15 14B scripts because the laptop (M5 Air, 16 GB) slowed down a lot.
Generation time per script: 7B 40-128 s (mostly 45-70 s); 14B 4371, 2412 and 1880 s (31-73 min) for
the three l2_weight scripts, about 40-90 times slower on the same prompt. The Coder prompt asks for
num_ctx 32768; a trivial prompt took 37-52 s on the 14B with 100% GPU at 9.3 GB and context 4096, so
the cost seems to come from the real prompt and context size (not measured further). Full NEW arm
would have been roughly 8-17 hours. Decision rule outcome: VOID (needed 15 scripts per arm, NEW has
3); no adoption or rejection is claimed.

7B baseline on these 5 tasks (first attempt, 15 scripts): exit 0 in 6, exit 1 in 6, syntax failure in
2 (batch run 1, lr run 1 never reached the sandbox); zero_init 0 of 3 at exit 0; shared-start
violations (extended metric) flagged in 6 of the 13 scripts that parsed. The 14B's three l2_weight
scripts all exited 0 (two flagged), which shows nothing about its ability at n = 3. Results in
tests/debug_coder_model_ab_results.json. Not tried: a smaller 14B run (shorter context, fewer
scripts), another machine, or a hosted model.

## [22 december 2026] -- Analyst and Director LLM cost persisted in the trajectory record

0e205f9: log_trajectory takes optional analyst_cost and director_costs and writes them as
"analyst_cost" and "director_cost" (None when not given); run_multiple_experiments takes
director_costs and passes analysis["llm_cost"] (None when the loop failed and the Analyst did not
run); the __main__ block passes {"topic_area": ..., "research_question": ...}. The Analyst needed no
change: grep shows llm_cost on all three return paths of analyze_result (lines 74, 89, 92). The
Director cost is the same two dicts in every trajectory of a run (one Director call feeds three
variations). Tests run before the commit: the new stubbed test and the Planner, Coder-cost and
sandbox-calls tests, all passed. Not run: python -m run_loop end to end for these two arguments.
Also fixed earlier today (c6287e0): test_run_loop_sandbox_calls now stubs task_adherence_check and
needs no Ollama. Open on #15: cost or budget enforcement only.

## [23 december 2026] -- Neo4j environment variables checked against a real non-default password

Follow-up to the entry on graph_client reading its settings from the environment, which listed a
real connection with a non-default password as not checked. Checked now with a throwaway container
(neo4j:5, name kepler-neo4j-test, ports 7688 and 7475, NEO4J_AUTH password different from the
file's default), removed afterwards; the real kepler-neo4j container and its graph were not used.
With NEO4J_URI and NEO4J_PASSWORD set for the single command, run_write_query('RETURN 1 AS ok')
returned [{'ok': 1}]; with a wrong password it failed with AuthError
(Neo.ClientError.Security.Unauthorized). NEO4J_USER was not varied (default neo4j in both runs);
it is covered only by tests/test_graph_client_config.py. The default password literal is still in
the file and in earlier commits.

## [24 december 2026] -- End-to-end run_loop check: Analyst and Director costs stored

Real run of python -m run_loop on 23 december (log in benchmark/run_loop_check_*.txt): all three
variations succeeded (2, 3 and 2 attempts). The three new trajectory files (20261223T131221Z, T131236Z,
T131305Z) hold planner_cost 617, 618, 632 tokens; analyst_cost 783, 484, 560; director_cost with the same
topic_area 339 and research_question 891 in all three (one Director call per run); coder_cost on every
attempt. The Analyst verdicts printed were refutes, inconclusive, supports with no warnings; they are
pipeline output, not benchmark results (these Director-proposed questions are outside the scoring rules).
This resolves the stub-only caveat in the 22 december entry for Analyst and Director storage. Two
trajectory files from 22 december (T202145Z, T202146Z) already carried director_cost from an earlier
run I did not note at the time; both had success False, so analyst_cost was None there. Open on #15:
cost or budget enforcement only. The run added one hypothesis and three Run nodes to the real graph (ids
...:90 to ...:92 for the runs).

## [25 december 2026] -- Soft shared-setup check recorded per attempt (not blocking)

d1da0bb adds agents/coder/shared_setup_check.py (check_shared_setup, reusing check_v2 from
tests/rescore_shared_setup_v2.py unchanged) and tests/test_shared_setup_check.py, which requires it to
agree with check_v2 on all 70 saved scripts from the two Coder shared-setup tests (23 flagged; not
broken down by arm). 25b22b0 wires it into run_loop.py: each history entry now carries
"shared_setup_flags" (list of (name, kind), [] when nothing is flagged, None when the code does not
parse). It is a soft check: it never blocks the sandbox run and does not change the retry prompt.
A blocking gate was deliberately not built: the metric was designed after reading scripts, is static,
and misses randint for initial values and append/global mutation, so a wrong flag would waste one of
three attempts. Tests run before the commit: tests/test_run_loop_shared_setup_flags.py (new),
test_run_loop_coder_cost, test_run_loop_sandbox_calls and test_shared_setup_check, all passed. Not
run: python -m run_loop end to end, so the import inside the Ray workers and the key in a real
trajectory file are unchecked. Open: how often the flag fires on real runs, and a decision rule for
blocking or for feeding the flag to the Coder as a retry reason.

## [28 december 2026] -- Soft shared-setup check verified on a real run

Real python -m run_loop run (log benchmark/run_loop_check_20261226T092945.txt, committed in ec8c28d;
started 26 december 09:29, trajectories written 27 december). In trajectory 20261227T103044Z (success False,
3 attempts) every attempt carries shared_setup_flags [["gradient_descent", "random-in-function"]], so the
import resolves inside the Ray workers and the key reaches the trajectory file. That is 3 flagged attempts in
one trajectory; it says nothing about how often the check fires in general. A second trajectory
(T103317Z) was written but its flags are not recorded here, and the third variation's file was not seen. The
run spanned more than a day; the cause was not determined. An empty log
benchmark/run_loop_check_20261227T160026.txt is untracked and not committed. The check stays soft.

## [29 december 2026] -- Follow-up: shared-setup flags for all three variations

Read from the trajectory files of the run in the previous entry. T103044Z (success False): 3 of 3 attempts
flagged (gradient_descent, random-in-function). T103317Z (success True): 2 of 2 flagged
(mini_batch_gradient_descent, random-in-function). T103420Z (success True): 1 attempt, not flagged. So the
third file, not seen when that entry was written, exists. Total 5 of 6 attempts flagged, from one run; this is
not a general rate, and whether the flags are correct was not checked against the scripts. The check log was
committed before the run had finished; its last 69 lines were added in 9d3cc60.

## [29 december 2026] -- Trajectory files were overwriting each other; fixed

log_trajectory named files by UTC time to the second and opened them with "w". Reproduced: two quick calls
gave one file. Test rule committed first (707578f): 20 back-to-back calls must leave 20 files; it failed
with 1 file before the fix and passed after. Fix (4de866d): microseconds added to the timestamp.
Damage, from a Neo4j query on Run.trajectory_file: 13 paths are shared by more than one Run node (12 by two,
20260802T024717Z by three), so 14 trajectory records were overwritten, from 1 august to 22 december. The
graph keeps those Run nodes, but their path now holds a different run's record. Not checked: whether any
earlier conclusion in these notes relied on a lost file. benchmark/run_benchmark.py line 86 uses the same
seconds-only format and is not yet checked.

Checked afterwards: run_benchmark.py writes one results file per whole run, so a same-second collision would need two runs finishing together. Left unchanged.

## [29 december 2026] -- One crashed Ray task no longer loses the whole run

run_multiple_experiments fetched all results with one ray.get, so a raising task stopped the run before any
variation was logged. Test rule committed first (5cafe0d); it failed with RuntimeError before the fix and
passed after. Fix (7b533ed): each result is fetched separately; a crashed variation is printed and logged as
success False, attempts 0, empty history (its attempt history and error are not saved). Tested with stubbed
Ray only, not with a real worker crash. Still open: an exception in the Analyst or in either logger still
stops the loop. The other run_loop tests were run after the change; test_budget_exceeded_flag failed because
its stub predated generate_code returning (code, cost) (ae268c3). Fixed in 0e31667, which also adds an
assertion; it passed with real containers.

## [29 december 2026] -- Runaway detector no longer kills repeated converged values

The detector flagged any 15 identical lines, so a converged "loss = 0.0100" counted as a runaway; "inf" also
matched inside "info" and "inference". No saved trajectory file contains a runaway kill, but 14 records were
overwritten and cannot be checked. Rule committed first (d8ae3b3): nan/inf as whole words at 15 repeats,
any other identical line only at 10,000. It failed on 3 of 7 cases before the change and passed after
(63a0759). The runaway detection, output limit (P1-P4, 0 failing), basic_sanity_check runaway and duration
tests exited 0 with real containers. Cost: a slow stuck loop without nan/inf now runs until the timeout.
Unchanged: the -2 path does not cap output (P3 returned 4.6 MB). Results from before and after 63a0759 use
different runaway rules.

## [29 december 2026] -- Soft stated-lambda check added (not wired in)

agents/coder/stated_numbers_check.py: if the question states lambda = N, is a lambda-like name bound to N?
Test rule with 9 hand-written cases committed first (a231208); passed with 1ed5eed. Replay on the logged
l2_penalty_train_mse_02 scripts in benchmark/run_log_v2_*.txt (9 scripts, done by Claude from a clone with a
throwaway script that is not committed): 5 ok, 4 missing, each agreeing with the value set in the code
(10 or 0.1). One question, one number, one reader; not a general accuracy figure. ok does not show the value
is used correctly. Not done: wiring into run_loop or the benchmark runner, and other stated numbers.

## [29 december 2026] -- Benchmark records the stated-lambda flag

Each critic_history entry in results files now has "stated_lambda", judged against the research question, not
the Planner's task text. Test rule committed first (751248d); it failed with [None, None] before the change
and passed after, with the model calls stubbed. No real benchmark run yet. The flag does not block, does not
reach the retry prompt and does not change v2 scoring.

## [29 december 2026] -- First real run with stated_lambda: NOT COMPARABLE despite match=True

l2_penalty_train_mse_02, benchmark/results_20261229T121703Z.json. Both attempts flagged "missing"; the code
uses lambda_ = 0.1, so the flag is correct. Analyst said refutes (the label), but under v2 section 4 the run is
NOT COMPARABLE: lambda is not 10, the two fits draw different random starting weights (C1), and one MSE is
printed per fit (C4). The Planner's task text dropped "lambda = 10" and also asked for "one iteration" (the code
ran 10,000). The Critic failed attempt 1 and passed attempt 2; the two scripts read as identical and gave the
same output, and attempt 1's reason cites a division by zero the task does not mention.

## [29 december 2026] -- Coder prompt now includes the research question

A/B with the rule committed first (52cd30f), 10 scripts per arm, task text from results_20261229T121703Z:
stated_lambda ok OLD 0/10, NEW 9/10; exit 0 OLD 8, NEW 7; ADOPT (2f538be). Wired in after a test rule
(bd1a13f): first and retry Coder prompts carry the question; the Critic still gets only the Planner's task
text. Also applies to the normal run_loop (Director question), which the A/B did not cover. Limits: one
question, one task text; ok only shows lambda is bound to 10, not that a run is comparable. Benchmark results
from before and after this change use different Coder prompts. No full run since the change.

## [29 december 2026] -- Full run after the prompt change: lambda ok, sandbox failed, retries did not change the code

benchmark/results_20261229T133108Z.json (log run_log_v2_20261229T185730.txt). All 3 attempts stated_lambda ok
and pass l2_penalty=10; all crashed on random.normal (does not exist). No verdict. The three scripts are byte
identical (same md5), although attempts 2 and 3 were given the traceback. Cause not established. One run.

## [29 december 2026] -- Retry prompt "change the failing line": REJECT

Rule committed first (94145d7). Same failing script (random.normal), 10 retries per arm: exit 0 OLD 2, NEW 4;
returned the failing script unchanged OLD 8, NEW 6. Needed NEW >= 7 and a gain >= 4. Not adopted. Across both
arms all 14 failures were the unchanged script and all 6 changed scripts exited 0. One failing script only.
Untested idea: a retry that does not show the failing code.

## [29 december 2026] -- Retry prompt "change the failing line": REJECT

Rule committed first (94145d7). Same failing script (random.normal), 10 retries per arm: exit 0 OLD 2, NEW 4;
returned the failing script unchanged OLD 8, NEW 6. Needed NEW >= 7 and a gain >= 4. Not adopted. Across both
arms all 14 failures were the unchanged script and all 6 changed scripts exited 0. One failing script only.
Untested idea: a retry that does not show the failing code.

## [29 december 2026] -- Retry prompt "change the failing line": REJECT

Rule committed first (94145d7). Same failing script (random.normal), 10 retries per arm: exit 0 OLD 2, NEW 4;
returned the failing script unchanged OLD 8, NEW 6. Needed NEW >= 7 and a gain >= 4. Not adopted. Across both
arms all 14 failures were the unchanged script and all 6 changed scripts exited 0. One failing script only.
Untested idea: a retry that does not show the failing code.

## [31 december 2026] -- Correction: duplicated entry

The entry "Retry prompt change the failing line: REJECT" appears three times because its command was run more than once. It records one experiment, run on 30 december (not 29 as headed). Left in place because this log is append-only.

## [01 January 2027] -- Retry without the failing code: REJECT

Rule committed first (b7e24ee). Same failing script, 10 retries per arm: exit 0 with current prompt 1, without code 4; identical to the failing script 9 and 0. Needed >= 7 and a gain >= 4. Not adopted. One failing script only.

## [01 January 2027] -- Soft stated-batch-size check added (not wired in)

check_stated_batch_size: every batch size stated in the question must be bound to a batch-like name. Test rule committed first (8dfeb6f); 8 hand-written cases pass, and the lambda test still passes. Not replayed on logged scripts and not wired into the benchmark.

## [01 January 2027] -- Total compute budget now stops retries

Test rule committed first (e22c00f); it failed before the change and passed after. No new attempt starts once total sandbox time exceeds compute_budget_seconds; "attempts" now reports attempts actually run. A running attempt is not cut short, so the total can still exceed the budget by one attempt. LLM time and tokens are not counted. Runs after this change may get fewer attempts than earlier ones.

## [02 January 2027] -- Template run for l2_penalty_train_mse_02: REJECT, first comparable run

Rule committed first (f08f566). The model wrote only step(); the harness fixed data, init, lambda = 10, lr and steps. 1 of 10 comparable (needed 5), and that one was MATCH (refutes). First comparable run; a template run, not added to v2 totals. It does not show the model can design an experiment. Of runs 1-5 (6-10 not read): 3 correct; 2 and 4 did not divide by n; 5 never updated b and did not divide by n; 1 had break outside a loop. Runs 1 and 5 include divergence checks not asked for; the Coder standing prompt is a possible cause, untested.

Clarification: in the entry above, "3 correct" means run number 3 was correct, not three runs.
