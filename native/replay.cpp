// Offline harness. Only audio, rate, fixed algorithm and schedule enter the engine.
#include "engine.hpp"
#include <vector>
#include <chrono>
#include <cstdio>
#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#endif
using namespace pitch;
int main(){
#ifdef _WIN32
    _setmode(_fileno(stdin),_O_BINARY);
#endif
    Engine engine;
    int header[4],prior=0;
    while(std::fread(header,sizeof(int),4,stdin)==4){
        const int rate=header[0],n=header[1],width=header[3];
        if((rate!=48000&&rate!=44100)||n<=0||n>rate*120||width<0||width>256)return 2;
        Options opt;opt.selective=header[2]!=0;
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
