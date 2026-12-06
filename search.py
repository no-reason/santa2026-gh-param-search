#!/usr/bin/env python3
"""Santa 2026 long-running parameter-matrix search.

Each worker starts from a fixed baseline program, repeatedly invokes a C++
Rudolph variant with perturbed parameters, strictly verifies every candidate,
and writes only its best verified programs. The merge job combines strict wins.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "code" / "rudolph"))
from verify import load_puzzles, verify, MAX_BYTES  # noqa: E402

csv.field_size_limit(1 << 30)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_baseline(path: Path) -> dict[str, list]:
    out = {}
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            out[r["id"]] = json.loads(r["program"])
    return out


def make_line(pid: str, puzzle: dict, prog: list) -> str:
    starts = puzzle["starting_values"]
    targets = sorted(puzzle["targets"])
    parts = [pid, str(puzzle["value_limit"]), str(len(starts)), str(len(targets))]
    parts += [str(x) for x in starts] + [str(x) for x in targets] + [str(len(prog))]
    for ins in prog:
        parts += [str(ins[0]), str(ins[1]), str(ins[2]), str(ins[3])]
    return " ".join(parts)


def run_binary(bin_path: Path, argv: list[str], line: str, timeout: float) -> tuple[str | None, str]:
    try:
        res = subprocess.run([str(bin_path)] + argv, input=line + "\n", text=True,
                             capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, "timeout"
    if res.returncode != 0:
        return None, f"rc={res.returncode}: {res.stderr[-200:]}"
    for out_line in res.stdout.splitlines():
        if out_line.startswith(line.split(" ", 1)[0] + " "):
            return out_line.split(" ", 1)[1], ""
    return None, "no output"


def select_ids(ids: list[str], puzzles: dict, base: dict[str, list], mode: str,
               rng: random.Random, pool_size: int, focus_path: str | None = None) -> list[str]:
    if mode == "focus":
        if not focus_path:
            raise SystemExit("focus mode requires --focus-ids")
        wanted = [x.strip() for x in Path(focus_path).read_text().splitlines() if x.strip()]
        missing = [pid for pid in wanted if pid not in base]
        if missing:
            raise SystemExit(f"focus ids missing from baseline: {missing[:5]}")
        return wanted
    if pool_size <= 0 or pool_size >= len(ids):
        pool_size = len(ids)
    if mode == "all":
        return ids
    if mode == "hardest":
        return sorted(ids, key=lambda p: -len(puzzles[p]["targets"]))[:pool_size]
    if mode == "longest":
        return sorted(ids, key=lambda p: -len(base[p]))[:pool_size]
    if mode == "random":
        vals = ids[:]
        rng.shuffle(vals)
        return vals[:pool_size]
    raise SystemExit(f"unknown mode {mode}")


def perturb_argv(argv: list[str], kind: str, rnd: int, wi: int, seed: int) -> list[str]:
    """Deterministic parameter jitter so a 6h worker explores a neighbourhood."""
    out = list(argv)
    def bump(idx: int, delta: int, lo: int, hi: int) -> None:
        if idx < len(out):
            try:
                out[idx] = str(max(lo, min(hi, int(out[idx]) + delta)))
            except ValueError:
                pass
    def bumpf(idx: int, delta: float, lo: float, hi: float) -> None:
        if idx < len(out):
            try:
                val = max(lo, min(hi, float(out[idx]) + delta))
                out[idx] = f"{val:.3f}"
            except ValueError:
                pass
    phase = (rnd // 8 + wi * 3 + seed % 5)
    bump(0, ((phase % 5) - 2) * 4, 6, 64)       # width
    bumpf(1, (((rnd // 12 + wi) % 5) - 2) * 0.02, 0.04, 0.42)  # alpha
    bump(2, (((rnd // 20 + wi) % 3) - 1) * 10, 20, 140)  # n_done
    bump(3, (((rnd // 25 + wi) % 5) - 2) * 10, 40, 180)  # n_recent
    bump(5, (((rnd // 30 + wi) % 3) - 1) * 8, 24, 72)    # small_n
    if kind == "repair" and len(out) >= 9:
        # Cycle repair groups; gidx is modulo ngroups inside the binary.
        out[7] = str((rnd // 2 + wi + seed) % 16)
    return out


def verify_candidate(puzzles: dict, pid: str, cell: str, cur_len: int) -> list | None:
    try:
        prog = json.loads(cell)
        n = verify(puzzles[pid]["starting_values"], puzzles[pid]["targets"],
                   puzzles[pid]["value_limit"], puzzles[pid]["registers"], prog)
        if len(cell.encode()) > MAX_BYTES or n >= cur_len:
            return None
        return prog
    except Exception:
        return None


def run_worker(a) -> None:
    rng = random.Random(a.seed)
    t_end = time.time() + a.deadline_seconds
    puzzles = load_puzzles(a.puzzles)
    base = read_baseline(Path(a.baseline))
    ids = select_ids(sorted(base), puzzles, base, a.mode, rng, a.pool_size, a.focus_ids)
    if a.worker_count > 1:
        ids = ids[a.worker_index::a.worker_count]
    current = {pid: base[pid] for pid in ids}
    improvements, events = [], []
    bin_path = Path(a.bin)
    rnd = 0
    while time.time() + 5 < t_end:
        rnd += 1
        argv = perturb_argv(a.argv.split(), a.perturb, rnd, a.worker_index, a.seed)
        n_imp = 0
        for pid in ids:
            left = t_end - time.time()
            if left < 5:
                break
            cell, err = run_binary(bin_path, argv, make_line(pid, puzzles[pid], current[pid]),
                                   min(a.per_puzzle_timeout, left))
            if err:
                events.append({"round": rnd, "id": pid, "error": err})
                continue
            cand = verify_candidate(puzzles, pid, cell, len(current[pid]))
            if cand is not None:
                gain = len(current[pid]) - len(cand)
                improvements.append({"round": rnd, "id": pid, "before": gain + len(cand),
                                     "after": len(cand), "gain": gain})
                current[pid] = cand
                n_imp += 1
        if rnd % 5 == 0 or n_imp:
            elapsed = a.deadline_seconds - max(0, t_end - time.time())
            print(json.dumps({"out": a.out, "round": rnd, "imp": n_imp,
                              "total_gain": len(improvements), "elapsed": elapsed}), flush=True)
        if rnd >= a.rounds:
            break
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        for pid in sorted(current):
            w.writerow([pid, json.dumps(current[pid], separators=(",", ":"))])
    meta = {"out": str(out), "mode": a.mode, "seed": a.seed, "worker_index": a.worker_index,
            "worker_count": a.worker_count, "rounds": rnd, "improvements": improvements,
            "events": events[-100:], "current_total": sum(len(v) for v in current.values()),
            "sha256": sha256(out)}
    out.with_suffix(".json").write_text(json.dumps(meta, indent=2))
    print(f"DONE {out} gain={len(improvements)}", flush=True)


def run_merge(a) -> None:
    puzzles = load_puzzles(a.puzzles)
    final = read_baseline(Path(a.baseline))
    base_total = sum(len(v) for v in final.values())
    improvements, invalid = [], 0
    files = sorted(Path().glob(a.glob))
    for path in files:
        with open(path, newline="") as f:
            for r in csv.DictReader(f):
                pid = r["id"]
                if pid not in final:
                    continue
                try:
                    prog = json.loads(r["program"])
                    n = verify(puzzles[pid]["starting_values"], puzzles[pid]["targets"],
                               puzzles[pid]["value_limit"], puzzles[pid]["registers"], prog)
                    if len(r["program"].encode()) > MAX_BYTES:
                        invalid += 1
                        continue
                except Exception:
                    invalid += 1
                    continue
                if n < len(final[pid]):
                    improvements.append({"id": pid, "before": len(final[pid]), "after": n,
                                         "source": str(path)})
                    final[pid] = prog
    out = Path(a.out)
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "program"])
        for pid in sorted(final):
            w.writerow([pid, json.dumps(final[pid], separators=(",", ":"))])
    total = 0
    for pid, prog in final.items():
        total += verify(puzzles[pid]["starting_values"], puzzles[pid]["targets"],
                        puzzles[pid]["value_limit"], puzzles[pid]["registers"], prog)
    report = {"baseline_total": base_total, "merged_total": total, "gain": base_total - total,
              "candidate_files": len(files), "invalid_rows": invalid,
              "improvements": improvements, "out_sha256": sha256(out),
              "better_than_baseline": total < base_total}
    Path(a.report).write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2), flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("worker")
    w.add_argument("--baseline", default="baseline.csv")
    w.add_argument("--puzzles", default="data/puzzles.csv")
    w.add_argument("--bin", required=True)
    w.add_argument("--argv", required=True)
    w.add_argument("--perturb", choices=["polish", "repair"], default="polish")
    w.add_argument("--out", required=True)
    w.add_argument("--deadline-seconds", type=float, required=True)
    w.add_argument("--per-puzzle-timeout", type=float, default=30.0)
    w.add_argument("--mode", choices=["all", "hardest", "random", "longest", "focus"], default="all")
    w.add_argument("--focus-ids", default=None)
    w.add_argument("--pool-size", type=int, default=0)
    w.add_argument("--seed", type=int, default=0)
    w.add_argument("--worker-index", type=int, default=0)
    w.add_argument("--worker-count", type=int, default=1)
    w.add_argument("--rounds", type=int, default=100000)
    w.set_defaults(func=run_worker)
    m = sub.add_parser("merge")
    m.add_argument("--baseline", default="baseline.csv")
    m.add_argument("--puzzles", default="data/puzzles.csv")
    m.add_argument("--glob", default="artifacts/**/worker_*.csv")
    m.add_argument("--out", default="candidate_next.csv")
    m.add_argument("--report", default="merge_report.json")
    m.set_defaults(func=run_merge)
    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
