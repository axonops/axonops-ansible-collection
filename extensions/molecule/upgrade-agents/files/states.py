#!/usr/bin/env python3
"""Prints, from two snapshots of snapshot.py, only what the checks read: the Cassandra process
and the versions of the AxonOps packages. The snapshots themselves are too large to send back.

    states.py before.json after.json"""
import json
import sys


def part(path):
    state = json.load(open(path))
    return {"cassandra": state["cassandra"],
            "packages": {k: v for k, v in state["packages"].items() if k.startswith("axon")}}


print(json.dumps({"before": part(sys.argv[1]), "after": part(sys.argv[2])}))
