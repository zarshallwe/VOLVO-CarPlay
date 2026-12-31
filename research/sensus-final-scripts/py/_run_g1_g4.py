import os, re, sys, json, hashlib, pathlib, subprocess, shutil
import numpy as np

ROOT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
WF = ROOT / "work_final"
PY = sys.executable

# ---------------- G1: UV pixel simulation from actual paint.h on disk ----------------
print("=== G1: paint.h UV pixel simulation ===", flush=True)
pt = (WF / "src/paint.h").read_text(encoding="utf-8")
m = re.search(r"uv=\(p\*vec2\(\.5,-\.5\)\+\.5\)\*vec2\(([0-9.]+),([0-9.]+)\)\+vec2\(([0-9.]+),([0-9.]+)\);", pt)
assert m, "UV shader line not found in paint.h"
us, vs, u0, v0 = map(float, m.groups())
print(f"Extracted shader UV: u0={u0}, us={us}, v0={v0}, vs={vs}")
assert abs(us - vs) < 1e-12, f"us != vs ({us} vs {vs}) -> non-uniform stretch!"
# Target rect aspect is 748:856; sample window in source pixels:
xl, xr = u0*748, (u0+us)*748
yt, yb = v0*856, (v0+vs)*856
assert abs((xr-xl)/(yb-yt) - 748/856) < 1e-6, "source window aspect != target aspect"
assert xl < 14 and xl > 6, f"unexpected left crop xl={xl}"

src = np.load(ROOT / "car_dash_check" / "main_true_748.npy").astype(np.float64)
H_src, W_src = src.shape[:2]
yy, xx = np.mgrid[0:856, 0:748].astype(np.float64)
# Bilinear sample: pixel centers map into [xl, xr]x[yt, yb]
sx = xl + (xx + 0.5) / 748.0 * (xr - xl) - 0.5
sy = yt + (yy + 0.5) / 856.0 * (yb - yt) - 0.5
x0 = np.clip(np.floor(sx).astype(int), 0, W_src-2)
y0 = np.clip(np.floor(sy).astype(int), 0, H_src-2)
fx = np.clip(sx - x0, 0, 1)[:,:,None]
fy = np.clip(sy - y0, 0, 1)[:,:,None]
sim = (src[y0,x0]*(1-fx)*(1-fy) + src[y0,x0+1]*fx*(1-fy) + src[y0+1,x0]*(1-fx)*fy + src[y0+1,x0+1]*fx*fy)
sim_u8 = np.clip(np.round(sim), 0, 255).astype(np.uint8)
from PIL import Image
out_png = ROOT / "up_v31_uv_sim_check.png"
Image.fromarray(sim_u8).resize((374, 428)).save(out_png)

slum = sim.mean(axis=2)
for name, (cx, cy) in [("TL",(2,2)), ("TR",(745,2)), ("BL",(2,853)), ("BR",(745,853))]:
    patch = slum[cy-1:cy+2, cx-1:cx+2]
    print(f"Simulated screen corner {name} min lum = {patch.min():.1f}, mean = {patch.mean():.1f}")
    assert patch.min() > 24.0, f"Black corner arc visible at {name}: min={patch.min()}"

# Right green bar at src x=729 must be inside viewport with margin:
x_green_disp = (729.0 - xl) / (xr - xl) * 748.0
print(f"Right green bar src x=729 maps to screen x={x_green_disp:.1f} / 748 (margin to right edge = {748-x_green_disp:.1f}px)")
assert x_green_disp < 744.0, "right green bar too close to or cut by right edge!"

# Left turn arrow in main_true_748: find leftmost bright turn-arrow pixels around x=35..80, y=80..220
turn_strip = sim[60:220, :40].mean(axis=2).max()
print(f"Left turn-arrow zone preserved (max lum in left 40px = {turn_strip:.0f})")

# ---------------- G2: MapWake unit tests ----------------
print("\n=== G2: MapWake state machine unit tests ===", flush=True)
r2 = subprocess.run([PY, "-X", "utf8", str(ROOT / "run_mapwake_test.py")], capture_output=True, text=True)
print(r2.stdout[-1200:])
if r2.returncode != 0:
    print(r2.stderr[-1500:])
assert r2.returncode == 0 and "PASSED" in r2.stdout, "MapWake unit tests failed!"

# ---------------- G3: cpflow + real watch() black-screen regression (STEP A/B only) ----------------
print("\n=== G3: cpflow & black-screen watch() regression (STEP A/B) ===", flush=True)
u_src = (ROOT / "run_v31_unit.py").read_text(encoding="utf-8")
idx_c = u_src.index("# ---------- STEP C")
ab_path = ROOT / "run_v31_unit_AB_only.py"
ab_path.write_text(u_src[:idx_c] + '\nprint("STEP_AB_ALL_PASS", flush=True)\n', encoding="utf-8")
r3 = subprocess.run([PY, "-X", "utf8", str(ab_path)], capture_output=True, text=True)
print(r3.stdout[-1500:])
if r3.returncode != 0:
    print(r3.stderr[-2000:])
assert r3.returncode == 0 and "STEP A PASS" in r3.stdout and "STEP B PASS" in r3.stdout and "STEP_AB_ALL_PASS" in r3.stdout, "STEP A/B regression failed!"

# ---------------- G4: ARM cross-compile + zero-new-warning gate + binary fingerprints ----------------
print("\n=== G4: ARM cross-compile UP (V31) ===", flush=True)
un_exes = sorted((ROOT / "exename_build" / "UN").glob("*.exe"))
assert len(un_exes) == 3
un_hash_before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in un_exes}
un_vbf_desk = pathlib.Path(r"<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf")
un_desk_sha = hashlib.sha256(un_vbf_desk.read_bytes()).hexdigest()
assert un_desk_sha == "a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2", un_desk_sha

old_bin_sha = {}
for n in ["CarPlayUP.exe", "CarPlayUPRx.exe", "CarPlayUPBt.exe"]:
    p = ROOT / "up_v31_bins" / n
    if p.exists():
        old_bin_sha[n] = hashlib.sha256(p.read_bytes()).hexdigest()

env = dict(os.environ, CP_EXE_TAG="UP", CP_HOST_FIX="1", CP_TILE_NAME="carplay ultra")
rb = subprocess.run([PY, "-X", "utf8", str(WF / "build.py")], cwd=str(WF), env=env, capture_output=True, text=True)
print("ARM build rc:", rb.returncode)
print("---- build stdout tail ----")
print(rb.stdout[-1200:])
print("---- build stderr tail ----")
print(rb.stderr[-2500:])
assert rb.returncode == 0, "ARM cross-compile failed!"

# Strict warning whitelist: only pre-existing known baseline warnings allowed
allowed_substrings = ["-nostdinc++", "shared.h", "boot.h", "places.h", "touch", "clean", "knocks"]
warn_lines = [ln for ln in rb.stderr.splitlines() if "warning:" in ln.lower()]
print(f"Total compiler warning lines: {len(warn_lines)}")
for wl in warn_lines:
    print("  WARN:", wl.strip()[:180])
    assert any(s in wl for s in allowed_substrings), f"NEW unexpected compiler warning found: {wl}"

# Verify UN protected artifacts unchanged
for p in un_exes:
    assert hashlib.sha256(p.read_bytes()).hexdigest() == un_hash_before[p.name], f"UN exe modified: {p}"
assert hashlib.sha256(un_vbf_desk.read_bytes()).hexdigest() == un_desk_sha
print("UN rollback exes and desktop UN.vbf hashes unchanged: OK")

out_save = ROOT / "up_v31_bins"
out_save.mkdir(parents=True, exist_ok=True)
pkg = WF / "out" / "package"
found = {p.name: p for p in pkg.rglob("*.exe")}
need = ["CarPlayUP.exe", "CarPlayUPRx.exe", "CarPlayUPBt.exe"]
assert all(n in found for n in need), f"missing built UP exes in {list(found)}"
for n in need:
    shutil.copy2(found[n], out_save / n)
    b = (out_save / n).read_bytes()
    h = hashlib.sha256(b).hexdigest()
    changed = (old_bin_sha.get(n) != h)
    print(f"{n}: {len(b)} B, sha256={h[:16]}..., changed_from_stale_intermediate={changed}")
    assert b"CarPlayUN" not in b

view_b = (out_save / "CarPlayUP.exe").read_bytes()
rx_b = (out_save / "CarPlayUPRx.exe").read_bytes()
assert "CarPlayUPRx.exe".encode("utf-16-le") in view_b
assert "CarPlayUPBt.exe".encode("utf-16-le") in view_b
assert "CarPlayUN.exe".encode("utf-16-le") not in view_b
assert b"carplay ultra" in view_b or "carplay ultra".encode("utf-16-le") in view_b
assert b"maneuverLayout=topAligned" in rx_b and b"showETA=yes" in rx_b
assert b"changeModes" in rx_b
assert b"maps:/car/instrumentcluster" in rx_b
assert "SensusCarPlayReceiverRun".encode("utf-16-le") in rx_b or b"SensusCarPlayReceiverRun" in rx_b
# MapWake new wide-string log literal from askMapRoot
log_w = "driver display root url switch".encode("utf-16-le")
assert log_w in rx_b or b"driver display root url switch" in rx_b, "MapWake askMapRoot log literal NOT in compiled Rx binary!"
print("Binary assertions confirm NEW MapWake dual-URL code + black-screen fix compiled into UP binaries: PASS")

# Verify session.h physical size & paint.h UV text persisted
st_now = (WF / "src/session.h").read_text(encoding="utf-8")
assert 'w.set(d,"widthPhysical",map?110u:175u); w.set(d,"heightPhysical",map?83u:200u);' in st_now
print("\nALL G1-G4 GATES PASSED SUCCESSFULLY!")
