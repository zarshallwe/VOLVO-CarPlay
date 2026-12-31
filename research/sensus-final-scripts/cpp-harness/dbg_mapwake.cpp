#include <cstdio>
struct MapWake {
    bool confirmed, askedOnce, watching, hasFrameAt;
    unsigned tries, phase, phaseAt, lastActAt, watchAt, lastCount, sampleFrames, sampleStart, lastFrameAt;
    enum Act : unsigned { None=0, AskTarget=1, AskRoot=2 };
    void reset() { confirmed=askedOnce=watching=hasFrameAt=false; tries=phase=phaseAt=lastActAt=watchAt=lastCount=sampleFrames=sampleStart=lastFrameAt=0; }
    Act tick(bool live,unsigned count,unsigned now) {
        if(!live) { if(confirmed||tries||phase||askedOnce||watching) reset(); return None; }
        if(!watching || now-watchAt>=500) {
            const unsigned delta = watching && count>=lastCount ? count-lastCount : 0u;
            if(delta) { lastFrameAt=now; hasFrameAt=true; }
            if(watching && now-sampleStart>=3000) {
                if(!confirmed && askedOnce && sampleFrames+delta>=6) { confirmed=true; phase=0; }
                sampleStart=now; sampleFrames=delta;
            } else if(watching) sampleFrames+=delta;
            else { sampleStart=now; sampleFrames=0; }
            watching=true; watchAt=now; lastCount=count;
        }
        if(confirmed) {
            if(hasFrameAt && now-lastFrameAt<10000u) return None;
            reset();
        }
        if(phase==1) {
            if(now-phaseAt<500u) return None;
            phase=0; lastActAt=now;
            return AskTarget;
        }
        if(!askedOnce) {
            askedOnce=true; lastActAt=now; tries=1;
            sampleStart=now; sampleFrames=0; watching=true; watchAt=now; lastCount=count;
            return AskTarget;
        }
        const unsigned interval = tries<12 ? 3500u : 10000u;
        if(now-lastActAt<interval) return None;
        lastActAt=now; ++tries;
        if((tries&1u)==0) { phase=1; phaseAt=now; return AskRoot; }
        return AskTarget;
    }
};
int main() {
    MapWake w;
    unsigned count = 0;
    for (unsigned t = 0; t <= 5000; t += 10) {
        if (t == 400) count = 1;
        MapWake::Act a = w.tick(true, count, t);
        if (a != MapWake::None || t == 3490 || t == 3500 || t == 3510 || t == 4000) {
            std::printf("t=%u act=%u askedOnce=%d watching=%d lastActAt=%u tries=%u phase=%u phaseAt=%u confirmed=%d\n",
                t, (unsigned)a, (int)w.askedOnce, (int)w.watching, w.lastActAt, w.tries, w.phase, w.phaseAt, (int)w.confirmed);
        }
    }
    std::fflush(stdout);
    return 0;
}
