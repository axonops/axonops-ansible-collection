#!/usr/bin/env python3
"""Prints the few values the checks need from two states written by snapshot.py.

The state files list every file under /opt and /etc, so they can be several MB.
Reading them back with slurp sends all of that through the connection; this
prints a short JSON object instead. Only reads."""
import json, sys

with open(sys.argv[1]) as f:
    before = json.load(f)
with open(sys.argv[2]) as f:
    after = json.load(f)

old_values = set(before["files"].values())
json.dump({
    "before": before["cassandra"],
    "after": after["cassandra"],
    "changed_env": sorted(path for path, value in after["files"].items()
                          if path.endswith("/cassandra-env.sh") and value not in old_values),
}, sys.stdout, sort_keys=True)
