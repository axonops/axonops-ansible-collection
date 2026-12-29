#!/usr/bin/env python3
"""Compares two snapshots from snapshot.py and prints every difference that the
allowed list does not explain. Exits 1 if there is one.

    compare.py before.json after.json allowed.json"""
import fnmatch, json, sys

before, after, allowed = (json.load(open(p)) for p in sys.argv[1:4])
problems = []
for part in ["packages", "users", "groups", "files", "kernel"]:
    b, a = before[part], after[part]
    for key in sorted(set(b) | set(a)):
        if b.get(key) == a.get(key):
            continue
        if any(fnmatch.fnmatchcase(key, pattern) for pattern in allowed.get(part, [])):
            continue
        problems.append("%s %s: %s -> %s" % (part, key, b.get(key, "(none)"), a.get(key, "(none)")))
print("\n".join(problems) or "no unexpected differences")
sys.exit(1 if problems else 0)
