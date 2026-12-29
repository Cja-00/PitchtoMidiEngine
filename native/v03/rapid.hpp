#pragma once
#include "strike.hpp"

namespace pitch {
// The six voices and all their MIDI state still belong to Poly. Inspect
// the latest history on its 2 ms clock, before publishing this hop.
struct Rapid : Poly {
    Tick quiet=never,stopped=never;
    int quietID=0;
    double low=0;
    void reset(){
        Poly::reset();
        quiet=stopped=never;quietID=0;low=0;incoming=hidden=first={};breakInTone={};
    }
    // If the mixture has the lower period and audible energy on orders
    // which belong to neither proposed string, do not adopt its second
    // and third partials as a new two-voice chord. Leave existing pairs
    // under the original tracking and hand-off rules.
    void couple(const Spectrum& sp,const double* x,const Voice* v,int count,Tick u,double floor,
                Batch& out,int& serial,unsigned flags){
        if((flags&fast::harmonic)&&count==2&&(v[0].onset()==u||v[1].onset()==u)){
            bool owned=false;
            for(auto& a:held)owned|=a.link!=0;
            double lo=min(v[0].pitch,v[1].pitch),hi=max(v[0].pitch,v[1].pitch);
            if(!owned&&lo>=40&&lag.err<.025&&abs(lag.note-hi)<.6&&
               (abs(hi-lo-12)<.55||abs(hi-lo-19.02)<.55)){
                // Short bass proposals entirely explained by the upper
                // series are suspect when the mixture also repeats at
                // the higher frequency. Check for a separate root.
                int n=sp.samples(20);
                double lower=sp.project(x,n,tau*hz(lo)/sp.r).amp()/(n-1);
                bool established=false;
                for(auto& a:held)if(a.id&&abs(a.pitch-lo)<.7)established=true;
                if(!established&&lower<.115*energy)return;
            }
            if(!owned&&abs(hi-lo-7.02)<.65&&lo>=46&&lag.err<.40&&abs(lag.note+12-lo)<.68){
                auto wave=cycle(x,lag.p);
                double distinct=0;
                for(int h:{1,5,7,11})distinct+=sp.bin(wave,h).power();
                if(distinct>sq(.20*energy))return;
            }
        }
        Poly::couple(sp,x,v,count,u,floor,out,serial);
    }
    void silence(const Spectrum& sp,const double* x,const Options& o,Batch& out){
        int span=sp.samples(3);
        if(rms(x-span,span)>.12*o.threshold||rms(x-span-sp.samples(16),sp.samples(14))<1.6*o.threshold)return;
        bool live=false;
        for(auto& v:held)if(v.id){
            if(now-v.born>=samples(250)||now-v.born<samples(8)||v.ensemble||v.handoff!=never)return;
            live=true;
        }
        if(!live)return;
        for(int i=0;i<6;i++)if(held[i].id)close(i,out,Decisions::FastDamp);
        stopped=now;quiet=never;low=0;
    }

    // A sustained collapse in level can end an isolated note before it
    // disappears from the 64 ms spectral view. Do not apply a mix gate to
    // the individual members of a chord.
    void damp(const Spectrum& sp,const double* x,const Options& o,Batch& out){
        int slot=-1;
        for(int i=0;i<6;i++)if(held[i].id){
            if(slot>=0){quiet=never;return;}
            slot=i;
        }
        if(slot<0){quiet=never;return;}
        auto& v=held[slot];
        auto age=now-v.born;
        if(v.link||v.handoff!=never||v.ensemble||age<samples(8)||age>=samples(250)){
            quiet=never;
            return;
        }
        double reference=rms(x-sp.samples(36),sp.samples(20));
        double after=rms(x-sp.samples(v.key<48?12:8),sp.samples(v.key<48?12:8));
        int span=sp.samples(v.key<48?10:4);
        double fast=rms(x-span,span);
        double previousBody=rms(x-span-sp.samples(12),sp.samples(10));
        bool dark=fast<max(o.threshold*.15,previousBody*.105)&&energy<.30*previousBody;
        bool still=lag.err<.11&&abs(lag.note-v.pitch)<.50;
        bool dip=age>=samples(24)&&reference>o.threshold*2
            &&after<reference*(v.key<48?.31:.37)&&(!still||after<.15*reference);
        if(!dip){quiet=never;}
        else if(quiet==never||quietID!=v.id){quiet=now;quietID=v.id;}
        if((dip&&now-quiet>=samples(o.grace/2))||(dark&&previousBody>=o.threshold*1.5)){
            stopped=now;low=fast;
            close(slot,out,Decisions::FastDamp);
            quiet=never;
        }
    }

    // A muted contact may ring periodically for a few milliseconds.
    // Compare adjacent windows rounded to complete cycles to avoid
    // measuring the phase of the waveform as a change of level.
    bool fading(const double* x,double period)const{
        int cycles=max(1,rnd(.004*spec.rate/period));
        int n=rnd(cycles*period);
        return rms(x-n,n)<.78*rms(x-2*n,n);
    }
    // Reuse the period and harmonic checks already made by the base path.
    // Two agreeing observations can support a shorter wait after a pick.
    void quick(const Options& o,const double* x,Batch& out,int& serial){
        if(now!=soloAt||lag.key()>96||lag.err>.105||agrees<2||lag.key()<40)return;
        auto age=now-lastPick;
        if(age<samples(5)||age>samples(32)||now-cluster<=samples(42))return;
        bool renewed=now-stopped<samples(64)&&lastPick>=stopped;
        if(now-retired[lag.key()]<samples(40)&&(!renewed||now-stopped<samples(8)))return;
        if(age>=samples(14)&&!renewed)return;
        if(energy<previous*.55||pick.depth<6||!contact(o.threshold))return;
        int others=0;
        for(auto& v:held)if(v.id){
            if(++others>1||now-v.born<samples(45)||v.link||v.ensemble||abs(v.pitch-lag.note)<1.4)return;
        }
        Group g;
        g.pitch=lag.note;g.key=lag.key();
        if(owner(g)>=0)return;
        auto wave=cycle(x,lag.p);
        g.level=rms(wave.data(),128);
        if(g.level<3.5*o.threshold||g.level<.45*energy)return;
        if(renewed&&g.level<3*low)return;
        if(fading(x,lag.p))return;
        open(g,-1,serial,out,Decisions::QuickPeriod);
    }
    // A short comparison of successive cycles can settle the pitch
    // while the 8 ms comparison still contains the previous note.
    // Require a strong root and low error for the one-observation path.
    Pending first{};
    void lead(const Spectrum& sp,const double* x,const Options& o,Batch& out,int& serial){
        auto age=now-lastPick;
        if(age>samples(24)||now-cluster<=samples(44)||
           energy<3.5*o.threshold||energy<previous*.65||pick.depth<4||!contact(o.threshold))return;
        int active=0;
        for(auto& v:held)if(v.id){
            if(++active>1||now-v.born<samples(64)||v.link||v.ensemble||v.handoff!=never)return;
        }
        auto shortLag=search;
        shortLag.w=sp.samples(3);
        auto q=shortLag.find(x);
        if(q.key()<42||q.key()>96||q.err>.105||q.p<4)return;
        bool after=now-stopped<samples(64)&&lastPick>=stopped;
        if(now-retired[q.key()]<samples(42)&&(!after||now-stopped<samples(9)))return;
        for(auto& v:held)if(v.id&&abs(v.pitch-q.note)<1.6)return;
        if(now==soloAt&&abs(lag.note-q.note)>.6&&lag.err<.08)return;
        auto w=cycle(x,q.p);
        double level=rms(w.data(),128);
        if(level<max(.6*energy,3.5*o.threshold)||(after&&level<3*low))return;
        double root=sp.bin(w,1).amp();
        if(root<.32*level)return;
        auto& p=first;
        p.hits=now-p.at<=samples(3)&&abs(q.note-p.pitch)<.32?min(p.hits+1,10):1;
        p.at=now;p.pitch=q.note;
        if(p.hits<2&&(q.err>.035||root<.67*level||q.key()<48))return;
        Group g;
        g.pitch=q.note;g.key=q.key();g.level=level;
        if(fading(x,q.p))return;
        // A ringing string may have more energy at the octave than
        // the fundamental. Trust a very clean, longer match to the
        // held pitch over the short estimate of another note.
        if(active&&lag.err<.015&&abs(lag.note-q.note)>.6)
            for(auto& v:held)if(v.id&&abs(v.pitch-lag.note)<.6)return;
        open(g,-1,serial,out,Decisions::QuickPeriod);
    }
    Pending incoming{};
    // Both tests share the same two observations. Limit the work to
    // one fit of each spectrum per hop, and publish at most one attack.
    void groups(const double* x,const Options& o,Batch& out,int& serial){
        if(pick.valid<14||now-cluster<=samples(64)||now-verified<=samples(64))return;
        int active=0;
        bool settled=true;
        for(auto& v:held)if(v.id){
            if(now-v.born<samples(44)||v.link||v.ensemble||v.handoff!=never)return;
            if(now-v.born<samples(80))settled=false;
            active++;
        }
        if(active==1&&now-lastPick>samples(72)&&pick.depth<6)return;
        if(!active&&now-stopped>samples(170))return;
        bool masked=(o.rapid&fast::phase)&&active>=2&&settled&&pick.valid>=25&&
            pick.change>=2.5&&now-cluster>samples(80)&&now-verified>samples(80);
        Strike rise;
        rise.measure(*this,o.threshold);
        bool strong=(o.rapid&fast::rising)&&rise.peak>=2*o.threshold;
        if(!strong&&!masked)return;
        int before=serial;
        Strike::Fit prediction;
        double ratio=0,peak=0;
        if(pick.valid>=25){
            Strike phase;
            phase.change(*this,o.threshold);
            peak=phase.peak;
            if(peak>=2*o.threshold)prediction=phase.best(*this,ratio);
        }
        if(strong)strike(x,o,out,serial,active,rise,prediction,ratio);
        if(masked&&serial==before&&peak>=2.5*o.threshold)
            overlap(o,out,serial,rise,prediction,ratio);
    }
    void strike(const double* x,const Options& o,Batch& out,int& serial,int active,const Strike& frame,
                const Strike::Fit& prediction,double ratio){
        double margin;
        auto fit=frame.best(*this,margin);
        auto& g=fit.g;
        if(g.key<46||g.hits<3||g.attacks<2||g.low<2||abs(g.pitch-g.key)>.46||
           fit.purity<.52||fit.accuracy>.37||margin<1.25)return;
        bool precise=g.hits>=4&&g.attacks>=3&&g.fresh>=2&&g.low>=2&&
            fit.purity>.8&&margin>1.45&&fit.accuracy<.10;
        bool soft=active&&precise&&now-soloAt>samples(6)&&pick.depth>=3.5&&g.growth>.18&&g.novelty>.065*energy;
        if(g.novelty<o.threshold*3.5||((pick.change<3.5||g.novelty<.16*energy)&&!soft))return;
        int slot=owner(g);
        if(slot>=0){
            if(now-held[slot].born<samples(60)||abs(g.pitch-held[slot].pitch)>.55)return;
        }else{
            if(now-retired[g.key]<samples(32))return;
            if((!contact(o.threshold)&&!soft)||g.hits<4||(!g.root&&g.hits<5))return;
            for(auto& v:held)if(v.id&&(abs(v.pitch-g.pitch)<1.6||
                Harmonics::multiple(hz(g.pitch),hz(v.pitch))))return;
        }
        double clarity=prediction.g.key==g.key?ratio:0;
        if(!clarity&&ratio>1.10&&!(precise&&margin>2.5&&ratio<1.35)&&
           prediction.g.hits>=3&&abs(prediction.g.pitch-g.pitch)>.8)return;
        auto& p=incoming;
        p.hits=now-p.at<=samples(precise&&now-soloAt>samples(5)?5:3)&&abs(g.pitch-p.pitch)<.35?min(10,1+p.hits):1;
        p.at=now;p.pitch=g.pitch;
        bool strong=clarity>1.25||(g.hits>=4&&g.low>=2&&g.fresh>=2&&g.novelty>.21*energy&&
            g.root>.14*frame.peak&&margin>1.45&&fit.accuracy<.18&&fit.purity>.66);
        bool secure=clarity>1.65&&fit.purity>.60&&margin>1.45&&g.attacks>=3&&g.fresh>=2;
        bool concentrated=strong&&margin>1.65&&g.attacks>=3&&fit.purity>.82&&
            fit.accuracy<.10&&g.growth>.56;
        int votes=(secure||concentrated||(precise&&margin>2.5))?2:(strong?3:4);
        if(p.hits<votes)return;
        if(!active&&fading(x,spec.rate/hz(g.pitch)))return;
        g.level=g.novelty;
        g.change=fit.purity;
        open(g,slot,serial,out,slot>=0?Decisions::Renew:Decisions::ShortGroup);
    }
    Pending hidden{};
    // A second estimate looks for the phase change of an already ringing
    // string. The amplitude of that string alone may actually have fallen.
    void overlap(const Options& o,Batch& out,int& serial,const Strike& rise,
                 Strike::Fit& fit,double ratio){
        auto& g=fit.g;
        if(g.key<46||g.hits<4||g.attacks<3||g.low<2||abs(g.pitch-g.key)>.51||
           fit.purity<.34||fit.accuracy>.34||ratio<1.02)return;
        if(g.novelty<o.threshold*6||g.novelty<.17*energy||energy<.65*previous)return;
        int slot=owner(g);
        if(slot>=0){
            if(abs(g.pitch-held[slot].pitch)>.6)return;
        }else{
            if(ratio<1.12||now-retired[g.key]<samples(55)||pick.change<4)return;
            if(!contact(o.threshold)||g.hits<5||(!g.root&&g.hits<6))return;
            for(auto& v:held)if(v.id&&(abs(v.pitch-g.pitch)<1.65||
               Harmonics::multiple(hz(g.pitch),hz(v.pitch))))return;
        }
        auto& p=hidden;
        p.hits=now-p.at<=samples(5)&&abs(g.pitch-p.pitch)<.48?min(10,1+p.hits):1;
        p.at=now;p.pitch=g.pitch;
        if(p.hits<3)return;
        if(p.hits<4){
            if(pick.history[(pick.pos-4)&31].flux<1.6)return;
            if(slot<0&&now-pick.crest<samples(2))return;
            if(slot>=0&&now-held[slot].born<samples(210)&&ratio<1.2)return;
        }
        auto a=rise.evaluate(*this,g.key).g;
        if(a.hits<2||a.novelty<o.threshold*2||pick.depth<3.5)return;
        g.level=max(a.novelty,.35*g.novelty);
        if(slot>=0)g.pitch=.75*held[slot].pitch+.25*g.pitch;
        g.change=fit.purity;
        open(g,slot,serial,out,slot>=0?Decisions::Renew:Decisions::ShortGroup);
    }
    // Compare energy before and after the pick at a delay of exactly
    // one period of the incoming voice. A ringing string on another
    // pitch survives this subtraction. A replaced note falls away.
    static double contrast(const double* x,int n,double period){
        double energy=0;
        for(int i=-n;i<0;i++)energy+=sq(x[i]-linear(x,i-period));
        return std::sqrt(energy/n);
    }
    void separate(const Spectrum& sp,const double* x,const Options& o,Batch& out){
        if(lag.err>.15||lag.note<40||now!=soloAt||agrees<2)return;
        int old=-1,recent=-1;
        for(int i=0;i<6;i++)if(held[i].id){
            auto& v=held[i];
            if(v.link||v.ensemble||v.handoff!=never)return;
            if(abs(v.pitch-lag.note)<.56){
                if(recent>=0||now-v.born>samples(34))return;
                recent=i;
            }else{
                if(old>=0||now-v.born>samples(245))return;
                old=i;
            }
        }
        if(old<0||recent<0||held[recent].born-held[old].born<samples(40))return;
        double semis=abs(held[old].pitch-lag.note);
        if(semis<.65||abs(semis-12)<.75||abs(semis-19.02)<.75)return;
        int gap=int((now-held[recent].born)/4)+sp.samples(24);
        double before=contrast(x-gap,sp.samples(13),lag.p);
        double after=contrast(x,sp.samples(7),lag.p);
        if(before<o.threshold*2)return;
        if(after<before*.55)
            close(old,out,Decisions::FastDamp);
    }
    struct Break {
        Tick at=never;
        int id=0;
        double level=0;
    } breakInTone;
    void repick(const Spectrum& sp,const double* x,const Options& o,Batch& out,int& serial){
        int slot=-1;
        for(int i=0;i<6;i++)if(held[i].id){
            if(slot>=0)return;
            slot=i;
        }
        if(slot<0)return;
        auto& v=held[slot];
        if(v.ensemble||v.link||v.handoff!=never||v.key<40||now-v.born<samples(32)||
           now-v.born>samples(265))return;
        double period=sp.r/hz(v.pitch);
        int n=sp.samples(4);
        double power=0,error=0;
        for(int i=-n;i<0;i++){
            double y=linear(x,i-period);
            power+=sq(y)+sq(x[i]);
            error+=sq(y-x[i]);
        }
        if(power>n*sq(3*o.threshold)&&error>.48*power){
            double prior=rms(x-sp.samples(23),sp.samples(11));
            if(prior>2*o.threshold&&contrast(x-sp.samples(12),sp.samples(11),period)<.52*prior)
                breakInTone={now,v.id,prior};
        }
        if(breakInTone.id!=v.id||now-breakInTone.at>samples(26)||now-breakInTone.at<samples(4))return;
        if(now!=soloAt||lag.err>.13||agrees<2||lag.key()>96||lag.key()<39||
            now-v.born<samples(43)||pick.depth<3.5||energy<max(3*o.threshold,.48*breakInTone.level))return;
        // Fret noise can be pitched and even move to the next key.
        // Re-picking needs some recovery of the body and new treble.
        double accent=0,prior=0;
        for(int j=0;j<8;j++){
            accent=max(accent,edges[(turn+23-j)%24]);
            prior+=edges[(turn+11-j)%24]/8;
        }
        if(accent<2*o.threshold||now-pick.crest>samples(24))return;
        double dip=energy;
        for(int k=2;k<=20;k+=2)dip=min(dip,rms(x-sp.samples(k+6),sp.samples(6)));
        bool reset=dip<.52*breakInTone.level&&energy>1.6*dip;
        if(!reset&&abs(lag.note-v.pitch)>.5&&accent<1.85*prior&&energy<1.14*breakInTone.level)return;
        if(abs(lag.note-v.pitch)<=.5){
            // A change of colour at the same pitch can alter the even
            // harmonics without restarting the underlying vibration.
            int n=min(sp.samples(27),max(sp.samples(10),rnd(2*period)));
            int shift=sp.samples(26);
            double w=tau/period;
            auto a=sp.project(x-shift,n,w);
            auto b=sp.project(x,n,w);
            if((b-a*unit(w*shift)).amp()<.32*max(a.amp(),b.amp()))return;
        }
        if(accent<.75*prior&&!reset)return;
        Group g;
        if(abs(lag.note-v.pitch)>.5){
            if(energy<(reset?.67:.85)*breakInTone.level&&accent<2*prior)return;
            double distance=abs(lag.note-v.pitch);
            if(distance<.61||distance>11.25||lag.err>.10||lag.key()==v.key)return;
            double before=contrast(x-sp.samples(24),sp.samples(12),lag.p);
            if(before<2.*o.threshold||contrast(x,sp.samples(7),lag.p)>.55*before)return;
        }
        g.pitch=lag.note;g.key=lag.key();g.level=energy;
        open(g,slot,serial,out,Decisions::Renew);
    }
    void step(const Spectrum& sp,const double* x,Tick end,const Options& o,Batch& out,int& serial){
        Poly::step(sp,x,end,o,out,serial);
        if(o.rapid&fast::damping){
            silence(sp,x,o,out);
            damp(sp,x,o,out);
        }
        if(o.rapid&fast::period){
            lead(sp,x,o,out,serial);
            quick(o,x,out,serial);
        }
        if((o.rapid&(fast::rising|fast::phase))&&pick.change>=2.25)groups(x,o,out,serial);
        if(o.rapid&fast::transition)separate(sp,x,o,out);
        if(o.rapid&fast::repeat)repick(sp,x,o,out,serial);
    }
};
} // namespace pitch
