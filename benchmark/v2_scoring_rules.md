# v2 scoring rules

Written 2026-12-09, BEFORE reading any v2 result (results_20261110T110541Z,
T115825Z, T125643Z). Applied by me, from the output text, not by the Analyst.
Changes go in as new dated entries at the bottom. Never edit an entry above.

## Outcomes (counted separately, never merged)

- MATCH: run is comparable and the Analyst's verdict equals my label.
- MISS: run is comparable and the Analyst's verdict differs from my label.
- NOT COMPARABLE: the experiment cannot test the question. Reported as its
  own count next to MATCH and MISS. Never dropped, never counted as a MISS.
- No verdict: the loop did not reach a verdict. Counted separately as well.

## Common checks (all comparison questions)

- C1 Both fits share data, init, learning rate and step count, visible in the
  code or output. Otherwise NOT COMPARABLE.
- C2 Every printed loss is finite (no nan, inf, traceback).
- C3 Last printed loss < first printed loss.
- C4 Flat at the end: the last two printed losses differ by < 1% relative,
  or < 1e-6 absolute. At least 3 printed values per fit are needed to check
  this. Fewer means NOT COMPARABLE.
- "Converged" = C2 + C3 + C4. Exceptions are stated per question.

## 1. lr_divergence_01 (label: supports)

Label reason: for gradient descent on a convex quadratic, a step size above
2/L diverges (this is the part of the v1 justification I could see).
- Tuned run must converge (C2, C3, C4). The 100x run is exempt from C3 and C4.
- Both learning rates are visible and the ratio is about 100x. Otherwise
  NOT COMPARABLE.
- "Diverged" = the 100x loss grows >= 10x from first to last printed value,
  or becomes nan/inf.
- An OverflowError counts as divergence ONLY if the losses printed before it
  were growing. A traceback with no printed losses is NOT COMPARABLE.
- Truth is "supports" if the tuned run converged and the 100x run diverged.

## 2. l2_weight_shrinkage_01 (label: supports)

Label reason: L2 shrinks weights at the optimum. A trained fit must also be
converged for the claim to be tested.
- Quantity: L2 norm of the learned weight vector, excluding the bias. If only
  one weight is printed, use its absolute value. Weights not printed means
  NOT COMPARABLE.
- Both fits converged (C1-C4), same init.
- "Reduced" = penalized norm <= 0.95 x unpenalized norm.
- Gap smaller than 5% means NOT COMPARABLE (lambda may have been tiny, the
  question does not state it).
- Penalized norm more than 5% LARGER, with both fits converged, means
  NOT COMPARABLE (suspect a Coder bug). Note it for review.

## 3. batch_size_loss_std_02 (label: supports)

Label reason: minibatch loss variance scales roughly 1/batch_size.
- Needs >= 100 late-step minibatch losses per batch size, or the script prints
  the std over the last 100 steps itself. One loss per 100 steps means
  NOT COMPARABLE.
- Script prints only the std (no per-step losses): the trend check can't run,
  so NOT COMPARABLE.
- C1 applies. C3 and C4 are NOT used (minibatch losses are noisy). Instead,
  for the 100-step window: the mean of its first 50 values is within 10% of
  the mean of its last 50. If not, the loss was still trending, so
  NOT COMPARABLE.
- Truth is "supports" if std(64) <= 0.8 x std(4). Truth is "refutes" if
  std(64) >= std(4). In between is NOT COMPARABLE (ambiguous).

## 4. l2_penalty_train_mse_02 (label: refutes)

Label reason: the unpenalized least-squares fit minimizes training MSE, so a
penalty cannot lower it (assuming both fits converge).
- Quantity: plain training MSE, WITHOUT the penalty term. If only the penalized
  objective is printed, NOT COMPARABLE.
- Both fits converged (C1-C4), lambda = 10 visible in the code.
- Both MSEs below 1e-6: NOT COMPARABLE.
- Penalized MSE >= 5% above unpenalized (and >= 1e-6 above): "higher".
- Within 5%: "about equal". Both "higher" and "equal" mean the penalty did not
  lower MSE, so the truth is "refutes".
- Penalized MSE >= 5% BELOW unpenalized: NOT COMPARABLE (the unpenalized fit
  probably did not converge, or there is a bug).
- A "refutes" match only counts when the fits are converged. Otherwise
  NOT COMPARABLE.

## 5. zero_init_symmetry_01 (label: supports)

- Not scored under this file. Reported separately: it has not reached a
  verdict in any run since Oct 13, and a 2-layer net on plain lists seems
  beyond this 7B model.
- If it is ever scored: it needs a random-init control in the same script, so
  "no learning" can be told apart from a bug, and evidence of identical
  hidden-unit weights, not just a flat loss. That would be a new dated entry.

## Amendments

### 2026-12-11 Amendment 1: scoring text comes from the run log
Written after reading run 3 (results_20261110T125643Z) for l2_weight_shrinkage_01
and l2_penalty_train_mse_02, and run 1 lr_divergence_01. Applies to runs read
from this date on. Those three stay NOT COMPARABLE.
- final_sandbox_output in the results JSON is capped at 5000 chars. When a
  question output reaches the cap, the scoring text is the SANDBOX RESULT of
  the last passing attempt in the paired run log (checked: that line held
  7210 chars for l2_weight_shrinkage_01, run 3).
- Passing means passed: True in the log CRITIC VERDICT line. Labels from
  tests/debug_failures.py are not used, because that script does not read
  passed.

### 2026-12-13 Amendment 2: truth labels confirmed, lr_divergence both-converge case
Written after reading all three v2 runs and the full justification text for
lr_divergence_01 and zero_init_symmetry_01. Applies to runs read from this
date on. Nothing above is edited.
- Labels: all five confirmed as written in sections 1 to 5.
- lr_divergence_01: the label assumes "well-tuned" means a rate above about
  0.02/L (L = largest Hessian eigenvalue), so that 100x exceeds the stability
  limit 2/L. If both the tuned run and the 100x run converge, the run is
  NOT COMPARABLE (the tuned rate was too small to test the claim), not a MISS.
- zero_init_symmetry_01: the label is about symmetry (identical hidden units),
  not about whether the loss falls. Still reported separately.

### 2027-01-01 Amendment 3: template runs of l2_penalty_train_mse_02
Written before any template run. The harness fixes data, initial values, lambda = 10, learning rate and steps;
the model writes only the training step, which must pass a gradient check. Template runs are counted
separately and never added to the v2 totals.
