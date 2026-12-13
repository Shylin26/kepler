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
(none yet)
