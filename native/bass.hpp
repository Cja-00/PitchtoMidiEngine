#pragma once
#include "dsp.hpp"
namespace pitch {
// One bank serves predictions while its replacement is fitted six
// harmonics at a time. Time origins are decimated input sample counts.
struct Bank {
    struct Tone {double phase=0,w=0,amp=0,slope=0;};
    Tone tones[37]{};
    Buffer<896> window{};
    Buffer<640> wave{};
    double stretch=0;
    void fit(const double* x,double r,double p,int first,int guard,int stride){
        int n=rnd(min(.072*r,max(.024*r,4*p))),step=rnd(.61*p);
        double mid=(n-1)*.5,base=tau/p;
        if(first==1){
            for(int j=0;j<n;j++)window[j]=2*(1-std::cos(tau*j/(n-1)))/(n-1);
            wave.fill(0);stretch=0;
            for(auto& t:tones)t={};
        }
        for(int h=first;h<=min(36,first+5)&&h<=.39*p;h++){
            double carrier=base*h*std::sqrt(1+stretch*h*h);
            Z d=unit(carrier),a{1,0},now,old;
            for(int j=0;j<n;j++){
                now=now+a*(x[-1-j]*window[j]);
                old=old+a*(x[-1-j-step]*window[j]);a=a*d;
            }
            double amp=now.amp(),past=old.amp();
            if(min(amp,past)<.00009)continue;
            double delta=wrap((now*old.conj()).phase()-carrier*step)/step;
            if(abs(delta)>.49*base)continue;
            double w=carrier+delta;
            if(h>=6)stretch=clip(stretch+.5*((sq(w/(base*h))-1)/(h*h)-stretch),0,.00025);
            double slope=clip(std::log(amp/past)*r/step,-10,1)/r;
            double phase=now.phase()-carrier*mid+w*(1+mid),scale=amp*std::exp(slope*(1+mid));
            tones[h]={phase+w*(guard-1),w,scale*std::exp(slope*(guard-1)),slope};
            a=unit(phase)*scale; d=unit(w)*std::exp(slope);
            for(int i=0;i<guard+stride+3;i++){wave[i]+=a.a;a=a*d;}
        }
    }
    void project(double* y,int n,Tick age,int k=1,bool decay=false,double* basis=nullptr,double extra=0)const{
        std::fill_n(y,n,0.);
        if(basis)std::fill_n(basis,n,0.);
        for(int h=basis?1:k;h<=36;h+=basis?1:k){
            const auto& z=tones[h];
            if(!z.amp)continue;
            Z a=unit(z.phase+z.w*age)*(z.amp*std::exp(age*z.slope));
            Z d=unit(-z.w)*(decay?std::exp(-z.slope):1.);
            for(int i=0;i<n;i++){
                y[i]+=a.a;
                if(basis && h%k==0){y[i]+=extra*a.a;basis[i]+=a.a;}
                a=a*d;
            }
        }
    }
};
struct Bass {
    Bank slots[2];
    int slot=0,part=0,owner=0,prior=0,blocked=0;
    Tick last=never,solo=0,prev=never,anchor=0,handoff=never,until=never,frame=0;
    double reference=0,period=0,relative=1,floor=0,blockedPitch=0,carryFloor=0;
    Buffer<20> errors{};
    Buffer<1024> extra{},basis{};
    bool carried=false;
    int offset=0;
    const Bank& model()const{return slots[1-slot];}
    void reset(){
        owner=prior=blocked=part=slot=0;last=prev=handoff=until=never;relative=1;carried=false;
    }
    bool predict(const Spectrum& sp,const double* x,Tick at,Tick u,const Voice& v,double* y,int width){
        int n=sp.samples(10),stride=sp.samples(12),guard=sp.samples(36),horizon=sp.samples(52);
        double r=sp.r;
        carried=false;
        if(prior!=v.id||at-prev>.003*r){
            solo=at;handoff=never;frame=0;part=0;
            if(owner!=v.id)owner=0;
        }
        prior=v.id;prev=at;
        if(at-solo<.087*r)return false;
        if(v.pitch<33||v.pitch>60||u-v.born<.36*r){owner=part=0;return false;}
        if(at-last>stride+2)owner=0;
        if(!part){anchor=at+n;reference=r/hz(v.pitch);}
        slots[slot].fit(x+(anchor-at)-guard,r,reference,part*6+1,guard,stride);
        if(++part==6){
            part=0;slot=1-slot;last=anchor;owner=v.id;period=reference;
            double loss=0,e=0;
            for(int j=0;j<n;j++){
                double a=x[-1-j-guard+n-(at-last)];
                e+=a*a;loss+=sq(a-model().wave[n-1-j]);
            }
            floor=std::sqrt(loss/n);relative=std::sqrt(loss/(e+1e-15));
        }
        if(owner!=v.id)return false;
        if(at-handoff<=horizon&&relative>.035){
            carried=true;offset=horizon-int(at-handoff);
            std::copy_n(extra.data()+offset,width,y);return true;
        }
        if(relative>.075){errors[frame++%20]=INFINITY;return false;}
        for(int j=0;j<width;j++)y[j]=model().wave[guard-1+at-last-j];
        double power=0,loss=0;
        for(int j=0;j<n;j++){power+=sq(x[-1-j]);loss+=sq(x[-1-j]-y[j]);}
        double sum=0,error=std::sqrt(loss/(power+1e-14));
        int count=int(std::clamp<Tick>(frame-11,0,8));
        for(int j=0;j<count;j++)sum+=errors[(frame-j-12)%20];
        errors[frame++%20]=error;
        return count?(sum/count<.04||error>1.9*sum/count):relative<.026;
    }
    bool support(const Pitch& q,const Amps& amps,double mag,const Voice& v,Tick released,
                 const double* residual,const double* prediction,int width)const{
        if(q.note<v.pitch+4||(!carried&&relative>.035)||q.err>.065||mag<4*(carried?carryFloor:floor)||released>=v.born)return false;
        double top=*std::max_element(amps.begin(),amps.end());
        if(std::count_if(amps.begin(),amps.end(),[&](double a){return a>.11*top;})<3)return false;
        int n=min(width,rnd(1.85*q.p)),rises=0;
        for(int h=2;h<=14&&h<=.37*q.p;h++){
            Z a{1,0},d=unit(tau*h/q.p),p,z;
            for(int i=0;i<n;i++){
                double w=1-std::cos(tau*i/(n-1));
                p=p+a*(w*prediction[i]);z=z+a*(w*residual[-1-i]);a=a*d;
            }
            if(z.amp()>n*.00016&&(p+z).amp()>p.amp()+.42*z.amp())++rises;
        }
        return rises>=2;
    }
    bool explained(const Spectrum& sp,const Pitch& q,const double* residual,Tick at,Tick u,
                   bool advanced,int voiceId,int width){
        if(!advanced)return voiceId==blocked && voiceId!=0 && u<until && abs(q.note-blockedPitch)<.5;
        double ratio=period/q.p;int k=rnd(ratio);
        if(k<2||k>6||abs(ratio/k-1)>.035)return false;
        Buffer<128> buf;int n=sp.samples(10);
        if(carried)std::copy_n(basis.data()+offset,n,buf.data());
        else model().project(buf.data(),n,at-last,k);
        double a=0,b=0,c=0;
        for(int j=0;j<n;j++){double y=residual[-1-j];a+=sq(buf[j]);b+=buf[j]*y;c+=y*y;}
        double corr=b/std::sqrt(a*c+1e-20);
        if(a<=1e-6||abs(corr)<=.88)return false;
        if(!carried&&corr>.97&&relative<.035&&blocked==owner&&u<until&&abs(q.note-blockedPitch)<.5){
            handoff=at;carryFloor=floor;int horizon=sp.samples(52);
            model().project(extra.data(),width+horizon,at-last+horizon,k,true,basis.data(),clip(b/a,0,4));
        }
        blocked=owner;until=u+Tick(std::ceil(.168*sp.r));blockedPitch=q.note;
        return true;
    }
    bool returned(const Spectrum& sp,const double* x,Tick at,Tick u,Voice& v,int bassID)const{
        if(!v.predicted||bassID!=owner||u-v.born<.176*sp.r||at-last>.8*sp.r||relative>.035)return false;
        int n=sp.samples(10);Buffer<128> buf;
        model().project(buf.data(),n,at-last);
        double a=0,b=0;
        for(int i=0;i<n;i++){double z=x[-1-i];a+=z*z;b+=sq(z-buf[i]);}
        v.returns=std::sqrt(b/(a+1e-16))<.15&&std::sqrt(b/n)<.28*v.level?v.returns+1:0;
        return v.returns>=2;
    }
};
} // namespace pitch
