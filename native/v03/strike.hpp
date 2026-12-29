#pragma once
#include "poly.hpp"

namespace pitch {
// Estimate the series that is growing, even if an older note remains
// louder. All spectra here are from the existing causal pick detector.
struct Strike {
    struct Rise {
        double frequency=0,amp=0,jump=0;
    };
    struct Fit {
        Harmonics::Group g{};
        double purity=0,accuracy=0;
    };
    static constexpr int N=Pick::lines;
    Rise spectrum[N]{};
    double step=0,peak=0,power=0;
    static double old(const double* a,int i){return max({a[i-1],a[i],a[i+1]});}
    // Predict the next complex spectrum at equal time intervals. Remove
    // the previous prediction error to discount unresolved beats and drift.
    static double error(const Pick::Frame& active,const Pick::Frame& a,const Pick::Frame& b,int k){
        auto z=a.z[k]*a.z[k]*b.z[k].conj()*(1./(a.amp[k]*b.amp[k]+1.e-16));
        int drift=int((active.at+1)/4-2*((a.at+1)/4)+(b.at+1)/4);
        if(drift)z=z*unit(drift*(tau/Pick::length)*k);
        return (active.z[k]-z).amp();
    }
    void change(const Poly& s,double threshold){
        step=s.spec.rate/Pick::length;
        auto& pick=s.pick;
        auto& cur=pick.history[pick.pos];
        auto& a=pick.history[(pick.pos-8)&31];
        auto& b=pick.history[(pick.pos-16)&31];
        auto& c=pick.history[(pick.pos-24)&31];
        auto* last=pick.history[(pick.pos-13)&31].amp;
        double x[N]{};
        for(int k=1;k<N;k++){
            double rise=max(0.,cur.amp[k]-max(old(a.amp,min(k,N-2)),.85*old(last,min(k,N-2))));
            double changed=max(0.,error(cur,a,b,k)-.7*error(a,b,c,k));
            x[k]=rise+min(cur.amp[k],changed);
        }
        for(int k=2;k<N-1;k++){
            if(x[k]<threshold*.36||x[k]<=x[k-1]||x[k]<x[k+1])continue;
            double l=std::log(max(.000001,x[k-1]/x[k]));
            double r=std::log(max(.000001,x[k+1]/x[k]));
            double dx=.5*(l-r)/(l+r);
            spectrum[k]={(k+dx)*step,cur.amp[k],x[k]};
            peak=max(peak,x[k]);power+=sq(x[k]);
        }
    }
    void measure(const Poly& s,double threshold){
        step=s.spec.rate/Pick::length;
        auto& pick=s.pick;
        auto* x=pick.history[pick.pos].amp;
        auto* a=pick.history[(pick.pos-8)&31].amp;
        auto* b=pick.history[(pick.pos-13)&31].amp;
        for(int k=2;k<N-1;k++){
            if(x[k]<threshold*.33||x[k]<=x[k-1]||x[k]<x[k+1])continue;
            double past=max(old(a,k),.85*old(b,k));
            double jump=x[k]-past;
            if(jump<threshold*.25||jump<.20*x[k])continue;
            double left=std::log(max(1.e-12,x[k-1])/x[k]);
            double right=std::log(max(1.e-12,x[k+1])/x[k]);
            double dx=.5*(left-right)/(left+right);
            spectrum[k]={(k+dx)*step,x[k],jump};
            peak=max(peak,jump);
            power+=sq(jump);
        }
    }
    Fit evaluate(const Poly& s,int key) const {
        Fit fit;
        if(peak<=0)return fit;
        auto& g=fit.g;
        g.key=key;
        double base=s.model.pitches[key];
        double level=0,p=0,sum=0,weight=0,quality=0;
        for(int h=1;h<=12;h++){
            double center=h*base;
            int bin=rnd(center/step);
            if(bin>N-2)break;
            double tol=max(24.,.032*center),best=0,delta=0;
            const Rise* hit=nullptr;
            for(int k=max(bin-2,2);k<=min(N-2,bin+2);k++){
                auto& r=spectrum[k];
                if(r.jump<.042*peak)continue;
                double error=abs(r.frequency-center)/tol;
                if(error>=1.)continue;
                double a=r.jump*(1.-.80*sq(error));
                if(a>best){best=a;delta=error;hit=&r;}
            }
            if(!hit)continue;
            double amp=hit->jump;
            g.shape[h-1]=amp;
            if(h==1)g.root=amp;
            if(h<=4)g.low++;
            if(h<=3)g.fresh++;
            if(amp>.10*peak)g.attacks++;
            g.hits++;
            level+=sq(hit->amp);p+=sq(amp);
            double amount=std::sqrt(amp);
            double m=amount*min(1.,center/1200.);
            sum+=m*(hit->frequency/center-1);
            weight+=m;
            quality+=delta*delta;
            g.score+=amount*(1.-.70*sq(delta));
        }
        if(!g.hits||!g.fresh||!g.attacks)return {};
        // An upper series also fits the even orders of an absent bass.
        // Look for energy off that grid before choosing the lower root.
        double odd=0,other=0;
        for(int n=1;n<=12;n++){
            if(n%2)odd+=sq(g.shape[n-1]);
            if(n%3)other+=sq(g.shape[n-1]);
        }
        if(min(odd,other)<.012*p)g.score*=.55;
        if(!g.root&&(g.low<2||g.hits<4))g.score*=.68;
        if(g.low<2)g.score*=.8;
        g.pitch=key+12*std::log2(1+sum/weight);
        g.novelty=std::sqrt(.5*p);
        g.level=std::sqrt(.5*level);
        g.growth=g.novelty/g.level;
        fit.purity=p/power;
        fit.accuracy=quality/g.hits;
        g.score*=.65+.35*fit.purity;
        return fit;
    }
    Fit best(const Poly& s,double& margin) const {
        Fit leader,runner;
        for(int k=41;k<=84;k++){
            auto f=evaluate(s,k);
            if(f.g.score>leader.g.score){runner=leader;leader=f;}
            else if(f.g.score>runner.g.score)runner=f;
        }
        margin=leader.g.score/max(.01,runner.g.score);
        return leader;
    }
};
} // namespace pitch
