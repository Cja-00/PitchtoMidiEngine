// Optional local diagnostic. Load the user's VST3 receiver in this process only.
// No audio driver, virtual MIDI port or host session. Leave startup preset intact.
#include "vst-test-module.hpp"
int main(int argc,char** argv){
    CHECK(argc==7||argc==8);
    std::setvbuf(stdout,nullptr,_IONBF,0);
    int rate=std::atoi(argv[3]),width=std::atoi(argv[4]),mode=std::atoi(argv[5]);
    CHECK((rate==48000||rate==44100)&&width>=32&&width<=256&&mode>=0&&mode<=5);
    const bool recorded=mode==5;
    CHECK(recorded==(argc==8));
    std::vector<float> di;
    std::ofstream log;
    if(recorded){
        _setmode(_fileno(stdin),_O_BINARY);
        int frames=0;
        CHECK(std::fread(&frames,4,1,stdin)==1&&frames>0&&frames<=300*rate);
        di.resize(frames);
        CHECK(std::fread(di.data(),4,frames,stdin)==di.size()&&std::fgetc(stdin)==EOF);
        for(auto v:di)CHECK(std::isfinite(v));
        CHECK(!std::ifstream(argv[7]));
        log.open(argv[7]);
        CHECK(log<<"sample,kind,member,keyOrWord,velocity,id,mappedParam\n");
    }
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
    const int setupLength=recorded?47*width:0;
    const int frames=recorded?int(di.size())+2*rate:4*rate;
    mono.reserve(frames);
    for(int t=-setupLength;t<frames;t+=width){
        // Configure the receiver with the probe's serialized RPN prefix
        // only. A seek cancels the probe before any test note can sound.
        if(recorded&&t==0)sender.context.projectTimeSamples+=rate;
        if(recorded&&t>=0)for(int j=0;j<width;j++)
            sender.input[0][j]=sender.input[1][j]=t+j<int(di.size())?di[t+j]:0.f;
        sender.process(width);
        CHECK(sender.outputSilence==3);
        if(recorded)CHECK(sender.panel->current(9)==int(t<0));
        // Recreate the failed one-block setup for comparison. The shipping
        // test button spaces CCs out so host parameter queues preserve order.
        if(mode==3||mode==4){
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
                CHECK(events.addEvent(e)==kResultOk);
                if(recorded){
                    CHECK(t>=0);
                    bool on=e.type==Event::kNoteOnEvent;
                    CHECK(on||e.type==Event::kNoteOffEvent);
                    log<<t+e.sampleOffset<<','<<(on?"on":"off")<<','
                       <<1+(on?e.noteOn.channel:e.noteOff.channel)<<','
                       <<(on?e.noteOn.pitch:e.noteOff.pitch)<<','
                       <<(on?int(std::round(127*e.noteOn.velocity)):0)<<','
                       <<(on?e.noteOn.noteId:e.noteOff.noteId)<<",-1\n";
                }
                continue;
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
            CHECK(queue->addPoint(e.sampleOffset,bend?(m.value+128*m.value2)/16383.:m.value/127.,i)==kResultOk);
            if(recorded){
                CHECK(bend==(t>=0));
                log<<t+e.sampleOffset<<','<<(bend?"bend":"cc")<<','<<1+int(m.channel)<<','
                   <<(bend?m.value+128*m.value2:int(m.controlNumber))<<','
                   <<(bend?0:int(m.value))<<",0,"<<id<<'\n';
            }
        }
        ProcessData d;
        d.symbolicSampleSize=kSample32;d.numSamples=width;d.numInputs=ni;d.numOutputs=no;
        d.inputs=ni?buffers.data():nullptr;d.outputs=buffers.data()+ni;
        d.inputEvents=&events;d.inputParameterChanges=&changes;
        ProcessContext ctx{};ctx.sampleRate=rate;ctx.projectTimeSamples=t+setupLength;ctx.state=ProcessContext::kPlaying;
        d.processContext=&ctx;
        for(auto& buf:buffers)buf.silenceFlags=0;
        CHECK(processor->process(d)==kResultOk);
        if(t>=0)for(int j=0;j<width&&t+j<frames;j++)
            mono.push_back(.5f*(channels[ni][0][j]+channels[ni][1][j]));
    }
    std::printf("on %d off %d bend %d CC %d expression %d unmapped %d\n",ons,offs,bends,cc,expr,unmapped);
    if(recorded){
        log.close();CHECK(log);
        CHECK(ons>0&&offs==ons&&bends>0&&cc==47&&unmapped==0&&!sender.panel->current(7));
    }else CHECK(ons==3&&offs==3);
    processor->setProcessing(false);c->setActive(false);
    if(a&&b&&separate){a->disconnect(b);b->disconnect(a);}
    if(a)a->release();
    if(b)b->release();
    if(ne)ne->release();
    if(mapping)mapping->release();
    if(separate)ctl->terminate();
    ctl->release();processor->release();c->terminate();c->release();
    CHECK(!std::ifstream(argv[6]));
    std::ofstream output(argv[6],std::ios::binary);
    CHECK(output.write(reinterpret_cast<char*>(mono.data()),mono.size()*4));
}
