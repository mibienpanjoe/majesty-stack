#!/usr/bin/env python3
"""Diff two cohort snapshots.

Each snapshot is JSON: {member: {bucket: [item, ...]}}. Items are strings
(or anything JSON; they are compared by their JSON form). Prints, for each
member and bucket, the items added (+) and removed (-). Exit code 1 when
anything differs, so it can gate a script.

    python cohort_diff.py before.json after.json
"""

import json
import sys


def key(item):
    return item if isinstance(item, str) else json.dumps(item, sort_keys=True)


def main(before_path, after_path):
    with open(before_path) as f:
        before = json.load(f)
    with open(after_path) as f:
        after = json.load(f)
    changed = False
    for member in sorted(set(before) | set(after)):
        old, new = before.get(member, {}), after.get(member, {})
        for bucket in sorted(set(old) | set(new)):
            a = {key(i) for i in old.get(bucket, [])}
            b = {key(i) for i in new.get(bucket, [])}
            if a == b:
                continue
            changed = True
            print(f"{member} {bucket}  {len(a)} -> {len(b)}")
            for item in sorted(b - a):
                print(f"  + {item}")
            for item in sorted(a - b):
                print(f"  - {item}")
    if not changed:
        print("no differences")
    return 1 if changed else 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2]))
