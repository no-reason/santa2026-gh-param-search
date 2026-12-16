"""Compare repository solver settings on an identical held-out panel."""
import concurrent.futures as cf
import json,random,sys,time
from pathlib import Path
from search import load_puzzles,read_baseline,make_line,run_binary,verify_candidate

cell=json.loads(Path('matrix.json').read_text())['cells'][int(sys.argv[1])]
p=load_puzzles('data/puzzles.csv')
b=read_baseline(Path('baseline.csv'))
panel=sorted(k for k in b if 45<=len(b[k])<=210)
random.Random(1216).shuffle(panel)
def bench(k):
    t=time.monotonic()
    result,err=run_binary(Path('code/rudolph')/cell['binary'],cell['argv'].split(),make_line(k,p[k],b[k]),15)
    sol=None if err else verify_candidate(p,k,result,len(b[k]))
    return dict(id=k,seconds=round(time.monotonic()-t,3),error=err[:32],
                gain=len(b[k])-len(sol) if sol else 0)
with cf.ThreadPoolExecutor(3) as pool:
    rows=list(pool.map(bench,panel[:72]))
summary=dict(cell=cell,rows=rows,gain=sum(r['gain'] for r in rows),errors=sum(bool(r['error']) for r in rows))
Path('metrics.json').write_text(json.dumps(summary))
print('gain',summary['gain'],'errors',summary['errors'])
assert summary['errors']<len(rows)
