#pragma once
#include "harmonics.hpp"

namespace pitch {
// A bounded complex matching pursuit for unresolved clusters. The 64 ms
// transform is already available for retention. Rotate it to the window
// centre so overlapping sinusoids can be removed with their actual phase.
// All interpolation and leakage coefficients are fixed during prepare().
struct Stack {
    static constexpr int first=35, keys=51, orders=12, bins=PartialFrame::bins;
    struct Atom {
        int bin=0;
        double interpolation[4]{},leakage[8]{};
        Z read(const Z* x)const{
            Z y;
            for(int i=0;i<4;i++)y=y+x[bin+i-1]*interpolation[i];
            return y;
        }
        void remove(Z* x,Z z)const{
            for(int j=0;j<8;j++)x[bin+j-3]=x[bin+j-3]-z*leakage[j];
        }
    };
    Atom atoms[keys][orders]{};
    int count[keys]{};
    Z phase[bins],rest[bins];
    double error=1;
    static double sinc(double x){return abs(x)<1.e-9?1.:std::sin(std::numbers::pi*x)/(std::numbers::pi*x);}
    static double hann(double x){return sinc(x)+.5*(sinc(x-1)+sinc(x+1));}
    void prepare(const PartialFrame& frame){
        double width=(frame.n-1.)/PartialFrame::N;
        for(int i=0;i<bins;i++)phase[i]=unit(std::numbers::pi*i*width);
        for(int k=0;k<keys;k++){
            count[k]=0;
            for(int j=0;j<orders;j++){
                double index=hz(k+first)*(j+1)/frame.binHz;
                if(index>=bins-5)break;
                auto& a=atoms[k][j];
                a.bin=int(index);
                double d=index-a.bin,gain=0;
                for(int i=0;i<8;i++)a.leakage[i]=hann((i-3-d)*width);
                for(int i=0;i<4;i++){
                    double w=1;
                    for(int l=0;l<4;l++)if(l!=i)w*=(1+d-l)/(i-l);
                    a.interpolation[i]=w;gain+=w*a.leakage[i+2];
                }
                for(double& w:a.interpolation)w/=gain;
                count[k]++;
            }
        }
    }
    Z line(const PartialFrame& frame,double f)const{
        auto* data=frame.ago(0);
        double index=f/frame.binHz;
        int k=int(index);
        if(!data||k<1||k+1>=bins)return {};
        double t=index-k;
        return (data->data[k].z*phase[k])*(1-t)+(data->data[k+1].z*phase[k+1])*t;
    }
    int fit(const PartialFrame& frame,Harmonics::Group* result){
        auto* data=frame.ago(0);
        if(!data||frame.top<1.e-9)return 0;
        double inv=1./frame.top;
        for(int i=0;i<bins;i++)rest[i]=data->data[i].z*phase[i]*inv;
        bool occupied[keys]{};
        int n=0;
        for(int pass=0;pass<6;pass++){
            double best=.36,level=0;
            int which=-1;
            for(int k=0;k<keys;k++)if(!occupied[k]){
                double root=atoms[k][0].read(rest).amp();
                if(root<.15)continue;
                double score=std::log(1+5*root);
                for(int j=1;j<count[k];j++)
                    score+=std::log(1+5*(j+1)*atoms[k][j].read(rest).amp());
                score*=std::sqrt(std::sqrt(root))/count[k];
                if(score>best){best=score;which=k;level=root;}
            }
            if(which<0)break;
            auto& g=result[n++];
            g.pitch=g.key=first+which;
            g.root=level*frame.top;g.score=best;g.level=.72*g.root;
            for(int k=max(0,which-1);k<=min(keys-1,which+1);k++)occupied[k]=true;
            for(int j=0;j<count[which];j++){
                auto& part=atoms[which][j];
                Z z=part.read(rest);
                double a=z.amp();
                g.hits+=a*(j+1)>.25*level;
                // Limit each debit. A strong shared line can still belong
                // to a second source. Keep the residual complex-valued.
                part.remove(rest,z*min(1.,level/max(1.e-12,a*(j+1))));
            }
        }
        double before=0,after=0;
        for(int k=3;k<bins;k++){
            before+=data->data[k].power*inv*inv;
            after+=rest[k].power();
        }
        error=after/max(1.e-20,before);
        return n;
    }
};
} // namespace pitch
