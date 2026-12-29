#pragma once
#include "bass.hpp"
namespace pitch {
struct PairDecision {
    int id=0;
    bool keep=false,mute=false,strike=false,bassStrike=false,restart=false;
    bool bassPresent=false,blockUpper=false,refresh=false,adjust=false,lowerMute=false;
    double level=0,bassLevel=0,gain=0,delta=0,pitch=0;
};
// A second, mixture-only measurement helps tell subtraction error from
// an upper mute. Only follow bands that were brighter at entry.
struct PartialLife {
    int n=0;
    Tick age=0,absent=0,since=100;
    Tick born=never;
    Buffer<16> pre{},start{},history[8]{};
    struct Stats {int lines=0,down=0,alive=0;double relative=0;bool ended=false;};
    int measure(const double* x,double omega,Buffer<16>& out){
        int count=min(16,int(.38*tau/omega));
        for(int h=0;h<count;h++){
            Z z,a{1,0},d=unit((h+1)*omega);
            for(int j=0;j<n;j++){z=z+a*(x[-1-j]*weights[j]);a=a*d;}
            out[h]=z.amp();
        }
        return count;
    }
    Buffer<420> weights{};
    Stats check(const double* x,double r,const Voice& v,double omega,double period){
        if(born!=v.born){
            n=min(int(std::ceil(.035*r)),rnd(max(.016*r,2.12*period)));
            for(int j=0;j<n;j++)weights[j]=(1-std::cos(tau*j/(n-1)))/(n-1);
            pre.fill(0);start.fill(0);
            measure(x-rnd(.044*r),omega,pre);
            born=v.born;age=absent=0;since=100;
        }
        auto& now=history[age%8];auto& old=history[(age+3)%8];
        int limit=measure(x,tau*hz(v.pitch)/r,now),falls=0;
        Stats s;
        for(int j=0;j<limit;j++){
            if(age<7)start[j]=max(start[j],now[j]);
            if(start[j]<max(.00013,2.35*pre[j]))continue;
            ++s.lines;
            if(now[j]<max(1.28*pre[j],.17*start[j]))s.down++;
            if(now[j]>max(1.65*pre[j],.21*start[j]))s.alive++;
            if(age>=5&&now[j]<.45*old[j])falls++;
            s.relative+=min(1.,now[j]/start[j]);
        }
        s.relative/=max(1,s.lines);
        absent=age>=8&&s.lines>=3&&s.down>=.65*s.lines&&s.relative<.35?absent+1:0;
        since=age>=7&&s.lines>=3&&falls>=.60*s.lines?0:since+1;
        s.ended=absent>=2&&since<=3;age++;
        return s;
    }
};
struct Column {
    Z z[12];Tick at=0;double power=0;
    void measure(const double* residual,int n,double omega,int count,Tick t){
        at=t;power=0;
        for(int h=0;h<count;h++){
            Z sum,a{1,0},d=unit((h+1)*omega);
            for(int j=0;j<n;j++){sum=sum+a*residual[j];a=a*d;}
            z[h]=sum;power+=sum.power();
        }
    }
};
// The selective branch reconstructs the new lower contribution. Predict
// it only over 12 ms, keeping the pre-pick upper as a separate term.
struct Refit {
    Column history[7];
    Buffer<12> phase{},speed{},level{};
    Buffer<10> errors{};
    Tick start=0;
    Tick step=0,votes=0,picks=0;
    double peak=0;
    void freeze(const Column& a,const Column& b,double omega,int count,double r){
        start=b.at;step=votes=picks=0;peak=0;
        for(int h=0;h<count;h++){
            phase[h]=b.z[h].phase();
            double w=omega*(h+1),dt=b.at-a.at,d=phase[h]-a.z[h].phase()-w*dt;
            speed[h]=w+clip(wrap(d)/dt,-tau*10/r,tau*10/r);
            level[h]=min(b.z[h].amp(),1.1*a.z[h].amp());peak=max(peak,level[h]);
        }
    }
    void check(const Column& now,int count,double r,PairDecision& out){
        auto& next=history[step%7];auto& prev=history[(step+4)%7];auto& past=history[(step+1)%7];
        next.at=now.at;
        double age=(now.at-start)/r,loss=0,energy=0,scatter=0,power=0;
        int lines=0,negative=0,aligned=0,change=0;
        for(int h=0;h<count;h++){
            if(level[h]<max(.00032,.1*peak))continue;
            double amp=level[h]*std::exp(-1.8*age);
            Z upper=unit(phase[h]+speed[h]*(now.at-start))*amp;
            next.z[h]=now.z[h]-upper;
            if(step<6)continue;
            double dt=now.at-prev.at,lag=prev.at-past.at;
            double turn=(prev.z[h]*past.z[h].conj()).phase()+speed[h]*(dt-lag);
            double gain=clip(prev.z[h].amp()/(past.z[h].amp()+1e-12),.91,1.02);
            Z diff=next.z[h]-prev.z[h]*(unit(turn)*gain);
            double dot=-diff.dot(upper);
            lines++;loss+=dot;energy+=sq(amp);power+=diff.power();
            scatter+=min(2.,diff.amp()/amp);
            if(diff.power()>.31*sq(amp))change++;
            if(dot>.28*sq(amp))negative++;
            if(diff.power()>.10*sq(amp)&&diff.power()<3*sq(amp)&&dot>.62*amp*diff.amp())aligned++;
        }
        double ratio=loss/(energy+1e-14);
        bool fall=step>=9&&lines>=3&&ratio>.38&&ratio<1.7&&negative>=.52*lines&&aligned>=.46*lines;
        votes=fall?votes+1:0;
        double floor=0;
        if(step>=15)for(int i=4;i<=9;i++)floor+=errors[(step-i)%10]/6;
        double error=errors[step%10]=scatter/max(1,lines);
        bool fresh=step>=15&&lines>=3&&change>=.52*lines&&floor<.36&&error>floor+.45&&
                   error>.75&&(ratio<.48||error>1.18);
        picks=fresh?picks+1:0;step++;
        if(out.bassPresent&&votes>=2)out.mute=true;
        double volume=std::sqrt(.5*power);
        if(out.bassPresent&&!out.mute&&picks==2&&volume>.0018){out.strike=true;out.level=volume;}
    }
};
struct Duet {
    Study study=Study::Original;
    // Over a short interval each band contains a sum of two rotating
    // phasors. Annihilate the lower rotation, then the upper. This avoids
    // dividing by the spacing of nearly coincident partials.
    struct Continuation {
        Column past[11];
        Tick steps=0,losses=0,changes=0;
        Tick picked=never,dipped=never;
        double floor=0,baseline=0;
        void begin(){steps=losses=changes=0;picked=dipped=never;floor=baseline=0;}
        void check(const Column& now,Refit& refit,const Bass& bass,double r,double gain,
                   int count,PairDecision& out,const PartialLife::Stats& partial,Study study){
            const auto& b=past[(steps+6)%11];
            const auto& a=past[(steps+1)%11];
            past[steps%11]=now;
            if(steps==5)baseline=gain;
            if(steps>=6)baseline=.95*baseline+.05*gain;
            bool relative=study==Study::Relative&&baseline>.35;
            if(steps>10&&gain<(relative?.15:.28)*baseline){
                out.lowerMute=true;out.bassPresent=out.mute=false;out.keep=true;return;
            }
            if(relative&&steps>10){
                out.bassPresent=true;
                if(gain<.71*baseline)dipped=now.at;
            }
            if(out.bassPresent){out.keep=true;out.mute=false;}
            if(++steps<11)return;
            if(gain<.71*baseline||now.at-picked<.068*r||now.at-dipped<.044*r){changes=losses=0;return;}
            double dt=now.at-b.at,lag=b.at-a.at,age=(now.at-refit.start)/r;
            double energy=0,error=0,loss=0;
            int used=0,changed=0,aligned=0;
            Z next[12]{};
            for(int h=0;h<count;h++){
                if(refit.level[h]<max(.00019,.105*refit.peak))continue;
                const double w=refit.speed[h];
                if(abs(w*bass.period/tau-rnd(w*bass.period/tau))>.29)continue;
                const int k=std::clamp(rnd(w*bass.period/tau),1,36);
                const auto& tone=bass.model().tones[k];
                double lower=tone.amp?tone.w:tau*k/bass.period;
                auto rotation=[&](double t){return unit(lower*t)*std::exp(-1.7*t/r);};
                Z upper=unit(w*dt)*std::exp(-1.8*dt/r);
                Z projection=b.z[h]*rotation(dt)+(b.z[h]-a.z[h]*rotation(lag))*upper*(dt/lag);
                Z diff=now.z[h]-projection;
                double amp=refit.level[h]*std::exp(-1.8*age);
                Z prior=unit(refit.phase[h]+w*(now.at-refit.start))*amp;
                next[h]=prior+diff;
                double dot=-diff.dot(prior),power=diff.power();
                loss+=dot;energy+=sq(amp);error+=power;
                if(power>.23*sq(amp))changed++;
                if(dot>.4*sq(amp)&&dot>.64*amp*diff.amp())aligned++;
                used++;
            }
            double magnitude=std::sqrt(error/(energy+1e-14)),drop=loss/(energy+1e-14);
            double scatter=std::sqrt(max(0.,sq(magnitude)-sq(drop)));
            bool stable=used>=2&&out.bassPresent&&steps>=15&&floor<.37;
            bool fresh=stable&&magnitude>.70&&scatter>.57&&changed>=.5*used;
            bool mute=stable&&drop>.71&&scatter<.66&&aligned>=.46*used;
            // A phase forecast can drift over a long ring. Check the
            // independent, raw bands before interpreting a loss as a pick.
            losses=mute?losses+1:0;changes=fresh?changes+1:0;
            floor=.92*floor+.08*min(1.,magnitude);
            if(out.bassPresent&&used>=2){
                out.mute=losses>=2||(mute&&magnitude>.91&&scatter<.48);
                if(study>=Study::Verified&&changes>=2&&partial.lines>=1&&partial.down>=.72*partial.lines&&
                   partial.relative<.30)out.mute=true;
                out.keep=!out.mute;
                if(!out.mute&&changes>=2&&error>.000004){
                    out.level=std::sqrt(.5*error);out.strike=true;picked=now.at;
                    refit.peak=0;refit.start=now.at;
                    for(int h=0;h<count;h++){
                        refit.level[h]=next[h].amp();refit.phase[h]=next[h].phase();
                        refit.peak=max(refit.peak,refit.level[h]);
                    }
                }
            }
        }
    } continuation;
    struct Root {int lines=0,turned=0;double error=0,gain=0,volume=0,similarity=0;};
    PairDecision state;
    Voice shadow;
    Tick until=never,last=never,changeAt=never,quiet=never,present=0;
    int owner=0,count=0,n=0;
    Tick step=0,drops=0,turns=0,restart=0;
    bool waiting=false,pending=false,fitted=false;
    double peak=0,priorError=1,base=0,omega=0;
    Buffer<12> transient{};
    Buffer<660> wave{},window{},residual{};
    Column frames[8];
    PartialLife life;
    Refit refit;
    void reset(){until=last=life.born=never;owner=shadow.id=0;state={};}
    void resize(int width){
        n=width;
        for(int j=0;j<n;j++)window[j]=(1-std::cos(tau*j/(n-1)))/(n-1);
    }
    Root lower(const double* x,int width,double p,bool fifth)const{
        const double ratio=omega*p/tau;
        bool close=fifth&&ratio>1.4&&ratio<1.6;
        int len=min(width,rnd((close?2.65:2.1)*p));
        double energy=0,power=0,cross=0,error=0;
        Root root;
        for(int h=1;h<=8;h++){
            if(abs(h-ratio*rnd(h/ratio))<(close?.39:.85))continue;
            Z a{1,0},d=unit(tau*h/p),model,obs;
            for(int j=0;j<len;j++){
                double w=(1-std::cos(tau*j/(len-1)))/len;
                model=model+a*(wave[j]*w);obs=obs+a*(x[-1-j]*w);a=a*d;
            }
            double amp=model.amp(),value=obs.amp(),dot=obs.dot(model);
            if(amp<.0008)continue;
            if(value>.36*amp&&dot<.55*amp*value)root.turned++;
            root.lines++;error+=(obs-model).power();energy+=amp*amp;power+=value*value;cross+=dot;
        }
        root.error=std::sqrt(error/(energy+1e-10));root.gain=std::sqrt(power/(energy+1e-10));
        root.volume=std::sqrt(.5*power);root.similarity=cross/std::sqrt(energy*power+1e-16);
        return root;
    }
    PairDecision compare(const double* x,double r,Tick at,Tick u,const Voice& v,const Bass& bass,
                         bool replaced,bool selective){
        auto& s=state;
        s.strike=s.bassStrike=s.restart=s.adjust=s.refresh=s.lowerMute=false;
        if(rnd((u+1)/(.008*r))%2)return s.id==v.id?s:PairDecision{};
        double p=bass.period;
        if(owner!=v.id||at-last>.005*r){
            owner=s.id=v.id;base=v.pitch;omega=tau*hz(base)/r;
            count=min(12,int(.38*tau/omega));
            resize(rnd(clip(2.25*tau/omega,.011*r,.024*r)));
            step=drops=turns=restart=0;peak=0;priorError=1;
            pending=waiting=fitted=false;changeAt=never;present=0;
            // The reference uses +Infinity until the first sharp fall.
            // A pair of losses can confirm a release before one is seen.
            quiet=-never;
            s.mute=s.keep=false;
        }
        last=at;
        Column& now=frames[step%8];auto& prior=frames[(step+6)%8];auto& old=frames[(step+4)%8];
        int width=int(std::ceil(.026*r));
        Tick age=at-bass.last;
        bass.model().project(wave.data(),max(width,n),age,1,true);
        Z a{1,0},d=unit(tau/p),mix,pred;double energy=0;
        for(int j=0;j<min(width,rnd(1.65*p));j++){
            mix=mix+a*x[-1-j];pred=pred+a*wave[j];energy+=sq(x[-1-j]);a=a*d;
        }
        double low=mix.amp()/(pred.amp()+1e-10);
        for(int j=0;j<n;j++)residual[j]=(x[-1-j]-(replaced&&fitted?0:wave[j]))*window[j];
        now.measure(residual.data(),n,omega,count,at);
        s.level=std::sqrt(.5*now.power);peak=max(peak,s.level);
        Root root=lower(x,width,p,selective);
        auto partial=life.check(x,r,v,omega,p);
        if(replaced){
            s.bassPresent=selective&&root.lines>=2&&root.gain>.29;
            s.blockUpper=true;
            s.keep=partial.lines>=3&&partial.alive>=.6*partial.lines&&partial.relative>.24;
            s.gain=v.gain;s.mute=partial.ended;
            if(fitted){
                if(study!=Study::Original)
                    continuation.check(now,refit,bass,r,root.gain,count,s,partial,study);
                else refit.check(now,count,r,s);
            }
            s.refresh=selective&&s.bassPresent&&s.mute;
            return s;
        }
        double scatter=0,shift=0,mass=0;
        int active=0,falls=0,broken=0,coherent=0;
        if(step>=4)for(int h=0;h<count;h++){
            double w=omega*(h+1),amp=now.z[h].amp(),before=old.z[h].amp(),prev=prior.z[h].amp();
            if(before<max(.00022,.08*std::sqrt(old.power)))continue;
            ++active;if(amp<.42*before)falls++;
            double dt=at-prior.at,lag=prior.at-old.at;
            double ph=(prior.z[h]*old.z[h].conj()).phase()+w*(dt-lag);
            double gain=clip(prev/before,.8,1.1);
            double error=(now.z[h]-(prior.z[h]*unit(ph))*gain).amp()/(amp+prev*gain+1e-12);
            scatter+=error;
            if(error>.38&&amp>.26*before)broken++;
            if(h<4&&amp>.25*before&&error<.25){
                double turn=(now.z[h]*prior.z[h].conj()).phase()-w*dt;
                shift+=wrap(turn)/(w*dt)*amp*amp;mass+=amp*amp;coherent++;
            }
        }

        if(root.error>.32&&priorError<.32&&step>=6)changeAt=at;
        bool altered=root.error>.31&&at-changeAt<.032*r;
        if(altered||root.error>.44){
            bool launch=root.turned>=.32*root.lines&&root.gain>.4&&(root.similarity<.62||root.error>.86);
            // An upper mute also changes the root projections. Require
            // both a fundamental rise and a surviving upper for early entry.
            bool support=study<Study::Verified||(low>1.12&&s.level>.15*peak);
            if(study>=Study::Earlier&&support&&root.turned>=1&&root.gain>1.08&&root.error>.56)launch=true;
            turns=altered&&root.lines>=2&&launch?turns+1:0;
            s.bassStrike=turns==2;
            if(s.bassStrike&&selective&&step>=7){
                bool extended=study!=Study::Original;
                resize(rnd(extended?clip(2*p,.016*r,.034*r):clip(3.25*p,.025*r,.055*r)));
                continuation.begin();
                Column pre[2];
                for(int i=0;i<2;i++){
                    int lag=rnd((extended&&!i?.056:.042-.012*i)*r);
                    bass.model().project(wave.data(),n,age-lag,1,true);
                    for(int j=0;j<n;j++)residual[j]=(x[-1-j-lag]-wave[j])*window[j];
                    pre[i].measure(residual.data(),n,omega,count,at-lag);
                }
                refit.freeze(pre[0],pre[1],omega,count,r);fitted=true;
            }
            s.bassLevel=root.volume;pending=false;
        }
        priorError=root.error;
        if(selective&&omega*p/tau>1.4&&omega*p/tau<1.6&&root.similarity>.72&&
           root.gain>.57&&root.gain<1.48&&!s.bassStrike)root=lower(x,width,p,false);
        s.bassPresent=root.lines>=2&&root.gain>.19&&root.similarity>.84;
        if(root.error>.57&&root.gain>.3)present=at;
        s.blockUpper=at-present<.06*r||root.error>.24;
        double ratio=step>=4?std::sqrt(now.power/(old.power+1e-14)):1;
        double ageMs=(u-v.onset())*250./r;
        bool stable=low>.5&&low<1.65&&energy>1e-8;
        bool decay=active>=3&&falls>=.6*active&&ratio<.48;
        double strength=scatter/max(1,active),baseline=0;
        if(step>=9)for(int j=4;j<=8;j++)baseline+=.2*transient[(step-j)%12];
        transient[step%12]=strength;
        bool sudden=step>=12&&baseline<.26&&strength>baseline+.22&&broken>=.32*active&&active>=3;
        bool lost=active>=3&&ratio<.58&&s.level<.42*peak&&falls>=.35*active;
        drops=stable&&ageMs>=34&&(decay||lost)?drops+1:0;
        s.mute=drops>=2;
        bool carry=step<4&&v.struck!=never;
        s.keep=stable&&s.level>.20*peak&&(active>=3||carry)&&!decay;
        s.gain=s.level/max(.0001,v.level);
        if(s.keep&&coherent>=2){
            double note=base+12*std::log2(clip(1+shift/mass,.85,1.16));
            s.delta=clip(.45*(note-v.pitch),-.08,.08);s.adjust=true;
        }
        if(ageMs>=44&&stable){
            s.strike=pending&&ratio>.26&&s.level>.17*peak&&!decay&&!lost&&low>.76&&low<1.25&&s.level>.0018;
            pending=sudden&&ratio>.36;
        }else pending=false;
        if(root.error>.31){s.strike=s.mute=s.adjust=false;s.gain=v.gain;}
        if(s.blockUpper){s.strike=false;s.keep=root.gain>.1;}
        if(stable&&!s.blockUpper&&step>=4){
            if(std::sqrt(now.power/(prior.power+1e-15))<.50||ratio<.27)quiet=at;
            s.mute=s.mute&&at-quiet<.012*r;
            if(!s.mute&&s.level>.10*peak&&strength<.24&&coherent>=2)s.keep=true;
        }
        if(baseline>.23||root.error>.23){
            s.keep=at-changeAt<.065*r&&root.gain>.13&&root.similarity>.72;s.adjust=false;
        }
        if(root.gain>.25&&root.similarity>.91&&root.error>.3)s.strike=s.mute=false;
        if(carry)s.keep=true;
        if(s.bassStrike&&fitted&&study!=Study::Original){s.keep=true;s.mute=false;s.gain=v.gain;}
        if(ageMs>=31){
            if(partial.lines>=3&&root.gain>.32&&partial.ended){
                s.mute=true;s.keep=s.strike=false;
            }
            if((partial.down>=.55*partial.lines&&partial.lines>=3)||(baseline>.16&&ratio<.88))s.strike=false;
            if(!s.blockUpper){
                if(partial.alive>=3&&partial.alive>.6*partial.lines&&partial.relative>.26)s.mute=false;
                if(strength<.2&&s.level>.14*peak&&coherent>=2&&root.error<.15){
                    s.keep=true;if(ratio>.32)s.mute=false;
                }
            }
        }
        if(!s.blockUpper&&partial.lines>=3&&ageMs>=32){
            if(partial.alive>=.55*partial.lines&&partial.relative>.24&&ratio>.30&&root.error<.16){
                s.keep=true;s.mute=false;
            }
            if(partial.ended){s.mute=true;s.strike=s.keep=false;}
        }
        if(waiting){
            int up=0;
            for(int i=0;i<count;i++)if(now.z[i].amp()>max(.00031,old.z[i].amp()*2.25))up++;
            restart=stable&&root.error<.24&&s.level>.32*peak&&ratio>1.65&&up>=3?restart+1:0;
            s.restart=restart>=2;
        }
        if(s.mute)waiting=true;
        step++;
        return s;
    }
    PairDecision update(const double* x,double r,Tick at,Tick u,Voice* voices,int size,const Bass& bass,bool selective){
        bool dormant=size==1 && at<until && shadow.id;
        if(!dormant&&size!=2){shadow.id=0;return {};}
        auto& upper=dormant?shadow:voices[1];
        auto& low=voices[0];
        bool replaced=size==2&&low.struck>upper.born;
        if(!upper.predicted||(!replaced&&low.id!=bass.owner)||upper.pitch<low.pitch+3||at-bass.last>1.2*r){
            shadow.id=0;return {};
        }
        auto s=compare(x,r,at,u,upper,bass,replaced,selective);
        if(dormant){
            if(!s.restart)return {};
            s.pitch=upper.pitch;shadow.id=0;
        }else{
            if(s.mute)shadow=upper;
            else shadow.id=0;
            until=at+Tick(std::ceil(.084*r));
        }
        return s;
    }
};
} // namespace pitch
