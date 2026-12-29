#pragma once
#include "harmonics.hpp"

namespace pitch::focus {
// An abrupt quiet interval can close the old low note before the new
// pitch has a strong enough onset. Permit a shorter wait for the same
// string only after checking a new, independently resolved waveform.
struct Restrike {
    int id=0,key=0;
    double minimum=0;
    Tick contact=never;
    double drop=1;
    void reset(){id=key=0;contact=never;minimum=0;}

    template<class Tracker>
    void observe(const Tracker& s,const Spectrum& sp,const double* x,Tick u,const Options& o) {
        if(!(o.rapid&active) || !(o.experiments&restrike))return;
        auto& a=s.history;
        if(a.gapAt!=u || a.index<0)return;
        auto& b=s.held[a.index];
        if(!b.id || u-b.born<s.samples(230))return;
        if(id!=b.id || u-contact>s.samples(50)){minimum=s.energy;drop=1;}
        // Avoid a re-attack when the short envelope merely oscillates.
        int w=sp.samples(14),d=sp.samples(21),n=sp.samples(24);
        double before=rms(x-d-n,n);
        if(before>3*o.threshold)drop=min(drop,rms(x-w,w)/before);
        minimum=min(minimum,s.energy);
        contact=u;
        key=b.key;
        id=b.id;
    }

    template<class Tracker>
    void inspect(Tracker& s,const Spectrum& sp,const double* x,const Options& o,Batch& out,int& serial) {
        if(!id)return;
        if(s.now-contact>s.samples(116))return reset();
        int slot=-1;
        for(int j=0;j<6;j++)if(s.held[j].id){
            auto& h=s.held[j];
            if(h.id!=id || h.link || h.handoff!=never || h.ensemble)return reset();
            slot=j;
        }
        if(o.explain && s.log && s.now-contact>=s.samples(12)){
            s.log->add({s.now,Decisions::ContactCheck,id,0,key,s.votes(s.lag.note,.33,.29),int(slot>=0),
                        s.lag.note,minimum,s.energy,s.lag.note,s.lag.err,(s.now-s.lastPick)*1000./s.rate,
                        s.energy,s.spec.flux,(s.now-contact)*1000./s.rate,0,0,s.pick.depth,
                        (s.now-s.pick.crest)*1000./s.rate});
        }
        if(slot>=0 && (drop>.53 || s.now-s.lastPick>s.samples(36) || s.pick.depth<4. || s.now-contact>s.samples(80)))return;
        if(s.now-s.retired[key]<s.samples(4) || s.now-contact<s.samples(12) ||
           (s.now-s.lastPick>s.samples(64) && s.pick.depth<2.4))return;
        auto pitch=s.lag;
        if(pitch.err>.24 || abs(pitch.note-key)>.48 || s.votes(pitch.note,.33,.29)<2)return;
        auto wave=cycle(x,pitch.p);
        double total=0,strong=0,odd=0,nonThird=0,peaks[12]{};
        for(int j=1;j<=12;j++){
            auto p=sp.bin(wave,j).power();
            if(j%2)odd+=p;
            if(j%3)nonThird+=p;
            peaks[j-1]=p;
            strong=max(strong,p);
            total+=p;
        }
        // Compare a whole measured cycle with the gap. At C2 a 6 ms
        // envelope can fall near a zero crossing even at a strong attack.
        if(peaks[0]<.035*strong || min(odd,nonThird)<.19*total ||
           .5*total<sq(max(2.6*o.threshold,(slot>=0 ? 4. : 3.1)*minimum)))return;
        int lines=0;
        for(auto p:peaks)if(p>.0081*strong)++lines;
        if(lines<6)return;
        Harmonics::Group g;
        g.key=key;
        g.pitch=pitch.note;
        g.level=std::sqrt(.5*total);
        g.hits=lines;
        g.novelty=g.level-minimum;
        // The forecast may still see pre-contact energy just after the
        // crest. Wait for a more complete cycle if it vetoes this attack.
        if(s.open(g,slot,serial,out,Decisions::PostContact)>=0)reset();
    }
};
} // namespace pitch::focus
