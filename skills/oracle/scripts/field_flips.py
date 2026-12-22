#!/usr/bin/env python3
"""Count per-field flips between two versions of a record set.

Each file is JSON: {record_id: {field: value}}. A value of null, "", [] or a
missing key counts as unknown. Prints counters:

    LOST     known -> unknown
    GAINED   unknown -> known
    CHANGED  known -> different known value

and, with --show FIELD, the records behind that field's flips.

    python field_flips.py old.json new.json [--show field.name]
"""

import argparse
import json
from collections import Counter


def unknown(value):
    return value is None or value == "" or value == [] or value == {}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("old")
    parser.add_argument("new")
    parser.add_argument("--show", help="list records whose FIELD flipped")
    args = parser.parse_args()
    with open(args.old) as f:
        old = json.load(f)
    with open(args.new) as f:
        new = json.load(f)

    counts = {"LOST": Counter(), "GAINED": Counter(), "CHANGED": Counter()}
    shown = []
    for rid in sorted(set(old) & set(new)):
        a, b = old[rid], new[rid]
        for field in sorted(set(a) | set(b)):
            x, y = a.get(field), b.get(field)
            if unknown(x) and unknown(y):
                continue
            if unknown(y):
                kind = "LOST"
            elif unknown(x):
                kind = "GAINED"
            elif json.dumps(x, sort_keys=True) != json.dumps(y, sort_keys=True):
                kind = "CHANGED"
            else:
                continue
            counts[kind][field] += 1
            if field == args.show:
                shown.append((kind, rid, x, y))

    only_old, only_new = set(old) - set(new), set(new) - set(old)
    print(f"records compared {len(set(old) & set(new))}"
          f" (only old {len(only_old)}, only new {len(only_new)})")
    for kind, counter in counts.items():
        print(kind, counter.most_common())
    for kind, rid, x, y in shown:
        print(f"{kind} {rid}: {json.dumps(x)} -> {json.dumps(y)}")


if __name__ == "__main__":
    main()
