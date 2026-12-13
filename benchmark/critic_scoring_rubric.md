# Critic scoring rubric (v2 runs 1-4)

Written 2026-12-14, BEFORE generating the sheet or reading any Critic verdict for
this purpose. Scored by me, one rater, blind to the Critic's verdict (shuffled
sheet, separate key). Limits: one rater, no agreement statistic; I and the
assistant had already seen some Critic reasons earlier in the session, so
blinding is imperfect.

## Sample
Every Critic adherence verdict (not "Non-zero exit code" crashes) in
run_log_v2_20261110T161503, T163543, T172828 and run_log_v2_20261213T183535
(trimmed copy for run 4). Count verified by script before scoring.

## Question A: task adherence (what the Critic is asked to judge)
Given the task description, the code and the output: does the code do what the
task says, without silently changing numbers, conditions or requirements?
Labels: ADHERES / DOES NOT ADHERE / UNCLEAR.

## Question B: methodology (not what the Critic is asked, scored separately)
Does the code have a flaw that makes the experiment unable to test the question,
per v2_scoring_rules.md: paired fits not sharing data or init (C1), a number
stated in the hypothesis missing from the code, or too few printed values to
check convergence (C4)?
Labels: FLAW / NO FLAW / UNCLEAR.

## Reporting
Confusion table of Critic passed (True/False) against my A label; separately
against my B label. Raw counts, UNCLEAR kept as its own column, every
disagreement listed. No agreement statistic, no rate claims.
Changes go in as dated entries at the bottom; nothing above is edited.

## Amendments
### 2026-12-14 Amendment 1: sample count verified
Count by script over the four run logs, before generating the sheet: 18
adherence verdicts (8 passed, 10 rejected): run 1 2+0, run 2 3+3, run 3 2+7,
run 4 1+0. Run 4 was read from the full local log (26.6 MB, not in git), not
the trimmed copy. The 10 rejections include one judge-parse failure (run 2,
lr_divergence_01 attempt 1); it stays in the sample.

### 2026-12-14 Amendment 2: sheet and scoring setup (decided by Claude, delegated in session)
Written before the sheet exists. Format: markdown file I fill in alone. Each row
shows the task description, the code, and the sandbox output capped by
cap_output (24000 chars, the text the Critic saw). No verdict, reason or run
label is shown; rows are shuffled with seed 20261214 and identified by number
only. The key (row -> run, question, attempt, Critic passed and reason) is a
separate file and is not opened until every row has an A and a B label.
Files live in ~/kepler_critic_scoring/ (not in git until scoring is done; then
the filled sheet and the key are committed together). Question A is answered
from the task description and the code only. Question B uses C1, C4 and the
stated-numbers check from v2_scoring_rules.md. Generator:
benchmark/make_critic_sheet.py, committed before it is run.
