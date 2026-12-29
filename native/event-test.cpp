// Windows local black-box VST3 test. One fresh instance per take.
// Float32 mono on stdin, captured events on stdout. No devices or editor.
#include "vst-test-module.hpp"
#include <thread>

// Optional high-resolution clock for the paired, paced comparison. Host-only.
// One row per callback. Late is the delay between the ideal collection time of
// the LAST input sample and the start of process(). No synthesized timestamps
// inside the plugin. Offset-stamped events stay in their original order.
struct Timing { int64 end,lateNs,processNs; };
struct Received { int start,end; Event data; };
struct Timer {
    HANDLE handle = CreateWaitableTimerExW(nullptr,nullptr,
        CREATE_WAITABLE_TIMER_HIGH_RESOLUTION,TIMER_ALL_ACCESS);
    ~Timer(){ if(handle) CloseHandle(handle); }
    using Clock=std::chrono::steady_clock;
    void wait(Clock::time_point due) {
        auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(due-Clock::now()).count();
        if(handle&&ns>400000){
            LARGE_INTEGER d{};d.QuadPart=-(ns-300000)/100;
            if(SetWaitableTimer(handle,&d,0,nullptr,nullptr,FALSE))
                WaitForSingleObject(handle,100);
        }
        while(Clock::now()<due)std::this_thread::yield();
    }
};
static void emit(const Received& row){
    auto& e=row.data;
    int ch=-1,val=-1,arg=0,id=-1;
    double extra=0;
    if(e.type==Event::kNoteOnEvent){
        auto& v=e.noteOn;ch=v.channel;val=v.pitch;arg=int(std::round(127*v.velocity));id=v.noteId;extra=v.tuning;
    }else if(e.type==Event::kNoteOffEvent){
        auto& v=e.noteOff;ch=v.channel;val=v.pitch;id=v.noteId;extra=v.tuning;
    }else if(e.type==Event::kLegacyMIDICCOutEvent){
        auto& v=e.midiCCOut;ch=v.channel;val=v.controlNumber;arg=v.value;extra=v.value2;
    }else if(e.type==Event::kNoteExpressionValueEvent){
        id=e.noteExpressionValue.noteId;val=int(e.noteExpressionValue.typeId);extra=e.noteExpressionValue.value;
    }
    std::printf("%d,%d,%d,%d,%d,%d,%d,%d,%.10g\n",
        row.start+e.sampleOffset,row.end,e.busIndex,int(e.type),ch+1,val,arg,id,extra);
}
// Local opaque state, loaded only through the public component API.
struct Snapshot final : IBStream {
    std::vector<char> bytes;
    int64 at=0;
    tresult PLUGIN_API queryInterface(const TUID id,void** p) override{
        *p=nullptr;
        if(!equal(id,FUnknown_iid)&&!equal(id,IBStream_iid))return kNoInterface;
        *p=static_cast<IBStream*>(this);return kResultOk;
    }
    uint32 PLUGIN_API addRef() override{return 1;}
    uint32 PLUGIN_API release() override{return 1;}
    tresult PLUGIN_API write(void* x,int32 n,int32* done) override{
        if(n<0||at+n>64*1024*1024)return kInvalidArgument;
        if(at+n>int64(bytes.size()))bytes.resize(at+n);
        if(n)std::memcpy(bytes.data()+at,x,n);
        at+=n;if(done)*done=n;return kResultOk;
    }
    tresult PLUGIN_API read(void* x,int32 n,int32* done) override{
        if(n<0)return kInvalidArgument;
        int count=int(std::min<int64>(n,int64(bytes.size())-at));
        if(count)std::memcpy(x,bytes.data()+at,count);
        at+=count;if(done)*done=count;return count||!n?kResultOk:kResultFalse;
    }
    tresult PLUGIN_API seek(int64 d,int32 mode,int64* done) override{
        int64 base=mode==kIBSeekSet?0:mode==kIBSeekCur?at:int64(bytes.size());
        if(d< -base||d>int64(bytes.size())-base)return kInvalidArgument;
        at=base+d;if(done)*done=at;return kResultOk;
    }
    tresult PLUGIN_API tell(int64* p) override{*p=at;return kResultOk;}
};
static bool finished=false;
static LRESULT CALLBACK panelProc(HWND w,UINT msg,WPARAM wp,LPARAM lp){
    if(msg==WM_CLOSE){finished=true;return 0;}
    return DefWindowProcW(w,msg,wp,lp);
}
static void pump(unsigned ms){
    auto stop=GetTickCount64()+ms;
    do{
        MSG msg{};
        while(PeekMessageW(&msg,nullptr,0,0,PM_REMOVE)){
            TranslateMessage(&msg);DispatchMessageW(&msg);
        }
        if(ms)Sleep(5);
    }while(GetTickCount64()<stop);
}
int main(int argc,char** argv){
    CHECK(argc==4||argc==6);
    bool save=argc==6&&std::strcmp(argv[4],"--save")==0;
    bool load=argc==6&&std::strcmp(argv[4],"--load")==0;
    CHECK(argc==4||save||load);
    const int rate=std::atoi(argv[2]),width=std::atoi(argv[3]);
    CHECK((rate==44100||rate==48000)&&width>=32&&width<=256);
    _setmode(_fileno(stdin),_O_BINARY);
    std::setvbuf(stderr,nullptr,_IONBF,0);
    const bool paced=std::getenv("PME_PACED")!=nullptr;
    const char* timingFile=std::getenv("PME_TIMING");
    CHECK(!timingFile||(!save&&paced&&!std::ifstream(timingFile)));
    std::vector<float> audio;
    std::vector<Timing> timing;
    std::vector<Received> received;
    if(!save){
        float buffer[8192];
        while(size_t n=std::fread(buffer,sizeof(float),8192,stdin)){
            CHECK(audio.size()+n<=size_t(rate)*1200);
            audio.insert(audio.end(),buffer,buffer+n);
        }
        CHECK(!std::ferror(stdin)&&!audio.empty());
        timing.reserve((audio.size()+width-1)/width);
        received.reserve(4096+audio.size()/8);
    }
    Application app;
    Module mod(argv[1]);
    PClassInfo ci{};
    for(int i=0;i<mod.f->countClasses();++i){
        CHECK(mod.f->getClassInfo(i,&ci)==kResultOk);
        if(!std::strcmp(ci.category,kVstAudioEffectClass))break;
    }
    CHECK(!std::strcmp(ci.category,kVstAudioEffectClass));
    std::fprintf(stderr,"effect=%s\n",ci.name);
    void* object=nullptr;
    CHECK(mod.f->createInstance(ci.cid,IComponent_iid,&object)==kResultOk&&object);
    auto* comp=static_cast<IComponent*>(object);
    CHECK(comp->initialize(&app)==kResultOk);
    auto* proc=get<IAudioProcessor>(comp,IAudioProcessor_iid);
    auto* ctl=optional<IEditController>(comp,IEditController_iid);
    bool separate=!ctl;
    if(separate){
        TUID id;CHECK(comp->getControllerClassId(id)==kResultOk);
        CHECK(mod.f->createInstance(id,IEditController_iid,&object)==kResultOk&&object);
        ctl=static_cast<IEditController*>(object);CHECK(ctl->initialize(&app)==kResultOk);
    }
    auto* a=optional<IConnectionPoint>(comp,IConnectionPoint_iid);
    auto* b=optional<IConnectionPoint>(ctl,IConnectionPoint_iid);
    if(a&&b&&separate){a->connect(b);b->connect(a);}
    Snapshot state;
    if(load){
        std::ifstream in(argv[5],std::ios::binary);
        CHECK(in);
        state.bytes.assign(std::istreambuf_iterator<char>(in),{});
        CHECK(!state.bytes.empty()&&comp->setState(&state)==kResultOk);
        if(separate){state.at=0;ctl->setComponentState(&state);}
    }
    std::fprintf(stderr,"parameters=%d\n",int(ctl->getParameterCount()));
    for(int i=0;i<ctl->getParameterCount();i++){
        ParameterInfo pi{};
        if(ctl->getParameterInfo(i,pi)!=kResultOk)continue;
        std::string title;
        for(auto c:pi.title){if(!c)break;title+=c<128?char(c):'?';}
        if(title.find("MIDI CC")!=0)std::fprintf(stderr,"param %u %s %.9g\n",unsigned(pi.id),title.c_str(),ctl->getParamNormalized(pi.id));
    }
    int ni=comp->getBusCount(kAudio,kInput),no=comp->getBusCount(kAudio,kOutput);
    int mi=comp->getBusCount(kEvent,kInput),mo=comp->getBusCount(kEvent,kOutput);
    std::fprintf(stderr,"audio=%d,%d events=%d,%d\n",ni,no,mi,mo);
    CHECK(ni==1&&no==1&&mo>0);
    SpeakerArrangement in=SpeakerArr::kStereo,out=in;
    CHECK(proc->setBusArrangements(&in,1,&out,1)==kResultTrue);
    ProcessSetup setup{kRealtime,kSample32,width,double(rate)};
    CHECK(proc->setupProcessing(setup)==kResultOk);
    CHECK(comp->activateBus(kAudio,kInput,0,true)==kResultOk);
    CHECK(comp->activateBus(kAudio,kOutput,0,true)==kResultOk);
    if(mi)comp->activateBus(kEvent,kInput,0,true);
    CHECK(comp->activateBus(kEvent,kOutput,0,true)==kResultOk);
    CHECK(comp->setActive(true)==kResultOk);
    CHECK(proc->setProcessing(true)==kResultOk);
    pump(450);
    std::fprintf(stderr,"declaredLatency=%u\n",unsigned(proc->getLatencySamples()));
    float left[256],right[256],ol[256],orr[256];
    float* src[]={left,right},*dst[]={ol,orr};
    AudioBusBuffers input{},output{};
    input.numChannels=output.numChannels=2;
    input.channelBuffers32=src;output.channelBuffers32=dst;
    ProcessContext ctx{};
    ctx.sampleRate=rate;ctx.tempo=120;
    ctx.state=ProcessContext::kPlaying|ProcessContext::kTempoValid;
    ProcessData d;
    d.processMode=kRealtime;d.symbolicSampleSize=kSample32;
    d.numInputs=d.numOutputs=1;d.inputs=&input;d.outputs=&output;d.processContext=&ctx;
    Events empty,events;Changes params,updates;
    events.data.reserve(1024);
    d.inputEvents=&empty;d.outputEvents=&events;
    d.inputParameterChanges=&params;d.outputParameterChanges=&updates;
    int pos=0;
    if(save){
        auto* view=ctl->createView(ViewType::kEditor);CHECK(view);
        ViewRect rc{};CHECK(view->getSize(&rc)==kResultOk);
        WNDCLASSW wc{};wc.lpfnWndProc=panelProc;wc.hInstance=GetModuleHandleW(nullptr);
        wc.lpszClassName=L"PMEStateHost";CHECK(RegisterClassW(&wc));
        RECT r{0,0,rc.getWidth(),rc.getHeight()};AdjustWindowRect(&r,WS_OVERLAPPEDWINDOW,false);
        HWND window=CreateWindowW(wc.lpszClassName,L"PME local benchmark - close to capture preset",
            WS_OVERLAPPEDWINDOW,10,10,r.right-r.left,r.bottom-r.top,nullptr,nullptr,wc.hInstance,nullptr);
        CHECK(window&&view->attached(window,kPlatformTypeHWND)==kResultOk);
        ShowWindow(window,SW_SHOW);
        std::fill_n(left,width,0.f);std::fill_n(right,width,0.f);
        d.numSamples=width;ctx.state=0;
        while(!finished){
            events.data.clear();updates.queues.clear();
            CHECK(proc->process(d)==kResultOk);
            pump(10);
        }
        CHECK(comp->getState(&state)==kResultOk&&!state.bytes.empty());
        CHECK(!std::ifstream(argv[5],std::ios::binary));
        std::ofstream outputState(argv[5],std::ios::binary);
        CHECK(outputState.write(state.bytes.data(),state.bytes.size()));
        view->removed();view->release();DestroyWindow(window);
    }
    std::atomic_bool complete=false;
    auto render=[&](){
    using clock=std::chrono::steady_clock;
    Timer timer;
    auto begin=clock::now();
    double worstUs=0,lateUs=0;
    int over=0;
    double outputPower=0;
    while(pos<int(audio.size())){
        int n=std::min(width,int(audio.size())-pos);
        std::copy_n(audio.data()+pos,n,left);
        std::copy_n(left,n,right);std::fill_n(ol,n,0.f);std::fill_n(orr,n,0.f);
        d.numSamples=n;input.silenceFlags=output.silenceFlags=0;
        events.data.clear();updates.queues.clear();
        ctx.projectTimeSamples=pos;
        auto due=begin+std::chrono::nanoseconds((int64(pos+n)*1000000000+rate-1)/rate);
        if(paced)timer.wait(due);
        auto t0=clock::now();
        CHECK(proc->process(d)==kResultOk);
        auto t1=clock::now();
        auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(t1-t0).count();
        auto lag=std::chrono::duration_cast<std::chrono::nanoseconds>(t0-due).count();
        if(timingFile)timing.push_back({pos+n,lag,ns});
        double us=ns*.001;
        worstUs=std::max(worstUs,us);
        if(us>1e6*n/rate)over++;
        if(paced)lateUs=std::max(lateUs,(lag+ns)*.001-1e6*n/rate);
        for(int i=0;i<n;i++)outputPower+=ol[i]*ol[i];
        for(auto& e:events.data){
            CHECK(e.sampleOffset>=0&&e.sampleOffset<n);
            CHECK(received.size()<received.capacity());
            received.push_back({pos,pos+n,e});
        }
        pos+=n;
    }
    std::fprintf(stderr,"power=%.5f\n",outputPower);
    std::fprintf(stderr,"paced=%d worstUs=%.1f over=%d backlogUs=%.1f\n",int(paced),worstUs,over,lateUs);
    complete=true;
    };
    if(!save){
        std::thread worker(render);
        while(!complete)pump(10);
        worker.join();
        if(timingFile){
            std::ofstream outTime(timingFile,std::ios::binary);
            CHECK(outTime.write(reinterpret_cast<const char*>(timing.data()),timing.size()*sizeof(Timing)));
            outTime.close();CHECK(outTime);
        }
        for(auto& row:received)emit(row);
    }
    CHECK(!std::ferror(stdin));
    std::fprintf(stderr,"processed=%d\n",pos);
    proc->setProcessing(false);comp->setActive(false);
    if(a&&b&&separate){a->disconnect(b);b->disconnect(a);}
    if(a)a->release();
    if(b)b->release();
    if(separate)ctl->terminate();
    ctl->release();proc->release();comp->terminate();comp->release();
}
