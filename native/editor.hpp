#pragma once
#include <commctrl.h>
#include <cwchar>
#include <string>
#include <shlobj.h>

namespace pme {
// Explicit, local, user-triggered capture. No disk or shell work in process().
inline bool Capture::save(){
    int old=Frozen;
    if(!state.compare_exchange_strong(old,Saving))return false;
    const auto write=[&]()->bool{
        if(!frames)return false;
        wchar_t path[MAX_PATH];
        if(FAILED(SHGetFolderPathW(nullptr,CSIDL_LOCAL_APPDATA,nullptr,SHGFP_TYPE_CURRENT,path)))return false;
        std::wstring folder=std::wstring(path)+L"\\PitchtoMidiEngine";
        CreateDirectoryW(folder.c_str(),nullptr);
        folder+=L"\\Captures";
        CreateDirectoryW(folder.c_str(),nullptr);
        SYSTEMTIME t;GetLocalTime(&t);
        wchar_t sub[80];
        swprintf(sub,80,L"\\%04u%02u%02u-%02u%02u%02u-%03u-%lu",t.wYear,t.wMonth,t.wDay,t.wHour,t.wMinute,t.wSecond,t.wMilliseconds,GetCurrentProcessId());
        folder+=sub;
        if(!CreateDirectoryW(folder.c_str(),nullptr))return false;
        return writeFiles(folder);
    };
    bool ok=false;
    try{ok=write();}catch(...){ok=false;}
    state=ok?Idle:Frozen;
    return ok;
}
class Editor final:public IPlugView {
    std::atomic<unsigned> refs{1};
    Plugin& plugin;
    HWND window=nullptr;
    static constexpr int width=646,height=458;
    int drag=-1,notice=0;
    double meter=0;
    static constexpr COLORREF ink=RGB(21,25,29),tile=RGB(35,41,46),edge=RGB(57,66,71),
        light=RGB(238,241,239),gray=RGB(169,181,184),mint=RGB(108,228,183),gold=RGB(245,194,106),
        red=RGB(255,137,121);
    static void fill(HDC dc,int x,int y,int w,int h,COLORREF color){
        RECT r{x,y,x+w,y+h};
        SetDCBrushColor(dc,color);FillRect(dc,&r,(HBRUSH)GetStockObject(DC_BRUSH));
    }
    static void text(HDC dc,int x,int y,int w,int h,const char* str,int size,COLORREF color,
                     int weight=FW_NORMAL,UINT align=DT_LEFT){
        HFONT font=CreateFontA(-size,0,0,0,weight,FALSE,FALSE,FALSE,DEFAULT_CHARSET,OUT_DEFAULT_PRECIS,
                 CLIP_DEFAULT_PRECIS,CLEARTYPE_QUALITY,DEFAULT_PITCH,"Segoe UI");
        auto old=SelectObject(dc,font);
        RECT r{x,y,x+w,y+h};
        SetTextColor(dc,color);SetBkMode(dc,TRANSPARENT);
        DrawTextA(dc,str,-1,&r,DT_SINGLELINE|DT_VCENTER|DT_NOPREFIX|align);
        SelectObject(dc,old);DeleteObject(font);
    }
    static void key(HDC dc,int x,int y,int w,const char* caption,COLORREF accent=light,bool selected=false){
        fill(dc,x,y,w,34,selected?accent:tile);
        text(dc,x,y,w,34,caption,14,selected?ink:accent,FW_SEMIBOLD,DT_CENTER);
    }
    int val(int i)const{return plain(i,plugin.getParamNormalized(i));}
    void toggle(HDC dc,int x,int y,int id){
        int selected=val(id);
        text(dc,x,y,296,20,spec[id].title,14,gray);
        key(dc,x,y+25,145,spec[id].low,mint,!selected);
        key(dc,x+148,y+25,146,spec[id].high,id==DryMute?gold:mint,selected);
    }
    void slider(HDC dc,int x,int id){
        int v=val(id),p=x+5+284*v/spec[id].steps;
        char txt[48];label(txt,id,v);
        text(dc,x,248,180,22,spec[id].title,15,light,FW_SEMIBOLD);
        text(dc,x+189,248,105,22,txt,15,mint,FW_SEMIBOLD,DT_RIGHT);
        fill(dc,x,286,294,4,edge);fill(dc,x,286,p-x,4,mint);
        fill(dc,p-4,279,8,18,light);
    }
    void paint(HDC dc){
        char str[144];
        fill(dc,0,0,width,height,ink);
        for(int i=0;i<5;i++){
            int len=std::array{10,22,30,16,8}[i];fill(dc,22+i*5,33-len/2,3,len,mint);
        }
        text(dc,56,12,284,40,"PitchtoMidiEngine",24,light,FW_SEMIBOLD);
        snprintf(str,sizeof(str),"v0.1    /    NST    /    %d Hz",plugin.current(10));
        text(dc,351,12,273,40,str,14,gray,FW_SEMIBOLD,DT_RIGHT);
        text(dc,22,59,78,20,"INPUT",12,gray,FW_BOLD);
        int db=meter<=0?-90:int(std::round(20*std::log10(meter)));
        for(int i=0;i<60;i++)fill(dc,95+i*8,65,6,9,db>=i-59?(i>56?red:i>50?gold:mint):edge);
        if(db<=-60)std::strcpy(str,"--");else snprintf(str,sizeof(str),"%d dB",db);
        text(dc,572,58,52,22,str,13,gray,FW_NORMAL,DT_RIGHT);
        constexpr const char* names[]={"C","C#","D","D#","E","F","F#","G","G#","A","A#","B"};
        for(int i=0;i<6;i++){
            int x=22+101*i,k=plugin.current(i);
            fill(dc,x,94,96,59,tile);fill(dc,x,94,96,2,k?mint:edge);
            snprintf(str,sizeof(str),"CH %d",i+2);text(dc,x,98,96,20,str,11,gray,FW_SEMIBOLD,DT_CENTER);
            if(k)snprintf(str,sizeof(str),"%s%d",names[k%12],k/12-1);
            else std::strcpy(str,"-");
            text(dc,x,114,96,34,str,23,k?mint:gray,FW_SEMIBOLD,DT_CENTER);
        }
        toggle(dc,22,169,Algorithm);toggle(dc,330,169,DryMute);
        slider(dc,22,Sensitivity);slider(dc,330,ReleaseTime);
        toggle(dc,22,314,Encoding);
        key(dc,330,339,142,plugin.current(9)?"Playing probe":"Test MPE",gold,plugin.current(9)!=0);
        key(dc,481,339,143,"Panic",red);
        fill(dc,22,390,602,1,edge);
        int cap=plugin.current(11);
        const char* action=cap==Capture::Recording?"Freeze capture":cap==Capture::Frozen?"Save capture":"Arm capture";
        key(dc,22,406,142,action,cap?gold:light);
        if(cap==Capture::Frozen)key(dc,173,406,88,"Discard",gray);
        if(notice==1)std::strcpy(str,"Saved in %LOCALAPPDATA%\\PitchtoMidiEngine\\Captures");
        else if(notice==2)std::strcpy(str,"Save failed. Capture retained.");
        else if(val(Bypass))std::strcpy(str,"Bypassed");
        else if(cap==Capture::Recording)snprintf(str,sizeof(str),"Rolling DI and events    %.1f / 8 s",
            plugin.capture.progress.load()/double(std::max(1,plugin.current(10))));
        else snprintf(str,sizeof(str),"Events sent  %d      Rejected  %d",plugin.current(8),plugin.current(7));
        text(dc,cap==Capture::Frozen?270:174,406,cap==Capture::Frozen?354:450,34,str,14,
             notice==2||(!notice&&plugin.current(7))?red:gray,FW_NORMAL,DT_RIGHT);
    }
    void slide(int x){
        if(drag<0)return;
        int pos=drag==Sensitivity?27:335;
        int v=plain(drag,(x-pos)/284.);
        if(v!=val(drag))plugin.edit(drag,v);
    }
    void click(int x,int y){
        bool right=x>=330;int j=x-(right?330:22);
        if(j<0||j>=294)return;
        notice=0;
        if(y>=194&&y<228)plugin.edit(right?DryMute:Algorithm,j>=148);
        if(y>=273&&y<305){drag=right?ReleaseTime:Sensitivity;SetCapture(window);slide(x);}
        if(y>=339&&y<373){
            if(!right)plugin.edit(Encoding,j>=148);
            else if(j<142)plugin.action(PlayProbe);
            else if(j>=151)plugin.action(Panic);
        }
        if(y>=406&&y<440&&!right){
            int cap=plugin.current(11);
            if(j<142){
                if(cap==Capture::Frozen)notice=plugin.capture.save()?1:2;
                else plugin.action(cap==Capture::Recording?FinishCapture:StartCapture);
            }else if(j>=151&&j<239&&cap==Capture::Frozen)plugin.action(ClearCapture);
        }
        InvalidateRect(window,nullptr,FALSE);
    }
    static LRESULT CALLBACK receive(HWND hwnd,UINT msg,WPARAM wp,LPARAM lp,UINT_PTR id,DWORD_PTR user){
        auto& self=*reinterpret_cast<Editor*>(user);
        switch(msg){
        case WM_NCDESTROY:
            self.window=nullptr;RemoveWindowSubclass(hwnd,receive,id);break;
        case WM_ERASEBKGND:return 1;
        case WM_TIMER:
            self.meter=std::max(self.meter*.82,self.plugin.current(6)/10000.);
            InvalidateRect(hwnd,nullptr,FALSE);return 0;
        case WM_LBUTTONDOWN:self.click(short(LOWORD(lp)),short(HIWORD(lp)));return 0;
        case WM_MOUSEMOVE:if(self.drag>=0)self.slide(short(LOWORD(lp)));return 0;
        case WM_LBUTTONUP:
            if(GetCapture()==hwnd)ReleaseCapture();
            self.drag=-1;return 0;
        case WM_CAPTURECHANGED:self.drag=-1;return 0;
        case WM_PRINTCLIENT:self.paint(reinterpret_cast<HDC>(wp));return 0;
        case WM_PAINT:{
            PAINTSTRUCT ps;
            HDC target=BeginPaint(hwnd,&ps);
            HDC dc=CreateCompatibleDC(target);auto image=CreateCompatibleBitmap(target,width,height);
            auto old=SelectObject(dc,image);
            self.paint(dc);BitBlt(target,0,0,width,height,dc,0,0,SRCCOPY);
            SelectObject(dc,old);DeleteObject(image);DeleteDC(dc);
            EndPaint(hwnd,&ps);return 0;
        }}
        return DefSubclassProc(hwnd,msg,wp,lp);
    }
public:
    explicit Editor(Plugin& p):plugin(p){plugin.addRef();}
    ~Editor(){removed();plugin.release();}
    tresult PLUGIN_API queryInterface(const TUID iid,void** obj) override{
        if(!obj)return kInvalidArgument;
        *obj=nullptr;
        if(!equal(iid,FUnknown_iid)&&!equal(iid,IPlugView_iid))return kNoInterface;
        *obj=static_cast<IPlugView*>(this);addRef();return kResultOk;
    }
    uint32 PLUGIN_API addRef() override{return ++refs;}
    uint32 PLUGIN_API release() override{auto n=--refs;if(!n)delete this;return n;}
    tresult PLUGIN_API isPlatformTypeSupported(FIDString type) override{
        return type&&!std::strcmp(type,kPlatformTypeHWND)?kResultTrue:kResultFalse;
    }
    tresult PLUGIN_API attached(void* parent,FIDString type) override{
        if(window||!parent||isPlatformTypeSupported(type)!=kResultTrue)return kResultFalse;
        window=CreateWindowExW(0,L"STATIC",L"PitchtoMidiEngine",WS_CHILD|SS_NOTIFY,
            0,0,width,height,(HWND)parent,nullptr,GetModuleHandleW(nullptr),nullptr);
        if(!window)return kResultFalse;
        if(!SetWindowSubclass(window,receive,1,reinterpret_cast<DWORD_PTR>(this))){
            DestroyWindow(window);window=nullptr;return kResultFalse;
        }
        SetTimer(window,1,55,nullptr);ShowWindow(window,SW_SHOWNA);
        return kResultOk;
    }
    tresult PLUGIN_API removed() override{
        if(window){KillTimer(window,1);DestroyWindow(window);window=nullptr;}
        return kResultOk;
    }
    tresult PLUGIN_API getSize(ViewRect* r) override{
        if(!r)return kInvalidArgument;
        *r=ViewRect(0,0,width,height);return kResultOk;
    }
    tresult PLUGIN_API onSize(ViewRect* r) override{return r&&r->getWidth()==width&&r->getHeight()==height?kResultOk:kResultFalse;}
    tresult PLUGIN_API setFrame(IPlugFrame*) override{return kResultOk;}
    tresult PLUGIN_API onFocus(TBool) override{return kResultOk;}
    tresult PLUGIN_API canResize() override{return kResultFalse;}
    tresult PLUGIN_API checkSizeConstraint(ViewRect* r) override{return getSize(r);}
    tresult PLUGIN_API onWheel(float) override{return kResultFalse;}
    tresult PLUGIN_API onKeyDown(char16,int16,int16) override{return kResultFalse;}
    tresult PLUGIN_API onKeyUp(char16,int16,int16) override{return kResultFalse;}
};
IPlugView* PLUGIN_API Plugin::createView(FIDString name){
    if(!name||std::strcmp(name,ViewType::kEditor))return nullptr;
    return new(std::nothrow) Editor(*this);
}
} // namespace pme
