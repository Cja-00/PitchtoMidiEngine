// Offline listening aid for previously measured deliveries from development DI.
// No detector or physical device. One fresh Surge XT instance for each file.
// Only the optional pad setting changes two parameters, via host automation.
// No preset loads, saves, active projects, setup files or external MIDI ports.
#include "vst-test-module.hpp"

struct Delivery {
    int frame,kind,member,key,value,id;
};
static_assert(sizeof(Delivery)==24);
constexpr int rate=48000, width=64;

static std::string idText(const String128& text){
    std::string s;
    for(auto c:text){
        if(!c)break;
        s.push_back(c<128?static_cast<char>(c):'?');
    }
    return s;
}
static void envelope(IEditController* edit,Changes& changes){
    // Names and display units are checked against the installed receiver.
    // The controller may not mirror the default patch before synchronization.
    struct Control {const char *name,*display;double normalized;};
    for(Control entry:{Control{"A Amp EG Attack","114.6 ms",.375},
                       Control{"A Amp EG Release","353.6 ms",.5}}){
        int found=0;
        for(int j=0;j<edit->getParameterCount();j++){
            ParameterInfo p{};
            if(edit->getParameterInfo(j,p)!=kResultOk||idText(p.title)!=entry.name)continue;
            String128 val{};
            CHECK(edit->getParamStringByValue(p.id,entry.normalized,val)==kResultOk);
            CHECK(idText(val)==entry.display);
            int32 index;
            auto* lane=changes.addParameterData(p.id,index);
            CHECK(lane&&lane->addPoint(0,entry.normalized,index)==kResultOk);
            std::fprintf(stderr,"envelope %s %u %.6f %s\n",entry.name,unsigned(p.id),entry.normalized,entry.display);
            found++;
        }
        CHECK(found==1);
    }
}

int main(int argc,char** argv){
    const bool pad=argc==4&&std::strcmp(argv[3],"--pad")==0;
    CHECK(argc==3||pad);
    _setmode(_fileno(stdin),_O_BINARY);
    int header[3];
    CHECK(std::fread(header,4,3,stdin)==3);
    const auto [frames,lead,count]=header;
    CHECK(frames>0&&frames<rate*300&&lead==59*width&&count>59&&count<1000000);
    std::vector<Delivery> rows(count);
    CHECK(std::fread(rows.data(),sizeof(Delivery),count,stdin)==size_t(count)&&std::fgetc(stdin)==EOF);
    int last=-lead;
    for(const auto& r:rows){
        CHECK(r.frame>=last&&r.frame%width==0&&r.frame<frames&&r.member>=1&&r.member<=9);
        CHECK(r.kind>=0&&r.kind<=3&&r.value>=0&&r.value<=127);
        CHECK(r.key>=0&&r.key<=(r.kind==2?16383:r.kind==3?128:127));
        CHECK(r.frame<0?r.kind==3:r.kind!=3||r.key==128);
        last=r.frame;
    }
    Application app;
    Module synth(argv[1]);
    PClassInfo info{};
    for(int j=0;j<synth.f->countClasses();++j){
        CHECK(synth.f->getClassInfo(j,&info)==kResultOk);
        if(!std::strcmp(info.category,kVstAudioEffectClass))break;
    }
    CHECK(!std::strcmp(info.category,kVstAudioEffectClass));
    void* obj=nullptr;
    CHECK(synth.f->createInstance(info.cid,IComponent_iid,&obj)==kResultOk&&obj);
    auto* c=static_cast<IComponent*>(obj);
    CHECK(c->initialize(&app)==kResultOk);
    auto* proc=get<IAudioProcessor>(c,IAudioProcessor_iid);
    auto* edit=optional<IEditController>(c,IEditController_iid);
    const bool separate=!edit;
    if(separate){
        TUID uid;
        CHECK(c->getControllerClassId(uid)==kResultOk);
        CHECK(synth.f->createInstance(uid,IEditController_iid,&obj)==kResultOk&&obj);
        edit=static_cast<IEditController*>(obj);
        CHECK(edit->initialize(&app)==kResultOk);
    }
    auto* a=optional<IConnectionPoint>(c,IConnectionPoint_iid);
    auto* b=optional<IConnectionPoint>(edit,IConnectionPoint_iid);
    if(separate&&a&&b){a->connect(b);b->connect(a);}
    auto* mapping=get<IMidiMapping>(edit,IMidiMapping_iid);
    const int ni=c->getBusCount(kAudio,kInput),no=c->getBusCount(kAudio,kOutput);
    CHECK(ni>=0&&no>0&&ni+no<=8&&c->getBusCount(kEvent,kInput)>0);
    AudioBusBuffers buses[8]{};
    float audio[8][2][width]{};
    float* channels[8][2]{};
    for(int j=0;j<ni+no;j++){
        BusInfo bus{};
        const int idx=j<ni?j:j-ni,dir=j<ni?kInput:kOutput;
        CHECK(c->getBusInfo(kAudio,dir,idx,bus)==kResultOk&&bus.channelCount==2);
        c->activateBus(kAudio,dir,idx,idx==0);
        channels[j][0]=audio[j][0];channels[j][1]=audio[j][1];
        buses[j].channelBuffers32=channels[j];
        buses[j].numChannels=2;
    }
    c->activateBus(kEvent,kInput,0,true);
    ProcessSetup setup{kRealtime,kSample32,width,double(rate)};
    CHECK(proc->setupProcessing(setup)==kResultOk);
    CHECK(c->setActive(true)==kResultOk&&proc->setProcessing(true)==kResultOk);

    std::vector<float> mono(frames);
    int index=0,ons=0,offs=0,bends=0,setupCC=0,pressure=0,unmapped=0;
    for(int pos=-lead;pos<frames;pos+=width){
        Events events;
        Changes changes;
        if(pad&&pos==-lead)envelope(edit,changes);
        while(index<count&&rows[index].frame==pos){
            const auto r=rows[index++];
            const int ch=r.member-1;
            if(r.kind==0||r.kind==1){
                Event e{};
                if(r.kind==0){
                    e.type=Event::kNoteOnEvent;
                    e.noteOn.channel=ch;e.noteOn.pitch=r.key;e.noteOn.noteId=r.id;
                    e.noteOn.velocity=r.value/127.f;
                    ++ons;
                }else{
                    e.type=Event::kNoteOffEvent;
                    e.noteOff.channel=ch;e.noteOff.pitch=r.key;e.noteOff.noteId=r.id;
                    ++offs;
                }
                CHECK(events.addEvent(e)==kResultOk);
            }else{
                const int ctrl=r.kind==2?int(kPitchBend):r.key;
                ParamID param;
                if(mapping->getMidiControllerAssignment(0,ch,ctrl,param)!=kResultOk){
                    CHECK(ctrl==128);
                    ++unmapped;
                    continue;
                }
                int32 q;
                auto* lane=changes.addParameterData(param,q);
                CHECK(lane->addPoint(0,r.kind==2?r.key/16383.:r.value/127.,q)==kResultOk);
                if(r.kind==2)++bends;
                else if(pos<0)++setupCC;
                else ++pressure;
            }
        }
        ProcessContext ctx{};
        ctx.sampleRate=rate;
        ctx.projectTimeSamples=pos+lead;
        ctx.state=ProcessContext::kPlaying;
        ProcessData d;
        d.symbolicSampleSize=kSample32;d.numSamples=width;
        d.numInputs=ni;d.numOutputs=no;
        d.inputs=ni?buses:nullptr;d.outputs=buses+ni;
        d.inputEvents=&events;d.inputParameterChanges=&changes;d.processContext=&ctx;
        for(auto& buf:buses)buf.silenceFlags=0;
        CHECK(proc->process(d)==kResultOk);
        if(pos>=0)for(int j=0;j<width&&pos+j<frames;j++){
            float y=.5f*(audio[ni][0][j]+audio[ni][1][j]);
            CHECK(std::isfinite(y));
            mono[pos+j]=y;
        }
    }
    CHECK(index==count&&setupCC==59&&ons&&bends);
    std::printf("%d %d %d %d %d %d\n",ons,offs,bends,setupCC,pressure,unmapped);
    proc->setProcessing(false);c->setActive(false);
    if(separate&&a&&b){a->disconnect(b);b->disconnect(a);}
    if(a)a->release();
    if(b)b->release();
    mapping->release();
    if(separate)edit->terminate();
    edit->release();proc->release();c->terminate();c->release();
    CHECK(!std::ifstream(argv[2]));
    std::ofstream out(argv[2],std::ios::binary);
    CHECK(out.write(reinterpret_cast<const char*>(mono.data()),frames*4));
}
