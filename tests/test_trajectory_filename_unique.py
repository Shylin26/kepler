"""Rule: 20 back-to-back log_trajectory calls must leave 20 files."""
import os
import tempfile

from memory.trajectory_store.logger import log_trajectory


class Spec:
    compute_budget_seconds = 60

    def model_dump(self):
        return {}


result = {"success": False, "attempts": 1, "final_code": "", "history": []}
os.chdir(tempfile.mkdtemp())
paths = [log_trajectory("q", Spec(), result) for _ in range(20)]
count = len(os.listdir("trajectories"))
assert len(set(paths)) == 20 and count == 20, f"{len(set(paths))} unique paths, {count} files"
print("PASS")
