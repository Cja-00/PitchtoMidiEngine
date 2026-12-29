// Offline harness. Only audio, rate, fixed algorithm and schedule enter the engine.
#include "engine.hpp"
#include <vector>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string_view>
#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#endif
using namespace pitch;
int main(int argc,char** argv){
    // Optional v0.1 controls for local replays. The default protocol is unchanged.
    double sensitivity=0;
    if(argc==3&&std::string_view(argv[1])=="--sensitivity"){
        char* tail=nullptr;
        sensitivity=std::strtod(argv[2],&tail);
        if(tail==argv[2]||*tail||!std::isfinite(sensitivity)||std::abs(sensitivity)>12)return 2;
    }else if(argc!=1)return 2;
#ifdef _WIN32
    _setmode(_fileno(stdin),_O_BINARY);
#endif
    Engine engine;
    int header[4],prior=0;
    while(std::fread(header,sizeof(int),4,stdin)==4){
        const int rate=header[0],n=header[1],width=header[3];
        if((rate!=48000&&rate!=44100)||n<=0||n>rate*300||width<0||width>256)return 2;
        const int mode=header[2];
        if(mode<0||mode>15)return 2;
        Options opt;
        opt.threshold=.002*std::pow(10.,-sensitivity/20.);
        opt.selective=mode>=1&&mode<=5;
        if(mode==2)opt.study=Study::Continuation;
        if(mode==3)opt.study=Study::Earlier;
        if(mode==4)opt.study=Study::Verified;
        if(mode==5)opt.study=Study::Relative;
        if(mode>=6&&mode<=8)opt.retention=Retention(mode-5);
        if(mode>=9)opt.model=Model(std::min(mode,13)-8);
        if(mode==14)opt.retention=Retention::Adaptive;
        if(mode==15)opt.retention=Retention::Partials;
        Inspection probe;
        Decisions records;
        Proposals proposals;
        if(std::getenv("PITCH_PROPOSALS"))opt.proposals=&proposals;
        if(std::getenv("PITCH_DECISIONS"))opt.decisions=&records;
        if(const char* key=std::getenv("PITCH_INSPECT")){
            probe.key=std::atoi(key);
            opt.inspection=&probe;
        }
        if(rate!=prior){engine.prepare(rate);prior=rate;}else engine.reset();
        std::vector<double> x(n);
        if(std::fread(x.data(),sizeof(double),n,stdin)!=size_t(n))return 3;
        struct Item {int u;Message msg;};
        std::vector<Item> events;
        events.reserve(8192);
        std::vector<double> us;
        int misses=0,blocks[]={32,128,64,256,48,96,192};
        double sum=0;
        for(int j=0;j<n;){
            int count=std::min(n-j,width?width:blocks[us.size()%7]);
            using Clock=std::chrono::steady_clock;
            auto start=Clock::now();
            for(int i=j;i<j+count;i++){
                Batch batch;
                engine.push(x[i],opt,batch);
                if(opt.proposals&&proposals.at==i){
                    const auto& d=proposals;
                    std::fprintf(stderr,"p,%d,%llx,%llx,%llx,%llx,%llx\n",i,
                        (unsigned long long)d.period,(unsigned long long)d.wave,(unsigned long long)d.spectrum,
                        (unsigned long long)d.stack,(unsigned long long)d.eligible);
                }
                if(opt.decisions&&records.n){
                    if(records.full)return 5;
                    for(int n=0;n<records.n;n++){
                        auto& d=records.list[n];
                        std::fprintf(stderr,"%d,%d,%d,%d,%d,%d,%d,%.4f,%.6f,%.6f,%.3f,%.3f,%.1f,%.5f,%.4f,%.4f,%.4f,%.3f,%.3f,%.3f\n",
                            int(d.time),d.action,d.id,d.ch,d.key,d.peaks,d.attacks,d.pitch,d.level,d.peak,d.lag,
                            d.error,d.age,d.energy,d.flux,d.novelty,d.weight,d.change,d.pick,d.crestAge);
                    }
                    records.n=0;
                }
                if(opt.inspection&&probe.at==i)
                    std::fprintf(stderr,"%d,%d,%.4f,%.6f,%.4f,%.4f,%.4f,%d,%d,%d,%d,%d,%.3f,%.3f,%.3f,%.1f,%.3f,%.4f\n",
                        i,probe.key,probe.pitch,probe.level,probe.score,probe.fit,probe.motion,
                        probe.lines,probe.newLines,probe.eligible,probe.voice,probe.reason,
                        probe.lagPitch,probe.lagError,probe.weight,probe.age,probe.flux,probe.amount);
                if(batch.overflow)return 4;
                for(int h=0;h<batch.n;h++)events.push_back({i,batch.e[h]});
            }
            double t=std::chrono::duration<double,std::micro>(Clock::now()-start).count();
            us.push_back(t);sum+=t;misses+=t>1e6*count/rate;j+=count;
        }
        std::sort(us.begin(),us.end());
        std::printf("{\"blocks\":%d,\"us\":%.3f,\"p99\":%.3f,\"peak\":%.3f,\"misses\":%d,\"events\":[",
            int(us.size()),sum,us[size_t(.99*us.size())],us.back(),misses);
        bool first=true;
        for(auto& it:events){
            auto& m=it.msg;
            std::printf("%s[%d,%d,%d,%d,%d,%d]",first?"":",",it.u,int(m.kind),m.channel,m.value,m.amount,m.id);
            first=false;
        }
        std::puts("]}");
    }
    return 0;
}
