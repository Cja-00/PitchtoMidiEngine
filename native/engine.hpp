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
struct Options { bool selective=false; double threshold=.002; int grace=16; };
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
