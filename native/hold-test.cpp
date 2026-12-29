// Offline instrument-response tests. Each experiment has a single analytic
// fundamental and a second application of the same signal after a stop.
// These are injected scalars, never played or exported as audio.
#include "dsp.hpp"
#include <cstdio>
#include <cstdlib>
#include <string_view>
#include <vector>

using namespace pitch;
namespace {
enum ShapeTest { Constant, Drift, Colour, Swell, Combined, BendUp, Noise, Pulse, Dispersive };
constexpr const char* names[]={"constant","drift","colour","swell","combined","bend","noise","pulse","dispersive"};
struct Generator {
    unsigned rng=18230471;
    double phase=0;
    double phases[13]{};
    double sample(double t,int sr,double f,double level,ShapeTest test,double& shift){
        double a=tau*t;
        shift=0;
        if(test==Drift||test==Combined||test==Dispersive)
            shift=.37*std::sin(a*.09)+.11*std::sin(a*4.1);
        if(test==BendUp)shift=3*clip(min((t-.25)/.28,(1.35-t)/.28),0,1);
        rng=1664525u*rng+1013904223u;
        double noise=2*double(rng)/4294967296.-1;
        if(test==Noise)return level*noise;
        if(test==Pulse)return std::fmod(t,.217)<.001?level*noise:0.;
        double omega=tau*f*std::exp2(shift/12)/sr;
        double amount=test==Swell||test==Combined?
            std::exp2(-2.50*(1-std::cos(a*.16))):1.;
        double s=0;
        for(int j=1;j<=12&&j*omega<.9*std::numbers::pi;j++){
            double m=test==Colour||test==Combined?
                .73+.53*std::cos(.07*a*j+.47*j):1.;
            if(test==Dispersive){
                // Normalize the first mode. Higher orders accumulate their
                // own phase errors even under common fundamental drift.
                double stretch=std::sqrt((1+.000035*j*j)/1.000035);
                double gain=(j==1?.55:j==2?1.:j==3?.92:1./j);
                s+=gain*std::sin(phases[j]+.713*j*j);
                phases[j]=std::fmod(phases[j]+j*omega*stretch,tau);
            }else s+=m*std::sin(phase*j+.713*j*j)/j;
        }
        phase=std::fmod(phase+omega,tau);
        return s*level*amount*min(1.,t/.003)+noise*1.e-6;
    }
};
struct Active { int id=0,key=0;double bend=0; };

// Keep two independent laboratory sources in the same input buffer.
// Voice identity is bound on the first valid On, never reassigned.
int pairTest(Engine& engine,const Options& o,int mode,int rate,int top,
             ShapeTest test,int sec,bool bassFirstOff){
    struct Tone {
        int key,start,stop,id=0,on=-1,off=-1,grids=0,bound=0,correct=0;
        double shift=0;
        Generator generator{};
    };
    int start=rate/10,join=start+rate/4,stop=join+sec*rate;
    Tone notes[]={{36,start,stop+(bassFirstOff?0:rate/3)},
                  {top,join,stop+(bassFirstOff?rate/3:0)}};
    notes[1].generator.phase=1.451;
    notes[1].generator.rng=665347u;
    Active a[17];
    int starts=0,open=0,grid=0;
    engine.reset();
    for(int i=0;i<stop+rate;i++){
        double x=0;
        for(auto& n:notes)if(i>=n.start&&i<n.stop){
            bool bass=n.key==36;
            ShapeTest shape=bass?(test==Dispersive?Dispersive:Constant):test;
            x+=n.generator.sample(double(i-n.start)/rate,rate,hz(n.key),bass?.073:.019,shape,n.shift);
        }
        Batch out;
        engine.push(float(x),o,out);
        if(out.overflow)return 1;
        if(o.decisions){
            auto& d=*o.decisions;
            if(d.full)return 1;
            for(int j=0;j<d.n;j++){
                auto& it=d.list[j];
                std::fprintf(stderr,"%d %d %d %.3f %d %d %d %.3f %.3f %.3f %.3f %.3f %.1f %.1f\n",
                    top,int(test),int(bassFirstOff),(i+1-stop)*1000./rate,it.action,it.id,it.ch,it.pitch,
                    it.level,it.energy,it.lag,it.error,it.pick,it.age);
            }
            d.n=0;
        }
        for(int j=0;j<out.n;j++){
            auto& e=out.e[j];
            if(e.channel<2||e.channel>7)return 1;
            auto& m=a[e.channel];
            if(e.kind==Bend){
                if(e.value<0||e.value>16383||(m.id&&m.id!=e.id))return 1;
                m.bend=48.*(e.value-8192)/8192;
            }else if(e.kind==On){
                if(m.id||e.amount<1||e.amount>127)return 1;
                starts++;
                m.id=e.id;m.key=e.value;
                for(auto& n:notes)if(!n.id&&n.start<=i&&i<n.stop&&abs(e.value+m.bend-n.key)<=.50){
                    n.id=m.id;n.on=i;
                }
            }else if(e.kind==Off){
                if(!m.id||m.id!=e.id||m.key!=e.value)return 1;
                for(auto& n:notes)if(m.id==n.id)n.off=i;
                m.id=0;
            }
        }
        if(i!=(Tick(grid)*rate+100)/200)continue;
        ++grid;
        for(auto& n:notes)if(i>=n.start+rate/10&&i<n.stop){
            n.grids++;
            for(auto& m:a)if(n.id&&m.id==n.id){
                n.bound++;
                n.correct+=abs(m.key+m.bend-n.key-n.shift)<=.50;
            }
        }
    }
    for(auto& m:a)open+=m.id!=0;
    int bad=starts!=2||open;
    std::printf("%d,%d,%s,%d,%d,%s,%d",rate,mode,names[test],top,sec,bassFirstOff?"bass":"upper",starts);
    for(auto& n:notes){
        double latency=n.on<0?-999999.:(n.on+1-n.start)*1000./rate;
        double release=n.off<0?-999999.:(n.off+1-n.stop)*1000./rate;
        bad|=!n.id||latency>80||release< -20||release>100||n.bound!=n.grids||n.correct<.99*n.grids;
        std::printf(",%.3f,%.3f,%d,%d,%d",latency,release,n.grids,n.bound,n.correct);
    }
    std::printf(",%d,%d\n",open,bad);
    std::fflush(stdout);
    return 0;
}
int run(Engine& engine,const Options& o,int mode,int rate,int key,ShapeTest test,
        int sec,double level,int sensitivity){
    Active a[17];
    int starts=0,misses=0,other=0,at=-1,end=-1,bound=0,correct=0,total=0,stuck=0;
    int first=0,velocity0=0,firstRecovery=-1,recovery=0,bad=0;
    double peak=0;
    std::vector<double> cents;
    const int start=rate/10,stop=start+rate*sec,again=stop+rate/4,
              done=again+rate/2,limit=done+rate/4;
    Generator gen;
    int grid=20;
    engine.reset();
    for(int i=0;i<limit;i++){
        bool firstRun=i>=start&&i<stop;
        double shift=0,signal=0;
        if(firstRun)signal=gen.sample(double(i-start)/rate,rate,hz(key),level,test,shift);
        if(i>=again&&i<done)signal=gen.sample(double(i-again)/rate,rate,hz(key),.075,Constant,shift);
        Batch out;
        engine.push(float(signal),o,out);
        if(out.overflow)return 1;
        for(int j=0;j<out.n;j++){
            auto& e=out.e[j];
            if(e.channel<2||e.channel>7)return 1;
            auto& m=a[e.channel];
            if(e.kind==Bend){
                if(e.value<0||e.value>16383|| (m.id&&m.id!=e.id))return 1;
                m.bend=48.*(e.value-8192)/8192;
            }else if(e.kind==On){
                if(m.id||e.amount<1||e.amount>127)return 1;
                m.id=e.id;m.key=e.value;
                bool right=abs(m.key+m.bend-key)<.5;
                if(i<again){
                    starts++;
                    if(test==Noise||test==Pulse||!right)other++;
                    else if(!first){at=i;first=e.id;velocity0=e.amount;}
                }else{
                    recovery++;
                    if(right&&firstRecovery<0)firstRecovery=i;
                }
            }else if(e.kind==Off){
                if(!m.id||m.id!=e.id||m.key!=e.value)return 1;
                if(first==m.id)end=i;
                m.id=0;
            }
        }
        if(i==again-1||i==limit-1)for(auto& m:a)stuck+=m.id!=0;
        if(!firstRun||test==Noise||test==Pulse||i-start!=(Tick(grid)*rate+100)/200)continue;
        ++grid;
        total++;
        bool found=false;
        for(auto& m:a)if(m.id&&m.id==first){
            double delta=100*abs(m.key+m.bend-key-shift);
            cents.push_back(delta);
            bound++;peak=max(peak,delta);correct+=delta<=50;
            found=true;
        }
        misses+=!found;
    }
    std::sort(cents.begin(),cents.end());
    double p95=cents.empty()?-1.:cents[size_t(std::ceil(.95*cents.size()))-1];
    auto elapsed=[&](int i,int base){return i<0?-999999.:(i+1-base)*1000./rate;};
    int expected=test==Noise||test==Pulse?0:1;
    bad=stuck||starts!=expected||other||firstRecovery<0||recovery!=1||
        (expected&&(!first||misses||correct<.99*total||end<stop-rate/50||end>stop+rate/10));
    std::printf("%d,%d,%s,%d,%d,%.6f,%d,%d,%d,%.3f,%.3f,%d,%d,%d,%d,%.3f,%.3f,%d,%.3f,%d,%d\n",
        rate,mode,names[test],key,sec,level,sensitivity,starts,other,elapsed(at,start),elapsed(end,stop),
        velocity0,total,bound,correct,p95,peak,recovery,elapsed(firstRecovery,again),stuck,bad);
    std::fflush(stdout);
    return 0;
}
} // namespace
int main(int argc,char** argv){
    if(argc!=4&&argc!=5)return 2;
    const std::string_view group=argc==5?argv[4]:"";
    if(argc==5&&group!="--dispersion"&&group!="--pairs"&&group!="--stiff-pair")return 2;
    int mode=std::atoi(argv[1]),duration=std::atoi(argv[2]),rate=std::atoi(argv[3]);
    if((rate!=44100&&rate!=48000)||duration<2||duration>1200||mode<0||mode>13)return 2;
    Engine engine;
    engine.prepare(rate);
    Options o;
    if(mode>=6&&mode<=8)o.retention=Retention(mode-5);
    else if(mode>=9)o.model=Model(mode-8);
    else if(mode!=0)return 2;
    if(group=="--pairs"||group=="--stiff-pair"){
        Decisions records;
        if(std::getenv("PITCH_DECISIONS"))o.decisions=&records;
        std::puts("rate,mode,case,upper,seconds,firstOff,starts,bassOn,bassOff,bassGrids,bassBound,bassCorrect,upperOn,upperOff,upperGrids,upperBound,upperCorrect,open,failed");
        for(auto test:{Constant,Drift,Colour,Dispersive})for(int key:{48,55})for(bool bassFirst:{false,true}){
            if(group=="--stiff-pair"&&(test!=Dispersive||key!=48))continue;
            if(pairTest(engine,o,mode,rate,key,test,duration,bassFirst))return 3;
        }
        return 0;
    }
    std::puts("rate,mode,case,key,seconds,gain,sensitivity,starts,wrong,onMs,offMs,velocity,grids,bound,inTune,p95Cents,maxCents,restarts,restartMs,open,failed");
    if(argc==5){
        for(int key:{36,48,55,64})
            if(run(engine,o,mode,rate,key,Dispersive,duration,.080,0))return 3;
        return 0;
    }
    for(auto test:{Constant,Drift,Colour,Swell,Combined}){
        for(int key:{36,55,64}){
            if(run(engine,o,mode,rate,key,test,duration,.080,0))return 3;
        }
    }
    for(auto test:{Noise,Pulse})if(run(engine,o,mode,rate,50,test,5,.040,0))return 3;
    for(int key:{36,43,50,57,64,67,84,89,91,93,95,96}){
        for(auto test:{Constant,BendUp})if(run(engine,o,mode,rate,key,test,2,.055,0))return 3;
    }
    for(int k:{36,64,91})for(int db:{-12,0,12})for(double gain:{.032,.008,.003,.001}){
        auto f=o;
        f.threshold=.002*std::pow(10.,-db/20.);
        if(run(engine,f,mode,rate,k,Constant,2,gain,db))return 3;
    }
    return 0;
}
