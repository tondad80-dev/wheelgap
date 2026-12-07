"""Small file operations for an isolated packaging workspace."""
import json
import re
import sys
from pathlib import Path

root = Path("/project").resolve()
a = json.loads(sys.stdin.readline())
path = (root / a.get("path", ".")).resolve()
if not path.is_relative_to(root):
    raise ValueError("use a path inside /project")

if a["action"] == "list":
    for entry in sorted(path.iterdir())[:100]:
        print(entry.name + ("/" if entry.is_dir() else ""))
elif a["action"] == "read":
    start = max(1, int(a.get("line", 1)))
    rows = path.read_text().splitlines()
    for n in range(start, min(len(rows) + 1, start + 80)):
        print(f"{n}: {rows[n-1][:400]}")
elif a["action"] == "search":
    regex = re.compile(a["pattern"], re.I)
    count = 0
    for n, line in enumerate(path.read_text().splitlines(), 1):
        if regex.search(line):
            print(f"{n}: {line[:350]}")
            count += 1
            if count == 35:
                break
elif a["action"] == "replace":
    before, after = a["old"], a["new"]
    contents = path.read_text()
    if not before or contents.count(before) != 1:
        raise ValueError("old must occur exactly once")
    path.write_text(contents.replace(before, after, 1))
    print("Edited", path.relative_to(root))
else:
    raise ValueError("unknown file action")
