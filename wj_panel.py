"""Controlled seed-count and neighborhood ablation on the public repository fixtures."""
import concurrent.futures as cf
import json,subprocess,sys,time
from pathlib import Path
from wangjakie_seeded.wj_driver import load_puzzles,read_baseline,load_seed_tapes,make_block,parse_output,verify,MAX_BYTES

cell=int(sys.argv[1])
engine=['incremental_seeded','anneal_seeded'][cell//6]
neighbors=[0,4,12][cell%3]
limit=[1,6][cell//3%2]
p=load_puzzles('data/puzzles.csv')
base=read_baseline('baseline.csv')
seeds=load_seed_tapes('seed_tapes_wj.json')
ids=Path('focus_ids_wj.txt').read_text().split()
def test(k):
    t=time.monotonic()
    puzzle=p[k]
    variants=[base[k]]
    for item in seeds.get(k,[]):
        tape=json.loads(item['program'])
        if tape not in variants:variants.append(tape)
    variants.sort(key=len)
    # Always keep the best input first. Use the same RNG seed for paired runs.
    block=make_block(k,puzzle,variants[:limit],240,neighbors,121600+int(k[-4:]))
    error=''
    gain=0
    generated=0
    try:
        proc=subprocess.run(['./'+engine],input=block,text=True,capture_output=True,timeout=19,check=True)
        generated=int(proc.stderr.split("generated ")[-1].strip())
        out=parse_output(proc.stdout)
        if out is None:raise ValueError('empty')
        n=verify(puzzle['starting_values'],puzzle['targets'],puzzle['value_limit'],puzzle['registers'],out)
        if len(json.dumps(out,separators=(',',':')).encode())>MAX_BYTES:raise ValueError('oversize')
        gain=max(0,len(variants[0])-n)
    except Exception as e:
        error=type(e).__name__
    return dict(id=k,seconds=round(time.monotonic()-t,3),error=error,generated=generated,gain=gain,seeds=min(limit,len(variants)))
with cf.ThreadPoolExecutor(3) as pool:
    rows=list(pool.map(test,ids))
summary=dict(cell=dict(id=cell,binary=engine,argv=f'240 {neighbors} {limit}'),rows=rows,
             gain=sum(r['gain'] for r in rows),errors=sum(bool(r['error']) for r in rows))
Path('metrics.json').write_text(json.dumps(summary))
print(summary['cell'],summary['gain'],summary['errors'])
assert (sum(r['generated'] for r in rows)>0)==(neighbors>0)
assert len(rows)==64 and summary['errors']<len(rows)
