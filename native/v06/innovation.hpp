#pragma once
#include "harmonics.hpp"

namespace pitch::focus {
// Estimate a newly struck series in the part of the mixture that the
// preceding chord fails to predict. A disappearing peak is not an attack.
// Both spectra and the phase increments come from completed input only.
struct Innovation {
    struct Peak { double f=0, amp=0, old=0, observed=0; };
    Peak peaks[64]{};
    int count=0;
    Tick at=never;
    double previous=0;
    int key=0;
    Tick accepted=never;
    int id=0;
    void reset(){at=accepted=never;key=count=id=0;previous=0;std::fill_n(fades,6,0);}

    // The slower mixture search can rediscover the same pick, sometimes
    // assigning it to a neighbouring held ID. Admit a separate new crest.
    template<class Tracker>
    bool repeated(const Tracker& s,const Harmonics::Group& g,int slot,Decisions::Action reason)const {
        if(!id || s.now-accepted>s.samples(42) || s.pick.crest>accepted+s.samples(5))return false;
        if(reason!=Decisions::Articulation && reason!=Decisions::Renew &&
           reason!=Decisions::SpectrumFit && reason!=Decisions::Pluck)return false;
        for(auto& v:s.held)if(v.id==id) {
            if(v.key==g.key || abs(v.pitch-g.pitch)<.65)return true;
            if(slot>=0 && s.held[slot].key==g.key &&
               s.held[slot].born<accepted-s.samples(100) && g.level<1.3*v.level)return true;
        }
        return false;
    }

    static Z remainder(const PartialFrame& s,int k,int back) {
        auto& v=*s.ago(back);
        const auto* a=s.ago(back+7);
        const auto* b=s.ago(back+14);
        auto p=PartialFrame::forecast(a,b,k,v.end,tau*k/PartialFrame::N);
        const auto& bin=v.data[k];
        double trust=min(1.,bin.power/max(a->data[k].power,1.e-16));
        return (bin.z-p)*std::sqrt(trust);
    }

    void detect(const PartialFrame& s,double floor) {
        count=0;
        auto* frame=s.ago(0);
        auto* prev=s.ago(1);
        double dt=double(frame->end-prev->end);
        if(dt<=0)return;
        double left=0,center=0;
        Z current;
        for(int j=3;j<PartialFrame::bins;j++) {
            int k=j-1;
            auto next=remainder(s,j,0);
            double right=next.power();
            if(center>left && center>=right && center>sq(floor)) {
                double a=std::log(left+1.e-18),b=std::log(center),c=std::log(right+1.e-18);
                double dx=parabola(a,b,c);
                double amp=std::sqrt(center)*std::exp(-.125*dx*(a-c));
                Z old=remainder(s,k,1);
                double step=wrap((current*old.conj()).phase()-tau*k*dt/PartialFrame::N);
                double f=(k+.58*dx)*s.binHz+.42*step*s.rate/(tau*dt);
                if(f>=54. && f<4400.) {
                    int i=count++;
                    while(i>0 && f<peaks[i-1].f){peaks[i]=peaks[i-1];--i;}
                    peaks[i]={f,amp,PartialFrame::before(s.ago(7),k),frame->data[k].z.amp()};
                    if(count==64)break;
                }
            }
            left=center;
            center=right;
            current=next;
        }
    }

    Harmonics::Group best(const Harmonics& model,double floor)const {
        Harmonics::Group result;
        double maximum=0;
        for(int i=0;i<count;i++) maximum=max(maximum,peaks[i].amp);
        if(maximum<floor)return result;
        for(int note=35;note<=88;note++) {
            double f=model.pitches[note],mass=0,moment=0,total=0,growth=0,score=0,root=0;
            int ix=0,hits=0,low=0,fresh=0;
            for(int j=1;j<=14 && j*f<4400.;j++) {
                double target=f*j;
                while(ix+1<count && abs(peaks[ix+1].f-target)<abs(peaks[ix].f-target))++ix;
                auto& p=peaks[ix];
                if(p.amp<.022*maximum)continue;
                double distance=abs(p.f-target)/max(11.,.031*target);
                if(distance>=1.)continue;
                double a=p.amp*(1.-.58*sq(distance));
                // An uncertain forecast in an old, loud band should not
                // turn a clear octave into a weak spurious subharmonic.
                double clarity=.16+.84*min(1.,p.amp/max(p.old,1.e-9));
                mass+=a*clarity;
                moment+=p.f*a*clarity/j;
                total+=sq(a);
                growth+=sq(max(0.,p.observed-p.old));
                score+=std::sqrt(a/j)*clarity;
                if(j==1)root=a;
                hits++;
                if(j<=3)low++;
                if(p.observed>max(.06*maximum,1.6*p.old))fresh++;
            }
            if(!root)score*=low>=2 && fresh>=4?.94:.63;
            if(score>result.score && low && hits>=2) {
                result.key=note;
                result.pitch=midi(moment/mass);
                result.root=root;
                result.hits=hits;
                result.low=low;
                result.score=score;
                result.attacks=fresh;
                result.level=std::sqrt(.5*total);
                result.novelty=std::sqrt(.5*growth);
                result.change=growth/total;
            }
        }
        return result;
    }

    // A held chord can decay at a different rate to the new pick. A
    // single short frame changing owner does not suffice. Test independent
    // bands of each old voice for a simultaneous fall over two full frames.
    int fades[6]{};
    template<class Tracker>
    void damping(Tracker& s, const Options& o, Batch& out) {
        if(accepted==never || !(o.experiments&damp) || s.now-accepted<s.samples(32) ||
           s.now-accepted>s.samples(360) || s.tail.valid<16)return;
        bool gone[6]{};
        int losses=0;
        const auto* old=s.tail.ago(15);
        const auto* now=s.tail.ago(0);
        for(int i=0;i<6;i++) {
            auto& h=s.held[i];
            if(!h.id || h.born>=accepted-s.samples(80) || h.link || abs(h.pitch-h.key)>.68)continue;
            double f=hz(h.pitch);
            int votes=0;
            double prior=0,current=0,moved=0;
            for(int j=1;j<=8 && j*f<3500;++j) {
                double line=j*f;
                int k=rnd(line/s.tail.binHz);
                if(k>=PartialFrame::bins-2)break;
                bool overlaps=false;
                for(auto& v:s.held)if(v.id && v.born>=accepted) {
                    double other=hz(v.pitch);
                    int order=rnd(line/other);
                    if(order>0 && abs(line-other*order)<max(38.,.035*line))overlaps=true;
                }
                if(overlaps)continue;
                double a=PartialFrame::before(old,k);
                double b=PartialFrame::before(now,k);
                if(a<max(o.threshold,.07*h.level))continue;
                prior+=sq(a);
                current+=sq(b);
                if(b<.29*a){moved+=sq(a);++votes;}
            }
            gone[i]=votes>=2 && prior>sq(1.8*o.threshold) &&
                    moved>.77*prior && current<.13*prior;
            losses+=gone[i];
        }
        for(int i=0;i<6;i++) {
            fades[i]=gone[i]&&losses>=2 ? fades[i]+1 : 0;
            if(fades[i]>=2)s.close(i,out,Decisions::SettledEnd);
        }
    }

    template<class Tracker>
    void step(Tracker& s,const Options& o,Batch& out,int& serial) {
        if(o.rapid&active)damping(s,o,out);
        if(!(o.rapid&active) || !(o.experiments&innovation) || s.spec.valid<16 ||
           s.pick.depth<2.75 || s.energy<o.threshold*2)return;
        int live=0,stationary=0;
        for(auto& h:s.held) if(h.id) {
            if(s.now-h.born<s.samples(144))return;
            stationary+=s.now-h.born>=s.samples(290);
            ++live;
        }
        if(stationary<3 || live==6)return;
        detect(s.spec,.30*o.threshold);
        auto g=best(s.model,o.threshold);
        if(o.explain && s.log)
            s.log->add({s.now,Decisions::Prediction,0,0,g.key,g.hits,g.attacks,g.pitch,g.level,g.root,
                        s.lag.note,s.lag.err,(s.now-s.lastPick)*1000./s.rate,s.energy,s.spec.flux,
                        g.novelty,g.score,g.change,s.pick.depth,(s.now-s.pick.crest)*1000./s.rate});
        if(!g.key || g.hits<3 || abs(g.pitch-g.key)>.56 ||
           (!g.root && (g.low<2 || g.attacks<4)) ||
           g.level<max(2.5*o.threshold,.11*s.energy) || g.attacks<2 ||
           g.novelty<.48*g.level || s.owner(g)>=0)return;
        bool coherent=s.now-at<=s.samples(5) && key==g.key && abs(g.pitch-previous)<.43;
        at=s.now;key=g.key;previous=g.pitch;
        if(!coherent || g.key<40 || s.now-s.retired[g.key]<s.samples(64))return;
        if(s.now-s.pick.crest<s.samples(10))return;
        // When the incoming string is the new lowest voice, the ordinary
        // long-period estimator can explain the higher partials too.
        double lowest=128;
        for(auto& v:s.held)if(v.id) lowest=min(lowest,v.pitch);
        if(g.pitch<lowest-.64)return;
        if(lowest>41.) {
            int bass=0;
            for(auto& p:s.recent)bass+=p.err<.48 && p.note>=34.5 && p.note<40.;
            if(bass>=2)return;
        }
        int slot=s.open(g,-1,serial,out,Decisions::Superposed);
        if(slot>=0) {
            reset();
            if(o.experiments&(protect|damp)) {
                if(o.experiments&protect)id=s.held[slot].id;
                accepted=s.now;
            }
        }
    }
};
} // namespace pitch::focus
