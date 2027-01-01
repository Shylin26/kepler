# Contributing to Kepler

Thank you for your interest. Kepler studies whether a small local model can run experiments that
really test a research question. Bug reports, tests, fixes and results from other models are all welcome.

## Setup

Requires Python 3.11.

    git clone https://github.com/Shylin26/kepler.git
    cd kepler
    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

These tests need neither Ollama nor a running Docker daemon:

    python -m tests.test_runaway_rule
    python -m tests.test_stated_lambda_check
    python -m tests.test_trajectory_filename_unique

The full pipeline also needs Docker, Neo4j and Ollama with `qwen2.5-coder:7b` (see README.md).

## Making a change

1. For anything beyond a typo, open an issue first so we can agree on the approach.
2. Work on a branch in your fork.
3. Commit the test or decision rule **before** running it.
4. Make the change in a separate commit, then run the test.
5. For experiments and behaviour changes, add a dated entry to NOTES.md. It is append-only.
6. Open a pull request.

## Pull request checklist

- What changed and why
- Which tests you ran, and which you could not run
- For experiments: the rule, the counts, and the decision, including rejections

Negative results are welcome. Please report counts (4 of 10), not just percentages.

## Reporting bugs

Open an issue with the command you ran, the full output, your OS and the model used.
For security problems, follow SECURITY.md instead.
