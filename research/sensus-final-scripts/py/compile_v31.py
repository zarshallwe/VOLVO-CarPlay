import os, sys, hashlib, subprocess, shutil
from pathlib import Path

ROOT = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
WF = ROOT / "work_final"
PY = sys.executable

un_exes = sorted((ROOT / "exename_build" / "UN").glob("*.exe"))
assert len(un_exes) == 3, f"expected 3 UN exes, got {un_exes}"
un_hash_before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in un_exes}
un_vbf_desk = Path(r"<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf")
un_desk_sha = hashlib.sha256(un_vbf_desk.read_bytes()).hexdigest()
assert un_desk_sha == "a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2", un_desk_sha
print("Baseline UN protected:", list(un_hash_before.keys()), "UN.vbf sha ok", flush=True)

env = dict(os.environ)
env["CP_EXE_TAG"] = "UP"
env["CP_HOST_FIX"] = "1"
env["CP_TILE_NAME"] = "carplay ultra"

r = subprocess.run([PY, "-X", "utf8", str(WF / "build.py")], cwd=str(WF), env=env, capture_output=True, text=True)
print("build rc:", r.returncode)
print("---- stdout tail ----")
print(r.stdout[-2500:])
print("---- stderr tail ----")
print(r.stderr[-4000:])
assert r.returncode == 0, f"ARM build failed rc={r.returncode}"

# Check UN exes untouched
for p in un_exes:
    assert hashlib.sha256(p.read_bytes()).hexdigest() == un_hash_before[p.name], f"UN exe modified: {p}"
print("UN exes untouched after build: OK")

# Locate built EXEs in WF/out
pkg = WF / "out" / "package"
found = {p.name: p for p in pkg.rglob("*.exe")}
print("built package exes:", sorted(found.keys()))
need = ["CarPlayUP.exe", "CarPlayUPRx.exe", "CarPlayUPBt.exe"]
for n in need:
    assert n in found, f"missing {n}"
assert not any("CarPlayUN" in n or "SensusCarPlay" in n for n in found), f"stale EXEs in package: {list(found)}"

out_save = ROOT / "up_v31_bins"
if out_save.exists():
    shutil.rmtree(out_save)
out_save.mkdir(parents=True)
for n in need:
    b = found[n].read_bytes()
    shutil.copy2(found[n], out_save / n)
    print(f"{n}: {len(b)} B sha256={hashlib.sha256(b).hexdigest()[:16]}")

view_b = (out_save / "CarPlayUP.exe").read_bytes()
rx_b = (out_save / "CarPlayUPRx.exe").read_bytes()
assert "CarPlayUPRx.exe".encode("utf-16-le") in view_b
assert "CarPlayUPBt.exe".encode("utf-16-le") in view_b
assert "CarPlayUN.exe".encode("utf-16-le") not in view_b
assert "CarPlayUNRx.exe".encode("utf-16-le") not in view_b
assert b"carplay ultra" in view_b or "carplay ultra".encode("utf-16-le") in view_b, "tile name missing"
assert b"maneuverLayout=topAligned" in rx_b and b"showETA=yes" in rx_b
assert b"changeModes" in rx_b
assert "SensusCarPlayReceiverRun".encode("utf-16-le") in rx_b or b"SensusCarPlayReceiverRun" in rx_b
print("Binary assertions for UP V31 (UI + blackscreen fix): ALL PASS")
