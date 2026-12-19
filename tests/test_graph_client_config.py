import os
import re

SRC = open("memory/knowledge_graph/graph_client.py").read()
lines = [l for l in SRC.split("\n") if re.match(r"^(URI|USER|PASSWORD) = ", l)]
assert len(lines) == 3, lines


def evaluate(env):
    old = {k: os.environ.get(k) for k in ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD")}
    for k in old:
        os.environ.pop(k, None)
    os.environ.update(env)
    try:
        ns = {"os": os}
        exec("\n".join(lines), ns)
        return ns["URI"], ns["USER"], ns["PASSWORD"]
    finally:
        for k, v in old.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v


assert evaluate({}) == ("bolt://localhost:7687", "neo4j", "keplerpassword"), evaluate({})
assert evaluate({"NEO4J_PASSWORD": "x", "NEO4J_USER": "u", "NEO4J_URI": "bolt://h:1"}) == ("bolt://h:1", "u", "x")
assert not re.search(r'^PASSWORD = "', SRC, re.M), "password assigned as a bare literal"
print("PASS: config comes from the environment with local defaults; no bare literal assignment")
