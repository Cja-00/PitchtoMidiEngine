#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <numbers>
namespace pitch {
using Tick = int64_t;
// u is relative to the current input epoch, inclusive. Channels are one-based.
enum Kind { On, Off, Bend, Control };
struct Message {
    Kind kind;
    int channel, value, amount, id;
};
struct Batch {
    Message e[64];
    int n = 0;
    bool overflow = false;
    void add(Kind type, int ch, int value, int amount, int id) {
        if(n < 64) e[n++] = {type,ch,value,amount,id};
        else overflow=true;
    }
};
// The additional studies are selected by offline replay only.
enum class Study { Original, Continuation, Earlier, Verified, Relative };
enum class Retention { Fixed, NoFloor, Adaptive, Partials };
enum class Model { Legacy, Greedy, Joint, Motion, Repick, Coupled };
// Optional one-key observation for the offline harness. No external code is
// called on the sample path, including when a diagnostic is requested.
struct Inspection {
    int key=0;
    Tick at=-1;
    double pitch=0,level=0,score=0,fit=0,motion=0;
    int lines=0,newLines=0,eligible=0,voice=0,reason=0;
    double lagPitch=0,lagError=1,weight=0,age=0,flux=0,amount=0;
};
// Offline only. A bit means that a proposal at that nominal key was
// available on this hop. A proposal need not be a new note or in tune.
struct Proposals {
    Tick at=-1;
    uint64_t period=0,wave=0,spectrum=0,stack=0,eligible=0;
    static uint64_t bit(int key){
        return key>=35&&key<=96?uint64_t(1)<<(key-35):0;
    }
};
// Optional readout from the offline harness. There is no allocation,
// formatting, callback or clock query on the engine side.
struct Decisions {
    enum Action { Period, SpectrumFit, Articulation, WavePair, Damping, PairEnd, Replaced, Chord };
    struct Item {
        Tick time;
        int action,id,ch,key,peaks,attacks;
        double pitch,level,peak,lag,error,age,energy,flux,novelty,weight,change;
        double pick,crestAge;
    };
    Item list[32];
    int n=0;
    bool full=false;
    void add(Item v){
        if(n==32)full=true;
        else list[n++]=v;
    }
};
struct Options {
    bool selective=false;
    double threshold=.002;
    int grace=16;
    Study study=Study::Original;
    Retention retention=Retention::Fixed;
    Model model=Model::Legacy;
    // Offline Phase 5 trial. Scale only evidence to open a fresh voice.
    // Sustaining, renewing and releasing an existing ID keep their rules.
    double entryScale=1.;
    Inspection* inspection=nullptr;
    Decisions* decisions=nullptr;
    Proposals* proposals=nullptr;
};
class Engine {
    struct Core;
    Core* state;
public:
    Engine();
    ~Engine();
    Engine(const Engine&)=delete;
    Engine& operator=(const Engine&)=delete;
    void prepare(int rate);
    void reset();
    void push(double sample, const Options& opt, Batch& out);
};
}
