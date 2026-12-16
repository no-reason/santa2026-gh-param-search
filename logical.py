"""Defer allocation during knockout as well as perturbation, keeping strict wins physical."""
from pathlib import Path
from deferred import patch
import sys

src,out=map(Path,sys.argv[1:3])
patch(src,out)
s=(src/'compact.inc').read_text()
s=s.replace('int width=0) {','int width=0,size_t incumbent=SIZE_MAX) {')
needle='if(live.size()>=best.size()||!compile(trial,tape))return false;'
assert s.count(needle)==1
s=s.replace(needle,'''if(live.size()>=best.size())return false;
            if(live.size()>=incumbent){
                // This trial cannot replace the incumbent. Its graph can
                // still seed the next turn, without building a tape.
                graph=live_only(trial,live);
                best.resize(live.size());
                return true;
            }
            if(!compile(trial,tape))return false;''')
(out/'compact.inc').write_text(s)
for path in out.glob('*_seeded.cpp'):
    code=path.read_text()
    assert code.count('expand?&nearby:nullptr,max_neighbors)')==1
    path.write_text(code.replace('expand?&nearby:nullptr,max_neighbors)','expand?&nearby:nullptr,max_neighbors,best.size())'))
