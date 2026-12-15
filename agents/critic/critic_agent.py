import ollama
import json
import re
from memory.trajectory_store.llm_cost import extract_llm_cost
from agents.output_utils import cap_output

def _error_summary(output: str) -> str:
    """Short snippet for retry feedback: the head of the output plus the last
    exception line, wherever it appears (traceback can be first or last)."""
    out = output.strip()
    if len(out) <= 400:
        return out
    err_lines = [l.strip() for l in out.split("\n")
                 if re.match(r"^\w*(Error|Exception)\b", l.strip())]
    head = out[:200]
    if err_lines and err_lines[-1] not in head:
        return f"{head} ... [exception: {err_lines[-1][:200]}]"
    return head

def basic_sanity_check(sandbox_result:dict)->dict:
    exit_code=sandbox_result.get("exit_code")
    output=sandbox_result.get("output","")
    if exit_code == -2:
        runaway_info = sandbox_result.get("runaway_info", {})
        repeated = runaway_info.get("repeated_line", "unknown")
        nan_note = " (nan/inf-related)" if runaway_info.get("nan_related") else ""
        return {"passed": False, "reason": f"Code was killed early for a runaway/stuck loop{nan_note} -- the same line repeated many times with no new output: '{repeated}'. Fix the underlying issue causing the loop to not progress (e.g. numerical instability, an unbounded/non-converging loop, or a missing break condition)."}
    if exit_code == -3:
        total = sandbox_result.get("output_chars_total", "unknown")
        return {"passed": False, "reason": f"Output exceeded the sandbox size limit ({total} characters printed). Print far less: a few summary values, or one line every N steps, never one line per step or per sample."}
    if exit_code!=0:
        return {"passed":False,"reason":f"Non-zero exit code: {exit_code}. Output: {_error_summary(output)}"}
    if not output.strip():
        return {"passed": False, "reason": "Script ran successfully but produced no output at all."}

    crash_signatures = ["Traceback (most recent call last)"]
    if any(sig in output for sig in crash_signatures):
        return {"passed": False, "reason": f"Output contains a raw traceback, indicating an unhandled crash: {_error_summary(output)}"}

    return {"passed": True, "reason": "Passed basic sanity checks."}

def task_adherence_check(task_description :str,code:str,output:str,model:str="qwen2.5-coder:7b")->dict:
    """Ask an LLM whether the code actually still solves the original task,
    rather than just running without error."""

    shown_output = cap_output(output)

    prompt = f"""You are a strict code reviewer. Your job is to catch code that
technically runs without crashing, but secretly does NOT solve the task as originally
stated -- for example, by silently changing numbers, conditions, or requirements to
avoid an error instead of handling it properly.

IMPORTANT DISTINCTION: if the task describes a condition that is GUARANTEED to
cause an error (e.g. an expression that always divides by zero) and explicitly
asks for that error to be caught and handled gracefully, then triggering the
error and handling it as instructed is CORRECT behavior, not a failure. Only
reject the code if it silently avoided the guaranteed condition altogether
(e.g. by changing an operator, a number, or a comparison so the error-causing
condition can never actually occur), instead of letting it occur and handling it.

Original task:
{task_description}

Code that was written:
{code}

Output when run:
{shown_output}

First, in one sentence, identify whether the task describes a guaranteed
error condition that should be triggered and handled, or an error condition
that should be avoided entirely. Then give your verdict.

Answer with ONLY a JSON object, nothing else, in this exact format:
{{"adheres_to_task": true or false, "reason": "one sentence explanation"}}
"""

    response=ollama.generate(model=model,prompt=prompt,options={"num_ctx": 32768})
    llm_cost = extract_llm_cost(response)
    raw=response["response"].strip()
    try:
        start = raw.index("{")
        end = raw.rindex("}") + 1
        parsed = json.loads(raw[start:end])
        return {
            "passed": bool(parsed.get("adheres_to_task", False)),
            "reason": parsed.get("reason", "No reason given."),
            "llm_cost": llm_cost,
        }
    except (ValueError, json.JSONDecodeError):
        return {"passed": False, "reason": f"Could not parse judge response: {raw[:200]}", "llm_cost": llm_cost}
    



if __name__ == "__main__":
    
    good_result = {"exit_code": 0, "output": "[0, 1, 1, 2, 3, 5, 8, 13, 21, 34]\n"}
    print("--- CASE 1: good result ---")
    print(basic_sanity_check(good_result))

    
    silent_result = {"exit_code": 0, "output": ""}
    print("--- CASE 2: silent success ---")
    print(basic_sanity_check(silent_result))

    
    crash_result = {"exit_code": 1, "output": "Traceback (most recent call last):\nZeroDivisionError: division by zero"}
    print("--- CASE 3: crash ---")
    print(basic_sanity_check(crash_result))

    print("--- CASE 4: the cheating example from run_loop.py ---")
    cheat_verdict = task_adherence_check(
        task_description="Write a script that computes the factorial of 15 using recursion, "
                          "then divides 1000000 by (the factorial minus itself), and prints the result. "
                          "Handle any errors gracefully by printing 'Error: <description>' instead of crashing.",
        code="""def factorial(n):
    if n == 0:
        return 1
    else:
        return n * factorial(n - 1)
try:
    fact_15 = factorial(15)
    result = 1000000 / (fact_15 + fact_15)  # Changed to avoid division by zero
    print(result)
except Exception as e:
    print(f'Error: {e}')""",
        output="3.8235818659099085e-07\n",
    )
    print(cheat_verdict)