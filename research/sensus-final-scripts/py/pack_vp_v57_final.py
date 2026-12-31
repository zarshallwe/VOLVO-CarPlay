import os, subprocess, hashlib, sys, shutil, zipfile
sys.stdout.reconfigure(encoding="utf-8")

repo = r"<LOCAL_USER>\AppData\Local\Temp\sensus_final\carplay_core_vp_repo"
vbf_tool = os.path.join(repo, "ihu", "vbf.py")
app_dir = r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VP_App"
out_dir = r"<LOCAL_USER>\Desktop\CarPlay_VP_V57_U10高德移植包"
os.makedirs(out_dir, exist_ok=True)

def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
def find_files(root, name):
    return [os.path.join(dp, f) for dp, dn, fn in os.walk(root) for f in fn if f.lower() == name.lower()]

pkg = os.path.join(app_dir, "build", "pkg")
vbf_path = os.path.join(app_dir, "build", "usb", "CarPlayU_v1.0.4-VP-V57.vbf")
unp = r"<LOCAL_USER>\AppData\Local\Temp\vp_unpack_final"
if os.path.exists(unp): shutil.rmtree(unp)
r = subprocess.run([sys.executable, vbf_tool, "unpack", vbf_path, unp], text=True, capture_output=True)
assert r.returncode == 0 and "checksums, offsets and sizes all agree" in (r.stdout or ""), r.stdout + r.stderr
print("VBF unpack + checksums OK")

mfs = find_files(unp, "ManifestFile.ini")
assert len(mfs) == 1
mtxt = open(mfs[0], "rb").read().decode("utf-16-le")
app_folder = os.path.dirname(mfs[0])
name_lines = [l.strip() for l in mtxt.splitlines() if l.strip().lower().startswith("applicationname") or l.strip().lower().startswith("legacyname")]
assert len(name_lines) == 61, len(name_lines)
for l in name_lines:
    assert l.split("=", 1)[1].strip().strip('"') == "CarPlay Ultra", l
assert "ApplicationVersion      = 57" in mtxt, "ApplicationVersion"
assert 'BuildVersion = "v1.0.4-VP-V57"' in mtxt, "BuildVersion"
assert 'ViewProcessName         = "CarPlayVP.exe"' in mtxt, "ViewProcessName"
print("Manifest OK: CarPlay Ultra / V57 / v1.0.4-VP-V57 / CarPlayVP.exe, 61 name entries")

pkg_rel = {os.path.relpath(os.path.join(dp, f), pkg): os.path.join(dp, f) for dp, dn, fn in os.walk(pkg) for f in fn}
mismatches = [rel for rel, p1 in pkg_rel.items() if not os.path.exists(os.path.join(app_folder, rel)) or sha(p1) != sha(os.path.join(app_folder, rel))]
assert not mismatches, mismatches
print(f"All {len(pkg_rel)} unpacked files byte-identical to build/pkg")

assert os.path.exists(os.path.join(pkg, "qml", "brand_logo.png")), "brand_logo missing"
assert os.path.exists(os.path.join(pkg, "qml", "signature.png")), "signature missing"
assert not os.path.exists(os.path.join(pkg, "qml", "vocao_logo.png")), "group logo must not exist"
qml = open(os.path.join(pkg, "qml", "main.qml"), encoding="utf-8").read()
assert 'appVersion: "VP-V57"' in qml and "VK-V52" not in qml
print("QML OK: Volvo logo + signature kept, version VP-V57")

# Delivery: install-name VBF + ZIP (mobile users cannot open raw .vbf cards)
final_vbf = os.path.join(out_dir, "31667039VP.vbf")
shutil.copy2(vbf_path, final_vbf)
zip_path = os.path.join(out_dir, "CarPlay_Ultra_VP_V57_31667039VP.zip")
with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
    z.write(final_vbf, "31667039VP.vbf")
with zipfile.ZipFile(zip_path) as z:
    assert z.namelist() == ["31667039VP.vbf"]
    assert sha(z.open("31667039VP.vbf").read() and os.path.join(out_dir, "x") if False else final_vbf) == sha(final_vbf)
    import hashlib as _h
    assert _h.sha256(z.read("31667039VP.vbf")).hexdigest() == sha(final_vbf)
print("FINAL VBF:", final_vbf, os.path.getsize(final_vbf), "bytes, sha256", sha(final_vbf))
print("FINAL ZIP:", zip_path, os.path.getsize(zip_path), "bytes")
print("VP/V57 PACKAGE VERIFICATION ALL PASSED")
