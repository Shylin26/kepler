import ast
import sys

path = sys.argv[1]
for line in open(path):
    if line.startswith("{'exit_code'") and "batch size 10, loss" in line:
        d = ast.literal_eval(line.strip())
        o = d["output"]
        print("exit:", d["exit_code"], "| chars:", len(o))
        print("batch size 2 lines:", o.count("batch size 2, loss"),
              "| batch size 10 lines:", o.count("batch size 10, loss"))
        first10 = o.find("batch size 10, loss")
        print("first 'batch size 10' at char:", first10)
        if len(o) > 24000:
            print("over the 24000 cap; start of batch size 10 hidden by the cap:",
                  12000 <= first10 < len(o) - 12000)
        else:
            print("under the 24000 cap: the Analyst saw everything")
        print("tail:", o[-300:].replace("\n", " | "))