#!/usr/bin/env python3
"""Standalone verifier/scorer for Santa 2026 Elf Calculator submissions."""
import argparse
import csv
import json
import sys

MAX_INS = 4096
MAX_BYTES = 131072


def load_puzzles(path):
    out = {}
    csv.field_size_limit(1 << 30)
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            row["starting_values"] = json.loads(row["starting_values"])
            row["targets"] = json.loads(row["targets"])
            row["value_limit"] = int(row["value_limit"])
            row["registers"] = int(row["registers"])
            out[row["id"]] = row
    return out


def verify(start, targets, limit, regs, prog):
    """Replay a program exactly; return its instruction count or raise ValueError."""
    if len(prog) > MAX_INS:
        raise ValueError(f"{len(prog)} instructions > {MAX_INS}")
    r = [None] * regs
    for k, v in enumerate(start):
        r[k] = v
    need = set(targets) - set(start)
    for n, ins in enumerate(prog):
        if len(ins) != 4:
            raise ValueError(f"step {n}: not 4 elements")
        op, i, j, d = ins
        for x in (i, j, d):
            if type(x) is not int or not 0 <= x < regs:
                raise ValueError(f"step {n}: register {x!r}")
        a, b = r[i], r[j]
        if a is None or b is None:
            raise ValueError(f"step {n}: undefined source")
        if op == "+":
            v = a + b
        elif op == "-":
            if a <= b:
                raise ValueError(f"step {n}: {a} - {b} not positive")
            v = a - b
        elif op == "*":
            v = a * b
        elif op == "/":
            if a % b:
                raise ValueError(f"step {n}: {a} / {b} not exact")
            v = a // b
        else:
            raise ValueError(f"step {n}: operator {op!r}")
        if v > limit:
            raise ValueError(f"step {n}: {v} > limit {limit}")
        r[d] = v
        need.discard(v)
    if need:
        raise ValueError(f"{len(need)} targets never produced, e.g. {min(need)}")
    return len(prog)


def score_file(puzzles, sub_path):
    csv.field_size_limit(1 << 30)
    with open(sub_path, newline="") as f:
        rows = list(csv.DictReader(f))
    ids = [r["id"] for r in rows]
    if sorted(ids) != sorted(puzzles) or len(set(ids)) != len(ids):
        raise ValueError("ids do not match puzzles exactly once")
    per = {}
    for r in rows:
        if len(r["program"].encode()) > MAX_BYTES:
            raise ValueError(f"{r['id']}: cell > {MAX_BYTES} bytes")
        p = puzzles[r["id"]]
        try:
            per[r["id"]] = verify(p["starting_values"], p["targets"], p["value_limit"],
                                  p["registers"], json.loads(r["program"]))
        except (ValueError, TypeError, json.JSONDecodeError) as e:
            raise ValueError(f"{r['id']}: {e}") from e
    return sum(per.values()), per


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("puzzles")
    ap.add_argument("submission", nargs="?", help="If omitted, just report puzzle stats")
    ap.add_argument("--ids", nargs="*", help="Score only these ids (submission may be a subset)")
    args = ap.parse_args()
    puzzles = load_puzzles(args.puzzles)
    print(f"puzzles: {len(puzzles)}")
    if not args.submission:
        return
    if args.ids:
        puzzles = {i: puzzles[i] for i in args.ids}
    total, per = score_file(puzzles, args.submission)
    sizes = sorted(per.values())
    print(f"submission: {args.submission}")
    print(f"verified: {len(per)} programs")
    print(f"SCORE (total instructions, lower is better): {total}")
    print(f"min/median/max per puzzle: {sizes[0]}/{sizes[len(sizes)//2]}/{sizes[-1]}")


if __name__ == "__main__":
    main()
