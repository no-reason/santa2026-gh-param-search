"""Enable bounded neutral replacements in Wang Jakie's two seeded engines."""
from pathlib import Path
import sys

def build(src,out):
    code=src.read_text()
    target='if(knockout(trial,candidate)&&candidate.size()<best.size()){best=candidate;champion=trial;}'
    assert code.count(target)==1
    code=code.replace('Tape best=tapes.front();','size_t generated=0; Tape best=tapes.front();')
    code=code.replace(target,'''// Sample equal-cost substitutions before crossover, retaining
            // a random member for subsequent perturbations.
            std::vector<Graph> nearby;
            bool expand=max_neighbors>0 && turn%5==4;
            if(knockout(trial,candidate,nullptr,expand?&nearby:nullptr,max_neighbors)
               && candidate.size()<best.size()){best=candidate;champion=trial;}
            generated+=nearby.size();
            if(!nearby.empty()){
                std::shuffle(nearby.begin(),nearby.end(),rng);
                for(size_t j=0;j<std::min<size_t>(3,nearby.size());++j)
                    pool.push_back(std::move(nearby[j]));
                while(pool.size()>12)pool.erase(pool.begin()+rng()%5);
            }''')
    assert code.count('return best;')==1
    code=code.replace('return best;', 'std::cerr<<"generated "<<generated<<std::endl; return best;')
    out.write_text(code)

if __name__=='__main__':
    for name in ['incremental_seeded','anneal_seeded']:
        build(Path(sys.argv[1])/(name+'.cpp'),Path(sys.argv[2])/(name+'.cpp'))
