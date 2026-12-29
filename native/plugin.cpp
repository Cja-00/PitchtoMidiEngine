#include "api.hpp"
#include "capture.hpp"
#include <new>
#if defined(_WIN32)
#include <windows.h>
#elif defined(__APPLE__)
#include <CoreFoundation/CoreFoundation.h>
#include "mac-editor.hpp"
#endif

namespace pme {
static_assert(std::atomic<int>::is_always_lock_free);
static_assert(std::atomic<bool>::is_always_lock_free && std::atomic<unsigned>::is_always_lock_free);
#ifdef PME_PHASE6
// Discrete controls. Consume at most one point per parameter per sample.
// Bad offsets, unordered points and duplicates end that queue for this block.
struct Automation {
    struct Lane {
        IParamValueQueue* q=nullptr;
        int32 index=0,count=0,at=0;
        double value=0;
        void advance(int after,int end){
            if(index>=count||q->getPoint(index++,at,value)!=kResultOk||
               at<=after||at>=end||!std::isfinite(value))q=nullptr;
        }
    } lanes[Count]{};
    int next,end;
    explicit Automation(ProcessData& d):next(d.numSamples),end(d.numSamples){
        if(auto* list=d.inputParameterChanges){
            const int n=std::min<int>(list->getParameterCount(),Count);
            for(int i=0;i<n;++i){
                auto* q=list->getParameterData(i);
                if(!q)continue;
                auto id=q->getParameterId();
                if(id>=Count||lanes[id].q)continue;
                auto& l=lanes[id];
                l.q=q;l.count=std::min<int32>(q->getPointCount(),end);
                l.advance(-1,end);
                if(l.q)next=std::min(next,int(l.at));
            }
        }
    }
    void apply(int offset,int* values,std::atomic<int>* controls){
        next=end;
        for(unsigned i=0;i<Count;i++){
            auto& l=lanes[i];
            if(!l.q)continue;
            if(l.at==offset){
                values[i]=plain(i,l.value);
                controls[i]=values[i];
                l.advance(offset,end);
            }
            if(l.q)next=std::min(next,int(l.at));
        }
    }
};
#endif
struct Held {int key=0,id=-1;};
class Plugin final : public IComponent, public IAudioProcessor, public IEditController,
                     public IProcessContextRequirements, public Panel {
    std::atomic<unsigned> refs{1};
    Engine engine;
    Batch pending;
    std::atomic<int> controls[Count];
    std::atomic<unsigned> commands{0};
    std::atomic<bool> dirty{true};
    std::atomic<int> meter{0}, notes[6]{}, rejected{0}, emitted{0}, testing{0}, actualRate{0};
    int last[Count]{}, rate=48000, channels=2, probeAt=-1, cursor=0;
    bool first=true, playing=false, hadTime=false, active=false, busActive=true;
    uint64 nextTime=0;
    double thresholds[spec[Sensitivity].steps+1]{};
    double mix=1.;
    Held held[6];
    int bend[6]{8192,8192,8192,8192,8192,8192};
    bool failed=false;
    IComponentHandler* handler=nullptr;
    int offset=0;
    IEventList* output=nullptr;

    bool send(Message m,int format) {
        Event e{};
        e.busIndex=0;
        e.sampleOffset=offset;
        e.flags=Event::kIsLive;
        const int ch=m.channel-1, k=ch-1;
        if(m.kind==On){
            e.type=Event::kNoteOnEvent;
            e.noteOn={int16(ch),int16(m.value),0.f,m.amount/127.f,0,m.id};
        }else if(m.kind==Off){
            e.type=Event::kNoteOffEvent;
            e.noteOff={int16(ch),int16(m.value),0.f,m.id,0.f};
        }else if(m.kind==Bend && format){
            if(held[k].id<0) return true; // defer pre-bend until the note ID exists
            e.type=Event::kNoteExpressionValueEvent;
            e.noteExpressionValue={kTuningTypeID,held[k].id,.5+(m.value-8192)/40960.};
        }else{
            e.type=Event::kLegacyMIDICCOutEvent;
            if(m.kind==Bend)
                e.midiCCOut={kPitchBend,int8(ch),int8(m.value&127),int8(m.value>>7)};
            else e.midiCCOut={uint8(m.value),int8(ch),int8(m.amount),0};
        }
        const bool ok=busActive && output && output->addEvent(e)==kResultOk;
        capture.event(m,ok,format);
        if(!ok){ ++rejected;return false; }
        ++emitted;
        if(m.kind==On) held[k]={m.value,m.id};
        else if(m.kind==Off) held[k]={};
        return true;
    }
    void route(Message m){
        if(failed) return;
        if(m.kind==Control){ send(m,last[Encoding]);return; }
        const int k=m.channel-2;
        if(k<0||k>=6){failed=true;return;}
        if(m.kind==On && held[k].id>=0){failed=true;return;}
        if(m.kind==Off && held[k].id!=m.id){failed=true;return;}
        if(m.kind==Bend) bend[k]=m.value;
        // A host may accept notes but drop pitch. Leave the probe audible
        // and count that loss. A rejected note still needs recovery.
        failed=!send(m,last[Encoding]) && m.kind!=Bend;
        if(!failed && m.kind==On && last[Encoding] && bend[k]!=8192)
            send({Bend,m.channel,bend[k],0,m.id},1);
    }
    void silence(){
        failed=false;
        for(int k=0;k<6;k++){
            if(held[k].id>=0 && !send({Off,k+2,held[k].key,0,held[k].id},last[Encoding])) failed=true;
            if(bend[k]!=8192 && !last[Encoding]) send({Bend,k+2,8192,0,0},0);
            bend[k]=8192;
        }
        probeAt=-1;cursor=0;
        pending.n=0;pending.overflow=false;
        engine.reset();
    }
    void wire(const Wire& w){
        const int ch=1+(w.status&15),key=w.x;
        switch(w.status&240){
            case 176: route({Control,ch,key,w.y,0});break;
            case 224: route({Bend,ch,key+128*w.y,0,0});break;
            case 144: route({On,ch,key,w.y,key});break;
            case 128: route({Off,ch,key,0,key});break;
        }
    }
    void block(ProcessData& d);
    tresult restore(IBStream* s){
        int32 data[Count+1],n=0;
        if(!s||s->read(data,sizeof(data),&n)!=kResultOk||n!=sizeof(data)||data[0]!=StateVersion)return kResultFalse;
        for(unsigned i=0;i<Count;i++) if(data[i+1]<0||data[i+1]>spec[i].steps)return kResultFalse;
        for(unsigned i=0;i<Count;i++)controls[i]=data[i+1];
        dirty=true;
        return kResultOk;
    }
public:
    Capture capture;
    Plugin(){
        for(unsigned i=0;i<Count;i++) controls[i]=last[i]=spec[i].initial;
        for(int i=0;i<=spec[Sensitivity].steps;i++)thresholds[i]=.002*std::pow(10.,(12-i)/20.);
        engine.prepare(rate);
    }
    ~Plugin(){if(handler)handler->release();}
    tresult PLUGIN_API queryInterface(const TUID iid,void** obj) override {
        if(!obj)return kInvalidArgument;
        *obj=nullptr;
        if(equal(iid,FUnknown_iid)||equal(iid,IComponent_iid)||equal(iid,IPluginBase_iid))*obj=static_cast<IComponent*>(this);
        else if(equal(iid,IAudioProcessor_iid))*obj=static_cast<IAudioProcessor*>(this);
        else if(equal(iid,IEditController_iid))*obj=static_cast<IEditController*>(this);
        else if(equal(iid,IProcessContextRequirements_iid))*obj=static_cast<IProcessContextRequirements*>(this);
        else if(equal(iid,PanelID))*obj=static_cast<Panel*>(this);
        else return kNoInterface;
        addRef();return kResultOk;
    }
    uint32 PLUGIN_API addRef() override {return ++refs;}
    uint32 PLUGIN_API release() override {auto n=--refs;if(!n)delete this;return n;}
    tresult PLUGIN_API initialize(FUnknown*) override {return kResultOk;}
    tresult PLUGIN_API terminate() override {setComponentHandler(nullptr);return kResultOk;}
    tresult PLUGIN_API getControllerClassId(TUID) override {return kNotImplemented;}
    tresult PLUGIN_API setIoMode(IoMode) override {return kResultOk;}
    int32 PLUGIN_API getBusCount(MediaType type,BusDirection dir) override {
        return (type==kAudio && (dir==kInput||dir==kOutput))||(type==kEvent&&dir==kOutput);
    }
    tresult PLUGIN_API getBusInfo(MediaType t,BusDirection d,int32 i,BusInfo& info) override {
        if(i!=0||!getBusCount(t,d))return kInvalidArgument;
        info={};info.mediaType=t;info.direction=d;info.busType=kMain;
        info.channelCount=t==kEvent?16:channels;
        info.flags=BusInfo::kDefaultActive;
        wide(info.name,t==kEvent?"MPE Out":d==kInput?"Guitar DI":"Dry");
        return kResultOk;
    }
    tresult PLUGIN_API getRoutingInfo(RoutingInfo& in,RoutingInfo& out) override {
        if(in.mediaType!=kAudio||in.busIndex!=0)return kResultFalse;
        out=in;return kResultTrue;
    }
    tresult PLUGIN_API activateBus(MediaType t,BusDirection d,int32 i,TBool on) override {
        if(i!=0||!getBusCount(t,d))return kInvalidArgument;
        if(t==kEvent){busActive=on;dirty=true;}
        return kResultOk;
    }
    tresult PLUGIN_API setActive(TBool on) override {
        active=on;first=true;dirty=true;
        if(!on)capture.finish();
        return kResultOk;
    }
    tresult PLUGIN_API setState(IBStream* s) override {return restore(s);}
    tresult PLUGIN_API setComponentState(IBStream* s) override {return restore(s);}
    tresult PLUGIN_API getState(IBStream* s) override {
        int32 data[Count+1]={StateVersion},n=0;
        for(unsigned i=0;i<Count;i++)data[i+1]=controls[i];
        return s&&s->write(data,sizeof(data),&n)==kResultOk&&n==sizeof(data)?kResultOk:kResultFalse;
    }
    tresult PLUGIN_API setBusArrangements(SpeakerArrangement* in,int32 ni,SpeakerArrangement* out,int32 no) override {
        if(!in||!out||ni!=1||no!=1||*in!=*out||(*in!=SpeakerArr::kMono && *in!=SpeakerArr::kStereo))return kResultFalse;
        channels=*in==SpeakerArr::kMono?1:2;return kResultTrue;
    }
    tresult PLUGIN_API getBusArrangement(BusDirection d,int32 i,SpeakerArrangement& a) override {
        if(i!=0||!getBusCount(kAudio,d))return kInvalidArgument;
        a=channels==1?SpeakerArr::kMono:SpeakerArr::kStereo;return kResultOk;
    }
    tresult PLUGIN_API canProcessSampleSize(int32 v) override {return v==kSample32?kResultTrue:kResultFalse;}
    uint32 PLUGIN_API getLatencySamples() override {return 0;}
    uint32 PLUGIN_API getTailSamples() override {return uint32(rate*3);}
    uint32 PLUGIN_API getProcessContextRequirements() override {return kNeedTransportState;}
    tresult PLUGIN_API setupProcessing(ProcessSetup& s) override {
        if(s.symbolicSampleSize!=kSample32 || (s.sampleRate!=44100 && s.sampleRate!=48000))return kResultFalse;
        rate=int(s.sampleRate);actualRate=rate;engine.prepare(rate);dirty=true;
        return kResultOk;
    }
    tresult PLUGIN_API setProcessing(TBool on) override {
        dirty=true;hadTime=false;first=true;
        if(!on){capture.finish();commands=0;}
        return kResultOk;
    }
    tresult PLUGIN_API process(ProcessData& d) override;
    int32 PLUGIN_API getParameterCount() override {return Count;}
    tresult PLUGIN_API getParameterInfo(int32 i,ParameterInfo& v) override {
        if(unsigned(i)>=Count)return kInvalidArgument;
        v={}; v.id=i;wide(v.title,spec[i].title);wide(v.shortTitle,spec[i].title);
        v.defaultNormalizedValue=normal(i,spec[i].initial);v.stepCount=spec[i].steps;
        v.flags=ParameterInfo::kCanAutomate|(i==Bypass?ParameterInfo::kIsBypass:0);
        return kResultOk;
    }
    tresult PLUGIN_API getParamStringByValue(ParamID i,ParamValue x,String128 s) override {
        if(i>=Count||!s)return kInvalidArgument;
        char buffer[48];label(buffer,i,plain(i,x));wide(s,buffer);return kResultOk;
    }
    tresult PLUGIN_API getParamValueByString(ParamID i,TChar* s,ParamValue& x) override {
        if(i>=Count||!s)return kInvalidArgument;
        for(int v=0;v<=spec[i].steps;v++){
            char buffer[48];label(buffer,i,v);
            int j=0;while(j<47&&s[j]&&s[j]==buffer[j])++j;
            if(!s[j]&&!buffer[j]){x=normal(i,v);return kResultOk;}
        }
        return kResultFalse;
    }
    ParamValue PLUGIN_API normalizedParamToPlain(ParamID i,ParamValue v) override {return i<Count?plain(i,v):0;}
    ParamValue PLUGIN_API plainParamToNormalized(ParamID i,ParamValue v) override {
        return i<Count && std::isfinite(v)?normal(i,int(std::round(std::clamp(v,0.,double(spec[i].steps))))):0;
    }
    ParamValue PLUGIN_API getParamNormalized(ParamID i) override {return i<Count?normal(i,controls[i]):0;}
    tresult PLUGIN_API setParamNormalized(ParamID i,ParamValue v) override {
        if(i>=Count)return kInvalidArgument;
        controls[i]=plain(i,v);return kResultOk;
    }
    tresult PLUGIN_API setComponentHandler(IComponentHandler* h) override {
        if(h)h->addRef();
        if(handler)handler->release();
        handler=h;return kResultOk;
    }
    IPlugView* PLUGIN_API createView(FIDString name) override;
    void PLUGIN_API action(Action a) override {
        if(a==ClearCapture){
            int frozen=Capture::Frozen;
            capture.state.compare_exchange_strong(frozen,Capture::Idle);
        } else if(a>=PlayProbe && a<=FinishCapture) commands.fetch_or(1u<<a);
    }
    int PLUGIN_API current(int field) override {
        if(field>=0&&field<6)return notes[field];
        switch(field){
            case 6:return meter.exchange(0);
            case 7:return rejected;
            case 8:return emitted;
            case 9:return testing;
            case 10:return actualRate;
            default:return capture.state;
        }
    }
    void edit(unsigned id,int value){
        const double v=normal(id,value);
        if(handler)handler->beginEdit(id);
        setParamNormalized(id,v);
        if(handler){handler->performEdit(id,v);handler->endEdit(id);}
    }
};
tresult PLUGIN_API Plugin::process(ProcessData& d){
    // A parameter flush has no sample stream. v0.1 also quantizes nonempty
    // blocks. In P6 the timed queues are consumed in block() below.
#ifdef PME_PHASE6
    if(!d.numSamples)
#endif
    if(auto* changes=d.inputParameterChanges){
        for(int i=0;i<std::min<int>(changes->getParameterCount(),Count);i++){
            auto* q=changes->getParameterData(i);
            if(!q||q->getParameterId()>=Count||q->getPointCount()<=0)continue;
            int32 t;double v;
            if(q->getPoint(q->getPointCount()-1,t,v)==kResultOk)setParamNormalized(q->getParameterId(),v);
        }
    }
    if(!d.numSamples)return kResultOk;
    if(!active||d.numSamples<0||d.symbolicSampleSize!=kSample32||d.numInputs!=1||d.numOutputs!=1||
       !d.inputs||!d.outputs||d.inputs[0].numChannels!=channels||d.outputs[0].numChannels!=channels||
       !d.inputs[0].channelBuffers32||!d.outputs[0].channelBuffers32)return kResultFalse;
    for(int c=0;c<channels;c++)if(!d.inputs[0].channelBuffers32[c]||!d.outputs[0].channelBuffers32[c])return kResultFalse;
    block(d);
    return kResultOk;
}
void Plugin::block(ProcessData& d){
    offset=0;output=d.outputEvents;
    const auto cmd=commands.exchange(0);
    const bool panic=cmd&(1u<<Panic), probe=!panic && (cmd&(1u<<PlayProbe));
    bool reset=dirty.exchange(false)||panic||failed;
    if(auto* context=d.processContext){
        const bool moving=context->state&ProcessContext::kPlaying;
        reset|=hadTime && playing && (!moving || nextTime!=uint64(context->projectTimeSamples));
        hadTime=true;playing=moving;nextTime=uint64(context->projectTimeSamples)+d.numSamples;
    } else hadTime=false;
    int values[Count];
    for(unsigned i=0;i<Count;i++)values[i]=controls[i];
#ifdef PME_PHASE6
    Automation points(d);
    if(points.next==0)points.apply(0,values,controls);
#endif
    auto changed=[&]{
        return values[Algorithm]!=last[Algorithm]||values[Encoding]!=last[Encoding]||values[Bypass]!=last[Bypass];
    };
    reset|=changed();
    if(reset||probe){
        silence();
        if(reset)capture.finish();
    }
    std::copy_n(values,Count,last);
    if(cmd&(1u<<FinishCapture))capture.finish();
    if(cmd&(1u<<StartCapture))capture.begin(rate,last);
    if(probe&&!last[Bypass]&&!failed){probeAt=0;rejected=0;emitted=0;}
    const Wire* script=rate==48000?probe48000:probe44100;
    // VST3 bridges can group CCs by parameter within a block, destroying
    // the RPN selector/data ordering. Serialize the explicit test setup.
    // Live playing assumes a configured synth, so never inject an unordered
    // setup burst on the first guitar attack or delay that attack.
    bool setupBlock=probeAt>=0 && cursor<179 && script[cursor].d==0;
    if(setupBlock)wire(script[cursor++]);
    double target;
    Options options;
    auto configure=[&]{
        target=last[DryMute]&&!last[Bypass]?0.:1.;
        options.threshold=thresholds[last[Sensitivity]];
        options.grace=last[ReleaseTime]+6;
#ifdef PME_PHASE6
        options.model=last[Algorithm]?Model::Legacy:Model::Coupled;
#else
        options.selective=bool(last[Algorithm]);
#endif
    };
    configure();
    if(first){mix=target;first=false;}
    const double slew=1./(.005*rate);
    auto input=d.inputs[0].channelBuffers32, dry=d.outputs[0].channelBuffers32;
    const auto silent=d.inputs[0].silenceFlags;
    uint64 silentChannels=(1u<<channels)-1;
    double peak=0;
    for(offset=0;offset<d.numSamples;offset++){
#ifdef PME_PHASE6
        if(offset==points.next){
            points.apply(offset,values,controls);
            if(changed()){
                silence();
                capture.finish();
                setupBlock=false;
            }
            std::copy_n(values,Count,last);
            configure();
        }
#endif
        float x[2]{};
        for(int c=0;c<channels;c++)if(!(silent&(1u<<c))){
            float sample=input[c][offset];
            x[c]=std::isfinite(sample)?sample:0.f;
        }
        double y=channels==1?x[0]:.5*(double(x[0])+x[1]);
        if(!std::isfinite(y))y=0.;
        peak=std::max(peak,std::abs(y));
        if(!failed && !panic && !last[Bypass]){
            if(setupBlock){
                if(probeAt<rate/2)++probeAt;
            }else if(probeAt>=0){
                while(cursor<179 && script[cursor].d==probeAt) wire(script[cursor++]);
                if(++probeAt==3*rate){probeAt=-1;engine.reset();}
            }else{
                // Request the sample after the last observation. If it was
                // the last sample of a block, deliver in the next callback.
                for(int j=0;j<pending.n;j++)route(pending.e[j]);
                pending.n=0;
                engine.push(std::clamp(y,-4.,4.),options,pending);
                if(pending.overflow){failed=true;++rejected;}
            }
        }
        capture.sample(float(y));
        mix+=std::clamp(target-mix,-slew,slew);
        for(int c=0;c<channels;c++){
            dry[c][offset]=mix==0?0.f:float(mix*x[c]);
            if(dry[c][offset]!=0)silentChannels&=~(uint64(1)<<c);
        }
    }
    d.outputs[0].silenceFlags=silentChannels;
    if(capture.state==Capture::Recording)capture.progress=capture.frames;
    // Hold a block peak until the editor reads it. Never spin in process().
    int level=int(std::min(1.,peak)*10000);
    if(level>meter.load(std::memory_order_relaxed))meter=level;
    for(int i=0;i<6;i++)notes[i]=held[i].id<0?0:held[i].key;
    testing=probeAt>=0?1:0;output=nullptr;
}

class Factory final : public IPluginFactory2 {
    std::atomic<uint32> refs{1};
public:
    tresult PLUGIN_API queryInterface(const TUID iid,void** p) override {
        if(!p)return kInvalidArgument;
        *p=nullptr;
        if(!equal(iid,FUnknown_iid)&&!equal(iid,IPluginFactory_iid)&&!equal(iid,IPluginFactory2_iid))
            return kNoInterface;
        *p=static_cast<IPluginFactory2*>(this);addRef();return kResultOk;
    }
    uint32 PLUGIN_API addRef() override{return ++refs;}
    uint32 PLUGIN_API release() override{return --refs;}
    tresult PLUGIN_API getFactoryInfo(PFactoryInfo* p) override{
        if(!p)return kInvalidArgument;
        *p=PFactoryInfo("PitchtoMidiEngine","","",PFactoryInfo::kUnicode);return kResultOk;
    }
    int32 PLUGIN_API countClasses() override{return 1;}
    tresult PLUGIN_API getClassInfo(int32 i,PClassInfo* c) override{
        if(i!=0||!c)return kInvalidArgument;
        *c=PClassInfo(ClassID,PClassInfo::kManyInstances,kVstAudioEffectClass,Product);
        return kResultOk;
    }
    tresult PLUGIN_API getClassInfo2(int32 i,PClassInfo2* c) override{
        if(i!=0||!c)return kInvalidArgument;
        *c=PClassInfo2(ClassID,PClassInfo::kManyInstances,kVstAudioEffectClass,Product,0,
                       "Fx|Tools","PitchtoMidiEngine",Version,kVstVersionString);
        return kResultOk;
    }
    tresult PLUGIN_API createInstance(FIDString cid,FIDString iid,void** p) override{
        if(!p)return kInvalidArgument;
        *p=nullptr;if(!equal(cid,ClassID))return kNoInterface;
        Plugin* instance=nullptr;
        try {instance=new Plugin;} catch(...){return kOutOfMemory;}
        const auto result=instance->queryInterface(iid,p);
        instance->release();
        return result;
    }
};
} // namespace pme
#if defined(__APPLE__)
#define PME_EXPORT extern "C" __attribute__((visibility("default")))
// No global resources or bundle handle are needed by this module.
PME_EXPORT bool bundleEntry(CFBundleRef){return true;}
PME_EXPORT bool bundleExit(){return true;}
pme::IPlugView* pme::Plugin::createView(FIDString name){
    if(!name||std::strcmp(name,ViewType::kEditor))return nullptr;
    return makeEditor(*this,*this,capture,[](IEditController& c,unsigned i,int v){
        static_cast<Plugin&>(c).edit(i,v);
    });
}
#else
#define PME_EXPORT extern "C" __declspec(dllexport)
PME_EXPORT bool InitDll(){return true;}
PME_EXPORT bool ExitDll(){return true;}
#include "editor.hpp"
#endif
PME_EXPORT Steinberg::IPluginFactory* PLUGIN_API GetPluginFactory(){
    static pme::Factory f;
    f.addRef();return &f;
}
