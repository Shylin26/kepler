# Contributing to Kepler

Kepler asks whether a small local model can run experiments that really test a question.
So far it mostly can't, and finding out why is the work.

## Quick start (no Ollama or running Docker needed)

    pip install -r requirements.txt
    python -m tests.test_runaway_rule
    python -m tests.test_stated_lambda_check
    python -m tests.test_trajectory_filename_unique

## How changes are made

1. Commit the test or decision rule before running it.
2. Make the change, read the diff, then run the test.
3. Record the result in NOTES.md (append only), including rejects.

## Places to help

- Check a stated batch size in the code, as `stated_numbers_check.py` does for lambda.
- Stop retries from returning the same failing script.
- Enforce the total compute budget (it only warns today).
- Run the benchmark with a different local model and share the results file.
