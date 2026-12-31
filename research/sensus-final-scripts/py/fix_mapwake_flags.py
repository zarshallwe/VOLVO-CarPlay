import pathlib, subprocess
from PIL import Image

root = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
wf = root / "work_final"
PY = r"<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe"

p = wf / "src/session.h"
t = p.read_text(encoding="utf-8")
old_s = '''struct MapWake {
    bool confirmed;
    unsigned tries, phase, phaseAt, lastActAt, watchAt, lastCount, sampleFrames, sampleStart, lastFrameAt;
    enum Act : unsigned { None=0, AskTarget=1, AskRoot=2 };
    void reset() { confirmed=false; tries=phase=phaseAt=lastActAt=watchAt=lastCount=sampleFrames=sampleStart=lastFrameAt=0; }
    Act tick(bool live,unsigned count,unsigned now) {
        if(!live) { if(confirmed||tries||phase||lastActAt) reset(); return None; }
        if(watchAt==0 || now-watchAt>=500) {
            const unsigned delta = watchAt==0 ? 0u : (count>=lastCount ? count-lastCount : 0u);
            if(delta) lastFrameAt=now;
            if(watchAt!=0 && now-sampleStart>=3000) {
                if(!confirmed && lastActAt!=0 && sampleFrames+delta>=6) { confirmed=true; phase=0; }
                sampleStart=now; sampleFrames=delta;
            } else sampleFrames+=delta;
            watchAt=now; lastCount=count;
        }
        if(confirmed) {
            if(lastFrameAt!=0 && now-lastFrameAt<10000u) return None;
            reset();
        }
        if(phase==1) {
            if(now-phaseAt<500u) return None;
            phase=0; lastActAt=now;
            return AskTarget;
        }
        if(lastActAt==0) {
            lastActAt=now; tries=1; sampleStart=now; sampleFrames=0; watchAt=now; lastCount=count;
            return AskTarget;
        }
        const unsigned interval = tries<12 ? 3500u : 10000u;
        if(now-lastActAt<interval) return None;
        lastActAt=now; ++tries;
        if((tries&1u)==0) { phase=1; phaseAt=now; return AskRoot; }
        return AskTarget;
    }
};'''
new_s = '''struct MapWake {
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
};'''
assert t.count(old_s) == 1
t = t.replace(old_s, new_s)
p.write_text(t, encoding="utf-8")
print("MapWake updated with explicit flags (no 0-sentinel)")

# Also make smaller PNG for reliable Read of latest_main_small
d = root / "car_dash_check"
im = Image.open(d / "latest_main_small.jpg")
im.thumbnail((900, 1200))
im.save(d / "latest_main_view.png")
print("saved latest_main_view.png", im.size)

# Re-run MapWake test (script reads struct fresh from session.h)
r = subprocess.run([PY, "-X", "utf8", str(root / "run_mapwake_test.py")], capture_output=True, text=True)
print(r.stdout)
print(r.stderr)
assert r.returncode == 0, "MapWake tests failed"
