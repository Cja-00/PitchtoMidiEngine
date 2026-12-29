#include "engine.hpp"
#include "chords.hpp"
#include "attacks.hpp"
#include "duet.hpp"
#include "poly.hpp"

namespace pitch {
// Host-independent Phase 4 tracker. All arrays, including the six voice
// slots and the recent retirement records, are allocated before streaming.
struct Engine::Core {
    Spectrum sp;
    LagSearch search;
    Chords chords;
    Bass bass;
    Duet duet;
    Poly poly;
    Buffer<4096> history{};
    Buffer<64> filter{};
    Buffer<41> taps{};
    Wave mix{},other{},residual{},predicted{},waves[6]{};
    Voice voices[6],retired[128];
    Tick released[128]{};
    int rate=0,size=0,serial=0,cursor=0,target=0,confirm=0;
    Tick time=0,prev=0,hop=1,rise=never;
    double proposal=0;
    void prepare(int sr){
        rate=sr;sp.prepare(sr*.25);search.prepare(sp.r);chords.prepare();poly.prepare(sr);
        double sum=0;
        for(int j=0;j<=40;j++){
            double x=j-20;
            taps[j]=(x?std::sin(.09*tau*x)/(.5*tau*x):.18)*(.5-.5*std::cos(tau*j/40));
            sum+=taps[j];
        }
        for(double& h:taps)h/=sum;
        reset();
    }
    void reset(){
        history.fill(0);filter.fill(0);std::fill_n(released,128,never);
        size=cursor=confirm=target=0;
        time=prev=0;hop=1;rise=never;
        chords.previous=never;bass.reset();duet.reset();poly.reset();
    }
    int nextID(){serial=serial>=0x7ffffff0?1:serial+1;return serial;}
    int samples(int ms)const{return rnd(rate*.001*ms);}
    Tick u()const{return time-1;}
    void birth(Batch& out,double pitch,const Shape& shape,double level,Relation rel={},bool dual=false,bool advanced=false){
        if(size>=6){out.overflow=true;return;}
        int key=rnd(pitch),mask=0;
        for(int i=0;i<size;i++){
            if(voices[i].key==key)return;
            mask|=1<<voices[i].ch;
        }
        int ch=2;
        while(ch<=7&&(mask&(1<<ch)))++ch;
        Voice& v=voices[size];waves[size].fill(0);size++;
        v={};v.id=nextID();v.ch=ch;v.key=key;v.value=word(pitch,key);v.pitch=pitch;v.shape=shape;
        v.attackLevel=v.level=level;v.born=u();v.rel=rel;v.dual=dual;v.predicted=advanced;
        out.add(Bend,ch,v.value,0,v.id);out.add(On,ch,key,velocity(level),v.id);
    }
    void off(Batch& out,int i){
        auto& v=voices[i];released[v.key]=v.retired=u();retired[v.key]=v;
        out.add(Off,v.ch,v.key,0,v.id);out.add(Bend,v.ch,8192,0,v.id);
        --size;
        for(int j=i;j<size;j++){voices[j]=voices[j+1];waves[j]=waves[j+1];}
    }
    void renew(Batch& out,Voice& v,double level){
        out.add(Off,v.ch,v.key,0,v.id);out.add(Bend,v.ch,8192,0,v.id);
        v.struck=u();v.id=nextID();v.attackLevel=level;confirm=0;
        out.add(Bend,v.ch,v.value,0,v.id);out.add(On,v.ch,v.key,velocity(level),v.id);
    }
    Correction lock(Voice& v,const double* x,int dt){
        int n=sp.samples(24);double w=tau*hz(v.pitch)/sp.r;
        auto z=sp.project(x,n,w)*(1./(n-1));
        double phase=z.phase()-w*(n-1)/2;
        if(v.initial<0){v.initial=max(1e-8,z.amp());v.prev=phase-w*dt;}
        double shift=wrap(phase-v.prev-w*dt);v.prev=phase;
        double delta=12*std::log2(max(.8,1+shift/(w*dt)));
        return {z.amp()/v.initial,clip(.28*delta,-.06,.06),true};
    }
    // Offline solo retention control. Update a rolling waveform in
    // the old phase coordinates.
    void refresh(Voice& v,const double* x,double step){
        auto seen=cycle(x,128/step);
        for(int j=0;j<128;j++){
            double target=sample(seen,j-v.phase)/v.gain;
            v.shape[j]+=.12*(target-v.shape[j]);
        }
    }
    // Follow coherent phase increments independently of template phase.
    // In a pair exclude every order the upper voice could explain.
    Correction partials(const Voice& v,const double* x,double upper=0)const{
        double f=hz(v.pitch);
        int n=rnd(clip(2.5*sp.r/f,.016*sp.r,.032*sp.r)),lag=sp.samples(6);
        double total=0,moment=0;
        for(int h=1;h<=6&&h*f<.41*sp.r;h++){
            if(upper>0&&abs(h*f-upper*rnd(h*f/upper))<max(20.,.027*h*f))continue;
            double w=tau*h*f/sp.r;
            auto a=sp.project(x,n,w)*(1./(n-1)),b=sp.project(x-lag,n,w)*(1./(n-1));
            double phase=wrap((a*b.conj()).phase()-lag*w);
            double delta=12*std::log2(clip(1+phase/(lag*w),.75,1.25));
            if(abs(delta)>.65)continue;
            total+=2*a.power();moment+=2*a.power()*delta;
        }
        return {std::sqrt(total)/max(1.e-8,v.level),clip(.25*moment/max(total,1.e-15),-.075,.075),true};
    }
    void follow(const double* x,int dt,int span,double level,PairDecision pair,const Options& opt,Batch& out){
        for(int i=0;i<size;){
            Voice& v=voices[i];
            bool paired=pair.id==v.id;
            if(paired&&pair.mute){
                off(out,i);
                if(pair.refresh&&size==1){
                    auto& low=voices[0];low.shape=cycle(x,sp.r/hz(low.pitch));
                    low.phase=0;low.level=level;low.gain=1;low.lost=never;
                }
                continue;
            }
            if(!(paired&&pair.keep)&&size==2&&i==1&&hop%2==0&&bass.returned(sp,x,prev,u(),v,voices[0].id)){
                off(out,i);continue;
            }
            double step=128*hz(v.pitch)/sp.r;
            v.phase=std::fmod(v.phase+dt*step,128.);
            int used=min(span,max(sp.samples(8),int(std::ceil(128/step))));
            double norm=0,cross=0,grad=0,curve=0;
            for(int j=0;j<span;j++){
                double predictedOther=mix[j]-waves[i][j],p=v.phase-j*step,a=sample(v.shape,p);
                waves[i][j]=a*v.gain;
                if(j>=used)continue;
                double delta=.5*(sample(v.shape,p+1)-sample(v.shape,p-1)),z=x[-1-j]-predictedOther;
                cross+=z*a;norm+=a*a;grad+=z*delta;curve+=delta*delta;
            }
            double estimated=cross/max(norm,1e-14),shift=clip(grad/max(1e-12,curve*v.gain),-2,2);
            Correction c;
            if(v.rel.k){
                const Voice* parent=nullptr;
                for(int j=0;j<size;j++)if(voices[j].born==v.born&&voices[j].pitch<v.pitch-5){parent=&voices[j];break;}
                c=Chords::track(sp,x,v,parent,size,u(),dt,level);
            }
            if(c.release){off(out,i);continue;}
            if(c.gain<0&&(v.dual||sp.r/hz(v.key)<12))c=lock(v,x,dt);
            if(opt.retention==Retention::Partials&&size==1&&u()-v.born>=samples(24))c=partials(v,x);
            if(c.gain>=0)estimated=c.gain;
            bool rescue=false;
            if(opt.model==Model::Coupled&&i==0&&!v.rel.k&&!v.dual){
                // A drifting bass can decorrelate from its first cycle.
                // Use independent partials to protect the ID and pitch,
                // never to increase subtraction of a now stale waveform.
                // Wait at least the duet predictor's 1.2 s horizon after
                // either attack. Earlier intervention can merge a re-pick.
                if(size==2&&v.pitch+6<voices[1].pitch&&
                   u()-max(v.onset(),voices[1].onset())>samples(1200)&&
                   level>opt.threshold&&(estimated<.22||v.gain<.22)){
                    const auto low=partials(v,x,hz(voices[1].pitch));
                    if(low.gain>.18){
                        rescue=true;
                        c=low;
                    }else if(low.gain<.08){
                        // With the lower orders gone, an isolated upper is
                        // evidence for releasing the bass even at high RMS.
                        auto remaining=search.find(x);
                        if(remaining.err<.08&&abs(remaining.note-voices[1].pitch)<.55)estimated=0;
                    }
                }
                v.supported=rescue;
            }
            bool protect=rescue||(paired&&pair.keep)||(!i&&pair.bassPresent)||v.protect>u();
            bool quiet=opt.retention!=Retention::NoFloor&&(estimated*v.level<opt.threshold*.35||level<opt.threshold*.25);
            if(!protect&&(estimated<.19*v.gain||quiet)){
                if(v.lost==never)v.lost=u();
                if(u()-v.lost>=samples(opt.grace)){off(out,i);continue;}
            }else{
                v.lost=never;v.gain=clip(.75*v.gain+.25*(paired&&pair.keep?pair.gain:estimated),.01,3);
                v.phase=std::fmod(v.phase+.55*shift,128.);
                if(opt.retention==Retention::Adaptive&&size==1)refresh(v,x,step);
                double delta=paired&&pair.adjust?pair.delta:c.pitch?c.delta:clip(17.31234*.045*shift/(dt*step),-.065,.065);
                v.pitch=clip(v.pitch+delta,v.key-5,v.key+5);
                int value=word(v.pitch,v.key);
                if(value!=v.value){v.value=value;out.add(Bend,v.ch,value,0,v.id);}
            }
            ++i;
        }
    }
    bool fits(Pitch q,const Amps& a,int lines)const{
        if(q.note<35.5&&lines<3)return false;
        double power=0,bottom=0;
        for(int h=1;h<=12;h++){power+=sq(a[h-1]);if(h<=4)bottom+=sq(a[h-1]);}
        if(size&&q.note<52&&bottom<.16*power)return false;
        int first=0;
        for(int i=0;i<size;i++){
            double ratio=std::exp2((voices[i].pitch-q.note)/12);
            int k=rnd(ratio);
            if(k<2||abs(ratio/k-1)>.025)continue;
            if(i==0)first=k;
            double unique=0,novel=0;
            for(int h=1;h<=12;h++)if(h%k){
                unique+=sq(a[h-1]);
                if(first&&h%first)novel+=sq(a[h-1]);
            }
            if(k<=12&&unique<.12*power)return false;
            if(size==2&&i==1&&voices[1].predicted&&first>=2&&first!=k&&novel<.18*power)return false;
        }
        if(q.note<50)return true;
        int t=int(q.p),len=min(search.width-2-t,sp.samples(12));
        double f=q.p-t,dot=0,norm=0;
        const auto& y=residual;
        for(int j=search.width-1;j>=search.width-len;j--){
            int i=j-t;
            double v=y[j]-.88*y[j-1],z=(1-f)*(y[i]-.88*y[i-1])+f*(y[i-1]-.88*y[i-2]);
            dot+=v*z;norm+=v*v+z*z;
        }
        return 2*dot>.84*norm;
    }
    int replacement(Pitch q,double lag,double mag,const double* x,const double* z,const PairDecision& pair){
        Voice* v=nullptr;
        bool occupied=false;
        double lowest=200;
        for(int i=0;i<size;i++){
            if(!v&&abs(voices[i].pitch-q.note)<.6)v=&voices[i];
            lowest=min(lowest,voices[i].pitch);
        }
        if(!v&&u()-released[q.key()]<samples(32))v=&retired[q.key()];
        if(!v||u()-v->onset()<samples(42)||mag<=.38*v->level*v->gain)return 0;
        for(int i=0;i<size;i++)if(v!=&voices[i]&&(voices[i].key==q.key()||abs(voices[i].pitch-q.note)<.8))occupied=true;
        if(occupied||v->protect>u()||(v==voices&&pair.bassPresent)||(v==voices+1&&pair.blockUpper))return 0;
        double step=128*hz(v->pitch)/sp.r;
        double phase=v->phase+((v->retired==never?0.:(u()-v->retired)/4.)-lag)*step;
        double dot=0,aa=0,bb=0;
        for(int j=0;j<search.w;j++){
            double y=sample(v->shape,phase-j*step),d=z[-1-j];
            aa+=y*y;bb+=d*d;dot+=y*d;
        }
        return Attacks::fresh(sp,x,*v,q,mag,dot/std::sqrt(max(aa*bb,1e-20)),lowest)?v->id:0;
    }
    void advance(const Options& opt,Batch& out){
        const double* x=history.data()+2048+cursor;
        int dt=int(time/4-prev);prev+=dt;
        const int w=search.w,width=search.width;
        const double r=sp.r,level=rms(x-w,w);
        if(level<opt.threshold)rise=never;
        else if(rise==never)rise=u();
        const auto* prior=x-sp.samples(24);
        double old=rms(prior-w,w);
        auto previous=old>opt.threshold*.5?search.find(prior):Pitch{};
        int start=sp.samples(44);
        double background=rms(x-start,start-sp.samples(36));
        double lag=previous.err<.24&&size?previous.p*std::ceil(sp.samples(24)/previous.p):0;
        int span=w;
        for(int i=0;i<size;i++)span=max(span,min(width,int(std::ceil(r/hz(voices[i].pitch)))));
        std::fill_n(mix.data(),span,0.);
        for(int i=0;i<size;i++){
            Voice& v=voices[i];double step=128*hz(v.pitch)/r;
            for(int j=0;j<span;j++){
                waves[i][j]=v.gain*sample(v.shape,v.phase+(dt-j)*step);
                mix[j]+=waves[i][j];
            }
        }
        duet.study=opt.study;
        auto pair=duet.update(x,r,prev,u(),voices,size,bass,opt.selective);
        if(pair.restart&&size==1){
            birth(out,pair.pitch,cycle(x,r/hz(pair.pitch)),pair.level,{},false,true);
            if(size==2){voices[1].protect=u()+Tick(std::ceil(.026*rate));voices[1].struck=u();}
            confirm=0;
        }
        if(pair.bassStrike){
            auto& low=voices[0];
            if(opt.study!=Study::Original){
                low.pitch=clip(midi(r/bass.period),low.key-5,low.key+5);
                low.value=word(low.pitch,low.key);
            }
            renew(out,low,pair.bassLevel);low.born=u();low.lost=never;
            low.shape=cycle(x,r/hz(low.pitch));low.phase=0;low.level=pair.bassLevel;
            low.gain=1;low.protect=u()+samples(40);
        }
        if(pair.lowerMute&&size==2){
            off(out,0);
            auto& top=voices[0];
            double period=r/hz(top.pitch);
            top.shape=cycle(x,period);top.phase=-dt*128/period;
            top.level=level;top.gain=1;top.lost=never;top.rel={};
            // The old mixture still contains the departing string.
            std::copy_n(waves[0].data(),span,mix.data());
            pair={};
        }
        follow(x,dt,span,level,pair,opt,out);
        bool advanced=size==1&&voices[0].lost==never&&bass.predict(sp,x,prev,u(),voices[0],predicted.data(),width);
        double* z=residual.data()+width;
        for(int j=0;j<width;j++){
            if(!advanced)predicted[j]=lag?linear(x,-1-j-lag):0;
            z[-1-j]=x[-1-j]-predicted[j];
        }
        double mag=rms(z-w,w);
        Pitch q;
        Shape shape;
        Amps amps;
        bool eligible=false;
        int replace=0;
        if(level>=opt.threshold&&mag>=max(opt.threshold,.045*old)){
            q=search.find(z);
            if(q.err<=.14&&q.key()>=0&&q.key()<128){
                if(lag&&size)replace=replacement(q,lag,mag,x,z,pair);
                bool other=false,held=false;
                for(int i=0;i<size;i++){
                    other|=abs(voices[i].pitch-q.note)<.8||voices[i].key==q.key();
                    held|=replace==voices[i].id;
                }
                // During recovery a bass and fifth can fit a spurious
                // common period one octave below the struck bass.
                if(opt.study!=Study::Original&&size==2&&pair.bassPresent&&pair.keep&&
                   u()-voices[0].struck<samples(80)&&q.key()+12==voices[0].key)other=true;
                if((replace||(!other&&u()-released[q.key()]>=samples(32)))&&
                   (size<6||held)&&level>=.25*old){
                    shape=cycle(z,q.p);double top=0;
                    for(int h=0;h<12;h++){amps[h]=sp.bin(shape,h+1).amp();top=max(top,amps[h]);}
                    int lines=int(std::count_if(amps.begin(),amps.end(),[&](double a){return a>top*.08;}));
                    eligible=lines>=2&&top>=opt.threshold&&rms(shape.data(),128)>=.48*mag&&
                        !(background>opt.threshold&&!size&&level<background*1.3)&&fits(q,amps,lines);
                }
            }
        }
        if(size>=2&&u()-voices[size-1].born>=samples(80)){
            for(int i=0;i<size;){
                auto& v=voices[i];
                bool protect=v.protect>u()||(i==0&&pair.bassPresent)||(pair.keep&&pair.id==v.id);
                double dot=0,den=0;
                if(!protect&&!v.supported&&lag&&q.err<.14&&abs(v.pitch-q.note)<.55){
                    for(int j=0;j<w;j++){dot-=waves[i][j]*z[-1-j];den+=sq(waves[i][j]);}
                }
                v.drop=den>1e-10&&dot>.48*den?v.drop+1:0;
                if(v.drop>=2&&size>=2)off(out,i);else i++;
            }
        }else for(int i=0;i<size;i++)voices[i].drop=0;
        if(!size&&rise!=never&&u()-rise>=samples(24)&&u()-rise<samples(28)){
            Chords::Seed seeds[2];
            if(chords.simultaneous(sp,x,u(),seeds)){
                for(auto& s:seeds)birth(out,s.pitch,s.shape,s.level,{},true);
                eligible=false;
            }
        }
        if(eligible){
            confirm=target==replace&&abs(proposal-q.note)<.4?confirm+1:1;
            target=replace;proposal=q.note;
            if(confirm>=2){
                bool independent=advanced&&!replace&&size==1&&bass.support(q,amps,mag,voices[0],released[q.key()],z,predicted.data(),width);
                Voice oldVoice;
                if(replace){
                    oldVoice=retired[q.key()];
                    for(int i=0;i<size;i++)if(voices[i].id==replace)oldVoice=voices[i];
                }
                if(!bass.explained(sp,q,z,prev,u(),advanced,size==1?voices[0].id:0,width)&&
                    (independent||(replace?Attacks::excited(sp,x,oldVoice,q.p,u(),false):Attacks::formation(sp,x,q,level,old)))){
                    if(replace)for(int i=0;i<size;i++)if(voices[i].id==replace){off(out,i);break;}
                    Chords::Seed extra[2];
                    if(!size&&Chords::shared(sp,x,q.note,shape,(u()-rise)/4.,extra)){
                        for(auto& s:extra)birth(out,s.pitch,s.shape,s.level,s.rel);
                    }else{
                        Relation rel;
                        if(size==1)rel=Attacks::attach(sp,x,u(),q,voices[0],replace?&oldVoice:nullptr);
                        birth(out,q.note,shape,mag,rel,false,advanced&&!replace);
                    }
                }
                confirm=0;
            }
        }else confirm=0;
        if((!confirm||pair.strike)&&size==2&&hop%2==0){
            auto& v=voices[1];bool attack=pair.id==v.id&&pair.strike;
            if(attack||(!pair.blockUpper&&v.rel.staggered&&v.lost==never&&v.pitch>voices[0].pitch+4&&
               u()-v.onset()>=samples(44)&&Attacks::excited(sp,x,v,r/hz(v.pitch),u(),true))){
                renew(out,v,attack?pair.level:v.level*v.gain);
                if(opt.study!=Study::Original&&attack&&duet.fitted)duet.owner=duet.state.id=v.id;
            }
        }
    }
    void push(double sample,const Options& o,Batch& out){
        filter[time&63]=sample;
        if((++time&3)==0){
            double y=0;
            for(int j=0;j<41;j++)y+=taps[j]*filter[(time-1-j)&63];
            history[cursor]=history[2048+cursor]=y;cursor=(cursor+1)&2047;
        }
        if(time==(rate*hop+250)/500){
            if(o.model==Model::Legacy)advance(o,out);
            else{
                poly.log=o.decisions;
                if(o.proposals)*o.proposals=Proposals{time-1};
                if(o.model==Model::Coupled){
                    Batch proposals;
                    Options evidence=o;
                    evidence.selective=true;evidence.study=Study::Relative;
                    advance(evidence,proposals);
                    if(o.proposals)for(int i=0;i<size;i++)if(voices[i].onset()==u())
                        o.proposals->wave|=Proposals::bit(voices[i].key);
                    poly.couple(sp,history.data()+2048+cursor,voices,size,time-1,o.threshold,out,serial);
                }
                poly.step(sp,history.data()+2048+cursor,time,o,out,serial);
            }
            hop++;
        }
    }
};
Engine::Engine():state(new Core){}
Engine::~Engine(){delete state;}
void Engine::prepare(int sr){state->prepare(sr);}
void Engine::reset(){state->reset();}
void Engine::push(double y,const Options& o,Batch& out){state->push(y,o,out);}
} // namespace pitch
