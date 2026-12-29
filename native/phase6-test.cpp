// Windows x64 VST3 boundary tests for the isolated P6 identity.
#include "vst-test-module.hpp"
#include <limits>

static void point(Changes& target,ParamID id,int sample,double value){
    int32 i;
    auto* q=target.addParameterData(id,i);
    CHECK(q && q->addPoint(sample,value,i)==kResultOk);
}
static void identity(IPluginFactory* factory){
    const TUID oldID=INLINE_UID(0x533F163D,0xDEEA4F17,0xA23FC378,0xEC2DF28F);
    auto* f=get<IPluginFactory2>(factory,IPluginFactory2_iid);
    PClassInfo2 info;
    CHECK(f->getClassInfo2(0,&info)==kResultOk);
    CHECK(!equal(info.cid,oldID)&&equal(info.cid,ClassID));
    CHECK(!std::strcmp(info.name,"PitchtoMidiEngine P6")&&!std::strcmp(info.version,"0.2.0"));
    void* ptr=nullptr;
    CHECK(f->createInstance(oldID,IComponent_iid,&ptr)!=kResultOk && !ptr);
    f->release();
}
static void states(IPluginFactory* factory,int rate){
    State state;
    int values[Count]={1,1,19,25,1,1};
    {
        Host h(factory,rate,2,0,false);
        CHECK(h.processor->getLatencySamples()==0);
        CHECK(h.ctl->getParameterCount()==Count);
        CHECK(h.processor->canProcessSampleSize(kSample64)==kResultFalse);
        for(unsigned i=0;i<Count;i++){
            ParameterInfo p;CHECK(h.ctl->getParameterInfo(i,p)==kResultOk);
            CHECK(p.id==i && p.defaultNormalizedValue==h.ctl->getParamNormalized(i));
            CHECK(p.stepCount==spec[i].steps);
            CHECK(bool(p.flags&ParameterInfo::kIsBypass)==(i==Bypass));
            for(int v=0;v<=p.stepCount;v++){
                String128 text{};double x=-1;
                CHECK(h.ctl->getParamStringByValue(i,normal(i,v),text)==kResultOk);
                CHECK(h.ctl->getParamValueByString(i,text,x)==kResultOk && x==normal(i,v));
                CHECK(h.ctl->normalizedParamToPlain(i,x)==v&&h.ctl->plainParamToNormalized(i,v)==x);
            }
            h.ctl->setParamNormalized(i,normal(i,values[i]));
        }
        CHECK(h.comp->getState(&state)==kResultOk&&state.size==4*(Count+1));
    }
    Host h(factory,rate,1,0,false);
    CHECK(h.comp->setState(&state)==kResultOk);
    for(unsigned i=0;i<Count;i++)CHECK(h.ctl->getParamNormalized(i)==normal(i,values[i]));
    h.ctl->setParamNormalized(Algorithm,0);
    CHECK(h.ctl->setComponentState(&state)==kResultOk && h.ctl->getParamNormalized(Algorithm)==1.);
    for(unsigned i=0;i<=Count;i++){
        State bad=state;
        int32 invalid=i?10000:0x504d4501;
        std::memcpy(bad.data+4*i,&invalid,4);
        CHECK(h.comp->setState(&bad)==kResultFalse);
        for(unsigned j=0;j<Count;j++)CHECK(h.ctl->getParamNormalized(j)==normal(j,values[j]));
    }
    Changes flush;
    point(flush,Algorithm,0,0);point(flush,Bypass,0,0);point(flush,Encoding,0,0);
    ProcessData empty;empty.numSamples=0;empty.inputParameterChanges=&flush;
    CHECK(h.processor->process(empty)==kResultOk);
    CHECK(!h.ctl->getParamNormalized(Algorithm)&&!h.ctl->getParamNormalized(Bypass));
    CHECK(!h.ctl->getParamNormalized(Encoding)&&h.ctl->getParamNormalized(DryMute)==1.);
    h.process(32);
    CHECK(h.queue.data.empty()&&h.outputSilence==1);
}
static void automation(IPluginFactory* factory,int rate){
    Host h(factory,rate,2,0,false);
    Changes points;
    point(points,DryMute,13,1);point(points,DryMute,78,0);point(points,DryMute,128,1);
    point(points,Sensitivity,2,0);point(points,Sensitivity,51,1);
    point(points,ReleaseTime,255,0);
    point(points,Count+1,0,1);
    for(int i=0;i<256;i++){
        h.input[0][i]=.25f;h.input[1][i]=-.25f;
    }
    double gain=1.,slew=1./(.005*rate);
    for(int run=0;run<2;run++){
        h.process(256,run?nullptr:&points);
        CHECK(h.queue.data.empty()); // anti-phase stereo averages to silence
        for(int i=0;i<256;i++){
            const bool mute=run || (i>=13 && i<78) || i>=128;
            gain+=std::clamp((mute?0.:1.)-gain,-slew,slew);
            CHECK(h.output[0][i]==float(.25*gain) && h.output[1][i]==float(-.25*gain));
        }
    }
    CHECK(h.ctl->getParamNormalized(DryMute)==1.&&h.ctl->getParamNormalized(Sensitivity)==1.);
    CHECK(h.ctl->getParamNormalized(ReleaseTime)==0.);
    h.process(64);CHECK(h.outputSilence==3);
    Changes malformed;
    point(malformed,DryMute,64,0);point(malformed,DryMute,0,0); // past block
    point(malformed,Sensitivity,5,0);point(malformed,Sensitivity,5,1);
    point(malformed,ReleaseTime,0,std::numeric_limits<double>::quiet_NaN());
    h.process(64,&malformed);
    CHECK(h.outputSilence==3&&h.ctl->getParamNormalized(DryMute)==1.);
    CHECK(h.ctl->getParamNormalized(Sensitivity)==0.&&h.ctl->getParamNormalized(ReleaseTime)==0.);
    // A full queue on each sample must remain finite and causal.
    Changes full;
    for(int i=0;i<256;i++)point(full,DryMute,i,i%2);
    h.process(256,&full);
    for(int i=0;i<256;i++)CHECK(h.output[0][i]==(i%2?0.f:float(.25*slew)));
    h.ctl->setParamNormalized(Bypass,1);
    h.process(256);
    CHECK(h.queue.data.empty()&&h.output[0][255]==.25f&&h.output[1][255]==-.25f);
    h.input[0][1]=std::numeric_limits<float>::infinity();
    h.input[0][2]=std::numeric_limits<float>::quiet_NaN();
    h.process(17,nullptr,2,true);
    CHECK(h.outputSilence==2&&h.input[0][0]==.25f&&h.input[0][1]==0.f&&h.input[0][2]==0.f);
    for(int i=0;i<17;i++)CHECK(h.input[1][i]==0.f);
}
static void loadProbe(Host& h){
    h.panel->action(PlayProbe);
    for(int i=0;i<160;i++)h.process(256);
    CHECK(h.panel->current(0)==60&&h.panel->current(1)==64&&h.panel->current(9));
}
static int offs(Host& h,int at){
    int mask=0;
    for(auto& e:h.queue.data){
        CHECK(e.type!=Event::kNoteOnEvent);
        if(e.type!=Event::kNoteOffEvent)continue;
        CHECK(e.sampleOffset==at);
        auto& n=e.noteOff;
        CHECK((n.channel==1&&n.pitch==60)||(n.channel==2&&n.pitch==64));
        CHECK(n.noteId==n.pitch && !(mask&(1<<n.channel)));
        mask|=1<<n.channel;
    }
    return mask;
}
static void cuts(IPluginFactory* factory,int rate){
    for(int id:{int(Algorithm),int(Encoding),int(Bypass)})for(int at:{0,1,64,127}){
        Host h(factory,rate,2,0,false);
        loadProbe(h);
        Changes p;point(p,id,at,1);
        h.process(128,&p);
        CHECK(offs(h,at)==6);
        CHECK(!h.panel->current(0)&&!h.panel->current(1)&&!h.panel->current(9));
        h.process(128);CHECK(h.queue.data.empty());
        h.ctl->setParamNormalized(id,0);
        loadProbe(h);
        h.context.state=0;
        h.process(32);
        CHECK(offs(h,0)==6);
        h.context.state=ProcessContext::kPlaying;h.context.projectTimeSamples=0;
        h.process(32);CHECK(h.queue.data.empty());
    }
    for(int mode=0;mode<7;mode++){
        Host h(factory,rate,1,0,true);
        loadProbe(h);
        if(mode==0){
            // Refuse all events, then accept one at a time.
            h.queue.block=true;h.panel->action(Panic);h.process(64);
            CHECK(h.panel->current(7)>=2&&h.queue.data.empty());
            CHECK(h.panel->current(0)&&h.panel->current(1));
            h.queue.block=false;h.queue.quota=1;
            h.process(64);CHECK(offs(h,0)==2);
            h.queue.quota=-1;
            h.process(64);CHECK(offs(h,0)==4);
        }else{
            if(mode==1){
                h.comp->activateBus(kEvent,kOutput,0,false);h.process(64);
                CHECK(h.queue.data.empty()&&h.panel->current(7)>=2);
                h.comp->activateBus(kEvent,kOutput,0,true);
            }
            if(mode==2){h.processor->setProcessing(false);h.comp->setActive(false);
                        h.comp->setActive(true);h.processor->setProcessing(true);}
            if(mode==3)h.context.projectTimeSamples=0;
            if(mode==4){State s;CHECK(h.comp->getState(&s)==kResultOk);CHECK(h.comp->setState(&s)==kResultOk);}
            if(mode==5){h.panel->action(Panic);h.panel->action(PlayProbe);}
            if(mode==6)h.context.projectTimeSamples+=211;
            h.process(64);CHECK(offs(h,0)==6);
        }
        h.process(64);CHECK(h.queue.data.empty()&&!h.panel->current(9));
        for(int i=0;i<6;i++)CHECK(!h.panel->current(i));
        loadProbe(h);
        h.panel->action(Panic);h.process(64);CHECK(offs(h,0)==6);
    }
}
int main(int argc,char** argv){
    CHECK(argc==2);
    Module plugin(argv[1]);identity(plugin.f);
    for(int rate:{44100,48000}){
        states(plugin.f,rate);automation(plugin.f,rate);cuts(plugin.f,rate);
    }
    std::puts("P6 identity, state, automation, dry, interrupted probe, queue loss and restart passed.");
}
