#pragma once
#include "api.hpp"
#include <string>

namespace pme {
// One writer on the audio thread. Once published, the payload is immutable
// until the editor releases it. All file access is on the editor thread.
struct Capture {
    enum State { Idle, Recording, Frozen, Saving };
    static constexpr int maxEvents=32768;
    struct Log {Tick frame; Message msg; bool accepted; int encoding;};
    std::atomic<int> state{Idle}, progress{0};
    int frames=0, used=0, rate=0, pos=0, tail=0;
    Tick total=0,dropped=0;
    int params[Count]{};
    float samples[48000*8];
    Log log[maxEvents];
    void begin(int r,const int* values) {
        if(state.load()!=Idle)return;
        total=dropped=0;
        frames=used=pos=tail=progress=0;
        rate=r;
        std::copy_n(values,Count,params);
        state=Recording;
    }
    void event(Message m,bool accepted,int encoding){
        if(state.load(std::memory_order_relaxed)!=Recording)return;
        if(used==maxEvents){
            if(log[tail].frame>=total-frames)++dropped;
        }else ++used;
        log[tail]={total,m,accepted,encoding};
        tail=(tail+1)%maxEvents;
    }
    void sample(float y){
        if(state.load(std::memory_order_relaxed)!=Recording)return;
        samples[pos++]=y;
        if(pos==rate*8)pos=0;
        if(frames<rate*8)++frames;
        ++total;
    }
    void finish(){
        if(state.load()==Recording){progress=frames;state=Frozen;}
    }
    bool save();
#ifdef __APPLE__
    using Path=std::string;
    static FILE* openFile(const Path& folder,const char* file){
        return std::fopen((folder+"/"+file).c_str(),"wb");
    }
#else
    using Path=std::wstring;
    static FILE* openFile(const Path& folder,const char* file){
        return _wfopen((folder+L"\\"+Path(file,file+std::strlen(file))).c_str(),L"wb");
    }
#endif
    bool writeFiles(const Path& folder) const {
        auto* wav=openFile(folder,"DI.wav");
        if(!wav)return false;
        uint32_t length=frames*4;
        const uint32_t header[]={0x46464952,36+length,0x45564157,0x20746d66,16,0x10003,
            uint32_t(rate),uint32_t(rate*4),0x200004,0x61746164,length};
        const int start=frames==rate*8?pos:0;
        const int first=std::min(frames,rate*8-start);
        bool ok=fwrite(header,1,sizeof(header),wav)==sizeof(header)&&
                fwrite(samples+start,4,first,wav)==unsigned(first)&&
                fwrite(samples,4,frames-first,wav)==unsigned(frames-first);
        if(fclose(wav)||!ok)return false;
        auto* meta=openFile(folder,"sender.csv");
        if(!meta)return false;
        std::fprintf(meta,"frame,type,member,key_or_word_or_cc,velocity_or_data,id,accepted,encoding\n");
        const char* kinds[]={"on","off","bend","cc"};
        for(int i=0;i<used;i++){
            auto& e=log[(tail+maxEvents-used+i)%maxEvents];const auto& m=e.msg;
            const Tick relative=e.frame-(total-frames);
            if(relative<0 || relative>=frames)continue;
            std::fprintf(meta,"%d,%s,%d,%d,%d,%d,%d,%d\n",int(relative),kinds[m.kind],m.channel,m.value,m.amount,
                         m.id,int(e.accepted),e.encoding);
        }
        ok=!ferror(meta);
        if(fclose(meta)||!ok)return false;
        auto* info=openFile(folder,"settings.txt");
        if(!info)return false;
        std::fprintf(info,"PitchtoMidiEngine 0.1.0\nRate %d\nFrames %d\nFirst sample since arm %lld\nOverwritten in-window events since arm %lld\nControls at arm\n",rate,frames,(long long)(total-frames),(long long)dropped);
        for(unsigned i=0;i<Count;i++){
            char text[48];label(text,i,params[i]);std::fprintf(info,"%s = %s\n",spec[i].title,text);
        }
        return fclose(info)==0;
    }
};
}
