import pathlib, subprocess, os, hashlib, struct, time, shutil
import sys
sys.stdout.reconfigure(encoding="utf-8")

R = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
VP = R / "work_VP_V57_final"
VPY = r"<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe"

# Clean out dir to force full rebuild of receiver.o (session.h changed); keep source files only
shutil.rmtree(VP / "out", ignore_errors=True)
assert not (VP / "out").exists()

env = dict(os.environ)
env["CP_EXE_TAG"] = "VP"
env["CP_HOST_FIX"] = "1"
env["CP_TILE_NAME"] = "carplay ultra"
env["PYTHONUTF8"] = "1"

t0 = time.time()
print("Starting VP cross-compile (identical flags to UY/V40)...", flush=True)
r = subprocess.run([VPY, "-B", str(VP / "build.py")], capture_output=True, text=True, env=env, timeout=1200)
print(f"build.py finished in {time.time()-t0:.1f}s rc={r.returncode}", flush=True)
print("--- stdout tail ---")
print(r.stdout[-3000:])
print("--- stderr tail ---")
print(r.stderr[-6000:])
assert r.returncode == 0, "build.py failed"

v_ex = VP / "out" / "CarPlayVP.exe"
r_ex = VP / "out" / "CarPlayVPRx.exe"
assert v_ex.is_file() and r_ex.is_file(), "expected VP executables missing"

v = v_ex.read_bytes()
rx = r_ex.read_bytes()

def pe_machine(b):
    off = struct.unpack_from("<I", b, 0x3c)[0]
    return struct.unpack_from("<H", b, off + 4)[0]

def pe_imports(b):
    off = struct.unpack_from("<I", b, 0x3c)[0]
    opt = off + 24
    magic = struct.unpack_from("<H", b, opt)[0]
    dd = opt + (96 if magic == 0x10b else 112)
    imp_rva, _ = struct.unpack_from("<II", b, dd + 8)
    nsec = struct.unpack_from("<H", b, off + 6)[0]
    sec_off = opt + struct.unpack_from("<H", b, off + 20)[0]
    secs = []
    for i in range(nsec):
        o = sec_off + 40 * i
        vsz, va, rsz, rptr = struct.unpack_from("<IIII", b, o + 8)
        secs.append((va, max(vsz, rsz), rptr))
    def r2o(rva):
        for va, sz, rp in secs:
            if va <= rva < va + sz:
                return rp + (rva - va)
        raise ValueError(hex(rva))
    out = []
    o = r2o(imp_rva)
    while True:
        oft, ts, fc, name_rva, ft = struct.unpack_from("<IIIII", b, o)
        if oft == 0 and name_rva == 0:
            break
        no = r2o(name_rva)
        out.append(b[no:b.index(b"\x00", no)].decode("latin1"))
        o += 20
    return out

v_imp, r_imp = pe_imports(v), pe_imports(rx)
print("View machine=0x%04x size=%d imports=%s" % (pe_machine(v), len(v), v_imp))
print("Rx   machine=0x%04x size=%d imports=%s" % (pe_machine(rx), len(rx), r_imp))
assert pe_machine(v) == 0x01C2 and pe_machine(rx) == 0x01C2
assert not any("bt" in x.lower() or "blue" in x.lower() for x in v_imp), v_imp
assert r_imp == ["COREDLL.dll"], r_imp

u16 = lambda x: x.encode("utf-16-le")
assert u16("CarPlayVPRx.exe") in v
assert u16("VP/V57 probe(1):") in v
assert u16("UY/V40 probe(1):") not in v
assert u16("CarPlayUYRx.exe") not in v and u16("CarPlayUY.exe") not in v
assert b"btapi4.dll" not in v and b"btapi4.dll" not in rx

for needle in (
    b"maps:/car/instrumentcluster?maneuverLayout=topAligned&showETA=yes",
    b"iAPChannel",
    b"iAPSendMessage",
    b"displayPanels",
    b"showsInstruments",
    b"Instrument Cluster",
    u16("StartRouteGuidanceUpdates"),
    u16("IdentificationInformation"),
    b"E9459FD0-BCAD-4C45-820F-1E72447EF2F2",
    u16("VP/V57 UY-V40 base + friend U10 iAP2/111"),
):
    assert needle in rx, ("missing Rx marker", needle[:60])
for bad in (
    b"showSpeedLimit=user",
    b"altScreenSuggestUIURLs",
    b"setNightMode",
    b"inside.c",
    b"luka",
    b"xc60_layout",
    b"SensusWiredAuto",
    b"mapwake",
):
    assert bad not in rx, ("forbidden Rx string", bad)
assert rx.count(b"maps:/car/instrumentcluster") == 1
print("VP BINARY CROSS-CHECKS PASSED")
sha = lambda b: hashlib.sha256(b).hexdigest()
print("CarPlayVP.exe   sha256:", sha(v))
print("CarPlayVPRx.exe sha256:", sha(rx))
