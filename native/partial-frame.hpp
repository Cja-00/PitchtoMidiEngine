#pragma once
#include "dsp.hpp"

namespace pitch {
// A trailing view of the quarter-rate mixture. The per-bin prediction uses
// previous completed views. No partials are supplied by the reference side.
struct PartialFrame {
    static constexpr int N=1024, bins=400, limit=64;
    struct Bin { Z z; double power; };
    struct View { Bin data[bins]; Tick end; };
    struct Peak {
        double f,amp,old,change;
        bool fresh()const{return amp>1.75*old;}
    };
    View views[16]{};
    int pos=0,valid=0,n=0;
    Z scratch[N],twiddle[N/2];
    int reverse[N]{};
    double window[N]{};
    Peak lines[limit]{};
    int count=0;
    double rate=0,binHz=0,top=0,total=0,power=0,bright=0,flux=0;
    void reset(){
        pos=valid=count=0;
        top=total=power=bright=flux=0;
    }
    void prepare(double r,int length=32){
        rate=r;binHz=r/N;n=rnd(r*length*.001);
        for(int j=0;j<N/2;j++)twiddle[j]=unit(-tau*j/N);
        for(int j=1;j<N;j++)reverse[j]=(reverse[j/2]>>1)|((j&1)*(N/2));
        for(int j=0;j<n;j++)window[j]=2*(1-std::cos(tau*j/(n-1)))/(n-1);
        reset();
    }
    const View* ago(int back)const{return valid>back?&views[(pos-back)&15]:nullptr;}
    static double before(const View* v,int k){
        if(!v)return 0;
        return std::sqrt(max({v->data[k-1].power,v->data[k].power,v->data[k+1].power}));
    }
    // Predict the complex line at a fixed bin from two earlier observations.
    // The sub-sample phase adjustment accounts for the 44.1 kHz hop pattern.
    static Z forecast(const View* one,const View* two,int k,Tick now,double omega){
        if(!two)return one?one->data[k].z:Z{};
        auto a=one->data[k],b=two->data[k];
        if(b.power<1.e-14)return {};
        auto z=a.z*a.z*b.z.conj()*(1./std::sqrt(a.power*b.power+1.e-32));
        int delta=int((now-one->end)-(one->end-two->end));
        return delta?z*unit(delta*omega):z;
    }
    void analyze(const double* x,Tick end){
        pos=(pos+1)&15;valid=min(valid+1,16);
        auto& view=views[pos];view.end=end;
        std::fill_n(scratch,N,Z{});
        power=bright=flux=0;
        for(int j=0;j<n;j++){
            double y=x[j-n];
            power+=window[j]*y*y*.5;
            scratch[reverse[j]].a=y*window[j];
        }
        for(int w=2;w<=N;w*=2)
            for(int j=0;j<N;j+=w)for(int k=0;k<w/2;k++){
                Z& a=scratch[j+k];Z& b=scratch[j+k+w/2];
                auto v=b*twiddle[k*(N/w)];
                b=a-v;a=a+v;
            }
        count=0;top=total=0;
        const View *one=ago(7),*two=ago(14);
        for(int k=0;k<bins;k++){
            auto& p=view.data[k];p={scratch[k],scratch[k].power()};
            if(k>3)top=max(top,p.power);
            if(k>=80)bright+=p.power;
            if(k>=20&&k%3==0){
                double excess=p.power-2*(one?one->data[k].power:0);
                if(excess>0)flux+=std::sqrt(excess);
            }
        }
        top=std::sqrt(top);
        double floor=sq(max(.00009,top*.004));
        for(int k=3;k<bins-1;k++){
            double a=view.data[k-1].power,b=view.data[k].power,c=view.data[k+1].power;
            if(b<=a||b<c||b<floor)continue;
            double l=std::log(a+1.e-20),m=std::log(b),r=std::log(c+1.e-20);
            double dx=parabola(l,m,r),f=(k+dx)*binHz;
            if(f<45)continue;
            double amp=std::sqrt(b)*std::exp(-.125*dx*(l-r));
            double old=before(one,k);
            Z predicted=forecast(one,two,k,end,tau*f/rate);
            double change=(view.data[k].z-predicted).amp();
            if(count<limit)lines[count++]={f,amp,old,change};
            total+=amp*amp;
        }
    }
    int nearest(double f,double tolerance)const{
        int lo=0,hi=count;
        while(lo<hi){
            int mid=(lo+hi)/2;
            if(lines[mid].f<f)lo=mid+1;else hi=mid;
        }
        if(lo&& (lo==count||f-lines[lo-1].f<lines[lo].f-f))--lo;
        return lo<count&&abs(lines[lo].f-f)<=tolerance?lo:-1;
    }
    double at(double f,int back=0)const{
        int k=rnd(f/binHz);
        return k>=1&&k<bins-1?before(ago(back),k):0;
    }
};
} // namespace pitch
