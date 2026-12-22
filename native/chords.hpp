#pragma once
#include "dsp.hpp"
namespace pitch {
// Coincident attacks and ownership. Corresponds to prediction-plus,
// shared and independence in the frozen JS reference.
struct Chords {
    struct Seed { double pitch=0,level=0; Shape shape{}; Relation rel{}; };
    struct Peak {double f,v;};
    struct Candidate {double f=0; unsigned mask=0; int peak[11]{};};
    double last[2]{};
    Tick previous=never;
    Z twiddle[256];
    int reverse[512]{};
    void prepare(){
        for(int j=0;j<256;j++)twiddle[j]=unit(-tau*j/512);
        for(int j=1;j<512;j++)reverse[j]=(reverse[j/2]>>1)|((j&1)*256);
    }
    bool simultaneous(const Spectrum& sp,const double* end,Tick u,Seed* result){
        int n=sp.samples(24);
        Z fft[512]{};
        for(int j=0;j<n;j++)fft[reverse[j]].a=sp.windows[n][j]/(n-1)*end[j-n];
        for(int size=2;size<=512;size*=2)
            for(int j=0;j<512;j+=size)for(int k=0;k<size/2;k++){
                Z& a=fft[j+k]; Z& b=fft[j+k+size/2];
                Z v=b*twiddle[k*(512/size)];
                b=a-v;a=a+v;
            }
        Peak peaks[32];int used=0;
        for(int i=1;i<=254;i++){
            double a=fft[i-1].power(),b=fft[i].power(),c=fft[i+1].power();
            if(b<1e-8||b<=a||b<c)continue;
            double f=(i+parabola(std::log(a+1e-20),std::log(b),std::log(c+1e-20)))*sp.r/512;
            if(f<48)continue;
            double v=2*std::sqrt(b);
            int j=used;
            while(j && peaks[j-1].v<v){if(j<32)peaks[j]=peaks[j-1];--j;}
            if(j<32)peaks[j]={f,v};
            used=min(32,used+1);
        }
        Candidate list[8];int count=0;double total=0;
        for(int i=0;i<used;i++){
            auto root=peaks[i];total+=sq(root.v);
            if(i>=8||root.f<63||root.v<.15*peaks[0].v)continue;
            Candidate item;double mass=0,moment=0;int lines=0;
            for(int h=1;h<=10;h++){
                item.peak[h]=-1;
                for(int j=0;j<used;j++){
                    if(abs(peaks[j].f-root.f*h)>=max(13.,.023*root.f*h))continue;
                    if(peaks[j].v<.04*peaks[0].v)break;
                    if(++lines==2&&h>4){lines=-100;break;}
                    mass+=peaks[j].v*h;moment+=peaks[j].v*peaks[j].f;
                    item.peak[h]=j;item.mask|=1u<<j;break;
                }
            }
            if(lines>=3){item.f=moment/mass;list[count++]=item;}
        }
        double best=.8;int indices[2]{};
        for(int i=0;i<count;i++)for(int j=i+1;j<count;j++){
            auto& a=list[i];auto& b=list[j];
            double ratio=max(a.f,b.f)/min(a.f,b.f);
            if(abs(ratio-rnd(ratio))<.04*ratio || std::popcount(a.mask&~b.mask)<3 || std::popcount(b.mask&~a.mask)<3)continue;
            double energy=0;
            for(int k=0;k<used;k++)if((a.mask|b.mask)&(1u<<k))energy+=sq(peaks[k].v);
            if(energy/total>best){
                best=energy/total;indices[0]=a.f<b.f?i:j;indices[1]=a.f<b.f?j:i;
            }
        }
        if(best==.8){previous=never;return false;}
        bool ok=u-previous<=rnd(.012*sp.r);
        previous=u;
        for(int i=0;i<2;i++){
            double f=list[indices[i]].f;
            ok=ok&&abs(std::log2(f/last[i]))*1200<=35;last[i]=f;
        }
        if(!ok)return false;
        for(int i=0;i<2;i++){
            const auto& q=list[indices[i]];
            auto& seed=result[i];
            for(int h=1;h<=10;h++){
                if(q.peak[h]<0 || (list[indices[1-i]].mask&(1u<<q.peak[h])))continue;
                Z z=sp.project(end,n,tau*q.f*h/sp.r)*(1./(n-1));
                for(int j=0;j<128;j++)seed.shape[j]+=2*(z*sp.lut[(j*h)&127]).a;
                seed.level+=2*z.power();
            }
            seed.level=std::sqrt(seed.level);seed.pitch=midi(q.f);
        }
        return true;
    }

    static double cubic(const double* x,double t){
        int i=int(std::floor(t));double f=t-i;
        return x[i]+f*((x[i+1]-x[i-1])*.5+f*(x[i-1]-2.5*x[i]+2*x[i+1]-.5*x[i+2]+
            f*(1.5*(x[i]-x[i+1])+.5*(x[i+2]-x[i-1]))));
    }
    struct Difference { double loss=1,change=0,unique=0,gain=0; bool valid=false; };
    static Difference inspect(const double* x,double r,double pitch,double age,int k,bool smooth){
        double p=r/hz(pitch),h=p/k,period=smooth?p*max(1,rnd(.018*r/p)):p;
        int n=int(std::floor(min(p*1.4,age-period-h-.0015*r)));
        if(n<max(15.,.2*h)||h<14||n+period*1.015+h>1019)return {};
        double lag=period,gain=1;
        for(int iter=0;iter<3;iter++){
            double aa=0,ab=0,bb=0,ay=0,by=0;
            for(int j=-n;j<0;j++){
                double t=j-lag;
                double y=x[j]-cubic(x,j-h),a=cubic(x,t)-cubic(x,t-h);
                double b=.5*(cubic(x,t-1)-cubic(x,t+1)-cubic(x,t-h-1)+cubic(x,t-h+1));
                aa+=a*a;ab+=a*b;bb+=b*b;ay+=a*y;by+=b*y;
            }
            double d=aa*bb-ab*ab;
            if(d<1e-15)return {};
            gain=clip((bb*ay-ab*by)/d,.82,1.08);
            lag=clip(lag+clip((aa*by-ab*ay)/(gain*d),-1.5,1.5),period*.985,period*1.015);
        }
        double total=0,error=0,raw=0,base=0;
        for(int j=-n;j<0;j++){
            double z=cubic(x,j-h),a=x[j]-gain*cubic(x,j-lag),b=z-gain*cubic(x,j-lag-h);
            error+=sq(a-b);total+=a*a+b*b;raw+=sq(x[j])+sq(z);base+=sq(x[j]-z);
        }
        if(total<1e-12||raw<1e-12)return {};
        return {error/total,std::sqrt(total/raw),std::sqrt(base/raw),gain,true};
    }

    static bool shared(const Spectrum& sp,const double* x,double pitch,const Shape& shape,double age,Seed* out){
        int n=min(48,int(.38*sp.r/hz(pitch)));
        if(n<10)return false;
        Z b[49];double a[50]{},peak=0;
        for(int h=1;h<=n;h++){
            b[h]=sp.bin(shape,h);
            a[h]=b[h].amp()*std::pow(double(h),.85);peak=max(peak,a[h]);
        }
        if(peak<1e-6)return false;
        int choice=0;double best=-1;
        for(int k:{2,3}){
            int low=0,run=0,chain=0,overlap=0,m=0;
            double excess=0,dev=0,logs=0,squares=0,s=0,y=0,ss=0,sy=0,yy=0;
            bool extension=false;
            for(int h=1;h<=n;h++){
                if(h%k){
                    if(h<n&&a[h]>.08*peak)low++;
                    if(a[h]>.05*peak){
                        double t=std::log(double(h)),z=std::log(a[h]);
                        ++m;s+=t;y+=z;ss+=t*t;sy+=t*z;yy+=z*z;
                    }
                    continue;
                }
                double l=a[h-1],r=a[h+1],v=a[h],ref=.5*(l+r);
                extension|=h>3&&v>.07*peak&&max(l,r)<.04*peak;
                if(h==n)continue;
                if(v>max(.048*peak,2.4*max(l,r))){chain=max(chain,++run);excess+=(v-ref)/peak;}
                else run=0;
                if(min(l,r)>.09*peak&&max(l,r)<2*min(l,r)){
                    ++overlap;dev+=(abs(v-ref)-abs(l-r))/peak;
                    double z=std::log((v+.01*peak)/(ref+.01*peak));logs+=z;squares+=z*z;
                }
            }
            double spread=overlap?std::sqrt(max(0.,squares/overlap-sq(logs/overlap))):0;
            double slope=(m*sy-s*y)/max(1e-9,m*ss-s*s);
            double scatter=m>=4?std::sqrt(max(0.,(yy-y*y/m-slope*(sy-s*y/m))/m)):1;
            double irregular=dev/max(1,overlap);
            if(low>=3&&((chain>=3&&(extension||overlap<3||spread>.115))||
                (scatter<.12&&overlap>=3&&spread>.115&&irregular>.035))&&excess+irregular>best){
                choice=k;best=excess+irregular;
            }
        }
        if(!choice){
            best=.12;
            for(int k:{2,3}){
                auto fit=inspect(x,sp.r,pitch,age,k,false);
                if(fit.unique>.25&&fit.change>.006&&fit.loss<best&&fit.gain<=1.005){best=fit.loss;choice=k;}
            }
        }
        if(!choice)return false;
        int k=choice;auto& high=out[1];auto& low=out[0];
        high.rel.k=k;
        for(int h=k;h<n;h+=k){
            double floor=.5*(a[h-1]+a[h+1]),excess=max(0.,1-floor/max(1e-10,a[h]));
            if(a[h]>max(.045*peak,3*max(a[h-1],a[h+1])))high.rel.mask|=1u<<(h/k);
            for(int j=0;j<128;j++)high.shape[j]+=excess*b[h].dot(sp.lut[((h/k)*j)&127]);
        }
        for(int i=0;i<128;i++)low.shape[i]=shape[i]-high.shape[(k*i)&127];
        high.level=rms(high.shape.data(),128); low.level=rms(low.shape.data(),128);
        high.pitch=pitch+12*std::log2(k);low.pitch=pitch;
        return high.level>=.001&&low.level>=.001;
    }

    static Correction track(const Spectrum& sp,const double* x,Voice& v,const Voice* parent,
                            int voices,Tick u,int step,double level){
        double r=sp.r;
        if(v.rel.count()<3){
            auto& ev=v.evidence;
            Buffer<1024> buf;
            if(parent&&u-ev.at>=.02*r){
                for(int j=-1024;j<0;j++)buf[j+1024]=(x[j]+8*x[j-1]+28*x[j-2]+56*x[j-3]+
                    70*x[j-4]+56*x[j-5]+28*x[j-6]+8*x[j-7]+x[j-8])/256;
                x=buf.data()+1024;
                auto d=inspect(x,r,parent->pitch,(u-v.born)/4.,int(v.rel.k),true);
                ev.at=u;
                if(d.valid){
                    if(d.loss<.06&&d.change>.0025&&d.unique>.35){
                        ev.seen++;ev.peak=max(d.change,ev.peak*.985);
                    }
                    ev.present=d.loss<.32&&d.change>.00055&&d.unique>.35;
                    ev.single=d.unique<.18;
                    ev.gone=d.unique>.45&&d.change<min(.003,.15*ev.peak)&&d.loss>.32;
                }
            }
            if(ev.seen<3)return {};
            if(!parent||ev.single){
                v.supported=false;
                if(!parent&&voices>1)return {};
                double p=r/hz(v.pitch),err=0,total=0;
                for(int j=-sp.samples(9);j<0;j++){
                    double y=cubic(x,j-p);err+=sq(x[j]-y);total+=sq(x[j])+y*y;
                }
                if(err>=.12*total)return {};
                return {max({v.gain*.3,.00075/v.level,level/v.level})};
            }
            v.supported=ev.present;
            if(ev.gone)return {0,0,true,true};
            if(v.supported)return {max(.25,v.gain)};
            return {};
        }
        if(!v.span){
            v.span=rnd(r*clip(2*v.rel.k/hz(v.pitch),.012,.032));v.pitches.fill(v.pitch);
        }
        double gains[5]{},changes[5]{};
        int used=0,ng=0,nc=0;
        for(int h=1;h<=24&&used<5;h++){
            if(!v.rel.has(h))continue;
            auto& bin=v.bins[used++];
            double omega=tau*hz(v.pitch)*h/r;
            if(omega>=tau*.45)continue;
            Z z=sp.project(x,v.span,omega)*.5;
            double phase=z.phase()-omega*(v.span-1)/2,amp=z.amp();
            if(u-v.born<.16*r)bin.ref=max(amp,bin.ref);
            double ratio=gains[ng++]=amp/max(bin.ref,1e-8);
            if(bin.valid&&ratio>.06){
                double shift=wrap(phase-bin.prev-omega*step)/(omega*step);
                changes[nc++]=12*std::log2(clip(1+shift,.9,1.1));
            }
            bin.prev=phase;bin.valid=true;
        }
        if(ng<2)return {};
        std::sort(gains,gains+ng);std::sort(changes,changes+nc);
        const double gain=gains[ng/2];
        v.supported=gain>.12;
        if(v.rel.staggered){
            double before=v.pitches[(v.pos+8)%16];
            v.glide=v.pitch-before;v.before=before-v.pitches[v.pos];
            v.pitches[v.pos]=v.pitch;v.pos=(v.pos+1)%16;
        }
        return {gain,nc>=2?clip(.38*changes[nc/2],-.09,.09):0,true};
    }
};
} // namespace pitch
