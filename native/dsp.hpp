#pragma once
#include "engine.hpp"
#include <bit>

namespace pitch {
using std::abs;
using std::min;
using std::max;
constexpr double tau=2*std::numbers::pi;
constexpr Tick never=-1000000000000LL;
inline double sq(double x){return x*x;}
inline double clip(double x,double lo,double hi){return std::clamp(x,lo,hi);}
inline int rnd(double x){return int(std::floor(x+.5));}
inline double hz(double x){return 440*std::exp2((x-69)/12);}
inline double midi(double f){return 69+12*std::log2(f/440);}
inline double wrap(double p){return std::atan2(std::sin(p),std::cos(p));}
inline double rms(const double* x,int n){
    double e=0;for(int i=0;i<n;++i)e+=sq(x[i]);return std::sqrt(e/n);
}
inline int word(double pitch,int key){return std::clamp(rnd(8192+(pitch-key)*8192/48),0,16383);}
inline int velocity(double mag){return std::clamp(rnd(127*std::sqrt(mag/.22)),1,127);}
struct Z {
    double a=0,b=0;
    double power()const{return a*a+b*b;}
    double amp()const{return std::sqrt(power());}
    double phase()const{return std::atan2(b,a);}
    Z operator*(Z z)const{return {a*z.a-b*z.b,b*z.a+a*z.b};}
    Z operator*(double m)const{return {a*m,b*m};}
    Z operator+(Z z)const{return {a+z.a,b+z.b};}
    Z operator-(Z z)const{return {a-z.a,b-z.b};}
    Z conj()const{return {a,-b};}
    double dot(Z z)const{return a*z.a+b*z.b;}
};
inline Z unit(double t){return {std::cos(t),std::sin(t)};}
template<int N>using Buffer=std::array<double,N>;
using Shape=Buffer<128>;
using Amps=Buffer<12>;
using Wave=Buffer<384>;
inline double sample(const Shape& shape,double pos){
    const int i=int(std::floor(pos));
    return shape[i&127]+(pos-i)*(shape[(i+1)&127]-shape[i&127]);
}
inline double linear(const double* x,double t){
    const int j=int(std::floor(t));return x[j]+(t-j)*(x[j+1]-x[j]);
}
inline Shape cycle(const double* end,double p){
    Shape s; double mean=0;
    for(int i=0;i<128;i++){s[i]=linear(end,-1-p*(1-i/128.));mean+=s[i];}
    for(double& a:s)a-=mean/128.;
    return s;
}
struct Spectrum {
    double r=0;
    std::array<Z,128> lut;
    // Indexed by exact trailing length. r is one quarter of source rate.
    std::array<Buffer<385>,385> windows;
    int samples(double ms)const{return rnd(r*ms/1000);}
    void prepare(double rate){
        r=rate;
        for(int i=0;i<128;i++)lut[i]=unit(i*tau/128);
        for(int n=2;n<=384;n++)
            for(int j=0;j<n;j++)windows[n][j]=1-std::cos(tau*j/(n-1));
    }
    Z bin(const Shape& s,int h)const{
        Z v;for(int j=0;j<128;j++)v=v+lut[(h*j)&127]*s[j];return v*(1./64);
    }
    Z project(const double* end,int n,double omega)const{
        Z v,d=unit(omega),a{1,0};
        const auto& w=windows[n];
        for(int j=0;j<n;j++){v=v+a*(end[-1-j]*w[j]);a=a*d;}
        return v;
    }
};
struct Relation{
    double k=0;
    unsigned mask=0;
    bool staggered=false;
    bool has(int h)const{return mask&(1u<<h);}
    int count()const{return std::popcount(mask);}
};
struct Voice {
    int id=0,ch=0,key=0,value=0,drop=0,returns=0;
    Tick born=0, struck=never,lost=never,protect=never,retired=never, pending=never;
    double phase=0,gain=1,level=0,pitch=0,attackLevel=0;
    bool dual=false,supported=false,predicted=false;
    Shape shape{};
    Relation rel;
    double glide=0,before=0,rough=-1,initial=-1,prev=0;
    int span=0,pos=0;
    Buffer<16> pitches{};
    struct Bin{double ref=0,prev=0;bool valid=false;} bins[5];
    struct Evidence { Tick at=never; double peak=0; Tick seen=0; bool present=false,single=false,gone=false; } evidence;
    Tick onset()const{return struck==never?born:struck;}
};
struct Pitch {
    double p=0,err=1,note=0;
    int key()const{return rnd(note);}
};
struct Correction{
    double gain=-1,delta=0; bool pitch=false,release=false;
};
inline double parabola(double a,double b,double c){
    double d=a-2*b+c;return clip(.5*(a-c)/(d?d:1),-.5,.5);
}
struct LagSearch {
    int w=0,lo=0,hi=0,width=0;
    double r=0;
    void prepare(double rate){
        r=rate;w=rnd(r*.008);lo=max(3,int(r/hz(99)));hi=int(std::ceil(r/hz(32.4)));width=w+hi+8;
    }
    Pitch find(const double* end)const{
        double y[384],d[256],ref=0;
        for(int i=0;i<hi+w+2;i++)y[i]=end[-1-i]-.5*end[-2-i];
        for(int i=0;i<w;i++)ref+=sq(y[i]);
        if(ref<1e-10)return {};
        double best=1;
        for(int k=lo-1;k<=hi+1;k++){
            double dot=0,e=ref;
            for(int i=0;i<w;i++){double v=y[i+k];dot+=y[i]*v;e+=v*v;}
            d[k]=1-2*dot/e;
            if(k>=lo&&k<=hi)best=min(best,d[k]);
        }
        for(int k=lo;k<=hi;k++){
            if(d[k]>=d[k-1]||d[k]>d[k+1])continue;
            const double shift=parabola(d[k-1],d[k],d[k+1]);
            if(k<=r/180 && d[k]<.32){
                int side=shift<0?-1:1;
                double grad=0,norm=0,base=0,cross=0;
                for(int i=0;i<w;i++){
                    double a=y[i+k],b=y[i+k+side]-a;
                    grad+=(y[i]-a)*b;norm+=b*b;base+=a*a;cross+=a*b;
                }
                double t=clip(grad/(norm?norm:1),0,.5);
                double loss=(d[k]*(ref+base)-2*t*grad+t*t*norm)/(ref+base+2*t*cross+t*t*norm);
                if(loss<=best+.045)return {k+t*side,max(0.,loss),midi(r/(k+t*side))};
            }
            if(d[k]<=best+.045)
                return {k+shift,max(0.,d[k]-.25*shift*(d[k-1]-d[k+1])),midi(r/(k+shift))};
        }
        return {};
    }
};
} // namespace pitch
