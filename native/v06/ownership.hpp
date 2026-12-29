#pragma once
#include "dsp.hpp"

// An observed upper peak may be part of an already-ringing string.
// Keep phase and amplitude separate. The instantaneous period of a single
// dominant partial can change by an octave with no physical second attack.
namespace pitch::focus {
struct Ownership {
    static constexpr int orders = 12;
    struct View {
        Tick end = 0;
        Z line[orders + 1]{};
        double total = 0, high = 0;
        int top = 1;
        double strength() const { return line[top].power() / max(total, 1.e-16); }
    };
    View ring[32]{};
    int head = 0, valid = 0, id = 0, index = -1;
    unsigned enabled = 0;
    double base = 0, per = 0;
    Tick lastStrong = never, gapAt = never;
    int dominant = 0;

    void reset() {
        head = valid = id = dominant = 0;
        enabled = 0;
        index = -1;
        lastStrong = gapAt = never;
    }
    const View& past(int n = 0) const { return ring[(head - n) & 31]; }

    // Use the lighter half of the 2 ms hops. End is measured at the actual
    // quarter-rate sample used, including alternating hop sizes at 44.1 kHz.
    template<class Tracker>
    void observe(const Tracker& s, const Spectrum& sp, const double* x, Tick u, const Options& o) {
        enabled = o.rapid & active ? o.experiments : 0;
        if(!enabled) return;
        int sole = -1;
        for(int i = 0; i < 6; i++) if(s.held[i].id) {
            auto& v = s.held[i];
            if(sole >= 0 || v.key < 35 || v.key > 45 || v.link || v.ensemble ||
               v.fromChord || v.handoff != never || abs(v.pitch - v.key) > .68) {
                reset();
                return;
            }
            sole = i;
        }
        if(sole < 0 || u - s.held[sole].born < s.samples(52)) {
            reset();
            return;
        }
        auto& v = s.held[sole];
        if(id != v.id) {
            lastStrong = gapAt = never;
            dominant = valid = 0;
            id = v.id;
            index = sole;
            base = hz(v.key);
            per = tau * base / sp.r;
        }
        // A physical touch before a second strike can remove the whole
        // sound while the long spectral estimate still looks stable. Test
        // a short RMS window against an earlier part of the same signal.
        if((enabled & contactGap) && valid>=12 && s.energy<.32*std::sqrt(past(5).total)){
            int n=sp.samples(24), delay=sp.samples(21);
            double previous=rms(x-n-delay,n);
            if(previous>3*o.threshold && s.energy<.31*previous)gapAt=u;
        }
        if(s.turn % 2) return;
        head = (head + 1) & 31;
        valid = min(32, valid + 1);
        auto& a = ring[head];
        a = {};
        a.end = (u + 1) / 4;
        int n = min(384, 1 + rnd(2 * sp.r / base));
        for(int k = 1; k <= orders; k++) {
            a.line[k] = sp.project(x,n,k*per) * (2./(n-1));
            a.total += a.line[k].power();
            if(a.line[k].power() > a.line[a.top].power()) a.top = k;
        }
        int w = sp.samples(6);
        for(int j = -w; j < 0; ++j)
            a.high += sq(x[j] - 2*x[j-1] + x[j-2]);
        a.high /= w;
        if(valid >= 4 && a.top > 1 && a.top <= orders && a.strength() > .72 &&
           a.total > 3 * sq(o.threshold) && abs(velocityError(a.top,3)) < .40) {
            lastStrong = u;
            dominant = a.top;
        }
    }

    double velocityError(int k, int gap) const {
        auto& a = past();
        auto& b = past(gap);
        double angle = k * per * (a.end-b.end);
        double offset = wrap((a.line[k]*b.line[k].conj()).phase() - angle);
        return 12 * std::log2(clip(1+offset/angle,.88,1.12));
    }

    // Test how far each complex coefficient rotates away from its local
    // angular velocity. Multiplying an old line by a positive scalar is free.
    double phaseError(int k, int gap) const {
        auto& a = past();
        auto& b = past(gap);
        auto& c = past(2*gap);
        auto across = a.line[k]*c.line[k];
        auto twice = b.line[k]*b.line[k];
        return abs(wrap((across*twice.conj()).phase() - k*per*(a.end+c.end-2*b.end)));
    }

    int anchors() const {
        auto& a = past();
        auto& b = past(8);
        int agreeing = 0;
        for(int k = 1; k <= 8; ++k) {
            if(a.line[k].power() < .004*a.total || b.line[k].power() < .00004*b.total) continue;
            if(phaseError(k,6)<.63 && abs(velocityError(k,4))<.38) ++agreeing;
        }
        return agreeing;
    }

    // Forecast past the gap from two intact views 36 ms apart. Continuing
    // the same partial phases through a large change in sound level is
    // evidence against the interpretation as a second pick.
    bool coherent() const {
        if(!(enabled & reunion) || valid<28)return false;
        auto& a=past();
        auto& b=past(18);
        auto& c=past(27);
        double shared=0;
        int votes=0;
        for(int k=1;k<=orders;k++){
            double now=a.line[k].power();
            if(now<.004*a.total || b.line[k].power()<.003*b.total ||
               c.line[k].power()<.002*c.total)continue;
            auto d=c.line[k]*b.line[k].conj();
            auto e=(a.line[k]*b.line[k].conj())*d*d;
            auto phase=wrap(e.phase()-k*per*(a.end+2*c.end-3*b.end));
            if(abs(phase)<.79){++votes;shared+=now;}
        }
        return votes>=3 && shared>.72*a.total;
    }

    template<class Tracker>
    bool alone(const Tracker& s) const {
        if(index < 0 || !id || id != s.held[index].id || valid < 20) return false;
        for(auto& h : s.held) if(h.id && h.id != id) return false;
        return true;
    }

    template<class Tracker, class Group>
    bool explains(const Tracker& s, const Group& g, int slot, Decisions::Action why) const {
        if(!enabled || !alone(s)) return false;
        auto& v = s.held[index];
        auto& a = past();
        auto& b = past(8);
        // A verified new cycle after sustained contact, with substantially
        // more high-band pick noise than before contact, can arrive before
        // the long harmonic view has cleared the preceding vibration.
        if(why==Decisions::PostContact && slot==index && valid>=24 &&
           a.high+past(1).high>9*(past(19).high+past(23).high))return false;
        if(slot==index && g.key==v.key && s.now-gapAt<s.samples(90) && coherent())return true;
        if(slot == index && g.key == v.key && (enabled & returnPick) &&
           (s.now-gapAt>=s.samples(96) || (why!=Decisions::LowAttack &&
             (s.now-s.lastPick>=s.samples(38) || s.pick.depth<7))) &&
           ((dominant && s.now-lastStrong < s.samples(88)) || a.total>2.6*b.total ||
            (a.high<2.5*b.high && (past(8).strength()>.4 || anchors()>=5)))) {
            // When energy returns from a single partial, the older quiet
            // harmonics can resurface with their original relative phases.
            int carry = 0;
            for(int h=1; h<=8; h++)
                if(a.line[h].power() > .009*a.total && b.line[h].power() > .00004*b.total &&
                   phaseError(h,6) < .72) ++carry;
            if((carry>=4 && phaseError(1,6)<.56 && phaseError(2,6)<.56) ||
               (dominant && carry>=2 && phaseError(dominant,6)<1.15) ||
               (carry>=3 && anchors()>=3 && phaseError(1,6)<.47)) return true;
        }
        if(!(enabled & owner) || slot>=0 || g.pitch<v.pitch+9) return false;
        double ratio = hz(g.pitch)/hz(v.pitch);
        int k = rnd(ratio);
        if(k < 2 || k > orders || abs(12*std::log2(ratio/k)) > .55) return false;
        // Give a genuine independently struck series priority. A single
        // rising partial, even a loud one, is insufficient by itself.
        int newLines = 0;
        for(int h=k; h<=orders; h+=k)
            if(a.line[h].power() > max(.001*a.total,1.8*b.line[h].power()) &&
               phaseError(h,8) > .65) ++newLines;
        if(newLines>=2) return false;
        // A new pick can initially leave the slow low-order phases
        // almost untouched. Listen for a broadband onset arriving first.
        if(k>=4 && s.now-s.lastPick<s.samples(30) && s.now-s.pick.crest<s.samples(20) &&
           s.pick.depth>5.5 && sq(s.strongest)>max(.000002,16*b.high))return false;
        if(s.now-gapAt<s.samples(90) && coherent())return true;
        if(k>=4 && phaseError(k,8)<.48 && anchors()>=3) return true;
        if((why == Decisions::Upper || why == Decisions::Period || why == Decisions::QuickPeriod) && k>=4 &&
           (phaseError(k,8)<.88 || (a.strength()>.51 && a.top>1 && k%a.top==0)))
            return true;
        return dominant && s.now-lastStrong<s.samples(64) &&
               (k%dominant==0 || dominant%k==0) && phaseError(dominant,6)<.9 &&
               (s.now-s.lastPick>s.samples(48) || a.high<max(.000001,b.high*3.));
    }

    template<class Tracker>
    bool continues(Tracker& s, int i, const Spectrum& sp, const double* x,
                   const Options& o, Batch& out) const {
        if(!(enabled & support) || index != i || !alone(s)) return false;
        auto& v=s.held[i];
        if(v.loss==never) return false;
        // A previously identified harmonic takeover can continue through
        // a level fluctuation. Other losses get the full release test.
        if(s.now-v.loss<s.samples(o.grace) &&
           (!dominant || s.now-lastStrong>s.samples(72))) return false;
        auto& a = past();
        if(a.total < 1.4*sq(o.threshold)) return false;
        // After the bass has been muted, a quieter octave can keep
        // several *even* lines phase-locked. It owns none of the root.
        if(a.line[1].power() < .00045*a.total &&
           (a.strength()<.87 || a.total < .08*past(11).total)) return false;
        int k=a.top;
        double delta=velocityError(k,3);
        bool steady=k>1 && a.strength()>.59 && abs(delta)<.48 &&
                    abs(v.pitch-v.key-delta)<.52 && past(3).line[k].power()>.12*a.total;
        // During harmonic takeover a rise on one stable partial can look
        // like contact. Check for a new transient or loss of continuity.
        bool back=s.now-gapAt<s.samples(90) && coherent();
        if(!back && s.now-gapAt<s.samples(96) &&
           (s.now-s.lastPick<s.samples(66) || (!steady && s.pick.depth>2.4)))return false;
        if(!back && !steady && (anchors()<3 || a.high>max(.000001,4*past(8).high))) return false;
        // A new pick can temporarily blank the old spectrum. Let the
        // ordinary release clock run during a strong, recent transient.
        if(s.now-s.lastPick<s.samples(28) && s.pick.depth>3.5 && !steady && !back) return false;
        double level = std::sqrt(.5*a.total);
        // Never extend into a physical mute on a stale spectral frame.
        int n=sp.samples(9);
        if(rms(x-n,n)<max(.25*o.threshold,.28*level)) return false;
        v.loss=never;
        v.level += .22*(level-v.level);
        v.peak=max(v.level,.96*v.peak);
        if(steady) s.adjust(v,v.pitch+clip(.23*(v.key+delta-v.pitch),-.052,.052),out);
        return true;
    }
};
} // namespace pitch::focus
