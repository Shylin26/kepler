"""Soft check: a lambda stated in the question should be the value the code uses.
Returns "not_stated", "unparsed", "ok" or "missing". It only reports; it never blocks a run.
Static analysis: it can miss values that are computed, read from dicts or passed through other names."""
import ast
import re

STATED = re.compile(r"(?:\blambda\b|λ)\s*(?:=|of)\s*(\d+(?:\.\d+)?)", re.IGNORECASE)
NAME = re.compile(r"lam|lmbda|l2|reg|penalty", re.IGNORECASE)


def _numbers(node):
    """Numeric literals in a value: 10, or [0, 10]."""
    items = node.elts if isinstance(node, (ast.List, ast.Tuple)) else [node]
    return [float(i.value) for i in items
            if isinstance(i, ast.Constant) and type(i.value) in (int, float)]


def check_stated_lambda(question: str, code: str) -> str:
    stated = STATED.search(question)
    if not stated:
        return "not_stated"
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return "unparsed"

    params = {n.name: [a.arg for a in n.args.args]
              for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    bound = []  # (name, value node)
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign):
            bound += [(t.id, n.value) for t in n.targets if isinstance(t, ast.Name)]
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.value:
            bound.append((n.target.id, n.value))
        elif isinstance(n, ast.For) and isinstance(n.target, ast.Name):
            bound.append((n.target.id, n.iter))
        elif isinstance(n, ast.FunctionDef) and n.args.defaults:
            args = n.args.args[-len(n.args.defaults):]
            bound += [(a.arg, d) for a, d in zip(args, n.args.defaults)]
        elif isinstance(n, ast.Call):
            bound += [(k.arg, k.value) for k in n.keywords if k.arg]
            if isinstance(n.func, ast.Name):
                bound += list(zip(params.get(n.func.id, []), n.args))

    value = float(stated.group(1))
    found = any(NAME.search(name) and value in _numbers(node) for name, node in bound)
    return "ok" if found else "missing"
