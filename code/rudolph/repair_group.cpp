// Group-repair driver: calls Rudolph improve() on a subset of targets.
#define RUDOLPH_NO_MAIN
#include "rudolph.cpp"

int main(int argc, char** argv) {
    if (argc > 1) WIDTH = atoi(argv[1]);
    if (argc > 2) ALPHA = atof(argv[2]);
    if (argc > 3) N_DONE = atoi(argv[3]);
    if (argc > 4) N_RECENT = atoi(argv[4]);
    if (argc > 5) SMALL_BITS = atoi(argv[5]);
    if (argc > 6) SMALL_N = atoi(argv[6]);
    int gsize  = argc > 7 ? atoi(argv[7]) : 4;
    int gidx   = argc > 8 ? atoi(argv[8]) : 0;
    int passes = argc > 9 ? atoi(argv[9]) : 1;
    string line;
    while (getline(cin, line)) {
        if (line.empty()) continue;
        istringstream in(line); string id; Puzzle P; int ns, nt, ni;
        in >> id >> P.lim >> ns >> nt;
        P.starts.resize(ns); P.targets.resize(nt);
        for (auto& x:P.starts) in >> x;
        for (auto& x:P.targets) in >> x;
        in >> ni; vector<array<int,4>> orig(ni);
        for (auto& o:orig) { string op; in >> op >> o[1] >> o[2] >> o[3]; o[0]=op[0]; }
        vector<Int> r(48,0);
        for (int k=0;k<ns;k++) r[k]=P.starts[k];
        for (Int s0:P.starts) P.have.insert(s0);
        for (auto& o:orig) { Int a=r[o[1]], b=r[o[2]], v=P.make((char)o[0],a,b); r[o[3]]=v; }
        vector<Int> allTargets=P.targets;
        auto emit=[&](const vector<array<int,4>>& best){
            string out="[";
            for(size_t i=0;i<best.size();i++){
                char buf[64];
                snprintf(buf,sizeof buf,"%s[\"%c\",%d,%d,%d]",i?",":"",(char)best[i][0],best[i][1],best[i][2],best[i][3]);
                out+=buf;
            }
            return out+"]";
        };
        auto prog=P.compile(); vector<array<int,4>> best=prog; int bestLen=(int)best.size();
        int sz=max(1,gsize);
        int ngroups=(int)((allTargets.size()+sz-1)/sz);
        int start=(gidx<0)?0:(gidx%max(1,ngroups));
        int end=(gidx<0)?ngroups:start+1;
        for(int pass=0;pass<passes;pass++){
            for(int g=start;g<end;g++){
                Puzzle Q;
                Q.lim=P.lim; Q.starts=P.starts; Q.targets=allTargets;
                vector<Int> rr(48,0);
                for(int k=0;k<ns;k++) rr[k]=Q.starts[k];
                for(Int s0:Q.starts) Q.have.insert(s0);
                for(auto& o:best){ Int a=rr[o[1]], b=rr[o[2]], v=Q.make((char)o[0],a,b); rr[o[3]]=v; }
                vector<Int> act;
                for(int k=g*sz;k<(int)allTargets.size() && k<(g+1)*sz;k++) act.push_back(allTargets[k]);
                if(act.empty()) continue;
                Q.eff=act;
                Q.improve(1);
                auto cand=Q.compile();
                if((int)cand.size()<bestLen){best=cand;bestLen=(int)best.size();}
            }
        }
        printf("%s %s\n", id.c_str(), emit(best).c_str());
        fflush(stdout);
    }
}
