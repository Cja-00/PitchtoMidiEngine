// In-process VST3 boundary test. No DAW, synth, audio device or MIDI port is opened.
#ifdef __APPLE__
#include <CoreFoundation/CoreFoundation.h>
#endif
#include "test-host.hpp"
#include <filesystem>
static void scripted(IPluginFactory* f,int r,int channels,int encoding,bool mute){
    Host h(f,r,channels,encoding,mute);
    h.panel->action(PlayProbe);
    int key[16]{},words[16]{};
    const Wire* script=r==44100?probe44100:probe48000;
    int i=0,part=0,ons=0,offs=0,tunings=0;
    const int blocks[]={32,64,128,256,48,192};
    for(int t=0;t<3*r;){
        const int n=std::min(blocks[part++%6],3*r-t);
        for(int c=0;c<channels;c++)for(int j=0;j<n;j++)h.input[c][j]=float(.3*std::sin(.04*(j+t)+c));
        h.process(n);
        for(int c=0;c<channels;c++)for(int j=0;j<n;j++)
            CHECK(h.output[c][j]==(mute?0.f:h.input[c][j]));
        for(auto& e:h.queue.data){
            if(encoding)while(i<179 && (script[i].status&240)==224 && !key[script[i].status&15])++i;
            CHECK(i<179);
            const auto w=script[i++];
            int k=w.status&15;
            if(!w.d)CHECK(e.sampleOffset==0&&part==i&&h.queue.data.size()==1);
            else CHECK(t+e.sampleOffset==w.d);
            if((w.status&240)==144){
                CHECK(e.type==Event::kNoteOnEvent&&!key[k]&&e.noteOn.channel==k&&e.noteOn.pitch==w.x);
                CHECK(std::round(e.noteOn.velocity*127)==w.y);
                key[k]=e.noteOn.noteId;++ons;
            }else if((w.status&240)==128){
                CHECK(e.type==Event::kNoteOffEvent&&e.noteOff.channel==k&&e.noteOff.pitch==w.x&&key[k]==e.noteOff.noteId);
                key[k]=0;++offs;
            }else if((w.status&240)==224&&encoding){
                CHECK(e.type==Event::kNoteExpressionValueEvent&&e.noteExpressionValue.typeId==kTuningTypeID);
                CHECK(e.noteExpressionValue.noteId==key[k]);
                CHECK(std::round((e.noteExpressionValue.value-.5)*40960)+8192==w.x+128*w.y);++tunings;
            }else{
                CHECK(e.type==Event::kLegacyMIDICCOutEvent&&e.midiCCOut.channel==k);
                if((w.status&240)==176)CHECK(e.midiCCOut.controlNumber==w.x&&e.midiCCOut.value==w.y);
                else{
                    CHECK(e.midiCCOut.controlNumber==kPitchBend&&e.midiCCOut.value==w.x&&e.midiCCOut.value2==w.y);
                    words[k]=w.x+128*w.y;
                }
            }
        }
        t+=n;
    }
    CHECK(ons==3&&offs==3&&i==179&&h.panel->current(7)==0);
    CHECK(encoding?tunings==123:(words[1]==8192&&words[2]==8192));
}
static void extendedSetup(IPluginFactory* f){
    for(int rate:{44100,48000})for(int width:{480,1024}){
        Host h(f,rate,2,0,true,width);
        h.panel->action(PlayProbe);
        int index=0;
        const auto* script=rate==48000?probe48000:probe44100;
        int delay=std::max(0,47*width-rate/2);
        for(int t=0;t<3*rate+delay;t+=width){
            h.process(width);
            for(const auto& e:h.queue.data){
                CHECK(index<179);
                CHECK(t+e.sampleOffset==(index<47?index*width:script[index].d+delay));
                ++index;
            }
        }
        CHECK(index==179&&h.panel->current(7)==0&&h.panel->current(9)==0);
    }
}
static void interruptions(IPluginFactory* f){
    for(int cause=0;cause<8;cause++){
        Host h(f,48000,1,0,false);
        h.panel->action(PlayProbe);
        for(int j=0;j<160;j++) h.process(256);
        CHECK(h.panel->current(0)==60&&h.panel->current(1)==64);
        if(cause==0)h.panel->action(Panic);
        if(cause==1)h.context.state=0;
        if(cause==2)h.context.projectTimeSamples+=48000;
        if(cause==3)h.ctl->setParamNormalized(Bypass,1);
        if(cause==4){h.queue.block=true;h.panel->action(Panic);h.process(64);h.queue.block=false;}
        if(cause==5){h.processor->setProcessing(false);h.processor->setProcessing(true);}
        if(cause==6)h.ctl->setParamNormalized(Algorithm,1);
        if(cause==7)h.ctl->setParamNormalized(Encoding,1);
        h.process(64);
        int offs=0;
        for(auto& e:h.queue.data)offs+=e.type==Event::kNoteOffEvent;
        CHECK(offs==2&&h.panel->current(0)==0&&h.panel->current(1)==0);
        h.process(64);CHECK(h.queue.data.empty());
    }
    for(int mode:{0,1}){
        Host h(f,48000,1,mode,false);
        h.queue.notesOnly=true;
        h.panel->action(PlayProbe);
        int on=0,off=0;
        for(int j=0;j<570;j++){
            h.process(256);
            for(auto& e:h.queue.data){
                on+=e.type==Event::kNoteOnEvent;
                off+=e.type==Event::kNoteOffEvent;
            }
        }
        CHECK(on==3 && off==3 && h.panel->current(7)>0);
    }
}
static void detector(IPluginFactory* f,const char* path){
    auto* input=std::fopen(path,"rb");CHECK(input);
    int hdr[4],cases=0;
    while(std::fread(hdr,sizeof(int),4,input)==4){
        const int rate=hdr[0],selective=hdr[1],n=hdr[2],notes=hdr[3];
        CHECK(n>0&&n<rate*2&&notes>0&&notes<64);
        std::vector<float> audio(n);
        std::vector<std::array<int,6>> refs(notes);
        CHECK(std::fread(audio.data(),sizeof(float),n,input)==unsigned(n));
        CHECK(std::fread(refs.data(),sizeof(int)*6,notes,input)==unsigned(notes));
        std::vector<std::array<int,5>> common;
#ifdef PME_PHASE6
        // Reuse the old Joint goldens for the fallback. For Ensemble,
        // compare the entire wire stream to direct causal analysis.
        if(selective){
            Engine core;core.prepare(rate);
            Options opts;opts.model=Model::Coupled;
            refs.clear();
            for(int u=0;u<n-1;u++){
                Batch b;core.push(audio[u],opts,b);
                CHECK(!b.overflow);
                for(int j=0;j<b.n;j++){
                    const auto& m=b.e[j];
                    if(m.kind==Bend)common.push_back({u+1,m.channel-1,kPitchBend,m.value&127,m.value>>7});
                    else{
                        CHECK(m.kind==On || m.kind==Off);
                        refs.push_back({u+1,m.kind==On,m.channel-1,m.value,m.id,m.amount});
                    }
                }
            }
            CHECK(!refs.empty());
        }
#endif
        for(int run=0;run<3;run++){
            Host h(f,rate,run==0?1:2,0,run==1);
#ifdef PME_PHASE6
            if(!selective)h.ctl->setParamNormalized(Algorithm,1);
#else
            h.ctl->setParamNormalized(Algorithm,selective);
#endif
            std::vector<std::array<int,5>> messages;
            int step=0,k=0,order[]={32,128,64,256,48,96,192};
            bool mute=run==1;
            double gain=mute?0:1;
            for(int at=0;at<n;){
                int width=std::min(n-at,run==0?64:order[step++%7]);
                if(run==2&&(step==78||step==79||step==120||step==159)){
                    mute=!mute;h.ctl->setParamNormalized(DryMute,mute);
                }
                for(int ch=0;ch<h.nch;ch++)std::copy_n(audio.data()+at,width,h.input[ch]);
                h.process(width);
                for(int j=0;j<width;j++){
                    double increment=1/(.005*rate);
                    gain+=std::clamp((mute?0.:1.)-gain,-increment,increment);
                    for(int ch=0;ch<h.nch;ch++)CHECK(h.output[ch][j]==float(audio[at+j]*gain));
                }
                for(const auto& e:h.queue.data){
                    int delivery=e.sampleOffset+at;
                    if(e.type==Event::kLegacyMIDICCOutEvent){
                        const auto& cc=e.midiCCOut;
                        messages.push_back({delivery,cc.channel,cc.controlNumber,cc.value,cc.value2});
                    }else{
                        bool on=e.type==Event::kNoteOnEvent;
                        CHECK(on||e.type==Event::kNoteOffEvent);
                        std::array<int,6> actual{delivery,int(on),on?e.noteOn.channel:e.noteOff.channel,
                            on?e.noteOn.pitch:e.noteOff.pitch,on?e.noteOn.noteId:e.noteOff.noteId,
                            on?int(std::round(e.noteOn.velocity*127)):0};
                        CHECK(k<int(refs.size())&&refs[k]==actual);k++;
                    }
                }
                at+=width;
            }
            CHECK(h.panel->current(7)==0&&k==int(refs.size()));
            if(!run&&common.empty())common=messages;
            else CHECK(common==messages);
        }
        ++cases;
    }
    CHECK(cases==16);std::fclose(input);
    std::puts("48 native fixture passes, note timing, IDs, velocity and dry parity verified.");
}

#ifdef __APPLE__
void macEditorTest(IEditController&,Panel&,Host&);
static void editor(IPluginFactory* f){
    Host h(f,48000,2,0,false);
    macEditorTest(*h.ctl,*h.panel,h);
}
#else
// Exercise the native child in an invisible parent and save its rendered pixels.
static void editor(IPluginFactory* f){
    Host h(f,48000,2,0,false);
    HWND parent=CreateWindowExW(0,L"STATIC",L"",WS_POPUP,0,0,700,500,nullptr,nullptr,GetModuleHandleW(nullptr),nullptr);
    CHECK(parent);
    auto* view=h.ctl->createView(ViewType::kEditor);
    CHECK(view&&view->attached(parent,kPlatformTypeHWND)==kResultOk);
    ViewRect rect;CHECK(view->getSize(&rect)==kResultOk);
    int w=rect.getWidth(),height=rect.getHeight();
    HWND child=GetWindow(parent,GW_CHILD);CHECK(child);
    auto click=[&](int x,int y){SendMessageW(child,WM_LBUTTONDOWN,0,MAKELPARAM(x,y));SendMessageW(child,WM_LBUTTONUP,0,0);};
    click(540,212);CHECK(h.ctl->getParamNormalized(DryMute)==1);
    click(380,212);CHECK(h.ctl->getParamNormalized(DryMute)==0);
    click(40,426);h.process(128);CHECK(h.panel->current(11)==1);
    click(40,426);h.process(128);CHECK(h.panel->current(11)==2);
    click(200,426);CHECK(!h.panel->current(11));
    click(375,353);h.process(128);CHECK(h.panel->current(9));
    for(int i=0;i<155;i++)h.process(256);
    HDC dc=CreateCompatibleDC(nullptr);
    BITMAPINFO bmi{};auto& info=bmi.bmiHeader;
    info.biSize=sizeof(info);info.biWidth=w;info.biHeight=-height;info.biPlanes=1;info.biBitCount=32;info.biCompression=BI_RGB;
    void* pixels=nullptr;
    auto image=CreateDIBSection(dc,&bmi,DIB_RGB_COLORS,&pixels,nullptr,0);CHECK(image&&pixels);
    auto saved=SelectObject(dc,image);
    SendMessageW(child,WM_PRINTCLIENT,(WPARAM)dc,PRF_CLIENT);GdiFlush();
    BITMAPFILEHEADER header{};header.bfType=0x4D42;header.bfOffBits=sizeof(header)+sizeof(info);
    header.bfSize=header.bfOffBits+w*height*4;
    FILE* out=std::fopen("editor.bmp","wb");CHECK(out);
    std::fwrite(&header,sizeof(header),1,out);std::fwrite(&info,sizeof(info),1,out);
    std::fwrite(pixels,4,w*height,out);std::fclose(out);
    SelectObject(dc,saved);DeleteObject(image);DeleteDC(dc);
    click(520,355);h.process(64);CHECK(!h.panel->current(9)&&!h.panel->current(0));
    CHECK(view->removed()==kResultOk);view->release();DestroyWindow(parent);
}
#endif
static void testCapture(){
#ifdef __APPLE__
    auto folder=std::filesystem::path("fixture-é-"+std::to_string(getpid())+"-"+
        std::to_string(std::chrono::steady_clock::now().time_since_epoch().count()));
#else
    auto folder=std::filesystem::path("fixture-"+std::to_string(GetCurrentProcessId())+"-"+std::to_string(GetTickCount64()));
#endif
    CHECK(std::filesystem::create_directory(folder));
    auto c=std::make_unique<Capture>();
    int values[Count]{};
    for(int rate:{44100,48000}){
        c->begin(rate,values);
        const int length=rate*8;
        c->event({On,2,60,70,1},true,0);
        for(int j=0;j<length+17;j++){
            if(j==17||j==length+16)c->event({Off,2,60,0,1},j==17,0);
            c->sample(float(j));
        }
        c->finish();CHECK(c->frames==length&&c->state==Capture::Frozen);
        c->sample(-1.f);
        CHECK(c->writeFiles(folder.native()));
        std::ifstream wav(folder/"DI.wav",std::ios::binary);
        uint32_t h[11];CHECK(wav.read(reinterpret_cast<char*>(h),44));
        CHECK(h[6]==unsigned(rate)&&h[10]==unsigned(length*4));
        for(int i=0;i<length;i++){
            float x;CHECK(wav.read(reinterpret_cast<char*>(&x),4)&&x==float(i+17));
        }
        CHECK(wav.peek()==EOF);
        std::ifstream csv(folder/"sender.csv");
        std::string row;
        CHECK(std::getline(csv,row));
        CHECK(std::getline(csv,row)&&row=="0,off,2,60,0,1,1,0");
        CHECK(std::getline(csv,row)&&row==std::to_string(length-1)+",off,2,60,0,1,0,0");
        CHECK(!std::getline(csv,row));
        c->state=Capture::Idle;
    }
    c->begin(48000,values);
    for(int i=0;i<Capture::maxEvents+1;i++)c->event({Bend,2,8192,0,2},true,0);
    CHECK(c->dropped==1&&c->used==Capture::maxEvents);
}
#ifdef _WIN32
// Time only the compiled process call and a pre-reserved host event sink.
// Supply the same clip for each schedule. Confirm exact output across runs.
static void timing(IPluginFactory* f){
    _setmode(_fileno(stdin),_O_BINARY);
    int header[4];
    while(std::fread(header,sizeof(int),4,stdin)==4){
        const int rate=header[0],n=header[1],mode=header[2],width=header[3];
        CHECK((rate==44100||rate==48000)&&n>0&&n<=240*rate&&width>=-1&&width<=256);
#ifdef PME_PHASE6
        CHECK(mode>=0&&mode<32);
        bool muted=!(mode&2);
        Host h(f,rate,2,0,muted);
        h.ctl->setParamNormalized(Algorithm,mode&1);
        if(mode&16)h.panel->action(StartCapture);
        double gain=muted?0.:1.;
#else
        CHECK(width>=0);
        Host h(f,rate,2,0,true);
        h.ctl->setParamNormalized(Algorithm,mode);
#endif
        h.queue.data.reserve(1024);
        std::vector<float> x(n);CHECK(std::fread(x.data(),4,n,stdin)==unsigned(n));
        int pos=0,misses=0,pattern[]={32,128,64,256,48,96,192};
        double sum=0,peakRatio=0;
        std::vector<double> times;
        std::vector<std::array<int,6>> events;
#ifdef PME_PHASE6
        uint32 seed=0x504d4506;
#endif
        while(pos<n){
#ifdef PME_PHASE6
            if(width<0&&times.size()%7==0){
                for(int j=6;j>0;j--){
                    seed=1664525u*seed+1013904223u;
                    std::swap(pattern[j],pattern[seed%unsigned(j+1)]);
                }
            }
            int count=std::min(n-pos,width>0?width:pattern[times.size()%7]);
            if((mode&4)&&(times.size()%29==3 || times.size()%29==7 || times.size()%29==9)){
                muted=!muted;
                h.ctl->setParamNormalized(DryMute,muted);
            }
            for(int i=0;i<count;i++)h.input[0][i]=h.input[1][i]=x[pos+i];
            double t=h.process(count,nullptr,0,mode&8);
            const auto buf=mode&8?h.src:h.dst;
            bool zero=true;
            for(int i=0;i<count;i++){
                double increment=1./(.005*rate);
                gain+=std::clamp((muted?0.:1.)-gain,-increment,increment);
                float expected=float(x[pos+i]*gain);
                CHECK(buf[0][i]==expected&&buf[1][i]==expected);
                zero&=expected==0;
            }
            CHECK(h.outputSilence==unsigned(zero?3:0));
#else
            int count=width?width:pattern[times.size()%7];
            for(int i=0;i<count;i++)h.input[0][i]=h.input[1][i]=pos+i<n?x[pos+i]:0.f;
            double t=h.process(count);
#endif
            times.push_back(t);sum+=t;
            double ratio=t*rate/(1e6*count);
            misses+=ratio>1;peakRatio=std::max(peakRatio,ratio);
            for(auto& e:h.queue.data){
                int u=pos+e.sampleOffset;
                if(u>=n)continue;
                if(e.type==Event::kNoteOnEvent){
                    auto a=e.noteOn;
                    events.push_back({u,0,a.channel,a.pitch,int(std::round(a.velocity*127)),a.noteId});
                }else if(e.type==Event::kNoteOffEvent){
                    auto a=e.noteOff;
                    events.push_back({u,1,a.channel,a.pitch,0,a.noteId});
                }else{
                    CHECK(e.type==Event::kLegacyMIDICCOutEvent);
                    auto a=e.midiCCOut;
                    events.push_back({u,2,a.channel,a.controlNumber,a.value,a.value2});
                }
            }
            pos+=count;
        }
        CHECK(!h.panel->current(7));
        std::sort(times.begin(),times.end());
        PROCESS_MEMORY_COUNTERS mem{};
        CHECK(GetProcessMemoryInfo(GetCurrentProcess(),&mem,sizeof(mem)));
        std::printf("{\"blocks\":%d,\"samples\":%d,\"us\":%.3f,\"p99\":%.3f,\"peak\":%.3f,"
                    "\"misses\":%d,\"worstRatio\":%.5f,\"peakHostBytes\":%llu,\"events\":[",
                    int(times.size()),pos,sum,times[size_t(.99*times.size())],times.back(),misses,peakRatio,
                    (unsigned long long)mem.PeakWorkingSetSize);
        bool first=true;
        for(auto& e:events){
            std::printf("%s[%d,%d,%d,%d,%d,%d]",first?"":",",e[0],e[1],e[2],e[3],e[4],e[5]);
            first=false;
        }
        std::puts("]}");
    }
}
#endif
int main(int argc,char** argv){
    CHECK(argc==3);
#ifdef __APPLE__
    auto path=std::filesystem::absolute(argv[1]).string();
    auto url=CFURLCreateFromFileSystemRepresentation(nullptr,
        reinterpret_cast<const UInt8*>(path.c_str()),path.size(),true);CHECK(url);
    auto module=CFBundleCreate(nullptr,url);CFRelease(url);
    CHECK(module&&CFBundleLoadExecutable(module));
    auto init=reinterpret_cast<bool(*)(CFBundleRef)>(CFBundleGetFunctionPointerForName(module,CFSTR("bundleEntry")));
    auto exitModule=reinterpret_cast<bool(*)()>(CFBundleGetFunctionPointerForName(module,CFSTR("bundleExit")));
    auto factory=reinterpret_cast<IPluginFactory*(*)()>(CFBundleGetFunctionPointerForName(module,CFSTR("GetPluginFactory")));
    CHECK(init&&exitModule&&factory&&init(module));
#else
    auto module=LoadLibraryA(argv[1]);CHECK(module);
    auto init=reinterpret_cast<bool(*)()>(GetProcAddress(module,"InitDll"));
    auto exitModule=reinterpret_cast<bool(*)()>(GetProcAddress(module,"ExitDll"));
    auto factory=reinterpret_cast<IPluginFactory*(*)()>(GetProcAddress(module,"GetPluginFactory"));
    CHECK(init&&exitModule&&factory&&init());
#endif
    auto* f=factory();CHECK(f&&f->countClasses()==1);
#ifdef _WIN32
    if(!std::strcmp(argv[2],"--timing")){
        timing(f);f->release();CHECK(exitModule());FreeLibrary(module);return 0;
    }
#endif
    for(int r:{44100,48000})for(int n:{1,2})for(int mode:{0,1})for(bool mute:{true,false})
        scripted(f,r,n,mode,mute);
    interruptions(f);
    extendedSetup(f);
    testCapture();
    detector(f,argv[2]);
    editor(f);
    f->release();CHECK(exitModule());
#ifdef __APPLE__
    CFRelease(module);
#else
    FreeLibrary(module);
#endif
    std::puts("VST3 scripted transport and lifecycle passed.");
}
