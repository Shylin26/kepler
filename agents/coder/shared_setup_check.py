"""Soft check for the shared-start defect in generated code (see tests/rescore_shared_setup_v2.py).
Returns a list of (name, kind) flags, [] when nothing is flagged, or None when the code does not
parse. It only reports; it never blocks a run. Static analysis: it misses randint used for initial
values and append/global mutation, and it can flag code that is fine."""
from tests.rescore_shared_setup_v2 import check_v2


def check_shared_setup(code: str):
    return check_v2(code)
