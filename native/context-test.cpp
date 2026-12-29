// Offline Phase 5 experiment. Supplies one continuous mixed stream to one
// fixed engine. Context changes affect admission of new voices only.
#include "engine.hpp"
#include <chrono>
#include <cstdio>
#include <string_view>
#include <vector>
#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#endif

using namespace pitch;
namespace {
struct Selector {
    // Observer has no notes, candidates, string labels or file identity.
    struct Sample { int attack=0, sounding=0; };
    Sample history[250]{};
    double sum=0,high=0,old=0,floor=0,brightness=0;
    int phase=0,next=1,last=-1000,anchor=0;
    int lineCount=0,holdCount=0,exitCount=0;
    int quick=0,slow=0,active=0;
    int state=0;
    int push(double x,int end,int rate){
        sum+=x*x;
        high+=(x-old)*(x-old);
        old=x;
        phase++;
        if(end!=(Tick(rate)*next+250)/500)return state;
        auto& h=history[next%250];
        double rms=std::sqrt(sum/phase),sharp=std::sqrt(high/phase);
        bool strike=next-last>=23&&rms>.002&&
              (rms>std::max(.004,2.7*floor)||sharp>std::max(.0008,2.6*brightness));
        if(strike)last=next;
        quick+=int(strike)-history[(next+175)%250].attack;
        slow+=int(strike)-h.attack;
        active+=int(rms>.002)-h.sounding;
        h={int(strike),int(rms>.002)};
        floor+=.15*(rms-floor);
        brightness+=.15*(sharp-brightness);
        // Line and texture are allowed to leave part of the range undecided.
        const double line=std::clamp(.30*slow+.10*quick,0.,1.);
        const double sustain=std::clamp((active/250.-.12)*1.35-.34*std::max(0,slow-1),0.,1.);
        lineCount=line>.75?lineCount+1:0;
        holdCount=sustain>.75?holdCount+1:0;
        exitCount=state&&(state==1?line:sustain)<.45?exitCount+1:0;
        if(next-anchor>=75){
            int target=state;
            if(lineCount>=30)target=1;
            else if(holdCount>=30)target=-1;
            else if(exitCount>=50)target=0;
            if(state!=target){state=target;anchor=next;exitCount=0;}
        }
        next++;sum=high=0;phase=0;
        return state;
    }
};

struct Change { int at,state; };
struct Row { int at; Message m; };
double scale(int value){return value==1?2.:value==-1?.5:1.;}
bool valid(int state){return -1<=state&&state<=1;}
int mainTest(bool perturb){
    int header[5];
    if(std::fread(header,4,5,stdin)!=5)return 2;
    int rate=header[0],frames=header[1],initial=header[2],count=header[3],width=header[4];
    if((rate!=48000&&rate!=44100)||frames<1||frames>300*rate||count<0||count>1024||
       (initial!=2&&!valid(initial))||width<32||width>256)return 2;
    bool causal=initial==2;
    if(causal&&count)return 2;
    std::vector<Change> user(count);
    for(int j=0;j<count;j++){
        int a[2];
        if(std::fread(a,4,2,stdin)!=2||!valid(a[1])||a[0]<=0||a[0]>=frames||
           (j&&a[0]<=user[j-1].at))return 2;
        user[j]={a[0],a[1]};
    }
    std::vector<float> x(frames);
    if(std::fread(x.data(),4,frames,stdin)!=size_t(frames)||std::fgetc(stdin)!=EOF)return 2;
    for(float v:x)if(!std::isfinite(v))return 2;
    Engine engine;
    engine.prepare(rate);
    Options o;o.model=Model::Coupled;
    Selector observer;
    int state=causal?0:initial;
    o.entryScale=scale(state);
    double delta=0;
    const int fade=(rate*30+500)/1000;
    int goal=state,remaining=0,cursor=0;
    std::vector<Row> events(100000);
    std::vector<Change> changes(4096);
    int eventCount=0,changeCount=1;
    changes[0]={0,state};
    std::vector<double> cost((frames+width-1)/width);
    int blocks=0,late=0;
    double total=0;
    using Clock=std::chrono::steady_clock;
    for(int b=0;b<frames;b+=width){
        auto start=Clock::now();
        for(int i=b;i<std::min(frames,b+width);i++){
            if(cursor<count&&user[cursor].at==i)goal=user[cursor++].state;
            if(goal!=state){
                if(changeCount>=int(changes.size()))return 3;
                changes[changeCount++]={i,goal};
                state=goal;remaining=fade;delta=(scale(goal)-o.entryScale)/fade;
            }
            if(remaining){
                o.entryScale+=delta;
                if(--remaining==0)o.entryScale=scale(state);
            }
            Batch out;
            // Negative control for selector feedback. Change the entire
            // candidate/event stream while keeping the mixed input fixed.
            if(!perturb)engine.push(x[i],o,out);
            else if(i%239==0)out.add(On,2+i%6,36+i%60,1,1);
            if(out.overflow||eventCount+out.n>int(events.size()))return 3;
            for(int j=0;j<out.n;j++)events[eventCount++]={i,out.e[j]};
            if(causal)goal=observer.push(x[i],i+1,rate);
        }
        double us=std::chrono::duration<double,std::micro>(Clock::now()-start).count();
        cost[blocks++]=us;total+=us;late+=us>1.e6*std::min(width,frames-b)/rate;
    }
    std::sort(cost.begin(),cost.end());
    auto p=[&](double x){return cost[size_t(std::ceil(x*blocks))-1];};
    std::printf("{\"us\":%.2f,\"p99\":%.2f,\"max\":%.2f,\"late\":%d,\"blocks\":%d,\"switches\":[",
        total,p(.99),cost.back(),late,blocks);
    for(int i=0;i<changeCount;i++)std::printf("%s[%d,%d]",i?",":"",changes[i].at,changes[i].state);
    std::printf("],\"events\":[");
    if(!perturb)for(int i=0;i<eventCount;i++){
        const auto& e=events[i];const auto& m=e.m;
        std::printf("%s[%d,%d,%d,%d,%d,%d]",i?",":"",e.at,int(m.kind),m.channel,m.value,m.amount,m.id);
    }
    std::puts("]}");
    return 0;
}
} // namespace
int main(int argc,char** argv){
#ifdef _WIN32
    _setmode(_fileno(stdin),_O_BINARY);
#endif
    bool perturb=argc==2&&std::string_view(argv[1])=="--false-candidates";
    if(argc!=1&&!perturb)return 2;
    return mainTest(perturb);
}
