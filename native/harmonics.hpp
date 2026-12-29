#pragma once
#include "partial-frame.hpp"
namespace pitch {
// Bounded proposals in a mixed spectrum. A note and an octave may use the
// same evidence, but only the unassigned part should invite a second birth.
struct Harmonics {
    static constexpr int H=12, maxGroups=16;
    struct Group {
        int key=0, index[H]{}, hits=0, low=0, fresh=0, revealed=0, changed=0;
        double pitch=0, level=0, score=0, growth=0, change=0, root=0, fit=0, base=0;
        double novelty=0;
        int attacks=0;
        double shape[H]{};
        uint64_t mask=0;
        bool valid=false,selected=false;
    };
    Group groups[maxGroups]{};
    int count=0;
    double pitches[128]{},weight[H]{};
    void prepare(){
        for(int k=0;k<128;k++)pitches[k]=hz(k);
        for(int j=0;j<H;j++)weight[j]=1./std::sqrt(1+j);
    }
    static bool multiple(double f,double g){
        double q=f/g;
        return q>1.7&&abs(q-rnd(q))<.028*q;
    }
    Group propose(const PartialFrame& s,int key,double floor)const{
        Group g;
        g.key=key;
        double f=pitches[key],mass=0,moment=0,e=0,growth=0,change=0;
        double strong=0,score=0,bottom=0;
        std::fill_n(g.index,H,-1);
        for(int j=0;j<H;j++){
            double h=j+1,center=f*h;
            if(center>4400)break;
            int k=s.nearest(center,max(j?7.:11.,.030*center));
            if(k<0)continue;
            const auto& p=s.lines[k];
            if(p.amp<floor)continue;
            if(!j)g.root=p.amp;
            g.index[j]=k;
            if(j<5){
                double a=p.amp*min(h,3.);
                mass+=a;moment+=a*p.f/h;
            }
            strong=max(strong,p.amp);
        }
        if(strong<floor*1.5||mass<=0)return g;
        f=moment/mass;
        g.pitch=midi(f);
        if(abs(g.pitch-key)>.54)return g;
        int early=0;
        for(int j=0;j<H;j++){
            int k=g.index[j];
            if(k<0)continue;
            const auto& p=s.lines[k];
            double center=f*(j+1);
            if(abs(p.f-center)>max(j?6.:11.,.014*center)||p.amp<strong*.026){
                g.index[j]=-1;continue;
            }
            g.mask|=uint64_t(1)<<k;
            if(j<4){g.low++;bottom+=sq(p.amp);}
            if(j<3)early++;
            g.hits++;
            g.fresh+=p.fresh();
            g.changed+=p.change>.68*p.amp&&p.amp>.45*p.old;
            growth+=sq(max(0.,p.amp-p.old));
            change+=sq(min(p.amp,p.change));
            e+=sq(p.amp);
            double delta=max(0.,p.amp-p.old);
            g.novelty+=sq(delta);
            if(delta>.085*strong&&p.fresh())g.attacks++;
            score+=weight[j]*std::sqrt(delta);
            g.shape[j]=min(delta/strong,1.65*weight[j]);
        }
        if(early<1||bottom<.2*e||!e)return g;
        if(g.index[0]<0&&(g.index[1]<0||g.index[2]<0||g.hits<4))return g;
        if(g.index[0]<0)score*=.60;
        else if(!s.lines[g.index[0]].fresh())score*=.55;
        if(g.index[0]>=0&&g.root<.07*strong)score*=.85;
        g.base=strong;
        g.level=std::sqrt(.5*e);
        g.novelty=std::sqrt(.5*g.novelty);
        g.growth=std::sqrt(growth/e);
        g.change=std::sqrt(change/e);
        g.score=score;
        g.valid=true;
        return g;
    }
    void solve(const PartialFrame& s,bool joint){
        double rest[PartialFrame::limit]{};
        for(int i=0;i<s.count;i++)rest[i]=max(0.,s.lines[i].amp-s.lines[i].old);
        // Non-negative coordinate descent with a fixed iteration cap. One
        // forward pass gives the greedy control. Later passes give energy
        // back to a competing voice and refit the previously selected ones.
        for(int pass=0;pass<(joint?4:1);pass++){
            for(int i=0;i<count;i++){
                auto& g=groups[i];
                double dot=0,norm=0;
                for(int j=0;j<H;j++)if(g.index[j]>=0){
                    dot+=rest[g.index[j]]*g.shape[j];
                    norm+=g.shape[j]*g.shape[j];
                }
                double next=clip(g.fit+(dot-.025*s.top)/max(norm,1.e-9),0.,1.2*g.base);
                for(int j=0;j<H;j++)if(g.index[j]>=0)
                    rest[g.index[j]]+=(g.fit-next)*g.shape[j];
                g.fit=next;
            }
        }
        uint64_t assigned=0;
        for(int i=0;i<count;i++){
            auto& g=groups[i];
            uint64_t news=0;
            for(int j=0;j<H;j++)if(g.index[j]>=0&&g.shape[j]>.05)news|=uint64_t(1)<<g.index[j];
            g.revealed=std::popcount(news&~assigned);
            if(g.fit<.25*g.base||g.revealed<1)continue;
            if(g.index[0]>=0&&(assigned&(uint64_t(1)<<g.index[0]))&&g.revealed<3)continue;
            g.selected=true;
            assigned|=news;
        }
    }
    void fit(const PartialFrame& s,double threshold,bool joint){
        count=0;
        if(s.top<threshold)return;
        double floor=max(.18*threshold,.022*s.top);
        for(int key=35;key<=96;key++){
            Group g=propose(s,key,floor);
            if(!g.valid||g.level<threshold)continue;
            int i=count;
            while(i&&groups[i-1].score<g.score){
                if(i<maxGroups)groups[i]=groups[i-1];
                --i;
            }
            if(i<maxGroups)groups[i]=g;
            count=min(maxGroups,count+1);
        }
        solve(s,joint);
    }
    // Complex residual fitting for dense attacks is in stack.hpp.
};
} // namespace pitch
