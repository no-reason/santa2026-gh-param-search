// Polish existing programs with Rudolph ruin-and-recreate.
#define RUDOLPH_NO_MAIN
#include "rudolph.cpp"

int main(int argc, char** argv) {
    if (argc > 1) WIDTH = atoi(argv[1]);
    if (argc > 2) ALPHA = atof(argv[2]);
    if (argc > 3) N_DONE = atoi(argv[3]);
    if (argc > 4) N_RECENT = atoi(argv[4]);
    if (argc > 5) SMALL_BITS = atoi(argv[5]);
    if (argc > 6) SMALL_N = atoi(argv[6]);
    int rounds = argc > 7 ? atoi(argv[7]) : 2;
    int pairs = argc > 8 ? atoi(argv[8]) : 0;
    string line;
    while (getline(cin, line)) {
        if (line.empty()) continue;
        istringstream in(line); string id; Puzzle P; int ns, nt, ni;
        in >> id >> P.lim >> ns >> nt;
        P.starts.resize(ns); P.targets.resize(nt);
        for (auto& x : P.starts) in >> x;
        for (auto& x : P.targets) in >> x;
        in >> ni; vector<array<int,4>> orig(ni);
        for (auto& o : orig) { string op; in >> op >> o[1] >> o[2] >> o[3]; o[0] = op[0]; }
        vector<Int> r(48,0);
        for (int k=0;k<ns;k++) r[k]=P.starts[k];
        for (Int s0:P.starts) P.have.insert(s0);
        for (auto& o:orig) { Int a=r[o[1]], b=r[o[2]], v=P.make((char)o[0],a,b); r[o[3]]=v; }
        auto prog=P.compile();
        int base=(int)prog.size();
        P.improve(rounds);
        P.improve_pairs(pairs);
        auto pol=P.compile();
        auto& best = pol.size()<orig.size()?pol:orig;
        if (base<(int)orig.size() && base<=(int)pol.size()) best=prog;
        string out="[";
        for(size_t i=0;i<best.size();i++){
            char buf[64];
            snprintf(buf,sizeof buf,"%s[\"%c\",%d,%d,%d]",i?",":"",(char)best[i][0],best[i][1],best[i][2],best[i][3]);
            out+=buf;
        }
        printf("%s %s\n", id.c_str(), (out+"]").c_str());
        fflush(stdout);
    }
}
