#pragma once
#include "harmonics.hpp"

namespace pitch::clarity {
template <class Tracker, class Held>
bool recentRing(const Tracker&,const Held&,const Held&,const Spectrum&,const double*,double);
}

namespace pitch::focus {
// Suppress an established low string. Compare both the body and its
// slope to a delayed copy, since an unrelated cycle can agree on the
// fundamental yet miss all the ripples of a freshly plucked waveform.
struct UpperCycle {
    static constexpr int capacity=320, lags=144;
    struct Estimate {
        double pitch=0, fit=0, level=0, contrast=0, slope=0, odd=0, nonThird=0;
        int lines=0, low=0;
    };
    double signal[capacity]{};
    int parent=0;
    Tick at=never,accepted=never;
    double prior=0;
    void reset(){parent=0;at=accepted=never;prior=0;}
    Estimate find(const Spectrum& sp,const double* x,double period,bool pair) {
        Estimate e;
        const int n=sp.samples(12),hi=sp.samples(10.85);
        if(n+hi+2>capacity || hi+1>=lags || period<64 || 2*period>440)return e;
        auto* y=signal+capacity;
        const int d=int(period),m=int(2*period);
        const double a=period-d,b=2*period-m;
        for(int j=-n-hi-2;j<0;++j){
            double old=x[j-d]+a*(x[j-d-1]-x[j-d]);
            if(pair)old=.5*(old+x[j-m]+b*(x[j-m-1]-x[j-m]));
            y[j]=x[j]-old;
        }
        double body=0,edge=0;
        for(int i=-n;i<0;i++){
            body+=sq(y[i]);
            edge+=sq(y[i]-y[i-1]);
        }
        e.level=std::sqrt(body/n);
        if(edge<1.e-12)return e;
        double f[lags]{},g[lags]{};
        for(int k=6;k<=hi;k++) {
            double q=0,r=0,s=0,t=0;
            for(int i=-n;i<0;i++){
                double v=y[i-k],u=v-y[i-k-1];
                q+=sq(v);
                r+=v*y[i];
                s+=sq(u);
                t+=u*(y[i]-y[i-1]);
            }
            g[k]=2*t/(edge+s+1.e-14);
            f[k]=.62*2*r/(body+q+1.e-14)+.38*g[k];
        }
        double best=0;
        for(int k=7;k<hi;k++)if(f[k]>f[k-1]&&f[k]>=f[k+1])best=max(best,f[k]);
        if(best<.32)return e;
        for(int k=7;k<hi;++k)if(f[k]>f[k-1]&&f[k]>=f[k+1]&&f[k]>=best-.073){
            double lag=k+parabola(f[k-1],f[k],f[k+1]);
            e.pitch=midi(sp.r/lag);
            e.fit=f[k];e.slope=g[k];
            auto wave=cycle(y,lag);
            double total=0,independent=0,odd=0,distinct=0;
            for(int h=1;h<=12 && h*sp.r<4400*lag;h++) {
                double power=sp.bin(wave,h).power();
                total+=power;
                double order=h*period/lag;
                if(abs(order-rnd(order))<.14)continue;
                independent+=power;
                if(h%2)odd+=power;
                if(h%3)distinct+=power;
                if(power>sq(.082*e.level)) {
                    ++e.lines;
                    if(h<=4)++e.low;
                }
            }
            e.contrast=independent/max(1.e-16,total);
            e.odd=odd/max(1.e-16,total);
            e.nonThird=distinct/max(1.e-16,total);
            return e;
        }
        return e;
    }

    // If the earlier upper string still accounts for most of its lines,
    // an impulse added elsewhere cannot steal the ID or repeat that note.
    bool continuing(const Spectrum& sp,const double* x,double period,double pitch,double floor) {
        int n=sp.samples(13),back=sp.samples(28);
        // Use unfiltered phases here. A long cancellation delay would
        // still contain part of the note which may just have ended.
        const double* y=x;
        double old=0,carried=0;
        int count=0;
        for(int h=1;h<=8;h++){
            double f=hz(pitch)*h;
            if(f>3500)break;
            double order=f*period/sp.r;
            if(abs(order-rnd(order))<.15)continue;
            double w=tau*f/sp.r;
            auto a=sp.project(y-back,n,w)*unit(w*back);
            if(a.power()<sq(.55*floor*(n-1)))continue;
            auto b=sp.project(y,n,w);
            old+=a.power();
            if(b.power()<.22*a.power() || b.power()>4*a.power() ||
               a.dot(b)<.64*a.amp()*b.amp())continue;
            carried+=a.power();
            count++;
        }
        return count>=2 && carried>.58*old;
    }

    // Test for a real break in the upper vibration near the new pick.
    // The intervening segment may still contain the stronger bass.
    double breakIn(const Spectrum& sp,const double* x,double bass,double upper) {
        int n=sp.samples(8),back=sp.samples(26),lag=int(upper);
        if(lag<5 || upper>140 || bass<64 || bass>220)return 0;
        double worst=0;
        for(int d=sp.samples(11);d<=back;d+=sp.samples(5)){
            double power=0,err=0;
            for(int j=-d-n;j<-d;j++){
                double a=x[j]-linear(x,j-bass);
                double b=linear(x,j-upper)-linear(x,j-upper-bass);
                err+=sq(a-b);
                power+=sq(a)+sq(b);
            }
            worst=max(worst,err/(power+1.e-14));
        }
        return worst;
    }

    // While a low string sustains, the two upper notes can overlap briefly.
    // Cancel the new pitch at both ends of a short interval. Leave the old
    // ID alone if it retains either energy or several continuing phases.
    template<class Tracker>
    void handoff(Tracker& s,const Spectrum& sp,const double* x,const Options& o,Batch& out) {
        int low=-1,fresh=-1,old=-1;
        for(int i=0;i<6;++i)if(s.held[i].id){
            const auto& h=s.held[i];
            auto age=s.now-h.born;
            if(h.key<=42 && age>s.samples(230) && low<0)low=i;
            else if(h.key>=43 && age<=s.samples(20) && fresh<0)fresh=i;
            else if(h.key>=43 && age>=s.samples(36) && age<=s.samples(148) && old<0)old=i;
            else return;
        }
        if(low<0 || fresh<0 || old<0)return;
        auto& cur=s.held[fresh];
        auto& prior=s.held[old];
        if(cur.born-prior.born<s.samples(35) || prior.link || prior.fromChord ||
           prior.handoff!=never || cur.fromChord || cur.link || abs(prior.pitch-prior.key)>.58)return;
        int gap=int((s.now-cur.born)/4)+sp.samples(26);
        if(s.departed(sp,x,prior.pitch,cur.pitch,gap,o.threshold) &&
           s.departed(sp,x,prior.pitch,cur.pitch,gap,o.threshold,true) &&
           !clarity::recentRing(s,prior,cur,sp,x,o.threshold) &&
           !continuing(sp,x,sp.r/hz(s.held[low].pitch),prior.pitch,o.threshold))
            s.close(old,out,Decisions::IsolatedEnd);
    }

    template<class Tracker>
    void step(Tracker& s,const Spectrum& sp,const double* x,const Options& o,Batch& out,int& serial) {
        if(!(o.rapid&active) || s.turn%2)return;
        if(o.experiments&passage)handoff(s,sp,x,o,out);
        if(!(o.experiments&remaining))return;
        int lo=-1,hi=-1;
        for(int i=0;i<6;i++)if(s.held[i].id) {
            auto& h=s.held[i];
            if(lo<0 && h.key<=42 && h.key>=35 && s.now-h.born>s.samples(230) &&
               abs(h.pitch-h.key)<.56)lo=i;
            else if(hi<0)hi=i;
            else return;
        }
        if(lo<0)return;
        auto& b=s.held[lo];
        if(parent!=b.id){reset();parent=b.id;}
        if(!o.explain && (s.pick.depth<2.5 || s.now-accepted<s.samples(39)))return;
        double base=sp.r/hz(b.pitch);
        auto z=find(sp,x,base,true);
        if(!o.explain && z.fit<.50)return;
        auto a=find(sp,x,base,false);
        if(o.explain && s.log)s.log->add({s.now,Decisions::UpperProbe,b.id,hi>=0?s.held[hi].key:0,rnd(z.pitch),
                   z.lines,z.low,z.pitch,z.level,b.pitch,a.pitch,a.fit,(s.now-s.lastPick)*1000./s.rate,
                   z.fit,a.contrast,z.slope,a.slope,z.contrast,s.pick.depth,(s.now-s.pick.crest)*1000./s.rate});
        if(s.pick.depth<2.5 || s.now-accepted<s.samples(39) || z.fit<.50)return;
        bool steady=s.now-at<=s.samples(5) && abs(z.pitch-prior)<.38;
        prior=z.pitch;
        at=s.now;
        if(!steady || z.fit<.58 || a.fit<.48 || abs(a.pitch-z.pitch)>.42 ||
           z.level<2*o.threshold || z.contrast<.17 || z.lines<4 || !z.low ||
           s.now-s.pick.crest<s.samples(4) || s.now-s.pick.crest>s.samples(24))return;
        int key=rnd(z.pitch);
        if(key<43 || key>79 || key-b.key<6 || abs(z.pitch-key)>.43 ||
           s.now-s.retired[key]<s.samples(36))return;
        // No new voice at an integral multiple of the bass. Cancellation
        // there discards the proposed upper's entire periodic component.
        double multiple=hz(z.pitch)/hz(b.pitch);
        double offset=abs(12*std::log2(multiple/rnd(multiple)));
        if(offset<(hi<0 && rnd(multiple)==2?1.10:.62))return;
        if(offset<1.5 && s.lag.err<.26 && abs(s.lag.note-z.pitch)>.46 &&
           abs(s.lag.note-b.pitch-12*std::log2(rnd(multiple)))<.4)return;
        int replace=-1;
        if(hi>=0){
            auto& h=s.held[hi];
            if(s.now-h.born<s.samples(39) || s.pick.crest-h.born<s.samples(21) ||
               s.now-h.born>s.samples(148) || h.fromChord || h.link || h.key-key==19)return;
            if(h.key-key==12 && z.odd<.22)return;
            if(continuing(sp,x,base,h.pitch,o.threshold))return;
            if(h.key==key || abs(h.pitch-z.pitch)<.56){
                if(h.key!=key || s.pick.depth<2.8 || abs(z.pitch-h.pitch)>.70)return;
                double gap=breakIn(sp,x,base,sp.r/hz(h.pitch));
                if(gap<.22 && (s.pick.depth<5. || z.fit<.67 || z.low<2))return;
                replace=hi;
            }
        }else{
            // A slowly evolving solo string can leave a periodic error in
            // the canceller, particularly at the fifth. When the full
            // waveform still fits the bass, require a separate excitation.
            if(key>55 || (z.nonThird<.10 && z.low<3) || (s.now-s.lastPick>s.samples(70) &&
               s.lag.err<.17 && abs(s.lag.note-b.pitch)<.38 && s.pick.depth<4.2))return;
        }
        Harmonics::Group g;
        g.pitch=z.pitch;
        g.key=key;
        g.level=z.level;
        g.hits=z.lines;
        g.low=z.low;
        g.novelty=z.level;
        if(s.open(g,replace,serial,out,Decisions::Unmasked)>=0)accepted=s.now;
    }
};
} // namespace pitch::focus
