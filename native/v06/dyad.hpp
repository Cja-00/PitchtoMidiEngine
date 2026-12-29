#pragma once
#include "partial-frame.hpp"

namespace pitch::focus {
// When two strings share a period, disappearance of a private joint
// waveform fit need not mean a public note has ended. Look for continued
// phase progression on partials which the higher string cannot supply.
struct Dyad {
    int low=0,high=0,multiple=0;
    Tick through=never;
    int dropped=0;
    double pitch=0,level=0,ratio=0;
    // The higher note has no uniquely owned frequencies. At its attack
    // memorize a pre-attack frame and look for a *series* of newly strong
    // components. Exclude its fundamental, where takeover is most likely.
    static constexpr int orders=10;
    double before[orders+1]{},unshared=0;
    bool learned=false,checkEdge=false;
    Tick lastUpper=never;
    int fading=0;
    void reset(){
        low=high=multiple=dropped=fading=0;
        through=lastUpper=never;
        level=pitch=ratio=0;
        learned=checkEdge=false;
    }

    static double offset(const PartialFrame& f,int k,int lag,double nominal) {
        auto& a=*f.ago(0);
        auto& b=*f.ago(lag);
        double angle=tau*nominal*(a.end-b.end)/f.rate;
        return wrap((a.data[k].z*b.data[k].z.conj()).phase()-angle)/angle;
    }

    template<class Tracker>
    void observe(const Tracker& s,Tick u,const Options& o) {
        if(!(o.rapid&active) || !(o.experiments&pairHold) || s.tail.valid<16)return;
        int lo=-1,hi=-1;
        for(int i=0;i<6;i++)if(s.held[i].id) {
            if(s.held[i].key<=45 && lo<0)lo=i;
            else if(s.held[i].key>45 && hi<0)hi=i;
            else return reset();
        }
        if(lo<0 || hi<0)return reset();
        auto& b=s.held[lo];
        auto& h=s.held[hi];
        int delta=h.key-b.key;
        if(b.key<35 || (delta!=12 && delta!=19) || b.foundation || b.underlaid || b.fromChord ||
           h.born-b.born<s.samples(190) || abs(b.pitch-b.key)>.7 || abs(h.pitch-h.key)>.7 ||
           b.handoff!=never || h.handoff!=never)return reset();
        if(low!=b.id || high!=h.id){
            reset();low=b.id;high=h.id;multiple=delta==12?2:3;
        }
        if(s.energy<.55*o.threshold)return reset();
        if(!learned && (o.experiments&upperHold) && u-h.born<s.samples(26)) {
            for(int j=2;j<=orders;j++)
                before[j]=sq(s.tail.at(hz(b.key)*multiple*j,15));
            unshared=0;
            for(int k=1;k<=11;k++)if(k%multiple)
                unshared+=sq(s.tail.at(hz(b.key)*k,15));
            learned=true;
            checkEdge=(o.experiments&shortLoss)!=0;
        }
        if(s.turn%2 || through==u)return;
        const auto& f=s.tail;
        const auto& a=*f.ago(0);
        const auto& p=*f.ago(3);
        double fundamental=hz(b.key);
        bool lostSeries=false;
        if(learned && u-h.born>s.samples(76)){
            double background=0;
            if(o.experiments&softHold){
                for(int k=1;k<=11;k++)if(k%multiple)
                    background+=sq(f.at(fundamental*k));
            }
            double proportion=clip(background/max(1.e-14,unshared),.09,1.);
            int steady=0,contrasts=0,missing=0;
            double previousPower=0,remainingPower=0;
            for(int j=2;j<=orders;j++){
                double nominal=fundamental*multiple*j;
                int center=rnd(nominal/f.binHz),k=center;
                if(center<1 || center+1>=PartialFrame::bins)continue;
                if(a.data[center-1].power>a.data[k].power)k=center-1;
                if(a.data[center+1].power>a.data[k].power)k=center+1;
                auto present=a.data[k].power;
                // Measure only lines that grew after the upper entered.
                // A change of the dominant shared partial is ambiguous.
                double recent=sq(PartialFrame::before(f.ago(15),center));
                if(recent>max(3.0*before[j],sq(.35*o.threshold))){
                    previousPower+=recent;
                    remainingPower+=present;
                    if(present<.10*recent)++missing;
                }
                if(present<sq(.35*o.threshold) || present<.18*p.data[k].power)continue;
                double change=offset(f,k,3,nominal);
                if(abs(change)>=.026 || abs(change-offset(f,k,5,nominal))>=.011)continue;
                if(present>=4*before[j])++steady;
                if(present>=4*proportion*before[j])++contrasts;
            }
            lostSeries=(o.experiments&upperOff) && missing>=2 && remainingPower<.16*previousPower &&
                       u-h.born>s.samples(155) && u-s.lastPick>s.samples(50) &&
                       abs(h.pitch-h.key)<.4 && abs(b.pitch-b.key)<.45;
            // As the bass decays a second quieter, co-moving harmonic
            // can be significant relative to the unshared series. Require
            // at least one new component even without that correction.
            if(steady>=2 || ((o.experiments&softHold) && steady && contrasts>=2))lastUpper=u;
        }
        int count=0,lost=0;
        double prior=0,current=0,removed=0;
        double power=0,value=0,weight=0,root=0;
        for(int j=1;j<=11;j++) {
            if(j%multiple==0)continue;
            auto nominal=fundamental*j;
            int center=rnd(nominal/f.binHz),k=center;
            if(a.data[center-1].power>a.data[k].power)k=center-1;
            if(a.data[center+1].power>a.data[k].power)k=center+1;
            double present=a.data[k].power,previous=p.data[k].power;
            double start=sq(PartialFrame::before(f.ago(15),center));
            if(start>sq(.35*o.threshold)) {
                prior+=start;
                current+=present;
                if(present<.08*start){removed+=start;++lost;}
            }
            if(present<sq(o.threshold*.43) || present<.20*previous || present>5.*previous)continue;
            double change=offset(f,k,3,nominal);
            if(abs(change)>.027 || abs(change-offset(f,k,5,nominal))>.011)continue;
            if(j==1)root=present;
            double w=std::sqrt(present)/j;
            power+=present;
            value+=w*change;
            weight+=w;
            ++count;
        }
        ratio=current/max(1.e-12,prior);
        fading=lostSeries && ratio>.23 && power>sq(o.threshold) ? min(fading+1,8) : 0;
        bool vanished=lost>=2 && removed>.72*prior && current<.09*prior &&
                      prior>sq(.85*o.threshold) && s.now-h.born>s.samples(110) &&
                      s.now-s.lastPick>s.samples(45) && s.energy>o.threshold;
        dropped=vanished && (o.experiments&pairOff) ? min(dropped+1,8) : 0;
        if(vanished)through=never;
        if(count<2 || power<max(sq(o.threshold*1.46),.002*f.total) ||
           (root<sq(.42*o.threshold) && count<3))return;
        level=std::sqrt(.5*power);
        pitch=b.key+12*std::log2(1+value/weight);
        through=u;
    }

    template<class Tracker>
    bool supports(const Tracker& s,int id)const {
        if(high && id==high && s.now-lastUpper<s.samples(10)){
            // The 64 ms frame cannot yet see a recent damper. Let the
            // previous tracker release on schedule if the high band has
            // already fallen by about 7 dB in the trailing 8 ms.
            if(checkEdge){
                double current=0.,older=0.;
                for(int j=1;j<=4;j++){
                    current+=sq(s.edges[(s.turn+24-j)%24]);
                    older+=sq(s.edges[(s.turn+11-j)%24]);
                }
                if(current<.215*older)return false;
            }
            for(auto& v:s.held)if(v.id==low)return true;
        }
        if(!low || id!=low || s.now-through>s.samples(9))return false;
        for(auto& v:s.held)if(v.id==high) {
            if(s.now-v.born<s.samples(55) && ratio<.45 && s.lag.err<.125 &&
               abs(s.lag.note-v.pitch)<.52)return false;
            return true;
        }
        return false;
    }

    template<class Tracker>
    bool follow(Tracker& s,int i,const Options& o,Batch& out)const {
        auto& v=s.held[i];
        if(!low || s.energy<o.threshold*.55)return false;
        if(v.id==high && fading>=2 && s.now-through<s.samples(9)) {
            for(auto& b:s.held)if(b.id==low){
                b.link=0;
                b.loss=never;
                s.close(i,out,Decisions::IsolatedEnd);
                return true;
            }
        }
        if(v.id==high && !v.link && v.loss!=never && s.now-v.loss>=s.samples(o.grace)
           && supports(s,v.id)){
            v.loss=never;
            return true;
        }
        if(v.id!=low)return false;
        if(dropped>=2) {
            for(auto& h:s.held)if(h.id==high && s.lag.err<.18 && abs(s.lag.note-h.pitch)<.65) {
                h.link=0;
                h.handoff=s.now;
                h.loss=never;
                h.level=h.peak=s.energy;
                s.close(i,out,Decisions::IsolatedEnd);
                return true;
            }
        }
        if(!supports(s,v.id) || v.link || v.loss==never || s.now-v.loss<s.samples(o.grace))return false;
        v.loss=never;
        v.level+=.24*(level-v.level);
        v.peak=max(v.level,.96*v.peak);
        if(abs(pitch-v.pitch)<.65)
            s.adjust(v,v.pitch+clip(.24*(pitch-v.pitch),-.046,.046),out);
        return true;
    }
};
} // namespace pitch::focus
