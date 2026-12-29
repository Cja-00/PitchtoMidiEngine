#pragma once
#include "partial-frame.hpp"

namespace pitch {
// Short trailing log-spectral change. The maximum of adjacent bins in the
// previous frame gives small pitch movements room without a new attack.
struct Pick {
    static constexpr int length=256,lines=102;
    struct Frame { double amp[lines]{};double flux=0;Tick at=never; };
    Frame history[32]{};
    unsigned int pos=0;
    int valid=0;
    double depth=0,change=0;
    Tick crest=never;
    void reset(){pos=valid=0;depth=change=0;crest=never;}
    void step(const Spectrum& sp,PartialFrame& work,const double* x,Tick now,double threshold){
        auto* scratch=work.scratch;
        std::fill_n(scratch,length,Z{});
        int n=sp.samples(16);
        for(int j=0;j<n;j++)scratch[work.reverse[j]>>2].a=sp.windows[n][j]*x[j-n];
        for(int w=2;w<=length;w*=2)
            for(int base=0;base<length;base+=w)for(int k=0;k<w/2;k++){
                Z& a=scratch[base+k];Z& b=scratch[base+k+w/2];
                auto v=b*work.twiddle[k*(PartialFrame::N/w)];
                b=a-v;a=a+v;
            }
        pos=(pos+1)&31;valid=min(32,valid+1);
        auto& frame=history[pos];
        auto& prior=history[(pos-8)&31];
        double total=0;
        for(int k=0;k<lines;k++){
            double s=2*scratch[k].amp()/(n-1);
            frame.amp[k]=s;
            if(!k||k==lines-1)continue;
            double past=valid<=8?0:max({prior.amp[k-1],prior.amp[k],prior.amp[k+1]});
            double floor=threshold*.075;
            if(s>past)total+=sq(std::log((floor+s)/(floor+past)));
        }
        frame.flux=change=std::sqrt(total);frame.at=now;
        depth=0;
        for(int i=0;i<min(valid,16);i++){
            const auto& h=history[(pos-i)&31];
            if(h.flux>depth){depth=h.flux;crest=h.at;}
        }
    }
};
} // namespace pitch
