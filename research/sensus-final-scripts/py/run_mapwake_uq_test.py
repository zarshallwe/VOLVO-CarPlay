import pathlib, re, subprocess

root = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
PY = r"<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe"
t = (root / "work_final/src/session.h").read_text(encoding="utf-8")
m = re.search(r"struct MapWake \{.*?\n\};", t, re.S)
assert m, "MapWake struct not found"

cpp = r'''
#include <cstdio>
#include <vector>
__STRUCT_CODE__
static int checks=0;
#define CHECK(c,m) do { ++checks; if(!(c)) { std::printf("FAIL line %d: %s\n",__LINE__,m); return 1; } } while(0)
int main() {
    // Not live: silent and reset.
    { MapWake w; for(unsigned t=0;t<100000;t+=10) CHECK(w.tick(false,0,t)==MapWake::None,"offline silent"); }

    // A static or 0.2 fps map must NOT be re-asked: one initial AskTarget only, never AskRoot.
    {
        MapWake w; unsigned count=0; std::vector<unsigned> at,acts;
        for(unsigned t=0;t<=120000;t+=10) {
            if(t==400 || (t>=5000 && t%5000==0)) ++count;
            MapWake::Act a=w.tick(true,count,t);
            if(a!=MapWake::None) { at.push_back(t); acts.push_back((unsigned)a); }
            CHECK(a!=MapWake::AskRoot,"never AskRoot on low fps");
        }
        CHECK(at.size()==1 && at[0]==0 && acts[0]==MapWake::AskTarget,"0.2fps only initial target");
        CHECK(w.confirmed,"single frame confirms liveness");
    }

    // No frame at all: finite 20s,20s,60s backoff; no 3.5s retry storm.
    {
        MapWake w; std::vector<unsigned> at;
        for(unsigned t=0;t<=130000;t+=10) if(w.tick(true,0,t)==MapWake::AskTarget) at.push_back(t);
        CHECK(at.size()==4,"no-frame ask count");
        CHECK(at[0]==0 && at[1]==20000 && at[2]==40000 && at[3]==100000,"20/20/60s backoff timeline");
    }

    // Confirmed stream then frozen: first gentle re-ask at lastFrame+45s, then 30s cooldown.
    {
        MapWake w; unsigned count=0; std::vector<unsigned> reask;
        for(unsigned t=0;t<=100000;t+=10) {
            if(t>=100 && t<=20000 && t%1000==0) ++count;
            MapWake::Act a=w.tick(true,count,t);
            if(t>20000 && a==MapWake::AskTarget) reask.push_back(t);
            CHECK(a!=MapWake::AskRoot,"freeze never AskRoot");
        }
        CHECK(reask.size()==2 && reask[0]==65000 && reask[1]==95000,"45s drought +30s cooldown");
    }

    // Drop/reconnect: immediate fresh target, no stale state.
    {
        MapWake w;
        CHECK(w.tick(true,0,1000)==MapWake::AskTarget,"initial target");
        CHECK(w.tick(false,0,5000)==MapWake::None,"drop silent");
        CHECK(!w.askedOnce && !w.confirmed && w.tries==0,"drop reset");
        CHECK(w.tick(true,0,6000)==MapWake::AskTarget,"reconnect immediate target");
    }

    // GetTickCount wraparound.
    {
        MapWake w; unsigned base=0xFFFFFF00u;
        CHECK(w.tick(true,0,base)==MapWake::AskTarget,"wrap initial");
        unsigned second=0;
        for(unsigned k=1;k<=3000;k++) { unsigned now=base+k*10u; if(w.tick(true,0,now)==MapWake::AskTarget) { second=now; break; } }
        CHECK(second==base+20000u,"wrap backoff works");
    }
    std::printf("ALL %d UQ MapWake checks PASSED\n",checks);
    return 0;
}
'''.replace("__STRUCT_CODE__", m.group(0))

src = root / "test_mapwake_uq.cpp"
exe = root / "test_mapwake_uq.exe"
src.write_text(cpp, encoding="utf-8")
r = subprocess.run([PY,"-m","ziglang","c++","-O2","-std=c++17","-Wall","-Wextra",str(src),"-o",str(exe)],capture_output=True,text=True)
print(r.stdout, r.stderr)
assert r.returncode==0
r2=subprocess.run([str(exe)],capture_output=True,text=True)
print(r2.stdout, r2.stderr)
assert r2.returncode==0 and "PASSED" in r2.stdout
