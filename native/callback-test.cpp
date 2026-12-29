// Private, paced Windows VST3 workload. The clock, wall/cycle counters and
// storage for measurements belong to the host. No device and no GUI.
#include "vst-test-module.hpp"
#include <thread>
#include <cstdint>

using Clock=std::chrono::steady_clock;
using Ns=std::chrono::nanoseconds;
struct Row {
    int64 end=0,late=0,elapsed=0;
    uint64 cycles=0;
    int32 events=0,stage=0;
};
static_assert(sizeof(Row)==40);
struct Snapshot {
    uint64 end,working,high,privateBytes,threadKernel,threadUser;
};
static uint64 convert(FILETIME t){return (uint64(t.dwHighDateTime)<<32)|t.dwLowDateTime;}
static Snapshot memory(uint64 at){
    PROCESS_MEMORY_COUNTERS_EX m{};
    CHECK(GetProcessMemoryInfo(GetCurrentProcess(),reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&m),sizeof(m)));
    FILETIME spawn,exit,k,u;
    CHECK(GetThreadTimes(GetCurrentThread(),&spawn,&exit,&k,&u));
    return {at,m.WorkingSetSize,m.PeakWorkingSetSize,m.PrivateUsage,convert(k),convert(u)};
}
struct Pacer {
    HANDLE timer=CreateWaitableTimerExW(nullptr,nullptr,CREATE_WAITABLE_TIMER_HIGH_RESOLUTION,TIMER_ALL_ACCESS);
    ~Pacer(){if(timer)CloseHandle(timer);}
    void until(Clock::time_point due){
        CHECK(timer);
        auto remaining=std::chrono::duration_cast<Ns>(due-Clock::now()).count();
        if(remaining>400000){
            LARGE_INTEGER d;d.QuadPart=-(remaining-300000)/100;
            CHECK(SetWaitableTimer(timer,&d,0,nullptr,nullptr,FALSE));
            CHECK(WaitForSingleObject(timer,INFINITE)==WAIT_OBJECT_0);
        }
        while(Clock::now()<due)YieldProcessor();
    }
};
struct Schedule {
    int pattern[7]={32,128,64,256,48,96,192};
    int index=0;
    uint32 seed=0x504d4506;
    int next(int width){
        if(width>0)return width;
        if(index==0&&width<0)for(int j=6;j>0;j--){
            seed=seed*1664525u+1013904223u;
            std::swap(pattern[j],pattern[seed%unsigned(j+1)]);
        }
        int result=pattern[index];
        index=(index+1)%7;
        return result;
    }
};
struct WireCheck {
    int ids[6]{},keys[6]{},word[6]={8192,8192,8192,8192,8192,8192};
    int ons=0,offs=0,bends=0,maxVoices=0,maxEvents=0;
    // A repeatability checksum. Full traces are saved separately on the
    // same input by the grid / development hosts.
    uint64 signature=14695981039346656037ull;
    void feed(uint64 value){signature=(signature^value)*1099511628211ull;}
    void accept(const std::vector<Event>& events,int at,int width){
        int prev=0;
        maxEvents=std::max(maxEvents,int(events.size()));
        for(const auto& e:events){
            CHECK(e.busIndex==0&&e.sampleOffset>=prev&&e.sampleOffset<width);
            prev=e.sampleOffset;feed(at+prev);feed(e.type);
            if(e.type==Event::kNoteOnEvent){
                const auto& n=e.noteOn;
                int i=n.channel-1;
                CHECK(i>=0&&i<6&&!ids[i]&&n.noteId>0&&n.velocity>0.f&&n.velocity<=1.f);
                for(int id:ids)CHECK(id!=n.noteId);
                ids[i]=n.noteId;keys[i]=n.pitch;ons++;
                feed(i);feed(n.pitch);feed(n.noteId);feed(uint64(std::round(n.velocity*127)));
                maxVoices=std::max(maxVoices,ons-offs);
            }else if(e.type==Event::kNoteOffEvent){
                const auto& n=e.noteOff;int i=n.channel-1;
                CHECK(i>=0&&i<6&&ids[i]==n.noteId&&keys[i]==n.pitch);
                ids[i]=0;offs++;feed(i);feed(n.pitch);feed(n.noteId);
            }else{
                CHECK(e.type==Event::kLegacyMIDICCOutEvent);
                const auto& m=e.midiCCOut;int i=m.channel-1;
                CHECK(i>=0&&i<6&&m.controlNumber==kPitchBend&&m.value>=0&&m.value2>=0);
                word[i]=m.value+128*m.value2;bends++;feed(i);feed(word[i]);
            }
        }
    }
    void done(){
        CHECK(ons>0&&ons==offs&&maxVoices>1);
        for(int i=0;i<6;i++)CHECK(!ids[i]&&word[i]==8192);
    }
};
static void checkTrace(const char* path,const std::vector<Row>& rows,size_t count){
    CHECK(!std::ifstream(path));
    std::ofstream out(path,std::ios::binary);
    CHECK(out.write(reinterpret_cast<const char*>(rows.data()),std::streamsize(count*sizeof(Row))));
    out.close();CHECK(out);
}
int main(int argc,char** argv){
    CHECK(argc==10);
    const int rate=std::atoi(argv[3]),width=std::atoi(argv[4]),seconds=std::atoi(argv[5]);
    const bool paced=std::atoi(argv[6])!=0,trace=std::atoi(argv[7])!=0,capture=std::atoi(argv[8])!=0;
    CHECK((rate==44100||rate==48000) &&
          (width==32||width==64||width==128||width==256||width==0||width==-1) &&
          seconds>=30&&seconds<=300&&seconds%30==0);
    const int periods=3,lead=rate*30,span=rate*seconds,total=lead+periods*span;
    std::vector<float> clip(lead);
    std::ifstream file(argv[2],std::ios::binary);
    CHECK(file.read(reinterpret_cast<char*>(clip.data()),lead*4)&&file.peek()==EOF);
    for(auto x:clip)CHECK(std::isfinite(x)&&std::abs(x)<1.f);
    const int maxRows=total/(width>0?width:32)+16;
    std::vector<Row> rows(maxRows);
    // Force observation storage resident before measuring incremental bytes.
    for(int i=0;i<maxRows;i+=64)rows[i].stage=-1;
    std::vector<Snapshot> snap;snap.reserve(128);
    Schedule blocks;
    WireCheck audit;
    Pacer timer;
    snap.push_back(memory(0));
    Module mod(argv[1]);
    Host host(mod.f,rate,2,0,true);
    host.queue.data.reserve(1024);
    auto capacity=host.queue.data.capacity();
    if(capture)host.panel->action(StartCapture);
    AudioBusBuffers input{},output{};
    input.channelBuffers32=host.src;output.channelBuffers32=host.dst;
    input.numChannels=output.numChannels=2;
    ProcessData d;
    d.numInputs=d.numOutputs=1;d.inputs=&input;d.outputs=&output;
    d.symbolicSampleSize=kSample32;d.outputEvents=&host.queue;d.processContext=&host.context;
    auto thread=GetCurrentThread();
    if(paced)CHECK(SetThreadPriority(thread,THREAD_PRIORITY_ABOVE_NORMAL));
    snap.push_back(memory(0));
    int pos=0,num=0,nextSnapshot=15*rate;
    uint64 stageNs[4]{},stageCycles[4]{};
    int stageBlocks[4]{};
    const auto start=Clock::now();
    for(int stage=0;stage<=periods;stage++){
        const int finish=lead+stage*span;
        while(pos<finish){
            const int n=std::min(finish-pos,blocks.next(width));
            int first=pos%lead;
            int head=std::min(lead-first,n);
            for(auto c:host.src){
                std::copy_n(clip.data()+first,head,c);
                if(head<n)std::copy_n(clip.data(),n-head,c+head);
            }
            d.numSamples=n;host.context.projectTimeSamples=pos;
            host.queue.data.clear();input.silenceFlags=output.silenceFlags=0;
            const auto due=start+Ns(int64(pos+n)*1000000000/rate);
            if(paced)timer.until(due);
            ULONG64 c0,c1;
            CHECK(QueryThreadCycleTime(thread,&c0));
            const auto enter=Clock::now();
            const auto result=host.processor->process(d);
            const auto leave=Clock::now();
            CHECK(QueryThreadCycleTime(thread,&c1)&&c1>=c0);
            CHECK(result==kResultOk&&host.queue.data.capacity()==capacity&&output.silenceFlags==3);
            for(int i=0;i<n;i++)CHECK(host.dst[0][i]==0.f&&host.dst[1][i]==0.f);
            const auto elapsed=std::chrono::duration_cast<Ns>(leave-enter).count();
            const auto late=paced?std::chrono::duration_cast<Ns>(enter-due).count():0;
            CHECK(elapsed>=0&&late>=0&&num<maxRows);
            if(trace)rows[num]={pos+n,late,elapsed,c1-c0,int32(host.queue.data.size()),stage};
            stageNs[stage]+=elapsed;stageCycles[stage]+=c1-c0;stageBlocks[stage]++;
            audit.accept(host.queue.data,pos,n);
            pos+=n;num++;
            if(pos>=nextSnapshot||pos==finish){
                snap.push_back(memory(pos));
                if(pos>=nextSnapshot)nextSnapshot+=15*rate;
            }
        }
        audit.done();CHECK(!host.panel->current(7));
    }
    auto wall=std::chrono::duration_cast<Ns>(Clock::now()-start).count();
    if(paced)CHECK(SetThreadPriority(thread,THREAD_PRIORITY_NORMAL));
    if(capture)CHECK(host.panel->current(11)==Capture::Recording);
    if(trace)checkTrace(argv[9],rows,num);
    std::printf("{\"rate\":%d,\"width\":%d,\"seconds\":%d,\"paced\":%d,\"trace\":%d,\"capture\":%d,"
        "\"blocks\":%d,\"wallNs\":%lld,\"events\":[%d,%d,%d],\"wire\":\"%016llx\","
        "\"maxVoices\":%d,\"peakEvents\":%d,\"capacity\":%d,\"stages\":[",
        rate,width,seconds,int(paced),int(trace),int(capture),num,(long long)wall,
        audit.ons,audit.offs,audit.bends,(unsigned long long)audit.signature,
        audit.maxVoices,audit.maxEvents,int(capacity));
    for(int j=0;j<4;j++)std::printf("%s[%d,%llu,%llu]",j?",":"",stageBlocks[j],
        (unsigned long long)stageNs[j],(unsigned long long)stageCycles[j]);
    std::printf("],\"memory\":[");
    for(size_t j=0;j<snap.size();j++){
        auto s=snap[j];
        std::printf("%s[%llu,%llu,%llu,%llu,%llu,%llu]",j?",":"",
            (unsigned long long)s.end,(unsigned long long)s.working,(unsigned long long)s.high,
            (unsigned long long)s.privateBytes,(unsigned long long)s.threadKernel,(unsigned long long)s.threadUser);
    }
    std::puts("]}");
}
