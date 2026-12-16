"""Keep logical DAGs during exploration and allocate only potential wins."""
from pathlib import Path
import sys
from enable_neighbors import build

def patch(src,out):
    out.mkdir(exist_ok=True)
    common=(src/'common.inc').read_text()
    common=common.replace('    Graph graph_from(','''    std::vector<std::vector<Value>> preferred;
    void remember(const Tape& tape){
        std::vector<Value> regs(registers);
        std::copy(starts.begin(),starts.end(),regs.begin());
        preferred.emplace_back();
        for(auto [op,a,b,d]:tape){
            regs[d]=calculate(op,regs[a],regs[b]);
            preferred.back().push_back(regs[d]);
        }
    }
    Graph graph_from(''')
    anchor='        if (pressure_order(graph, order) && allocate(graph, order, tape)) return true;'
    assert common.count(anchor)==1
    common=common.replace(anchor,anchor+'''
        // Preserve the order of surviving definitions. New dependencies
        // are visited immediately before their first consumer.
        std::set<Value> required(order.begin(),order.end());
        for(const auto& hint:preferred){
            std::vector<Value> sorted;
            for(Value x:hint)if(required.count(x))sorted.push_back(x);
            sorted.insert(sorted.end(),roots.begin(),roots.end());
            if(order_for(graph,sorted,order)&&allocate(graph,order,tape))return true;
        }''')
    (out/'common.inc').write_text(common)
    for stem in ('anneal_seeded','incremental_seeded'):
        target=out/(stem+'.cpp')
        build(src/target.name,target)
        text=target.read_text().replace('size_t generated=0;', 'for(const Tape& t:tapes)remember(t); size_t generated=0;')
        old='''if(!compile(trial,candidate)||candidate.size()>cap){trial=champion;continue;}
            if(candidate.size()<best.size()){best=candidate;champion=trial;}'''
        assert text.count(old)==1
        text=text.replace(old,'''std::vector<Value> active;
            if(!order_for(trial,targets,active)||active.size()>cap){trial=champion;continue;}
            trial=live_only(trial,active);
            if(active.size()<best.size()&&compile(trial,candidate)&&candidate.size()<best.size()){
                best=candidate;champion=trial;
            }
            // knockout uses its tape only as a length bound on entry.
            // It replaces that tape with a compiled program on success.
            candidate.clear();
            candidate.resize(active.size());''')
        target.write_text(text)

if __name__=='__main__':patch(Path(sys.argv[1]),Path(sys.argv[2]))
