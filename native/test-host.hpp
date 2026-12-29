#pragma once
#include "api.hpp"
#include "capture.hpp"
#include <memory>
#include <fstream>
#include <chrono>
#ifdef _WIN32
#include <io.h>
#include <fcntl.h>
#include <windows.h>
#include <psapi.h>
#else
#include <unistd.h>
#endif
#include <vector>
using namespace pme;
#define CHECK(x) do { if(!(x)){std::fprintf(stderr,"failed at %d: %s\n",__LINE__,#x); std::exit(1);} }while(false)
struct Events final : IEventList {
    std::vector<Event> data;
    bool block=false,notesOnly=false;
    int quota=-1;
    tresult PLUGIN_API queryInterface(const TUID,void**) override{return kNoInterface;}
    uint32 PLUGIN_API addRef() override{return 1;}
    uint32 PLUGIN_API release() override{return 1;}
    int32 PLUGIN_API getEventCount() override{return int(data.size());}
    tresult PLUGIN_API getEvent(int32 i,Event& e) override{
        if(unsigned(i)>=data.size())return kInvalidArgument;
        e=data[i];return kResultOk;
    }
    tresult PLUGIN_API addEvent(Event& e) override{
        if(block || (quota>=0 && int(data.size())>=quota) ||
           (notesOnly && e.type!=Event::kNoteOnEvent && e.type!=Event::kNoteOffEvent))return kResultFalse;
        data.push_back(e);return kResultOk;
    }
};
struct State final : IBStream {
    unsigned char data[256];
    int32 size=0;
    tresult PLUGIN_API queryInterface(const TUID,void**) override{return kNoInterface;}
    uint32 PLUGIN_API addRef() override{return 1;}
    uint32 PLUGIN_API release() override{return 1;}
    tresult PLUGIN_API write(void* x,int32 n,int32* done) override{
        CHECK(n>=0&&n<=256);std::memcpy(data,x,n);*done=size=n;return kResultOk;
    }
    tresult PLUGIN_API read(void* x,int32 n,int32* done) override{
        *done=std::min(size,n);std::memcpy(x,data,*done);return kResultOk;
    }
    tresult PLUGIN_API seek(int64,int32,int64*) override{return kNotImplemented;}
    tresult PLUGIN_API tell(int64*) override{return kNotImplemented;}
};
template<class T>T* get(FUnknown* c,const TUID iid){
    void* v=nullptr;CHECK(c->queryInterface(iid,&v)==kResultOk && v);
    return static_cast<T*>(v);
}
struct Host {
    IComponent* comp;
    IAudioProcessor* processor;
    IEditController* ctl;
    Panel* panel;
    int rate,nch;
    Events queue;
    ProcessContext context{};
    float input[2][1024]{},output[2][1024]{};
    float *src[2]={input[0],input[1]},*dst[2]={output[0],output[1]};
    Host(IPluginFactory* f,int r,int n,int encoding,bool mute,int maxBlock=256):rate(r),nch(n){
        PClassInfo info{};
        CHECK(f->getClassInfo(0,&info)==kResultOk&&equal(info.cid,ClassID));
        void* obj=nullptr;
        CHECK(f->createInstance(info.cid,IComponent_iid,&obj)==kResultOk&&obj);
        comp=static_cast<IComponent*>(obj);
        CHECK(comp->initialize(nullptr)==kResultOk);
        processor=get<IAudioProcessor>(comp,IAudioProcessor_iid);
        ctl=get<IEditController>(comp,IEditController_iid);
        panel=get<Panel>(comp,PanelID);
        CHECK(comp->getBusCount(kEvent,kOutput)==1);
        BusInfo bus{};
        CHECK(comp->getBusInfo(kEvent,kOutput,0,bus)==kResultOk&&bus.channelCount==16);
        auto arr=n==1?SpeakerArr::kMono:SpeakerArr::kStereo;
        CHECK(processor->setBusArrangements(&arr,1,&arr,1)==kResultTrue);
        ProcessSetup setup{kRealtime,kSample32,maxBlock,96000.};
        CHECK(processor->setupProcessing(setup)==kResultFalse);
        setup.sampleRate=r;
        CHECK(processor->setupProcessing(setup)==kResultOk);
        CHECK(comp->activateBus(kEvent,kOutput,0,true)==kResultOk);
        State state;
        ctl->setParamNormalized(Encoding,encoding);
        ctl->setParamNormalized(DryMute,mute);
        CHECK(comp->getState(&state)==kResultOk);
        ctl->setParamNormalized(DryMute,!mute);
        CHECK(comp->setState(&state)==kResultOk&&ctl->getParamNormalized(DryMute)==mute);
        --state.size;CHECK(comp->setState(&state)==kResultFalse);
        CHECK(comp->setActive(true)==kResultOk);
        CHECK(processor->setProcessing(true)==kResultOk);
        context.sampleRate=r;
        context.state=ProcessContext::kPlaying;
    }
    uint64 outputSilence=0;
    double process(int n,IParameterChanges* changes=nullptr,uint64 quiet=0,bool inPlace=false){
        CHECK(n>0&&n<=1024);
        ProcessData d;
        AudioBusBuffers in{},out{};
        in.numChannels=out.numChannels=nch;in.channelBuffers32=src;out.channelBuffers32=inPlace?src:dst;
        in.silenceFlags=quiet;d.inputParameterChanges=changes;
        d.symbolicSampleSize=kSample32;d.numSamples=n;d.numInputs=d.numOutputs=1;
        d.inputs=&in;d.outputs=&out;d.outputEvents=&queue;d.processContext=&context;
        queue.data.clear();
        auto start=std::chrono::steady_clock::now();
        CHECK(processor->process(d)==kResultOk);
        double us=std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-start).count();
        outputSilence=out.silenceFlags;
        context.projectTimeSamples+=n;
        int prior=0;
        for(auto& e:queue.data){
            CHECK(e.busIndex==0&&e.sampleOffset>=prior&&e.sampleOffset<n);
            prior=e.sampleOffset;
        }
        return us;
    }
    ~Host(){
        processor->setProcessing(false);comp->setActive(false);
        ctl->release();processor->release();panel->release();comp->terminate();CHECK(comp->release()==0);
    }
};
