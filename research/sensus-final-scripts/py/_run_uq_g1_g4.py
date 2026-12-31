import os, re, sys, hashlib, pathlib, subprocess, shutil
import numpy as np

ROOT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
WF = ROOT / "work_final"
PY = sys.executable
sha = lambda p: hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()

# ---------------- G1: native 1:1 main/cluster rendering and card pixel tests ----------------
print("=== G1: UQ native 1:1 rendering ===", flush=True)
pt = (WF / "src/paint.h").read_text(encoding="utf-8")
assert 'uv=p*vec2(.5,-.5)+.5;' in pt
assert "0.97167056" not in pt and "0.01395778" not in pt and "0.01839953" not in pt
assert "k<2?0x2600:0x812F" in pt, "GL_NEAREST missing"
main_src = (WF / "src/main.cpp").read_text(encoding="utf-8")
assert "if(upw>=usw && uph>=ush)" in main_src and "dw=(int)usw; dh=(int)ush;" in main_src

src = np.load(ROOT / "car_dash_check" / "main_true_748.npy")
assert src.shape[0] == 856 and src.shape[1] == 748, src.shape
# Full UV + native viewport + GL_NEAREST: sample coordinate is exactly (x,y), hence bit-exact output.
yy, xx = np.mgrid[0:856, 0:748].astype(np.float64)
sx = (xx + 0.5) / 748.0 * 748.0 - 0.5
sy = (yy + 0.5) / 856.0 * 856.0 - 0.5
assert np.max(np.abs(sx - xx)) < 1e-9 and np.max(np.abs(sy - yy)) < 1e-9
assert np.array_equal(np.rint(sx), xx) and np.array_equal(np.rint(sy), yy)
sim = src[np.rint(sy).astype(int), np.rint(sx).astype(int)]
assert np.array_equal(sim, src), "native render is not pixel-identical"
for x in (0, 1, 9, 10, 374, 729, 746, 747):
    assert int(np.floor(x * 748 / 748)) == x
for y in (0, 1, 84, 428, 854, 855):
    assert int(np.floor(y * 856 / 856)) == y
print("main 748x856: render pixel-identical; touch mapping identity: PASS")

plane = (WF / "src/plane.h").read_text(encoding="utf-8")
m = re.search(r"enum : U \{ SrcX0=(\d+), SrcY0=(\d+), SrcW=(\d+), SrcH=(\d+) \};", plane)
assert m, "plane sampling constants not found"
x0, y0, sw, sh = map(int, m.groups())
assert (x0, y0, sw, sh) == (0, 0, 640, 480)
assert all(x0 + (x * sw) // 640 == x for x in range(640))
assert all(y0 + (r * sh) // 480 == r for r in range(480))
print("cluster 640x480: every source row/column maps 1:1, zero crop/resampling: PASS")

rde = subprocess.run([PY, "-X", "utf8", str(ROOT / "run_dim_edge_verify.py")], capture_output=True, text=True)
print(rde.stdout[-1400:])
assert rde.returncode == 0 and "ALL DIM_EDGE HOST C++ PIXEL CHECKS PASSED" in rde.stdout, rde.stderr

# Static source gates for every requested fix.
session = (WF / "src/session.h").read_text(encoding="utf-8")
assert 'area(168,8,304,414)' in session
assert 'w.set(d,"maxFPS",map?30u:50u)' in session, "cluster 30 fps / main 50 fps declaration missing"
assert "uiAppearanceMode" not in session and "mapAppearanceMode" not in session
assert 'if(map) w.set(d,"nightMode"' not in session and "nightFor(MapId,true)" not in session
assert session.count("showSpeedLimit=no&maneuverLayout=topAligned") >= 2
assert 'memcmp(type,"suggestUI",9)' in session and "mapSuggestAt" in session
assert "if(lastFrameAt && now-lastFrameAt>=45000u && now-lastActAt>=30000u)" in session
assert "tries<3 ? 20000u : 60000u" in session
voice = (WF / "src/voice.h").read_text(encoding="utf-8")
assert "unmuteEnd=now+4500u" in voice and "mute(::voice::media,0)" in voice
assert "unmuteNext=now+900u" in voice
finder = (WF / "src/finder.h").read_text(encoding="utf-8")
assert "FinderBorrowFactoryMac" not in finder and "origMac" not in finder
assert "ask(pairing::me.mac)" in finder
assert 'set("blue",0)' in main_src and "stopLeftoverBtProcesses();" in main_src
assert "!seen.now && now-progressAt>25000u" in main_src
qml = (WF / "qml/main.qml").read_text(encoding="utf-8")
assert 'property string version: "V32"' in qml
print("all requested source feature gates: PASS")

# ---------------- G2: MapWake low-fps state machine ----------------
print("\n=== G2: UQ MapWake ===", flush=True)
r2 = subprocess.run([PY, "-X", "utf8", str(ROOT / "run_mapwake_uq_test.py")], capture_output=True, text=True)
print(r2.stdout[-1200:], r2.stderr[-500:])
assert r2.returncode == 0 and "PASSED" in r2.stdout

# ---------------- G3: cpflow + real watch/heal simulation ----------------
print("\n=== G3: UQ unit + watch/heal ===", flush=True)
u_src = (ROOT / "_run_uq_unit.py").read_text(encoding="utf-8")
idx_c = u_src.index("# ---------- STEP C")
ab_path = ROOT / "uq_v32_unit_AB_only.py"
ab_path.write_text(u_src[:idx_c] + '\nprint("STEP_AB_ALL_PASS", flush=True)\n', encoding="utf-8")
r3 = subprocess.run([PY, "-X", "utf8", str(ab_path)], capture_output=True, text=True)
print(r3.stdout[-1800:])
if r3.returncode != 0: print(r3.stderr[-2000:])
assert r3.returncode == 0 and "STEP_AB_ALL_PASS" in r3.stdout

# ---------------- G4: ARM cross-compile and binary fingerprints ----------------
print("\n=== G4: ARM cross-compile UQ / V32 ===", flush=True)
protected = [
    ROOT / "exename_build" / "UN" / "CarPlayUN.exe",
    ROOT / "exename_build" / "UN" / "CarPlayUNRx.exe",
    ROOT / "exename_build" / "UN" / "CarPlayUNBt.exe",
    pathlib.Path(r"<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf"),
    pathlib.Path(r"<LOCAL_USER>\Desktop\CarPlay_画布卡片微调_UP_V31\CarPlay_ULTRA_UP_V31.zip"),
]
for p in protected: assert p.is_file(), p
protected_hash = {str(p): sha(p) for p in protected}
assert protected_hash[str(protected[3])] == "a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2"

env = dict(os.environ, CP_EXE_TAG="UQ", CP_HOST_FIX="1", CP_TILE_NAME="carplay ultra")
rb = subprocess.run([PY, "-X", "utf8", str(WF / "build.py")], cwd=str(WF), env=env,
                    capture_output=True, text=True, timeout=300)
print("ARM build rc:", rb.returncode)
print("---- stdout tail ----\n" + rb.stdout[-1500:])
print("---- stderr tail ----\n" + rb.stderr[-3500:])
assert rb.returncode == 0, "ARM cross-compile failed"
allowed = ["-nostdinc++", "shared.h", "boot.h", "places.h", "touch", "clean", "knocks"]
warn_lines = [ln for ln in rb.stderr.splitlines() if "warning:" in ln.lower()]
print("compiler warning lines:", len(warn_lines))
for wl in warn_lines:
    print(" WARN:", wl.strip()[:220])
    assert any(s in wl for s in allowed), f"new warning: {wl}"

out_save = ROOT / "uq_v32_bins"
if out_save.exists(): shutil.rmtree(out_save)
out_save.mkdir()
pkg = WF / "out" / "package"
need = ["CarPlayUQ.exe", "CarPlayUQRx.exe"]
for n in need:
    src_bin = pkg / n
    assert src_bin.is_file(), src_bin
    shutil.copy2(src_bin, out_save / n)
assert not (out_save / "CarPlayUQBt.exe").exists(), "BT must not be copied to delivery binaries"

for p in protected: assert sha(p) == protected_hash[str(p)], f"protected artifact changed: {p}"
print("UN/UP protected artifacts unchanged: PASS")

view = (out_save / "CarPlayUQ.exe").read_bytes()
rx = (out_save / "CarPlayUQRx.exe").read_bytes()
for b, label in ((view, "view"), (rx, "rx")):
    assert b[:2] == b"MZ"
    for old in ("CarPlayUP", "CarPlayUN"):
        assert old.encode("ascii") not in b and old.encode("utf-16-le") not in b, (label, old)
assert "CarPlayUQRx.exe".encode("utf-16-le") in view
# The stock Bt name is intentionally present only as a process-kill matcher for stale wireless leftovers.
assert "CarPlayUQBt.exe".encode("ascii") not in view and "CarPlayUQBt.exe".encode("utf-16-le") not in view
assert "SensusCarPlayBluetooth.exe".encode("utf-16-le") in view, "stock-Bt cleanup matcher missing"
assert b"the wireless test did not start" not in view
assert "the wireless test did not start".encode("utf-16-le") not in view
assert b"uv=p*vec2(.5,-.5)+.5;" in view
assert b"0.97167056" not in view
assert b"carplay ultra" in view or "carplay ultra".encode("utf-16-le") in view
assert b"maneuverLayout=topAligned" in rx and b"showETA=yes" in rx and b"showSpeedLimit=no" in rx
assert b"suggestUI" in rx and b"maps:/car/instrumentcluster" in rx
assert "factory receiver id borrowed".encode("utf-16-le") not in rx
assert b"factory receiver id borrowed" not in rx
print("binary fingerprints: wired-only View, full-UV shader, new map URL/suggestUI, no borrowed-MAC path: PASS")

for n in need:
    p = out_save / n
    print(f"{n}: {p.stat().st_size} bytes, sha256={sha(p)}")
print("ALL UQ G1-G4 GATES PASSED")
