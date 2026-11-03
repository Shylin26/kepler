from benchmark.planted_questions import PLANTED_QUESTIONS, PlantedQuestion

_v1 = {q.id: q for q in PLANTED_QUESTIONS}

PLANTED_QUESTIONS_V2 = [
    _v1["lr_divergence_01"],
    _v1["l2_weight_shrinkage_01"],
    PlantedQuestion(
        id="batch_size_loss_std_02",
        research_question=(
            "Is the standard deviation of the minibatch loss over the last 100 training "
            "steps lower with batch size 64 than with batch size 4, when training a simple "
            "linear regression model on the same synthetic data with the same learning rate?"
        ),
        ground_truth_verdict="supports",
        ground_truth_justification=(
            "The variance of a minibatch estimate scales roughly as 1/batch_size under "
            "i.i.d. sampling, so the per-step minibatch loss fluctuates less with a larger "
            "batch. Measured over late steps, after the loss has stopped trending."
        ),
        mechanism="batch_size",
    ),
    PlantedQuestion(
        id="l2_penalty_train_mse_02",
        research_question=(
            "Does adding a large L2 penalty (lambda = 10) lower the final training MSE "
            "compared to no penalty, when fitting simple linear regression to the same data?"
        ),
        ground_truth_verdict="refutes",
        ground_truth_justification=(
            "The unregularized least-squares fit minimizes training MSE, so any penalty "
            "can only leave it equal or higher. Assumes both runs converge. v1's "
            "epochs_always_improve_01 had a ground truth that depended on an instability "
            "the question never stated; this replaces it."
        ),
        mechanism="regularization",
    ),
    _v1["zero_init_symmetry_01"],
]
