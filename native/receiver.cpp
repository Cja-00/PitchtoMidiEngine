// Optional local diagnostic. Load the user's VST3 receiver in this process only.
// No audio driver, virtual MIDI port or host session. Leave startup preset intact.
#include "test-host.hpp"
#include <pluginterfaces/vst/ivsthostapplication.h>
#include <pluginterfaces/vst/ivstmessage.h>
#include <pluginterfaces/vst/ivstnoteexpression.h>
#include <deque>
#include <string>
struct Application final : IHostApplication {
    tresult PLUGIN_API queryInterface(const TUID id,void** p) override {
        *p=nullptr;
        if(!equal(id,FUnknown_iid)&&!equal(id,IHostApplication_iid))return kNoInterface;
        *p=static_cast<IHostApplication*>(this);return kResultOk;
    }
    uint32 PLUGIN_API addRef() override{return 1;}
    uint32 PLUGIN_API release() override{return 1;}
    tresult PLUGIN_API getName(String128 name) override {wide(name,"PitchtoMidiEngine test");return kResultOk;}
    tresult PLUGIN_API createInstance(TUID,TUID,void** p) override{*p=nullptr;return kNotImplemented;}
};
struct Queue final : IParamValueQueue {
    ParamID id;
    std::vector<std::pair<int32,ParamValue>> points;
    tresult PLUGIN_API queryInterface(const TUID,void**) override{return kNoInterface;}
    uint32 PLUGIN_API addRef() override{return 1;}
    uint32 PLUGIN_API release() override{return 1;}
    ParamID PLUGIN_API getParameterId() override{return id;}
    int32 PLUGIN_API getPointCount() override{return int(points.size());}
    tresult PLUGIN_API getPoint(int32 i,int32& u,ParamValue& v) override{
        if(unsigned(i)>=points.size())return kResultFalse;
        u=points[i].first;v=points[i].second;return kResultOk;
    }
    tresult PLUGIN_API addPoint(int32 u,ParamValue v,int32& i) override{
        i=int(points.size());points.emplace_back(u,v);return kResultOk;
    }
};
struct Changes final : IParameterChanges {
    std::deque<Queue> queues;
    tresult PLUGIN_API queryInterface(const TUID,void**) override{return kNoInterface;}
    uint32 PLUGIN_API addRef() override{return 1;}
    uint32 PLUGIN_API release() override{return 1;}
    int32 PLUGIN_API getParameterCount() override{return int(queues.size());}
    IParamValueQueue* PLUGIN_API getParameterData(int32 i) override {
        return unsigned(i)<queues.size()?&queues[i]:nullptr;
    }
    IParamValueQueue* PLUGIN_API addParameterData(const ParamID& id,int32& i) override{
        i=0;
        for(auto& q:queues){if(q.id==id)return &q;i++;}
        queues.emplace_back();queues.back().id=id;
        return &queues.back();
    }
};
template<class T>T* optional(FUnknown* c,const TUID id){
    void* v=nullptr;
    return c->queryInterface(id,&v)==kResultOk?static_cast<T*>(v):nullptr;
}
struct Module {
    HMODULE lib;
    IPluginFactory* f;
    Module(const char* path){
        lib=LoadLibraryA(path);CHECK(lib);
        auto init=reinterpret_cast<bool(*)()>(GetProcAddress(lib,"InitDll"));
        auto factory=reinterpret_cast<IPluginFactory*(*)()>(GetProcAddress(lib,"GetPluginFactory"));
        CHECK(init&&factory&&init());f=factory();CHECK(f);
    }
    ~Module(){
        f->release();
        auto end=reinterpret_cast<bool(*)()>(GetProcAddress(lib,"ExitDll"));
        CHECK(end&&end());FreeLibrary(lib);
    }
};
int main(int argc,char** argv){
    CHECK(argc==7);
    std::setvbuf(stdout,nullptr,_IONBF,0);
    int rate=std::atoi(argv[3]),width=std::atoi(argv[4]),mode=std::atoi(argv[5]);
    CHECK((rate==48000||rate==44100)&&width>=32&&width<=256&&mode>=0&&mode<=4);
    Application app;
    Module source(argv[1]),synth(argv[2]);
    Host sender(source.f,rate,2,mode==1||mode==4,true);
    PClassInfo info{};
    for(int i=0;i<synth.f->countClasses();i++){
        CHECK(synth.f->getClassInfo(i,&info)==kResultOk);
        if(!std::strcmp(info.category,kVstAudioEffectClass))break;
    }
    CHECK(!std::strcmp(info.category,kVstAudioEffectClass));
    std::printf("%s, %d Hz, block %d, mode %d\n",info.name,rate,width,mode);
    void* obj=nullptr;
    CHECK(synth.f->createInstance(info.cid,IComponent_iid,&obj)==kResultOk&&obj);
    auto* c=static_cast<IComponent*>(obj);
    CHECK(c->initialize(&app)==kResultOk);
    auto* processor=get<IAudioProcessor>(c,IAudioProcessor_iid);
    auto* ctl=optional<IEditController>(c,IEditController_iid);
    bool separate=!ctl;
    if(separate){
        TUID id;CHECK(c->getControllerClassId(id)==kResultOk);
        CHECK(synth.f->createInstance(id,IEditController_iid,&obj)==kResultOk&&obj);
        ctl=static_cast<IEditController*>(obj);
        CHECK(ctl->initialize(&app)==kResultOk);
    }
    auto* a=optional<IConnectionPoint>(c,IConnectionPoint_iid);
    auto* b=optional<IConnectionPoint>(ctl,IConnectionPoint_iid);
    if(a&&b&&separate){a->connect(b);b->connect(a);}
    auto* mapping=optional<IMidiMapping>(ctl,IMidiMapping_iid);
    auto* ne=optional<INoteExpressionController>(ctl,INoteExpressionController_iid);
    int tuning=0;
    if(ne)for(int i=0;i<ne->getNoteExpressionCount(0,1);i++){
        NoteExpressionTypeInfo n{};
        if(ne->getNoteExpressionInfo(0,1,i,n)==kResultOk&&n.typeId==kTuningTypeID)tuning++;
    }
    std::printf("MIDI mapping %d, tuning types on channel 2 %d, event inputs %d\n",
        mapping!=nullptr,tuning,int(c->getBusCount(kEvent,kInput)));
    CHECK(c->getBusCount(kEvent,kInput)>0);
    int ni=c->getBusCount(kAudio,kInput),no=c->getBusCount(kAudio,kOutput);
    CHECK(ni<8&&no>0&&no<=8);
    std::vector<AudioBusBuffers> buffers(ni+no);
    float channels[8][2][256]{};
    float* ptr[8][2]{};
    for(int j=0;j<ni+no;j++){
        int idx=j<ni?j:j-ni;
        int dir=j<ni?kInput:kOutput;
        BusInfo bus{};CHECK(c->getBusInfo(kAudio,dir,idx,bus)==kResultOk);
        CHECK(bus.channelCount==2&&j<8);
        c->activateBus(kAudio,dir,idx,idx==0);
        ptr[j][0]=channels[j][0];ptr[j][1]=channels[j][1];
        buffers[j].numChannels=2;buffers[j].channelBuffers32=ptr[j];
    }
    c->activateBus(kEvent,kInput,0,true);
    ProcessSetup setup{kRealtime,kSample32,width,double(rate)};
    CHECK(processor->setupProcessing(setup)==kResultOk);
    CHECK(c->setActive(true)==kResultOk&&processor->setProcessing(true)==kResultOk);
    sender.panel->action(PlayProbe);
    int bends=0,cc=0,unmapped=0,ons=0,offs=0,expr=0;
    std::vector<float> mono;
    std::deque<Event> setupMessages;
    for(int t=0;t<4*rate;t+=width){
        sender.process(width);
        // Recreate the failed one-block setup for comparison. The shipping
        // test button spaces CCs out so host parameter queues preserve order.
        if(mode>=3){
            if(t<47*width){
                CHECK(sender.queue.data.size()==1&&sender.queue.data.front().type==Event::kLegacyMIDICCOutEvent);
                setupMessages.push_back(sender.queue.data.front());
                sender.queue.data.clear();
            }
            if(setupMessages.size()==47){
                CHECK(sender.queue.data.empty());
                sender.queue.data.assign(setupMessages.begin(),setupMessages.end());
                setupMessages.clear();
            }
        }
        Events events;
        Changes changes;
        for(auto& e:sender.queue.data){
            if(e.type!=Event::kLegacyMIDICCOutEvent){
                ons+=e.type==Event::kNoteOnEvent;offs+=e.type==Event::kNoteOffEvent;
                expr+=e.type==Event::kNoteExpressionValueEvent;
                events.addEvent(e);continue;
            }
            if(mode==2)continue; // straight-note control
            auto m=e.midiCCOut;
            ParamID id;
            if(!mapping||mapping->getMidiControllerAssignment(0,m.channel,m.controlNumber,id)!=kResultOk){
                unmapped++;continue;
            }
            bool bend=m.controlNumber==kPitchBend;
            if(bend)bends++;else cc++;
            int32 i;
            auto* queue=changes.addParameterData(id,i);
            queue->addPoint(e.sampleOffset,bend?(m.value+128*m.value2)/16383.:m.value/127.,i);
        }
        ProcessData d;
        d.symbolicSampleSize=kSample32;d.numSamples=width;d.numInputs=ni;d.numOutputs=no;
        d.inputs=ni?buffers.data():nullptr;d.outputs=buffers.data()+ni;
        d.inputEvents=&events;d.inputParameterChanges=&changes;
        ProcessContext ctx{};ctx.sampleRate=rate;ctx.projectTimeSamples=t;ctx.state=ProcessContext::kPlaying;
        d.processContext=&ctx;
        for(auto& buf:buffers)buf.silenceFlags=0;
        CHECK(processor->process(d)==kResultOk);
        for(int j=0;j<width&&t+j<4*rate;j++)
            mono.push_back(.5f*(channels[ni][0][j]+channels[ni][1][j]));
    }
    std::printf("on %d off %d bend %d CC %d expression %d unmapped %d\n",ons,offs,bends,cc,expr,unmapped);
    CHECK(ons==3&&offs==3);
    processor->setProcessing(false);c->setActive(false);
    if(a&&b&&separate){a->disconnect(b);b->disconnect(a);}
    if(a)a->release();
    if(b)b->release();
    if(ne)ne->release();
    if(mapping)mapping->release();
    if(separate)ctl->terminate();
    ctl->release();processor->release();c->terminate();c->release();
    std::ofstream output(argv[6],std::ios::binary);
    CHECK(output.write(reinterpret_cast<char*>(mono.data()),mono.size()*4));
}
