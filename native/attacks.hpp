#pragma once
#include "dsp.hpp"
namespace pitch {
// Fresh excitation and high-partial evidence. All pointers mark the
// exclusive end of available samples in the mirrored history.
struct Attacks {
    static Relation attach(const Spectrum& sp,const double* x,Tick u,Pitch q,const Voice& bass,const Voice* old){
        if(q.note<bass.pitch+5||u-bass.born<.24*sp.r)return {};
        if(old&&old->rel.staggered)return old->rel;
        int n=rnd(clip(2*q.p,.009*sp.r,.016*sp.r));
        Relation bands{hz(q.note)/hz(bass.pitch),0,true};
        for(int h=4;h<=15&&h<=.37*q.p;h++){
            double w=tau*h/q.p;
            if(sp.project(x,n,w).amp()>max(.002*n/h,3*sp.project(x-sp.samples(32),n,w).amp()))
                bands.mask|=1u<<h;
        }
        return bands.count()>=3?bands:Relation{};
    }
    static double high(const double* x,int n){
        double e=0;
        for(int i=-n;i<0;i++)e+=sq(x[i]-2*x[i-1]+x[i-2]);
        return e;
    }
    static bool fresh(const Spectrum& sp,const double* x,const Voice& v,Pitch q,double mag,double rotation,double lowest){
        if(lowest>=v.pitch-2||(abs(v.before)>.075&&abs(v.glide)>.045))return false;
        int span=rnd(sp.r*std::ceil(.008*hz(lowest))/hz(lowest));
        if(abs(rotation)<.86&&high(x,span)>1.75*min(high(x-span,span),high(x-2*span,span)))return true;
        if(!v.rel.staggered)return false;
        int n=rnd(clip(2.2*q.p,.01*sp.r,.019*sp.r)),lag=sp.samples(30);
        double prior=0,power=0,old=0,coherent=0;bool valid=false;Z sum;
        int count=0,lines=0;
        for(int h=5;h<=14&&h<=.38*q.p;h++){
            if(!v.rel.has(h)){valid=false;continue;}
            double w=tau*h/q.p;
            auto a=sp.project(x,n,w),b=sp.project(x-lag,n,w);
            double now=2*h*a.amp()/n,before=2*h*b.amp()/n;
            if(min(now,before)<max(.003,.15*mag)){valid=false;continue;}
            double ph=a.phase()-b.phase();
            if(now>.24*before){coherent+=std::cos(ph-w*lag);lines++;}
            if(valid){sum=sum+unit(ph-prior);power+=now*now;old+=before*before;count++;}
            valid=true;prior=ph;
        }
        return (lines>=3&&coherent<.25*lines)||(count>=4&&sum.amp()/count<.62&&power>.06*old);
    }
    static bool formation(const Spectrum& sp,const double* x,Pitch q,double rms,double old){
        if(old<.002||rms>1.8*old)return true;
        int n=rnd(clip(1.8*q.p,.008*sp.r,.016*sp.r)),count=0,strong=0;
        double total=0,excess=0;
        for(int h=1;h<=9&&h<=.38*q.p;h++){
            double w=tau*h/q.p,now=sp.project(x,n,w).amp()/n;
            if(now<.0005)continue;
            double before=.5*(sp.project(x-sp.samples(28),n,w).amp()+sp.project(x-sp.samples(48),n,w).amp())/n;
            count++;strong+=now>1.6*before;
            total+=now;excess+=max(0.,now-before);
        }
        return strong>=2||(strong==1&&(count<3||excess>.25*total||q.err<.015));
    }
    static bool excited(const Spectrum& sp,const double* x,Voice& v,double p,Tick u,bool probe){
        int step=sp.samples(probe?6:8),n=rnd(clip(1.7*p,.008*sp.r,.016*sp.r));
        int lines=0,returning=0,changed=0,stable=0;
        double error=0,amplitude=0;
        for(int h=4;h<=14&&h<=.38*p;h++){
            if(v.rel.staggered&&!v.rel.has(h))continue;
            Z z[4];for(int i=0;i<4;i++)z[i]=sp.project(x-i*step,n,tau*h/p)*(1./n);
            double now=z[0].amp(),before=z[3].amp();
            if(now*h>.004&&before<.16*now)returning++;
            if(min(now,before)*h<.0015)continue;
            double jump=0,level=0,turn=0;
            for(int i=1;i<=2;i++){
                Z a=z[i-1]*z[i+1],b=z[i]*z[i];
                double left=a.amp(),right=z[i].power(),norm=left+right+1e-14;
                jump=max(jump,(a-b).amp()/norm);level=max(level,abs(left-right)/norm);
                turn=max(turn,std::sqrt(max(0.,2*(left*right-a.dot(b))))/norm);
            }
            error+=jump;amplitude+=level;
            if(jump>.4&&turn>.18&&level>.12)changed++;
            if(now>.23*before&&now*h>.004)stable++;
            if(++lines==6)break;
        }
        double score=error/max(lines,1);
        if(!probe)return returning>=3||(lines>=3&&score>.35&&amplitude>.18*lines);
        bool survives=lines>=3&&stable>=.7*lines;
        double prior=v.rough<0?score:v.rough;
        v.rough=prior+.125*(score-prior);
        bool pass=survives&&changed>=.6*lines&&score>.48&&amplitude>.26*lines&&score>prior+.24;
        bool pending=u-v.pending<=.02*sp.r;
        v.pending=pass&&!pending?u:never;
        return pending&&survives;
    }
};
} // namespace pitch
