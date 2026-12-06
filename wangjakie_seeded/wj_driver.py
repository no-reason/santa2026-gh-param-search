#!/usr/bin/env python3
"""Driver for community Wang Jakie seeded incremental/anneal engines.

Unlike Rudolph parameter polish, this searches over multiple seed tapes via
graph crossover/rotation/knockout. Candidates are accepted only after exact
replay with verify.py.
"""
from __future__ import annotations
import argparse, csv, json, random, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GH = ROOT.parent
sys.path.insert(0, str(GH / 'code' / 'rudolph'))
from verify import load_puzzles, verify, MAX_BYTES

csv.field_size_limit(1 << 30)


def load_seed_tapes(path):
    return json.loads(Path(path).read_text())


def read_baseline(path):
    out = {}
    with open(path, newline='') as f:
        for r in csv.DictReader(f):
            out[r['id']] = json.loads(r['program'])
    return out


def make_block(pid, puz, seeds, rounds, max_neighbors, seed):
    starts = puz['starting_values']
    targets = sorted(puz['targets'])
    lines = ['1']
    lines.append(' '.join(map(str, [puz['value_limit'], puz['registers'], rounds, max_neighbors, seed])))
    lines.append(str(len(starts)) + ' ' + ' '.join(map(str, starts)))
    lines.append(str(len(targets)) + ' ' + ' '.join(map(str, targets)))
    lines.append(str(len(seeds)))
    for prog in seeds:
        lines.append(str(len(prog)))
        for ins in prog:
            lines.append(' '.join(map(str, ins)))
    return '\n'.join(lines) + '\n'


def parse_output(out):
    parts = out.strip().split()
    if not parts:
        return None
    n = int(parts[0])
    vals = parts[1:]
    if len(vals) != n * 4:
        return None
    prog = []
    for i in range(n):
        op, a, b, d = vals[i*4:i*4+4]
        prog.append([op, int(a), int(b), int(d)])
    return prog


def run_engine(bin_path, block, timeout):
    try:
        res = subprocess.run([str(bin_path)], input=block, text=True,
                             capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None
    if res.returncode != 0:
        return None
    return parse_output(res.stdout)


def select_seeds(seeds, limit, offset, rotate):
    if not seeds:
        return []
    if limit <= 0 or limit >= len(seeds):
        chosen = seeds[:]
    else:
        chosen = [seeds[0]] + seeds[1:][offset % max(1, len(seeds)-1):] + seeds[1:][:offset % max(1, len(seeds)-1)]
        chosen = chosen[:limit]
    if rotate and len(chosen) > 1:
        k = offset % (len(chosen)-1) + 1
        chosen = chosen[k:] + chosen[:k]
    return chosen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--puzzles', required=True)
    ap.add_argument('--baseline', required=True)
    ap.add_argument('--seed-tapes', required=True)
    ap.add_argument('--engine', choices=['incremental_seeded', 'anneal_seeded'], required=True)
    ap.add_argument('--bin', required=True)
    ap.add_argument('--focus-ids', required=True)
    ap.add_argument('--worker-index', type=int, required=True)
    ap.add_argument('--worker-count', type=int, required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--deadline-seconds', type=float, required=True)
    ap.add_argument('--rounds', type=int, default=2000)
    ap.add_argument('--max-neighbors', type=int, default=8)
    ap.add_argument('--seed-limit', type=int, default=8)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--chunk-timeout', type=float, default=120.0)
    a = ap.parse_args()

    puz = load_puzzles(a.puzzles)
    base = read_baseline(a.baseline)
    seeds_all = load_seed_tapes(a.seed_tapes)
    focus = [x.strip() for x in Path(a.focus_ids).read_text().splitlines() if x.strip()]
    focus = focus[a.worker_index::a.worker_count]
    current = {pid: base[pid] for pid in focus}
    gains = []
    events = []
    t_end = time.time() + a.deadline_seconds
    rnd = 0
    while time.time() + 10 < t_end:
        rnd += 1
        n_imp = 0
        for pid in focus:
            left = t_end - time.time()
            if left < 10:
                break
            seed_entries = seeds_all.get(pid, [])
            seed_progs = [json.loads(x['program']) for x in seed_entries]
            # keep current best as first seed
            if current[pid] not in seed_progs:
                seed_progs = [current[pid]] + seed_progs
            seed_progs = select_seeds(seed_progs, a.seed_limit, rnd + a.worker_index, rotate=True)
            seed = a.seed + rnd * 1009 + a.worker_index * 7919
            block = make_block(pid, puz[pid], seed_progs, a.rounds, a.max_neighbors, seed)
            cand = run_engine(a.bin, block, min(a.chunk_timeout, left))
            if cand is None:
                events.append({'round': rnd, 'id': pid, 'error': 'engine failed/timeout'})
                continue
            try:
                cell = json.dumps(cand, separators=(',', ':'))
                n = verify(puz[pid]['starting_values'], puz[pid]['targets'],
                           puz[pid]['value_limit'], puz[pid]['registers'], cand)
                if len(cell.encode()) > MAX_BYTES or n >= len(current[pid]):
                    continue
            except Exception:
                continue
            gain = len(current[pid]) - n
            current[pid] = cand
            gains.append({'round': rnd, 'id': pid, 'before': n + gain, 'after': n, 'gain': gain})
            n_imp += 1
        if rnd % 5 == 0 or n_imp:
            print(json.dumps({'out': a.out, 'round': rnd, 'imp': n_imp,
                              'total_gain': len(gains),
                              'elapsed': a.deadline_seconds - max(0, t_end-time.time())}), flush=True)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, 'w', newline='') as f:
        w = csv.writer(f); w.writerow(['id','program'])
        for pid in sorted(current):
            w.writerow([pid, json.dumps(current[pid], separators=(',', ':'))])
    meta = {'engine': a.engine, 'rounds_param': a.rounds, 'max_neighbors': a.max_neighbors,
            'seed_limit': a.seed_limit, 'seed': a.seed, 'worker_index': a.worker_index,
            'worker_count': a.worker_count, 'rounds_done': rnd, 'gains': gains,
            'events': events[-100:], 'total': sum(len(v) for v in current.values())}
    out.with_suffix('.json').write_text(json.dumps(meta, indent=2))
    print(f"DONE {out} gain={len(gains)}", flush=True)


if __name__ == '__main__':
    main()
