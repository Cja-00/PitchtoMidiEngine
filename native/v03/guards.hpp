#pragma once
#include "harmonics.hpp"

namespace pitch {
// The long spectrum
// sometimes fits a freshly picked bass as two coincident upper roots.
// Only defer a secondary candidate when multiple independent orders of
// a common, earlier period are already present in the same mixture.
template<class Tracker>
bool underlying(const Tracker& source,const Harmonics::Group& g){
    const auto& lag=source.lag;
    const auto& spec=source.spec;
    if(lag.err>.29||lag.note<39||lag.note>61||g.hits>5)return false;
    double f=hz(lag.note),q=hz(g.pitch)/f;
    int h=rnd(q);
    if(h<2||h>4||abs(h-q)>.023*q)return false;
    if(g.attacks>3)return false;
    int support=0;
    double power=0;
    for(int j=1;j<=12;j++){
        if(!(j%h))continue;
        int i=spec.nearest(f*j,max(9.,.022*f*j));
        if(i<0)continue;
        auto& p=spec.lines[i];
        double rise=p.amp-p.old;
        if(rise>.12*g.novelty){
            support++;
            power+=sq(p.amp);
        }
    }
    return support>=2&&power>sq(g.level);
}
} // namespace pitch
