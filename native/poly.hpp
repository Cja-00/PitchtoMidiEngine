#pragma once
#include "harmonics.hpp"
#include "pick.hpp"
#include "stack.hpp"

namespace pitch {
// Phase 6 mixed-input voice owner. Channels are stable slot assignments.
// Only analysis history, live parameter values and the input clock enter.
struct Poly {
    using Group=Harmonics::Group;
    struct Held {
        int id=0,key=0,word=8192;
        double pitch=0,level=0,peak=0;
        Tick born=never,loss=never,last=never,handoff=never;
        int link=0;
        bool ensemble=false;
        Z prior{};
        Tick at=never;
    };
    struct Pending {
        Tick at=never;
        double pitch=0;
        int hits=0;
    };
    int rate=0;
    Tick turn=0;
    Tick now=0,lastPick=never;
    Held held[6]{};
    Pending pending[128]{};
    Pending secondary[128]{};
    Tick retired[128]{};
    PartialFrame spec,tail;
    Pick pick;
    Stack stack;
    Harmonics model;
    LagSearch search;
    Pitch lag;
    Pitch recent[6]{};
    Tick soloAt=never;
    Tick sounding=never,cluster=never,verified=never;
    double soloPitch=0;
    int agrees=0;
    Decisions* log=nullptr;
    double energy=0,previous=0,brightness=0;
    double edges[24]{},strongest=0;
    int samples(int ms)const{return rnd(ms*.001*rate);}
    void prepare(int sr){
        rate=sr;spec.prepare(sr*.25);tail.prepare(sr*.25,64);
        model.prepare();search.prepare(sr*.25);stack.prepare(tail);reset();
    }
    void reset(){
        turn=0;now=0;lastPick=never;
        std::fill_n(held,6,Held{});
        std::fill_n(pending,128,Pending{});
        std::fill_n(secondary,128,Pending{});
        std::fill_n(retired,128,never);
        spec.reset();tail.reset();pick.reset();energy=previous=brightness=0;soloAt=never;agrees=0;
        std::fill_n(edges,24,0.);strongest=0;
        sounding=cluster=verified=never;
        std::fill_n(recent,6,Pitch{});
    }
    void record(int slot,Decisions::Action how,const Group* g=nullptr){
        const auto& v=held[slot];
        if(log)log->add({now,how,v.id,slot+2,v.key,g?g->hits:0,g?g->attacks:0,v.pitch,
            v.level,v.peak,lag.note,lag.err,(now-lastPick)*1000./rate,energy,spec.flux,
            g?g->novelty:0,g?2*sq(g->level)/max(1.e-12,spec.total):0,g?g->change:0,
            pick.depth,(now-pick.crest)*1000./rate});
    }
    void close(int i,Batch& batch,Decisions::Action reason=Decisions::Damping){
        auto& v=held[i];
        record(i,reason);
        batch.add(Off,i+2,v.key,0,v.id);
        batch.add(Bend,i+2,8192,0,v.id);
        retired[v.key]=now;
        v=Held{};v.last=now;
    }
    int open(const Group& g,int slot,int& serial,Batch& out,Decisions::Action reason){
        if(slot<0){
            for(int i=0;i<6;i++)if(!held[i].id&&(slot<0||held[i].last<held[slot].last))slot=i;
            if(slot<0)return -1; // Never steal a held voice.
        }else close(slot,out,Decisions::Replaced);
        auto& v=held[slot];
        serial=serial>=0x7ffffff0?1:serial+1;
        v.id=serial;v.key=g.key;v.born=now;v.pitch=g.pitch;
        v.peak=v.level=g.level;v.word=word(v.pitch,v.key);
        out.add(Bend,slot+2,v.word,0,v.id);
        out.add(On,slot+2,v.key,velocity(g.level),v.id);
        pending[g.key]={};
        record(slot,reason,&g);
        return slot;
    }
    void adjust(Held& v,double pitch,Batch& batch){
        v.pitch=clip(pitch,v.key-5.,v.key+5.);
        int value=word(v.pitch,v.key);
        if(abs(value-v.word)>=2){v.word=value;batch.add(Bend,int(&v-held)+2,value,0,v.id);}
    }
    // The waveform model can separate two voices even if every partial of
    // one is also a partial of the other. Its IDs remain private evidence.
    // Take only pairs supported by the residual or simultaneous fit.
    void couple(const Spectrum& sp,const double* x,const Voice* voices,int count,Tick u,double floor,Batch& out,int& serial){
        now=u;
        int linked=0,live=0;
        for(auto& h:held)if(h.link){
            linked++;
            for(int j=0;j<count;j++)live+=h.link==voices[j].id;
        }
        if(linked&&live<linked){
            double bottom=128,level=0;
            for(auto& h:held)if(h.link){
                bottom=min(bottom,h.pitch);level=max(level,h.level);
            }
            for(int i=0;i<6;i++)if(held[i].link){
                auto& h=held[i];
                bool remains=false,restruck=false;
                for(int j=0;j<count;j++){
                    remains|=h.link==voices[j].id;
                    restruck|=count==2&&h.key==voices[j].key&&voices[j].onset()==now;
                }
                // An immediate new attack on this same string reuses its
                // slot. open() emits Off and centres before the new ID.
                // The disappearing bass often takes the whole pair fit
                // with it. Check the much quieter upper against the new
                // mixture before killing its ID or trusting a stale peak.
                if(!restruck&&count<2&&h.pitch>bottom+4&&energy<.25*level&&
                   energy>floor*.14&&now-lastPick>samples(56)){
                    h.handoff=now;h.link=0;h.loss=never;
                }else if(live&&!remains&&!restruck)close(i,out,Decisions::PairEnd);
                else h.link=0;
            }
        }
        if(count!=2){
            for(auto& h:held)h.link=0;
            if(count==1&&voices[0].onset()==now&&voices[0].pitch>=34.75&&voices[0].key<46){
                for(auto& h:held)if(h.id)return;
                auto& v=voices[0];
                if(now-retired[v.key]<samples(52)||now-lastPick>samples(40)||
                   pick.depth<6||v.level<6*floor)return;
                // A C major stack can mimic the period of a low C with
                // no fundamental. Require an independent bass partial.
                if(lag.err>.05&&sp.bin(v.shape,1).amp()<.12*v.level&&
                   sp.bin(v.shape,11).amp()<.16*v.level)return;
                Group g;
                g.key=v.key;g.pitch=v.pitch;g.level=v.level;
                open(g,-1,serial,out,Decisions::WavePair);
            }
            return;
        }
        const auto& b=voices[1];
        if(min(voices[0].pitch,b.pitch)<34.75){
            for(auto& h:held)h.link=0;
            return;
        }
        // A periodic residual alone can be the ringing string's own
        // upper series. Ask for a fresh change before adopting a pair.
        if(!linked&&now-lastPick>samples(72)&&pick.depth<.75)return;
        double interval=std::exp2(abs(voices[0].pitch-b.pitch)/12);
        bool closePair=(abs(interval-2.)<.06||abs(interval-3.)<.085)&&
            abs(voices[0].onset()-b.onset())<samples(80);
        if(!b.predicted&&!b.rel.k&&!b.rel.staggered&&!b.dual&&!closePair&&!linked)return;
        if(now!=b.onset()&&now!=voices[0].onset()&&(!linked||live!=linked))return;
        if(!linked&&closePair&&abs(voices[0].onset()-b.onset())<samples(18)){
            const auto& low=voices[0].pitch<b.pitch?voices[0]:b;
            if(sp.bin(low.shape,1).amp()<.25*low.level)return;
        }
        int slots[2]={-1,-1};
        for(int i=0;i<6;i++)if(held[i].id){
            const auto& h=held[i];
            int which=-1;
            for(int j=0;j<2;j++)if(h.link==voices[j].id||h.key==voices[j].key||
               abs(h.pitch-voices[j].pitch)<.7)which=j;
            if(which<0||slots[which]>=0){
                for(auto& item:held)item.link=0;
                return;
            }
            slots[which]=i;
        }
        if(slots[0]<0&&now-voices[0].onset()>samples(32))return;
        for(int j=0;j<2;j++){
            const auto& v=voices[j];
            int i=slots[j];
            // Removing a strong lower waveform can look like a fresh
            // upper attack in the prediction residual. A large fall in
            // total level with the same upper still audible is negative
            // evidence for a second strike. Keep the original public ID.
            bool falling=false;
            if(linked&&v.onset()==now&&v.pitch>voices[1-j].pitch+4){
                int recent=sp.samples(8),span=sp.samples(24);
                double before=rms(x-span-sp.samples(16),span);
                falling=rms(x-recent,recent)<.40*before;
            }
            if(i<0||(v.onset()==now&&now-held[i].born>samples(40)&&!falling)){
                Group g;
                g.key=v.key;g.pitch=v.pitch;g.level=v.attackLevel;
                i=open(g,i,serial,out,Decisions::WavePair);
            }
            if(i<0)continue;
            held[i].link=v.id;held[i].loss=held[i].handoff=never;
            adjust(held[i],v.pitch,out);
        }
    }
    bool shared(int i,double f)const{
        for(int j=0;j<6;j++)if(j!=i&&held[j].id){
            double b=hz(held[j].pitch);
            int h=rnd(f/b);
            if(h>0&&h<=14&&abs(f-h*b)<max(12.,f*.021)){
                if(h>=4&&held[i].pitch>held[j].pitch+21)continue;
                return true;
            }
        }
        return false;
    }
    // In a dense fit an independent line may temporarily stop being a
    // local peak. Follow its complex projection, including during beats.
    void projected(int i,const Options& o,Batch& batch){
        auto& v=held[i];
        double f=hz(v.pitch);
        auto z=stack.line(tail,f);
        double amplitude=.70710678*z.amp();
        Tick at=(now+1)/4;
        double floor=o.threshold*.2;
        if(amplitude<max(floor,.62*v.peak)||energy<o.threshold*.18){
            if(v.loss==never)v.loss=now;
            if(now-v.loss>=samples(o.grace)&&
               (amplitude<max(floor,.39*v.peak)||energy<o.threshold*.18))close(i,batch);
            else v.peak*=.986;
            return;
        }
        if(v.at!=never&&at-v.at<.008*tail.rate){
            double angle=tau*f*(at-v.at)/tail.rate;
            double delta=wrap((z*v.prior.conj()).phase()-angle)/angle;
            double motion=12*std::log2(clip(1+delta,.95,1.05));
            adjust(v,v.pitch+clip(.24*motion,-.085,.085),batch);
        }
        v.loss=never;v.prior=z;v.at=at;
        v.level+=.24*(amplitude-v.level);
        v.peak=max(v.level,.986*v.peak);
    }
    void follow(int i,const Options& o,const Spectrum& sp,const double* x,Batch& batch){
        auto& v=held[i];
        if(v.link)return;
        if(v.handoff!=never){
            Pitch q=energy>o.threshold*.14?search.find(x):Pitch{};
            if(q.err<=.17&&abs(q.note-v.pitch)<.55){
                v.level=v.peak=energy;v.loss=never;
                adjust(v,v.pitch+clip(.4*(q.note-v.pitch),-.075,.075),batch);
            }else if(v.loss==never)v.loss=now;
            else if(now-v.loss>=samples(o.grace)){close(i,batch);return;}
            if(now-v.handoff>=samples(56))v.handoff=never;
            return;
        }
        if(v.ensemble){projected(i,o,batch);return;}
        const auto& frame=now-v.born>=samples(56)?tail:spec;
        double f=hz(v.pitch),mass=0,moment=0,independent=0,common=0;
        int lines=0;
        for(int h=1;h<=6&&h*f<4200;h++){
            double center=h*f;
            int k=frame.nearest(center,max(6.,center*.037));
            if(k<0)continue;
            auto& p=frame.lines[k];
            if(p.amp<o.threshold*.12)continue;
            double e=.5*sq(p.amp);
            if(shared(i,p.f)){common+=e;continue;}
            independent+=e;lines++;
            double a=p.amp/(h+.5);
            moment+=a*(p.f/h-f);
            mass+=a;
        }
        double mag=std::sqrt(independent+.06*common);
        bool gone=mag<max(o.threshold*.20,.11*v.level)||energy<o.threshold*.18;
        // Compare the current tone with a slow envelope of this voice.
        // Sustains can drift indefinitely. A fast damping edge can leave
        // measurable energy for a long time after the useful tone stops.
        if(now-v.born>samples(90)&&mag<.32*v.peak)gone=true;
        if(!lines&&common>0&&now-v.born>samples(80))gone=true;
        if(gone){
            if(v.loss==never)v.loss=now;
            if(now-v.loss>=samples(o.grace))close(i,batch);
            return;
        }
        v.loss=never;
        v.level+=.2*(mag-v.level);
        v.peak=now-v.born<samples(48)?v.level:max(v.level,.986*v.peak);
        if(mass>0){
            double delta=12*std::log2(clip(1+moment/(mass*f),.93,1.07));
            double step=o.model>=Model::Motion?clip(.45*delta,-.16,.16):clip(.22*delta,-.05,.05);
            // A stable local period sees motion earlier than the long
            // retention window. Use it only for a near, unambiguous owner.
            if(o.model>=Model::Motion&&now-v.born>=samples(28)){
                bool alone=true;
                for(auto& other:held)if(other.id&&other.id!=v.id)alone=false;
                if(alone&&lag.err<.045&&now==soloAt&&agrees>=2&&abs(lag.note-v.pitch)<.45)
                    step=clip(.55*(lag.note-v.pitch),-.15,.15);
                // Near the upper band edge there are too few samples in
                // one period. Use coherent phase in the fundamental instead.
                if(alone&&v.key>=72){
                    int n=sp.samples(12),delay=sp.samples(4);
                    double w=tau*f/sp.r;
                    Z a=sp.project(x,n,w),b=sp.project(x-delay,n,w);
                    if(min(a.amp(),b.amp())>.25*(n-1)*energy){
                        double diff=wrap((a*b.conj()).phase()-delay*w);
                        double shift=12*std::log2(clip(1+diff/(delay*w),.92,1.08));
                        if(abs(shift)<.55)step=clip(.64*shift,-.15,.15);
                    }
                }
            }
            adjust(v,v.pitch+step,batch);
        }
    }
    int owner(const Group& g)const{
        for(int i=0;i<6;i++)if(held[i].id&&
            (held[i].key==g.key||abs(held[i].pitch-g.pitch)<.73))return i;
        return -1;
    }
    bool parent(const Group& g)const{
        if(g.key<46)return false;
        for(int i=0;i<model.count;i++){
            const auto& h=model.groups[i];
            if(h.key>g.key-11||h.index[0]<0||h.attacks<2)continue;
            if(!Harmonics::multiple(hz(g.pitch),hz(h.pitch)))continue;
            if(h.novelty>=g.novelty*1.04&&h.score>.5*g.score&&
               h.hits>=g.hits&&h.attacks>=g.attacks)return true;
        }
        return false;
    }
    bool growingParent(const Group& g)const{
        // A struck low string's even partials may dominate before its
        // fundamental is resolvable. Look for fresh energy at orders that
        // cannot come from the proposed upper. Do not debit old sustain.
        bool established=false;
        for(auto& v:held)established|=v.id&&now-v.born>=samples(60);
        if(!established)return false;
        double f=hz(g.pitch);
        for(int ratio:{2,3}){
            double low=f/ratio,power=0;
            if(low<60)continue;
            int entries=0;
            for(int h=1;h<=12&&h*low<4400;h++)if(h%ratio){
                int k=spec.nearest(h*low,max(8.,.024*h*low));
                if(k<0)continue;
                const auto& p=spec.lines[k];
                if(!p.fresh())continue;
                double delta=p.amp-p.old;
                power+=sq(delta);
                entries+=delta>.11*g.novelty;
            }
            if(power>sq(.42*g.novelty)||(entries>=2&&power>sq(.24*g.novelty)))return true;
        }
        return false;
    }
    bool contact(double threshold)const{
        // Weak fret contact is often pitched, with little high-frequency
        // change. A very clean periodic tone can enter even without a pick.
        return strongest>=4*threshold||lag.err<=.006||(lag.err<=.012&&lag.p<spec.rate/220&&agrees>=5)||
            (strongest>=2*threshold&&strongest>=.18*energy&&lag.err<=.10);
    }
    int gate(const Group& g,int own,const Options& o)const{
        if(own>=0&&held[own].link)return 16;
        if(g.pitch<34.75)return 1;
        if(!g.selected)return 20;
        // Fewer usable harmonics near the upper band edge. A very clean
        // isolated root may still qualify at the calibrated RMS floor.
        bool exposed=2*sq(g.level)>.90*spec.total&&g.key>=76&&g.index[0]>=0;
        double threshold=o.threshold*(own<0?o.entryScale:1.);
        if(!exposed&&own<0&&!contact(threshold))return 19;
        if(g.novelty<threshold*(exposed?1.1:3.5)||pick.depth<(exposed?1.:3.5))return 1;
        // A very short prefix of a low string can resemble isolated higher
        // partials. Wait for the body of a pick to occupy the trailing view.
        if(now-lastPick<samples(16)||spec.total<1.25*spec.power)return 13;
        if(now-soloAt<=samples(4)&&soloPitch<48&&Harmonics::multiple(hz(g.pitch),hz(soloPitch)))return 14;
        if(now-soloAt<=samples(6)&&agrees>=2&&abs(soloPitch-g.pitch)>.68&&
           (g.growth<.45||2*sq(g.level)<.52*spec.total))return 14;
        if(now-lastPick<samples(22)&&g.key>=44&&now-soloAt>samples(6))return 15;
        double fraction=2*sq(g.level)/max(spec.total,1.e-12);
        if(g.hits<2&&!(g.hits==1&&fraction>.93&&g.key>=45))return 2;
        if(g.low<2&&g.hits<3&&fraction<.68)return 3;
        if(g.hits<3&&g.key<50)return 4;
        if(parent(g))return 17;
        if(own>=0){
            if(o.model<Model::Repick||now-held[own].born<samples(70))return 5;
            if(pick.depth<3.5)return 6;
            if(g.attacks<2||g.change<.56||g.growth<.25)return 6;
        }else{
            if(now-retired[g.key]<samples(44)&&(g.attacks<2||g.growth<.3))return 7;
            if(g.growth<.26||!g.fresh)return 8;
            if(growingParent(g))return 18;
            if(now-lastPick>samples(55)&&g.attacks<2)return 9;
            if(fraction<.05||g.level<spec.top*.065)return 10;
            for(auto& v:held)if(v.id){
                // New upper energy can sit exactly on an older series.
                // Require a fresh cluster, not a single growing harmonic.
                if(Harmonics::multiple(hz(g.pitch),hz(v.pitch))&&
                   (now-v.born<samples(52)||g.attacks<3||g.growth<.4||g.novelty<.1*v.level))return 11;
                if(abs(g.pitch-v.pitch)<1.6&&g.growth<.8)return 12;
            }
        }
        return 0;
    }
    void periodic(const Spectrum& sp,const double* x,const Options& o,Batch& out,int& serial){
        lag=energy>o.threshold?search.find(x):Pitch{};
        recent[turn%6]=lag;
        if(lag.err>.50||lag.note<34.75||lag.key()>101)return;
        if(o.proposals)o.proposals->period=Proposals::bit(lag.key());
        Shape wave=cycle(x,lag.p);
        double peaks[12]{},strong=0;
        int limit=min(12,int(lag.p*.44));
        for(int j=0;j<limit;j++){peaks[j]=sp.bin(wave,j+1).amp();strong=max(strong,peaks[j]);}
        if(strong<o.threshold*1.5)return;
        int lines=0;
        for(int j=0;j<limit;j++)lines+=peaks[j]>.09*strong;
        // The highest useful partials of a stiff bass string can disagree
        // with its low period. Check non-overlapping orders in a whole cycle.
        // A common subharmonic of two higher strings seldom has this support.
        bool bass=lag.key()<48&&lines>=8&&peaks[0]>.12*strong&&
            peaks[10]>.15*strong&&peaks[6]+peaks[10]>.28*strong;
        bool absent=lag.err<.018&&lines>=7&&peaks[1]>.25*strong&&peaks[2]>.20*strong&&
            peaks[4]>.12*strong&&peaks[6]>.10*strong&&peaks[10]>.08*strong;
        if(!bass&&!absent&&(lag.err>.13||peaks[0]<.19*strong))return;
        if(lines<2&&lag.err>.03)return;
        int octave=0;
        for(auto& p:recent)octave+=p.err<.22&&abs(p.note-lag.note-12)<.45;
        if(octave>=2&&lag.err>.035)return;
        agrees=now-soloAt<=samples(5)&&abs(lag.note-soloPitch)<.4?min(agrees+1,100):1;
        soloAt=now;soloPitch=lag.note;
        // Continue a bend above the top fretted attack without permitting
        // a new key beyond the configured range.
        if(lag.key()>96)return;
        auto age=now-lastPick;
        if((age<samples(14)&&lag.err>.012)||age>samples(46)||agrees<2||
           now-retired[lag.key()]<samples(40)||energy<previous*.35)return;
        Group g;
        g.pitch=lag.note;g.key=lag.key();g.level=rms(wave.data(),128);
        double threshold=o.threshold*o.entryScale;
        if(!contact(threshold))return;
        if(owner(g)>=0)return;
        if(now-cluster<=samples(42)&&lag.err>.06&&agrees<4)return;
        if((pick.depth<5.5||g.level<3.5*threshold)&&
           (lag.err>.012||agrees<5||g.level<1.10*threshold))return;
        int active=0;
        for(auto& v:held)if(v.id){
            if(now-v.born<samples(45)||abs(v.pitch-g.pitch)<1.4)return;
            active++;
        }
        if(active>=2&&lag.err>.035)return;
        open(g,-1,serial,out,Decisions::Period);
    }
    // Reconsider unresolved *independent* roots after a common attack.
    // Waiting for more frequency resolution is charged to these voices only.
    void chord(const Options& o,Batch& out,int& serial){
        int recent=0,bottom=128;
        for(auto& h:held)if(h.id&&!h.link&&now-h.born<=samples(44)&&now-h.born>=samples(8)){
            recent++;bottom=min(bottom,h.key);
        }
        if(recent<2||tail.top<3*o.threshold)return;
        for(int key=bottom+1;key<=96;key++){
            Group g=model.propose(tail,key,max(.20*o.threshold,.012*tail.top));
            if(!g.valid||g.hits<2||g.index[0]<0||g.low<2||owner(g)>=0||
               g.root<max(.070*tail.top,2*o.threshold)||now-retired[key]<samples(60))continue;
            auto& root=tail.lines[g.index[0]];
            if(abs(root.f/hz(g.pitch)-1)>.016||root.amp<3*tail.at(root.f,14))continue;
            bool explained=false;
            for(auto& v:held)if(v.id){
                double q=root.f/hz(v.pitch);
                if(abs(q-rnd(q))<q*.032||abs(g.pitch-v.pitch)<1.5)explained=true;
            }
            if(explained)continue;
            auto& p=secondary[key];
            if(o.proposals)o.proposals->stack|=Proposals::bit(key);
            p.hits=now-p.at<=samples(9)&&abs(p.pitch-g.pitch)<.3?min(p.hits+1,100):1;
            p.at=now;p.pitch=g.pitch;
            if(p.hits>=2){
                g.level=root.amp*.8;
                open(g,-1,serial,out,Decisions::Chord);
            }
        }
    }
    bool resolve(const Options& o,Batch& out,int& serial){
        Tick age=now-sounding;
        if(energy<o.threshold||age>samples(112)||age<samples(18))return false;
        for(auto& v:held)if(v.id&&(v.link||v.born<sounding))return false;
        if(age<=samples(48)&&now-soloAt>samples(4)){
            int roots=0;
            for(int i=0;i<spec.count;i++)
                roots+=spec.lines[i].f<900&&spec.lines[i].amp>.32*spec.top;
            if(roots>=3)cluster=now;
        }
        if(now-cluster>samples(88))return false;
        if(age<samples(52))return now-soloAt>samples(4);
        if(now-soloAt<=samples(4)&&agrees>=3&&lag.err<.06)return false;
        if(tail.top<4*o.threshold||turn%4)return now-verified<=samples(8);
        Group roots[6];
        int number=stack.fit(tail,roots);
        if(o.proposals)for(int i=0;i<number;i++)o.proposals->stack|=Proposals::bit(roots[i].key);
        if(o.inspection&&o.inspection->key==0){
            auto& d=*o.inspection;
            d=Inspection{0,now};
            d.fit=stack.error;d.lines=number;
            d.age=(now-soloAt)*1000./rate;d.lagError=lag.err;
        }
        if(number<3||stack.error>.085)return false;
        verified=now;
        for(int j=0;j<number;j++){
            auto& g=roots[j];
            g.change=stack.error;
            if(owner(g)>=0||g.level<2*o.threshold||now-retired[g.key]<samples(56))continue;
            bool weak=g.hits*5<3*stack.count[g.key-Stack::first]||g.root<.19*tail.top;
            auto& p=secondary[g.key];
            p.hits=now-p.at<=samples(18)?min(p.hits+1,100):1;
            p.at=now;p.pitch=g.pitch;
            if(p.hits>=(weak?3:2)||(g.hits>=8&&g.root>.45*tail.top&&stack.error<.05)){
                int slot=open(g,-1,serial,out,Decisions::Chord);
                if(slot>=0)held[slot].ensemble=true;
            }
        }
        return true;
    }
    void step(const Spectrum& sp,const double* x,Tick end,const Options& o,Batch& out,int& serial){
        now=end-1;
        // Brightness is a causal pick cue independent of voice count.
        int size=rnd(.002*spec.rate);
        double e=0;
        for(int j=-size;j<0;j++)e+=sq(x[j]-2*x[j-1]+x[j-2]);
        double hi=std::sqrt(e/size);
        edges[turn%24]=hi;
        strongest=*std::max_element(edges,edges+24);
        energy=rms(x-size*3,size*3);
        if(energy<o.threshold)sounding=never;
        else if(sounding==never)sounding=now;
        if(hi>max(.00055,brightness*2.4)||energy>max(o.threshold,previous*2.4))lastPick=now;
        brightness+=.24*(hi-brightness);previous+=.2*(energy-previous);
        pick.step(sp,spec,x,now,o.threshold);
        periodic(sp,x,o,out,serial);
        if(++turn%2)return;
        spec.analyze(x,end/4);
        tail.analyze(x,end/4);
        for(int i=0;i<6;i++)if(held[i].id)follow(i,o,sp,x,out);
        if(resolve(o,out,serial))return;
        model.fit(spec,o.threshold,o.model>=Model::Joint);
        auto* diag=o.inspection;
        if(diag&&diag->key>0){
            *diag=Inspection{diag->key,now};
            diag->lagPitch=lag.note;diag->lagError=lag.err;
            diag->age=(now-lastPick)*1000./rate;diag->amount=energy;
            diag->flux=spec.flux;
        }
        for(int i=0;i<model.count;i++){
            auto& g=model.groups[i];int own=owner(g);
            int reason=gate(g,own,o);
            if(o.proposals){
                o.proposals->spectrum|=Proposals::bit(g.key);
                if(!reason)o.proposals->eligible|=Proposals::bit(g.key);
            }
            if(diag&&diag->key==g.key){
                diag->pitch=g.pitch;diag->level=g.level;diag->score=g.score;
                diag->fit=g.fit;diag->motion=g.change;diag->lines=g.hits;
                diag->newLines=g.fresh;diag->reason=reason;
                diag->weight=2*sq(g.level)/max(1.e-12,spec.total);
                diag->voice=own>=0?held[own].id:0;
            }
            if(reason)continue;
            auto& p=pending[g.key];
            p.hits=now-p.at<=samples(9)&&abs(g.pitch-p.pitch)<.38?min(p.hits+1,100):1;
            p.at=now;p.pitch=g.pitch;
            if(diag&&diag->key==g.key)diag->eligible=p.hits;
            bool clearStrike=own>=0&&g.attacks>=5&&g.change>.75&&g.index[0]>=0&&g.growth>.5;
            if(clearStrike||p.hits>=(g.key<47||(g.key>=68&&own<0)?3:2)){
                g.level=g.novelty;
                open(g,own,serial,out,own<0?Decisions::SpectrumFit:Decisions::Articulation);
            }
        }
        chord(o,out,serial);
    }
};
} // namespace pitch
