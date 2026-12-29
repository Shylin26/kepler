import docker
import re
import time

NAN_REPEAT_THRESHOLD = 15  # a nan/inf line repeated this many times in a row = runaway
RUNAWAY_REPEAT_THRESHOLD = 10_000  # any other line: converged values can repeat legitimately
POLL_INTERVAL_SECONDS = 0.5
MAX_OUTPUT_CHARS = 500_000   # kill or cut above this many output characters
KEEP_HEAD_TAIL = 50_000      # characters kept at each end when output is cut


def _cap_for_size(logs: str) -> str:
    """Keep the head and tail of oversized output with an explicit marker."""
    omitted = len(logs) - 2 * KEEP_HEAD_TAIL
    return logs[:KEEP_HEAD_TAIL] + f"\n[... {omitted} characters omitted ...]\n" + logs[-KEEP_HEAD_TAIL:]

def _check_for_runaway(logs: str) -> dict:
    """Look at the tail of captured logs for a stuck loop: the same line
    repeating many times consecutively. Does NOT require nan/inf specifically
    -- any tight repeating print-loop wastes budget the same way -- but flags
    nan/inf separately since that's the originally observed failure mode."""
    lines = [l for l in logs.strip().split("\n") if l.strip()]
    if not lines:
        return {"runaway": False}

    repeated_line = lines[-1]
    is_nan_related = bool(re.search(r"\b(nan|inf)\b", repeated_line, re.IGNORECASE))
    threshold = NAN_REPEAT_THRESHOLD if is_nan_related else RUNAWAY_REPEAT_THRESHOLD
    if len(lines) >= threshold and len(set(lines[-threshold:])) == 1:
        return {
            "runaway": True,
            "repeated_line": repeated_line,
            "repeat_count_observed": threshold,
            "nan_related": is_nan_related,
        }
    return {"runaway": False}


def run_code_in_sandbox(code: str, timeout: int = 30) -> dict:
    client = docker.from_env()
    container = client.containers.run(
        image="python:3.11-slim",
        command=["python3", "-c", code],
        detach=True,
        network_disabled=True,
        mem_limit="512m",
        cpu_period=100000,
        cpu_quota=50000,
    )
    start = time.monotonic()
    exit_code = None
    logs = ""
    runaway_info = {"runaway": False}
    killed_early_for_runaway = False
    output_limit_exceeded = False
    output_chars_total = 0

    try:
        while True:
            elapsed = time.monotonic() - start
            container.reload()
            if container.status == "exited":
                result = container.wait(timeout=1)
                exit_code = result["StatusCode"]
                logs = container.logs().decode("utf-8", errors="replace")
                if len(logs) > MAX_OUTPUT_CHARS:
                    output_chars_total = len(logs)
                    exit_code = -3
                    output_limit_exceeded = True
                    logs = _cap_for_size(logs) + f"\n[Output exceeded {MAX_OUTPUT_CHARS} characters; cut to head and tail]"
                break

            if elapsed >= timeout:
                exit_code = -1
                logs = container.logs().decode("utf-8", errors="replace")
                if len(logs) > MAX_OUTPUT_CHARS:
                    output_chars_total = len(logs)
                    logs = _cap_for_size(logs)
                logs += "\n[Container did not finish within timeout]"
                container.kill()
                break

            logs = container.logs().decode("utf-8", errors="replace")
            runaway_info = _check_for_runaway(logs)
            if runaway_info["runaway"]:
                exit_code = -2
                logs += "\n[Killed early: runaway output detected -- same line repeated " \
                        f"{runaway_info['repeat_count_observed']}+ times consecutively" \
                        f"{' (nan/inf related)' if runaway_info['nan_related'] else ''}]"
                container.kill()
                killed_early_for_runaway = True
                break

            if len(logs) > MAX_OUTPUT_CHARS:
                output_chars_total = len(logs)
                exit_code = -3
                output_limit_exceeded = True
                logs = _cap_for_size(logs) + f"\n[Killed early: output exceeded {MAX_OUTPUT_CHARS} characters]"
                container.kill()
                break

            time.sleep(POLL_INTERVAL_SECONDS)

    except Exception as e:
        exit_code = -1
        logs = f"Container did not finish in time or errored: {e}"
        container.kill()
    finally:
        duration_seconds = time.monotonic() - start
        container.remove(force=True)

    return {
        "exit_code": exit_code,
        "output": logs,
        "duration_seconds": round(duration_seconds, 3),
        "killed_early_for_runaway": killed_early_for_runaway,
        "runaway_info": runaway_info,
        "output_limit_exceeded": output_limit_exceeded,
        "output_chars_total": output_chars_total or len(logs),
    }