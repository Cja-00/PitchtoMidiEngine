#pragma once
#include <pluginterfaces/base/ipluginbase.h>
#include <pluginterfaces/base/ibstream.h>
#include <pluginterfaces/vst/ivstaudioprocessor.h>
#include <pluginterfaces/vst/ivsteditcontroller.h>
#include <pluginterfaces/vst/ivstprocesscontext.h>
#include <pluginterfaces/vst/ivstparameterchanges.h>
#include <pluginterfaces/vst/ivstmidicontrollers.h>
#include <pluginterfaces/vst/ivstevents.h>
#include <pluginterfaces/gui/iplugview.h>
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <algorithm>
#include <cmath>
#include <array>
#include "engine.hpp"

namespace pme {
using namespace Steinberg;
using namespace Steinberg::Vst;
using namespace pitch;
#ifdef PME_PHASE6
constexpr TUID ClassID = INLINE_UID(0x1376AAEB,0x26DE4979,0x9BE45240,0xE4D9572E);
constexpr char Product[]="PitchtoMidiEngine P6",Version[]="0.2.0";
constexpr int32 StateVersion=0x504d4502;
#else
constexpr TUID ClassID = INLINE_UID(0x533F163D,0xDEEA4F17,0xA23FC378,0xEC2DF28F);
constexpr char Product[]="PitchtoMidiEngine",Version[]="0.1.0";
constexpr int32 StateVersion=0x504d4501;
#endif
struct Wire { int d,status,x,y; };
#include "probe.inc"
static_assert(std::size(probe44100)==179 && std::size(probe48000)==179);
inline bool equal(const char* x,const char* y){return x && y && !std::memcmp(x,y,16);}
enum Parameter : unsigned { DryMute, Algorithm, Sensitivity, ReleaseTime, Encoding, Bypass, Count };
// Optional local test/GUI bridge. No host transport settings are changed.
enum Action { PlayProbe, Panic, StartCapture, FinishCapture, ClearCapture };
struct Panel : FUnknown {
    virtual void PLUGIN_API action(Action a)=0;
    virtual int PLUGIN_API current(int field)=0;
};
constexpr TUID PanelID=INLINE_UID(0x8F07BA13,0xAC1D418E,0xA43497C8,0x80307BCE);
struct Spec { const char* title; int steps; int initial; const char* low; const char* high; };
constexpr Spec spec[]={
    {"DI monitoring",1,0,"Pass","Mute"},
#ifdef PME_PHASE6
    {"Tracker",1,0,"Ensemble","Joint (v0.1)"},
#else
    {"Tracker",1,0,"Joint","Selective"},
#endif
    {"Sensitivity",24,12,nullptr,nullptr},
    {"Release",40,10,nullptr,nullptr},
    {"MPE output",1,0,"Channel bends","Note expression"},
    {"Bypass",1,0,"Off","On"}
};
inline double normal(unsigned i, int v){return std::clamp(double(v)/spec[i].steps,0.,1.);}
inline int plain(unsigned i,double v){return std::isfinite(v)?int(std::round(std::clamp(v,0.,1.)*spec[i].steps)):spec[i].initial;}
inline void wide(char16* out,const char* in){
    int i=0;
    while(i<127 && in[i]) {out[i]=in[i];i++;}
    out[i]=0;
}
inline void label(char* dest,unsigned i,int v){
    if(i==Sensitivity) std::snprintf(dest,48,"%+d dB",v-12);
    else if(i==ReleaseTime) std::snprintf(dest,48,"%d ms",v+6);
    else std::snprintf(dest,48,"%s",v?spec[i].high:spec[i].low);
}
}
