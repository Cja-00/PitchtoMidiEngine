#pragma once
#include "ownership.hpp"

namespace pitch::focus {
// Test a second independently excited series against a prediction of
// every old partial. The shared bass amplitude change is estimated only
// on interleaved orders that the proposed upper note cannot explain.
struct NewSeries {
    Z delta[Ownership::orders+1]{};
    double fade=1., total=0, family=0, exclusive=0, odd=0;
    int lines=0, newLines=0;
    void predict(const Ownership& m, int q, int back, double threshold) {
        auto& a=m.past(back);
        auto& b=m.past(back+6);
        auto& c=m.past(back+12);
        Z expected[Ownership::orders+1]{};
        double gain=0., weight=0.;
        for(int k=1;k<=Ownership::orders;k++) {
            Z z=b.line[k], y=c.line[k];
            double norm=std::sqrt(z.power()*y.power());
            if(norm<1.e-12) continue;
            auto v=z*z*y.conj()*(1./norm);
            Tick correction=a.end+c.end-2*b.end;
            expected[k]=correction ? v*unit(k*m.per*correction) : v;
            if(k%q) {
                gain+=a.line[k].dot(expected[k]);
                weight+=z.power();
            }
        }
        fade=clip(gain/max(1.e-12,weight),.05,1.3);
        for(int k=1;k<=Ownership::orders;k++) {
            delta[k]=a.line[k]-expected[k]*fade;
            double e=delta[k].power();
            total+=e;
            if(k%q==0) {
                family+=e;
                if((k/q)%2)odd+=e;
                if(k%(5-q)!=0) exclusive+=e;
            }
        }
        for(int k=q;k<=Ownership::orders;k+=q) {
            if(delta[k].power()<max(.012*family,sq(threshold)))continue;
            ++lines;
            if(a.line[k].power()>25*b.line[k].power() ||
               a.line[k].dot(expected[k])<.825*a.line[k].amp()*expected[k].amp())
                ++newLines;
        }
    }
};

template <class Tracker>
void incoming(Tracker& s, const Options& o, Batch& batch, int& serial) {
    auto& m=s.history;
    if(!(m.enabled & residual) || !(s.turn%2) || !m.alone(s)) return;
    auto& bass=s.held[m.index];
    if(bass.link || bass.loss!=never || abs(bass.pitch-bass.key)>.4 ||
       s.now-m.gapAt<s.samples(68) ||
       s.now-bass.born<s.samples(170) || s.now-s.lastPick>s.samples(48))return;
    auto& a=m.past();
    auto& b=m.past(6);
    if(a.high<max(sq(.0012),4.84*b.high) || b.total<sq(4*o.threshold))return;
    for(int q : {2,3}) {
        int key=bass.key+(q==2 ? 12 : 19);
        if(s.now-s.retired[key]<s.samples(96))continue;
        NewSeries prev,cur;
        cur.predict(m,q,0,o.threshold);
        if(cur.fade<.51 || cur.fade>1.11 || cur.lines<3 || cur.newLines<2 ||
           cur.family<max(sq(2.5*o.threshold),(q==2?.84:.71)*cur.total) ||
           cur.exclusive<.39*cur.family || cur.delta[q].power()>.82*cur.family)continue;
        // If only even orders are independently excited, the evidence
        // belongs just as well to a pick an octave higher.
        if(cur.odd<.06*cur.family)continue;
        prev.predict(m,q,1,o.threshold);
        if(prev.family<.027*cur.family || prev.family>1.24*cur.family)continue;
        int agree=0;
        double power=0,step=0,odd=0;
        for(int k=q;k<=Ownership::orders;k+=q) {
            auto d=cur.delta[k];
            if(d.power()<max(.012*cur.family,sq(o.threshold)) ||
               prev.delta[k].power()<.04*d.power())continue;
            double angle=k*m.per*(a.end-m.past(1).end);
            double err=wrap((d*prev.delta[k].conj()).phase()-angle)/angle;
            if(abs(err)>.033)continue;
            ++agree;
            power+=d.power();
            if((k/q)%2)odd+=d.power();
            step+=err*d.power();
        }
        if(agree<2 || power<.29*cur.family || odd<.10*power)continue;
        Harmonics::Group g;
        g.key=key;
        g.pitch=key+clip(10*step/power,-.15,.22);
        g.level=std::sqrt(.5*cur.family);
        g.hits=cur.lines;
        g.attacks=cur.newLines;
        g.change=cur.family/cur.total;
        g.novelty=std::sqrt(cur.exclusive);
        int slot=s.open(g,-1,serial,batch,Decisions::Emergence);
        if(slot>=0) {
            s.held[slot].combined=s.held[slot].predictedSeries=s.held[slot].fromResidual=true;
            // Energy the two tones now share cannot count against the
            // bass when its first independent-level estimate is tested.
            double alone=0;
            for(int h=1;h<=6;h++)if(h%q) alone+=b.line[h].power();
            double reference=max(o.threshold,std::sqrt(.5*alone));
            bass.peak=min(bass.peak,1.45*reference);
            bass.level=min(bass.level,reference);
        }
        return;
    }
}
} // namespace pitch::focus
