from agents.critic.critic_agent import basic_sanity_check

r = basic_sanity_check({"exit_code": -3, "output": "x", "output_chars_total": 25666670})
assert r["passed"] is False
assert "size limit" in r["reason"] and "25666670" in r["reason"], r
r = basic_sanity_check({"exit_code": 1, "output": "Traceback\nNameError: x"})
assert r["passed"] is False and r["reason"].startswith("Non-zero exit code: 1"), r
r = basic_sanity_check({"exit_code": -2, "output": "a\n" * 20, "runaway_info": {"repeated_line": "a", "nan_related": False}})
assert r["passed"] is False and "runaway" in r["reason"], r
print("PASS: -3 gives a size-limit reason, generic non-zero and -2 unchanged")
