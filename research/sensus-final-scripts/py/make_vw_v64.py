from pathlib import Path, PureWindowsPath
import hashlib
import json
import shutil
import sys

sys.stdout.reconfigure(encoding="utf-8")
R = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
VP_REPO = R / "carplay_core_vp_repo"
VW_REPO = R / "carplay_core_vw_repo"
VK_CORE = R / "carplay_core_vg_repo" / "backups_vk_before_vl"
VK_APP = Path(r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VK_App")
VW_APP = Path(r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VW_App")
VP_APP = Path(r"<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VP_App")
BASE = json.loads((R / "vk_v52_baseline_hashes_for_vp.json").read_text(encoding="utf-8"))
ALLOWED_CORE = {"core/inside.c", "core/inside.h", "core/map.c"}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rel_posix(rel):
    return PureWindowsPath(rel).as_posix()


assert not VW_REPO.exists(), f"target already exists: {VW_REPO}"
assert not VW_APP.exists(), f"target already exists: {VW_APP}"
ignore = shutil.ignore_patterns("out", "build", "__pycache__", ".pytest_cache", "zig-cache")
shutil.copytree(VP_REPO, VW_REPO, ignore=ignore)
shutil.copytree(VK_APP, VW_APP, ignore=ignore)
print("Copied independent toolchain/tests and clean VK app; original trees are untouched")

# Restore every recorded core file from the real VK/V52 backup, not from a later version.
for rel, expected in BASE["core"].items():
    parts = PureWindowsPath(rel).parts
    assert parts[0] == "core"
    src = VK_CORE.joinpath(*parts[1:])
    dst = VW_REPO.joinpath(*parts)
    assert src.is_file() and sha(src) == expected, f"bad VK backup: {rel}"
    shutil.copy2(src, dst)
    assert sha(dst) == expected, f"VK restore failed: {rel}"
print(f"VK/V52 core restored and verified: {len(BASE['core'])} files")

# The clean VK self-use app must match the recorded source before the version bump.
for rel, expected in BASE["app_files"].items():
    p = VW_APP / PureWindowsPath(rel)
    assert p.is_file() and sha(p) == expected, f"bad VK app baseline: {rel}"
print(f"VK/V52 app baseline verified: {len(BASE['app_files'])} files")

# Reuse the exact, historical VK -> VP U10 displayPanels/direct-showUI patch.
# Only paths and install-version identifiers are changed for VW/V64.
patch_file = R / "apply_vp_u10_cluster.py"
patch = patch_file.read_text(encoding="utf-8")
replacements = [
    ('carplay_core_vp_repo', 'carplay_core_vw_repo'),
    ('CarPlayUltra_VP_App', 'CarPlayUltra_VW_App'),
    ('CarPlayVP.exe', 'CarPlayVW.exe'),
    ('Version         = 57', 'Version         = 64'),
    ('1.0.4-VP-V57', '1.0.4-VW-V64'),
    ('"VP-V57"', '"VW-V64"'),
    ('"VP · V57"', '"VW · V64"'),
]
for old, new in replacements:
    assert old in patch, f"patch template token missing: {old}"
    patch = patch.replace(old, new)
# The preserved VK QML has one appVersion token, not the obsolete second label
# expected by the historical helper. This changes no QML layout or behavior.
old_assert = 'assert s.count("VK-V52") == 1 and s.count("VK · V52") == 1'
assert patch.count(old_assert) == 1
patch = patch.replace(old_assert, 'assert s.count("VK-V52") == 1', 1)
# The baseline manifest stores Windows paths; compare both sides as POSIX.
for kind in ("core", "app"):
    old_check = f'if rel not in allowed_{kind}: assert now == old, f"out-of-scope {kind} change: {{rel}}"'
    new_check = f'if rel.replace("\\\\", "/") not in allowed_{kind}: assert now == old, f"out-of-scope {kind} change: {{rel}}"'
    assert patch.count(old_check) == 1, (kind, patch.count(old_check))
    patch = patch.replace(old_check, new_check, 1)
exec(compile(patch, str(patch_file) + " [VW/V64]", "exec"), {"__name__": "__main__"})

# Behavioral source must be exactly the historical U10 displayPanels/showUI implementation.
for rel in sorted(ALLOWED_CORE):
    p = PureWindowsPath(rel)
    assert sha(VW_REPO.joinpath(*p.parts)) == sha(VP_REPO.joinpath(*p.parts)), f"not exact VK+U10 implementation: {rel}"
print("Authorized U10 files are byte-identical to the existing VK+U10 implementation")

# Every other recorded core file remains byte-identical to VK/V52.
for rel, expected in BASE["core"].items():
    if rel_posix(rel) in ALLOWED_CORE:
        continue
    p = PureWindowsPath(rel)
    assert sha(VW_REPO.joinpath(*p.parts)) == expected, f"out-of-scope core difference: {rel}"
print("Out-of-scope core differences: 0")

# App differences are confined to app.conf and the two QML version strings.
for rel, expected in BASE["app_files"].items():
    if rel_posix(rel) in ("app.conf", "qml/main.qml"):
        continue
    p = PureWindowsPath(rel)
    assert sha(VW_APP.joinpath(*p.parts)) == expected, f"out-of-scope app difference: {rel}"
conf = (VW_APP / "app.conf").read_text(encoding="utf-8")
assert "ApplicationName = CarPlay Ultra" in conf
assert "ViewProcess     = CarPlayVW.exe" in conf
assert "Version         = 64" in conf
assert "VersionName     = 1.0.4-VW-V64" in conf
qml_new = (VW_APP / "qml/main.qml").read_text(encoding="utf-8")
qml_old = (VK_APP / "qml/main.qml").read_text(encoding="utf-8")
assert qml_new.count("VW-V64") == 1 and "VK-V52" not in qml_new
assert qml_new.replace("VW-V64", "VK-V52") == qml_old
print("App shell, Volvo logo, signature, assets and QML layout: VK byte-identity preserved")

inside = (VW_REPO / "core/inside.c").read_text(encoding="utf-8")
map_c = (VW_REPO / "core/map.c").read_text(encoding="utf-8")
combined = inside + "\n" + map_c + "\n" + (VW_REPO / "core/inside.h").read_text(encoding="utf-8")
for needed in ("displayPanels", "initialVideoStreams", "maps:/car/instrumentcluster?maneuverLayout=topAligned&showETA=yes"):
    assert needed in combined, f"missing requested U10 token: {needed}"
for forbidden in (
    "iAPSendMessage", "IdentificationInformation", "StartRouteGuidanceUpdates",
    "DataStream 130", "type==130", "0x1D00", "0x1D01", "0x1D02",
    "altScreenURLs\"", "carplay_route", "forceKeyFrame",
):
    assert forbidden not in combined, f"forbidden extra mechanism: {forbidden}"
assert "rightAligned" not in map_c and "URL_PRIME" not in map_c
assert "p->width = MAP_W; p->height = MAP_H; p->wide_mm = 140; p->high_mm = 105; p->fps = 30;" in map_c
print("Scope gate: displayPanels + initialVideoStreams + direct showUI only; no MFi/RGI/DataStream/route/keyframe additions")

receipt = {
    "version": "VW/V64",
    "base": "VK/V52",
    "requested_change": "U10 displayPanels/initialVideoStreams and direct first-frame showUI",
    "allowed_core_changes": sorted(ALLOWED_CORE),
    "allowed_app_changes": ["app.conf", "qml/main.qml (version strings only)"],
    "core_sha256": {rel: sha(VW_REPO / PureWindowsPath(rel)) for rel in sorted(ALLOWED_CORE)},
    "unchanged_vk_core_files": len(BASE["core"]) - len(ALLOWED_CORE),
    "unchanged_vk_app_files": len(BASE["app_files"]) - 2,
    "forbidden_additions": ["MFi 0xAAxx", "iAP2 RGI", "DataStream 130", "altScreenURLs", "carplay_route", "forceKeyFrame"],
}
out = R / "vw_v64_source_receipt.json"
out.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("VW/V64 SOURCE VERIFICATION ALL PASSED")
print("Receipt:", out)
