import os, sys, shutil, json, subprocess, hashlib, re, difflib

VENV_PY = r"<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe"
WORK_BASE = r"<LOCAL_USER>\AppData\Local\Temp\sensus_build_work"
BUILD_DIR = os.path.join(WORK_BASE, "ui_src")
LY_DIR = r"<LOCAL_USER>\AppData\Local\Temp\lys_work_023"
STR_RE = re.compile(r'"(?:\\.|[^"\\])*"')

def remap_lits(block, new_lits):
    matches = list(STR_RE.finditer(block))
    assert len(matches) == len(new_lits), f"literal count {len(matches)} != {len(new_lits)} in block:\n{block[:300]}"
    out = []
    pos = 0
    for m, nl in zip(matches, new_lits):
        assert '"' not in nl and "\n" not in nl, f"bad new literal: {nl!r}"
        out.append(block[pos:m.start()])
        out.append('"' + nl + '"')
        pos = m.end()
    out.append(block[pos:])
    res = "".join(out)
    # guarantee non-string skeleton byte-identical
    assert STR_RE.sub('""', res) == STR_RE.sub('""', block)
    return res

src_pristine = open(r"<LOCAL_USER>\AppData\Local\Temp\sensus_src_104_path.txt").read().strip()
shutil.rmtree(BUILD_DIR, ignore_errors=True)
shutil.copytree(src_pristine, BUILD_DIR)

summary = {"checks": {}, "all_green": False}

# ---------- 1. C++ edits ----------
reopen_p = os.path.join(BUILD_DIR, "src", "reopen.h")
t = open(reopen_p, encoding="utf-8").read()
old_r = 'text(id,L"0x000000e9");'
assert t.count(old_r) == 2
t2 = t.replace(old_r, 'text(id,L"0x000000b9");')
with open(reopen_p, "w", encoding="utf-8", newline="") as f: f.write(t2)

boot_p = os.path.join(BUILD_DIR, "src", "boot.h")
b = open(boot_p, encoding="utf-8").read()
old_b = r'L"\\HDD3\\homebrew\\Store\\qta\\0x000000E9.zip"'
assert b.count(old_b) == 1, f"boot count {b.count(old_b)}"
b2 = b.replace(old_b, r'L"\\HDD3\\homebrew\\Store\\qta\\0x000000B9.zip"')
with open(boot_p, "w", encoding="utf-8", newline="") as f: f.write(b2)
summary["checks"]["cpp_edits"] = True

# ---------- 2. QML localization via literal-only substitution ----------
qml_p = os.path.join(BUILD_DIR, "qml", "main.qml")
q_orig = open(os.path.join(src_pristine, "qml", "main.qml"), encoding="utf-8").read()
q = q_orig

def rep_lits(old_block, new_lits, expected_blocks=1):
    global q
    c = q.count(old_block)
    assert c == expected_blocks, f"block count {c} != {expected_blocks}: {old_block[:120]}"
    new_block = remap_lits(old_block, new_lits)
    q = q.replace(old_block, new_block)

rep_lits('property string version: "1.0.4 beta"', ["1.0.4-UI-V25"])

lines = q_orig.split("\n")
# libraryGuide: lines 54..56 (1-based)
lib_old = "\n".join(lines[53:56])
assert lib_old.strip().startswith("property string libraryGuide:"), lib_old[:80]

# PREFLIGHT: dry-run section 2 assertions on fresh pristine qml text to surface ALL literal mismatches at once
ROWS_MAP = {
    "Car firewall": "车机防火墙", "open": "已放行", "error ": "错误 ",
    "Our receiver": "接收服务广播", "announced": "已广播",
    "iPhone": "iPhone 响应", "accepted the call": "已应答", "no answer": "无应答", "refused: ": "拒绝: ",
    "Connection to us": "连接到我们", "yes": "已建立",
    "Pairing": "配对验证", "done": "已完成", "rejected": "被拒绝",
    "Apple authorisation": "苹果授权签名", "signed": "签名成功", "chip did not sign": "芯片未签名",
    "Sound": "声音", "music": "音乐", "speech": "语音", "received": "已接收",
    "Centre picture": "中控画面", "   •   ": "  •  ", " × ": " × ",
    "Driver display map": "仪表地图", "drawn   •   ": "已绘制 · ", "display error ": "显示错误 ", "decoder error ": "解码错误 ",
    "": "",
}
ROWS_ORIG_LITS = [m.group()[1:-1] for m in STR_RE.finditer("\n".join(q_orig.split("\n")[95:105]))]
_rows_unmapped = [x for x in ROWS_ORIG_LITS if x not in ROWS_MAP]
if _rows_unmapped:
    print("ROWS UNMAPPED LITERALS:", _rows_unmapped)
    raise SystemExit(3)
ROWS_NEW_LITS = [ROWS_MAP[x] for x in ROWS_ORIG_LITS]

def _preflight():
    errs = []
    global q
    saved_q = q
    q = q_orig
    rows_old = "\n".join(q_orig.split("\n")[95:105])
    l280 = [ln for ln in q_orig.split("\n") if ln.strip().startswith("text: index===3 ? (blue===")]
    assert len(l280) == 1
    lib_old = "\n".join(q_orig.split("\n")[53:56])
    steps = [
        ("lib_old", lambda: rep_lits(lib_old, [
            "正在复制到 U 盘", "正在读取屏幕程序", ": 第 ", " / ", " 个", "。请保持 U 盘连接并停留在此页。",
            "已保存 ", " / ", " 个文件，现在可拔出 U 盘。",
            "未找到 U 盘，请插入后重新点击。", "无法复制屏幕程序，详见 U 盘报告。"
        ])),
        ("rows_old_check", lambda: (_ for _ in ()).throw(AssertionError("rows line check failed")) if not ("property var rows:" in rows_old and rows_old.count("row(") == 9) else None),
        ("rows_old", lambda: rep_lits(rows_old, ROWS_NEW_LITS)),
        ("nonefn", lambda: rep_lits('function none(text) { return over ? text : "waiting" }', ["等待中"])),
        ("nonearg", lambda: rep_lits('return [name, good ? yes : bad ? no : none("not reached")', ["未到达"])),
        ("title", lambda: rep_lits('text: settings ? "Settings" : "SensusCarPlay"', ["设置", "SensusCarPlay"])),
        ("words", lambda: rep_lits('text: running || blue || libraries===1 ? words : "Not connected."', ["未连接 CarPlay"])),
        ("fullscreen", lambda: rep_lits('text: "Full screen"', ["进入全屏"])),
        ("bigbtn", lambda: rep_lits('text: running===1 ? "Stop" : running ? "Reconnect" : "Connect"', ["停止", "重新连接", "开始连接"], expected_blocks=1)),
        ("tabs", lambda: rep_lits('text: index ? "Test" : "Settings"', ["测试", "设置"])),
        ("autostart", lambda: rep_lits('text: "Start with the car"', ["随车自动启动（已禁用）"])),
        ("autostart_exp", lambda: rep_lits('text: "Not available yet. In the last version it could keep the app from opening. Open the app and tap Connect."',
                 ["此功能尚未完成，已固定关闭（开启会导致打不开）。请每次手动打开本应用，点「开始连接」。"])),
        ("libbtn", lambda: rep_lits('text: libraries===1 ? "Copying…" : "Get screen programs (USB stick)"',
                 ["正在复制…", "提取屏幕程序到 U 盘（调试专用，一般不用点）"])),
        ("l280", lambda: rep_lits(l280[0], [
            "停止无线测试", "无线测试",
            "再点确认删除", "清除数据", "已清除", "未清净",
            "保存报告到U盘", "已保存到U盘", "未找到U盘", "保存失败",
            "停止", "重新连接", "开始连接"
        ])),
        ("waitpic", lambda: rep_lits('text: "Waiting for the picture"', ["正在等待 CarPlay 画面"])),
    ]
    for name, fn in steps:
        try:
            fn()
        except Exception as e:
            errs.append((name, str(e)[:400]))
    q = saved_q
    return errs

pf_errs = _preflight()
if pf_errs:
    for e in pf_errs: print("PREFLIGHT_ERR:", e)
    raise SystemExit(2)
print("PREFLIGHT_ALL_LITERAL_STEPS_OK")

rep_lits(lib_old, [
    "正在复制到 U 盘", "正在读取屏幕程序", ": 第 ", " / ", " 个", "。请保持 U 盘连接并停留在此页。",
    "已保存 ", " / ", " 个文件，现在可拔出 U 盘。",
    "未找到 U 盘，请插入后重新点击。", "无法复制屏幕程序，详见 U 盘报告。"
])

# blueGuide: lines 66..77 (1-based)
bg_old = "\n".join(lines[65:77])
assert bg_old.strip().startswith('property string blueGuide:'), bg_old[:60]
bg_lits_orig = [m.group()[1:-1] for m in STR_RE.finditer(bg_old)]
bg_map_dict = {
    "Wireless test: ": "无线测试（实验）：",
    "it works, CarPlay runs without a cable.": "无线 CarPlay 已正常运行。",
    "the iPhone is connected, waiting for the picture.": "iPhone 已连接，等待画面。",
    "the iPhone disconnected. It may come again.": "iPhone 已断开，可能再次连接。",
    "the iPhone has reached us over Wi-Fi. Unlock it and allow CarPlay.": "iPhone 已连到本机 Wi-Fi，请解锁并允许 CarPlay。",
    "starting.": "正在启动。",
    "on the iPhone turn Bluetooth off and on. If nothing happens in a minute, remove the car there and pair it again.": "请在手机上关闭再开蓝牙；若无反应，请忽略此车后重配。",
    "the iPhone is talking to us. Please wait.": "iPhone 正在与本机通信，请稍候。",
    "please open the car’s Wi-Fi hotspot settings and turn the hotspot on.": "请开启车机的 Wi-Fi 热点。",
    "the iPhone wants the Wi-Fi, getting the car’s hotspot ready.": "iPhone 正在请求 Wi-Fi，正在准备热点。",
    "the iPhone agreed to connect. Unlock it and wait.": "iPhone 已同意连接，请解锁稍候。",
    "the iPhone was found on the hotspot, asking it to connect.": "已在热点找到 iPhone，请求连接中。",
    "check that the iPhone is on the car’s hotspot, then wait.": "请确认 iPhone 已连上车机热点，稍候。",
    "success, CarPlay ran without a cable.": "已成功：无线 CarPlay 运行过。",
    "the iPhone connected, but no picture came.": "iPhone 已连接，但未收到画面。",
    "the iPhone reached us over Wi-Fi, but did not finish.": "iPhone 已通过 Wi-Fi 接入，但未完成握手。",
    "it stopped unexpectedly.": "意外停止。",
    "the car did not let us in, error ": "车机拒绝接入，错误 ",
    "the iPhone did not come.": "iPhone 未发起连接。",
    "the iPhone came, but did not accept us.": "iPhone 已连接，但未接受配对。",
    "the iPhone accepted us, but not the signature.": "iPhone 接受了配对，但未通过签名。",
    "the iPhone accepted us, but did not ask for CarPlay.": "iPhone 已接受配对，但未请求 CarPlay。",
    "the car did not give us its hotspot.": "车机未提供热点信息。",
    "the iPhone called us over Wi-Fi, but our answer did not get back.": "iPhone 已呼叫本机，但回包未送达（热点未放行）。",
    "the iPhone agreed to connect, but did not reach us.": "iPhone 同意连接，但未到达接收器。",
    "the iPhone was found on the hotspot, but did not agree to connect.": "找到 iPhone，但未同意连接。",
    "a device on the hotspot answered, but no iPhone with CarPlay.": "热点有设备应答，但非 CarPlay iPhone。",
    "nothing on the hotspot answered the radio.": "热点无设备应答车机。",
    " The report is on the USB stick.": " 报告已存到 U 盘。",
    " Save the report to a USB stick (Settings, Test).": " 可在齿轮「测试」页存报告。",
}
bg_new_lits = []
for lit in bg_lits_orig:
    if lit in bg_map_dict: bg_new_lits.append(bg_map_dict[lit])
    elif lit in (".", ""): bg_new_lits.append(lit)
    else: raise SystemExit("UNMAPPED BG LIT: " + repr(lit))
rep_lits(bg_old, bg_new_lits)

# guide: lines 83..92 (1-based)
g_old = "\n".join(lines[82:92])
assert g_old.strip().startswith("property string guide:"), g_old[:80]
g_lits_orig = [m.group()[1:-1] for m in STR_RE.finditer(g_old)]
g_map_dict = {
    "The receiver did not start.": "连接程序未能启动，请重新点「开始连接」或重启车机。",
    "The receiver stopped unexpectedly. Save the report to a USB stick (Settings, Test).": "连接程序意外停止，可在右上角齿轮「测试」页保存报告或重连。",
    "The receiver could not begin.": "连接程序无法启动。",
    "Disconnected.": "已断开连接。",
    "The iPhone joined but did not finish connecting.": "iPhone 已接入但未完成连接。",
    "The iPhone was found but did not connect.": "已发现 iPhone，但未建立连接。",
    "The car did not see the iPhone.": "车机未检测到 iPhone。",
    " The report is on the USB stick.": " 报告已存到 U 盘。",
    " Save the report to a USB stick (Settings, Test).": " 可在「测试」页存报告。",
    "Saving the report and files for analysis. Do not remove the USB stick.": "正在保存诊断报告，请勿拔出 U 盘。",
    "Preparing the receiver. Do not plug in the iPhone yet.": "正在准备接收器，请先不要插 iPhone（已插请先拔掉）。",
    "iPhone connected, but the centre picture does not work. Stop and save the report (Settings, Test).": "iPhone 已连接但中控画面异常，请点「停止」。",
    "iPhone connected.": "iPhone 已连接。",
    "The iPhone disconnected. Plug it in again or stop the receiver.": "iPhone 已断开连接，请重新插线或点「停止」。",
    "The iPhone is connecting. Unlock it and allow CarPlay.": "iPhone 正在接入，请解锁手机并点「允许」CarPlay。",
    "Calling the iPhone. Unlock it and allow CarPlay.": "正在呼叫 iPhone，请解锁屏幕并留意「允许」弹窗。",
    "Now unlock the iPhone and plug it in with a cable.": "接收器已就绪：请现在解锁 iPhone 并插入数据线，手机上点「允许」。",
    "Unplug the iPhone, then tap Connect.": "拔掉 iPhone 线，点「开始连接」，按提示插线。",
}
g_new_lits = []
for lit in g_lits_orig:
    if lit in g_map_dict: g_new_lits.append(g_map_dict[lit])
    elif lit == "": g_new_lits.append("")
    else: raise SystemExit("UNMAPPED G LIT: " + repr(lit))
rep_lits(g_old, g_new_lits)

rep_lits('function none(text) { return over ? text : "waiting" }', ["等待中"])
rep_lits('return [name, good ? yes : bad ? no : none("not reached")', ["未到达"])

rows_old = "\n".join(q_orig.split("\n")[95:105])
assert "property var rows:" in rows_old and rows_old.count("row(") == 9
rep_lits(rows_old, ROWS_NEW_LITS)

rep_lits('text: settings ? "Settings" : "SensusCarPlay"', ["设置", "SensusCarPlay"])
rep_lits('text: running || blue || libraries===1 ? words : "Not connected."', ["未连接 CarPlay"])
rep_lits('text: "Full screen"', ["进入全屏"])
# Both big button (line 173) and test button0 (line 280) have exact expression text: running===1 ? "Stop" : running ? "Reconnect" : "Connect"
rep_lits('text: running===1 ? "Stop" : running ? "Reconnect" : "Connect"', ["停止", "重新连接", "开始连接"], expected_blocks=1)
rep_lits('text: index ? "Test" : "Settings"', ["测试", "设置"])
rep_lits('text: "Start with the car"', ["随车自动启动（已禁用）"])
rep_lits('text: "Not available yet. In the last version it could keep the app from opening. Open the app and tap Connect."',
         ["此功能尚未完成，已固定关闭（开启会导致打不开）。请每次手动打开本应用，点「开始连接」。"])
rep_lits('text: libraries===1 ? "Copying…" : "Get screen programs (USB stick)"',
         ["正在复制…", "提取屏幕程序到 U 盘（调试专用，一般不用点）"])

old_btn_tail = 'text: index===3 ? (blue===1 ? "Stop test" : "Wireless test") : index===2 ? (sure ? "Really delete?" : ["Clear data","Data deleted","Not all deleted"][wiped]) : index ? ["Save to USB","Saved to USB","No USB stick","Save failed"][exported]'
# Note: line 280 already got its tail replaced by rep_lits above, so replace prefix strings directly via full line remap:
l280 = [ln for ln in q.split("\n") if ln.strip().startswith("text: index===3 ? (blue===")]
assert len(l280) == 1, l280
rep_lits(l280[0], [
    "停止无线测试", "无线测试",
    "再点确认删除", "清除数据", "已清除", "未清净",
    "保存报告到U盘", "已保存到U盘", "未找到U盘", "保存失败",
    "停止", "重新连接", "开始连接"
])

rep_lits('text: "Waiting for the picture"', ["正在等待 CarPlay 画面"])

with open(qml_p, "w", encoding="utf-8", newline="") as f: f.write(q)

# Global skeleton check
sk1 = STR_RE.sub('""', q_orig)
sk2 = STR_RE.sub('""', q)
assert sk1 == sk2, "GLOBAL QML SKELETON MISMATCH!"
obj1 = sorted(re.findall(r'objectName:\s*"([^"]+)"', q_orig))
obj2 = sorted(re.findall(r'objectName:\s*"([^"]+)"', q))
assert obj1 == obj2
summary["checks"]["qml_skeleton_and_objectnames_identical"] = True

rem_strings = [m.group()[1:-1] for m in STR_RE.finditer(q)]
eng_left = []
for s in rem_strings:
    if s.startswith("#"): continue
    if re.search(r'[A-Za-z]{3,}\s+[A-Za-z]{2,}', s):
        eng_left.append(s)
summary["remaining_english_phrases"] = eng_left

cpp_diffs = []
for rel in ["src/reopen.h", "src/boot.h"]:
    a = open(os.path.join(src_pristine, rel), encoding="utf-8").read().splitlines()
    bl = open(os.path.join(BUILD_DIR, rel), encoding="utf-8").read().splitlines()
    for ln in difflib.unified_diff(a, bl, fromfile=rel, tofile=rel, n=1):
        cpp_diffs.append(ln)
summary["cpp_diff"] = cpp_diffs

# ---------- 3. Build ARM package ----------
b_log = os.path.join(WORK_BASE, "ui_build.log")
with open(b_log, "w", encoding="utf-8") as lf:
    p = subprocess.run([VENV_PY, "-B", "build.py"], cwd=BUILD_DIR, stdout=lf, stderr=subprocess.STDOUT, timeout=280)
assert p.returncode == 0, f"build.py failed rc={p.returncode}: {open(b_log, encoding='utf-8').read()[-1500:]}"
summary["checks"]["arm_build_ok"] = True

paths = json.load(open(r"<LOCAL_USER>\AppData\Local\Temp\sensus_work_paths.json"))
off_dir = paths["off_dir"]
bin_info = {}
for name in ["SensusCarPlay.exe", "SensusCarPlayReceiver.exe", "SensusCarPlayBluetooth.exe"]:
    bp = os.path.join(BUILD_DIR, "out", "package", name)
    bb = open(bp, "rb").read()
    ob = open(os.path.join(off_dir, name), "rb").read()
    assert "0x000000e9".encode("utf-16-le") not in bb, f"lowercase 0xE9 still in {name}"
    assert "0x000000E9".encode("utf-16-le") not in bb, f"uppercase 0xE9 still in {name}"
    assert ".zip" not in name  # sanity
    diffs = sum(1 for x, y in zip(bb, ob) if x != y) if len(bb) == len(ob) else -1
    bin_info[name] = {"size": len(bb), "sha256": hashlib.sha256(bb).hexdigest(), "byte_diff_vs_official": diffs,
                      "has_b9_lower": "0x000000b9".encode("utf-16-le") in bb,
                      "has_b9_upper": "0x000000B9".encode("utf-16-le") in bb}
# Check 0x000000E9.zip UTF-16 also absent
for name in bin_info:
    bb = open(os.path.join(BUILD_DIR, "out", "package", name), "rb").read()
    assert "0x000000E9.zip".encode("utf-16-le") not in bb
    assert "0x000000e9.zip".encode("utf-16-le") not in bb

bt_b = open(os.path.join(BUILD_DIR, "out", "package", "SensusCarPlayBluetooth.exe"), "rb").read()
bt_o = open(os.path.join(off_dir, "SensusCarPlayBluetooth.exe"), "rb").read()
diff_offs = [i for i in range(min(len(bt_b), len(bt_o))) if bt_b[i] != bt_o[i]] if len(bt_b) == len(bt_o) else [-1]
assert all(i in (0x80, 0x81) for i in diff_offs), f"Bluetooth EXE changed unexpectedly at {diff_offs[:20]}"
summary["checks"]["bluetooth_exe_only_timestamp_diff"] = True
summary["binaries"] = bin_info

# ---------- 4. Build clean deploy package for PackageID 0xB9 / Version 25 ----------
PKG_DIR = os.path.join(WORK_BASE, "ui_pkg_clean")
shutil.rmtree(PKG_DIR, ignore_errors=True)
os.makedirs(PKG_DIR)
pkg_out = os.path.join(BUILD_DIR, "out", "package")
for item in os.listdir(pkg_out):
    if item == "ManifestFile.ini": continue
    s = os.path.join(pkg_out, item)
    d = os.path.join(PKG_DIR, item)
    if os.path.isdir(s): shutil.copytree(s, d)
    else: shutil.copy2(s, d)

shutil.copyfile(os.path.join(PKG_DIR, "tile.png"), os.path.join(PKG_DIR, "tile_icon.png"))

app_conf_path = os.path.join(WORK_BASE, "ui_app.conf")
conf_txt = """PackageID       = 0x000000B9
PartNumber      = 49000185AA
ApplicationName = SensusCarPlay
Category        = 3
ViewProcess     = SensusCarPlay.exe
Version         = 25
VersionName     = 1.0.4-UI-V25
MemoryKB        = 24576
AudioPriority   = 0
MaximizedTile   = 1
"""
open(app_conf_path, "w", encoding="utf-8").write(conf_txt)
sys.path.insert(0, os.path.join(LY_DIR, "ihu"))
import manifest as ly_manifest
c = ly_manifest.read_conf(app_conf_path)
ly_manifest.write_manifest(c, os.path.join(PKG_DIR, "ManifestFile.ini"))

mbytes = open(os.path.join(PKG_DIR, "ManifestFile.ini"), "rb").read()
assert mbytes[:2] == b"\xff\xfe", "Manifest must be UTF-16 LE BOM"
mtext = mbytes.decode("utf-16")
assert "PackageID               = 0x000000B9" in mtext
assert 'ViewProcessName         = "SensusCarPlay.exe"' in mtext
assert "ApplicationVersion      = 25" in mtext
assert 'PartNumber              = "49000185AA"' in mtext
assert "ServiceProcessName" not in mtext
assert 'AppIcon     = "tile_icon.png"' in mtext
assert not any(fn.startswith("Lysview") for fn in os.listdir(PKG_DIR))
summary["checks"]["manifest_verified"] = True
summary["manifest_text"] = mtext

# ---------- 5. Run unmodified preview.py --test with msyh font on localized QML ----------
pv = os.path.join(BUILD_DIR, "preview.py")
pv_code = open(pv, encoding="utf-8").read()
anchor = "app = QGuiApplication([])\n"
inject = anchor + "from PySide6.QtGui import QFont, QFontDatabase\n_fid = QFontDatabase.addApplicationFont(r'C:\\Windows\\Fonts\\msyh.ttc')\n_fams = QFontDatabase.applicationFontFamilies(_fid)\nif _fams: app.setFont(QFont(_fams[0]))\n"
t_copy = os.path.join(WORK_BASE, "preview_ui_test_copy.py")
open(t_copy, "w", encoding="utf-8").write(pv_code.replace(anchor, inject))
runner = os.path.join(WORK_BASE, "run_preview_ui.py")
open(runner, "w", encoding="utf-8").write(
    "import sys\nsys.argv = [r'%s', '--test']\n" % pv +
    "code = open(r'%s', encoding='utf-8').read()\n" % t_copy +
    "exec(compile(code, r'%s', 'exec'), {'__file__': r'%s', '__name__': '__main__'})\n" % (pv, pv)
)
pr_log = os.path.join(WORK_BASE, "preview_ui.log")
with open(pr_log, "w", encoding="utf-8") as lf:
    pr = subprocess.run([VENV_PY, "-B", runner], cwd=BUILD_DIR, stdout=lf, stderr=subprocess.STDOUT, timeout=90)
pr_txt = open(pr_log, encoding="utf-8").read()
assert pr.returncode == 0 and pr_txt.strip().endswith("OK"), f"preview test failed rc={pr.returncode}:\n{pr_txt[-1500:]}"
summary["checks"]["preview_test_ok"] = True

# ---------- 6. Pack VBF and independently unpack + verify SHA256 ----------
VBF_OUT_RAW = os.path.join(WORK_BASE, "vbf_out")
shutil.rmtree(VBF_OUT_RAW, ignore_errors=True)
vbf_py = os.path.join(LY_DIR, "ihu", "vbf.py")
vp = subprocess.run([VENV_PY, "-B", vbf_py, "pack", PKG_DIR, VBF_OUT_RAW, "--part", "31667039", "--sw-version", "UI", "--app-version", "1.0.4-UI-V25"],
                    cwd=WORK_BASE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90)
assert vp.returncode == 0, f"vbf pack failed: {vp.stdout.decode('utf-8', 'replace')}"
vbf_files = [f for f in os.listdir(VBF_OUT_RAW) if f.endswith(".vbf")]
assert len(vbf_files) == 1, vbf_files
raw_vbf = os.path.join(VBF_OUT_RAW, vbf_files[0])
final_vbf_dir = r"<LOCAL_USER>\Desktop\SensusCarPlay_UI_Ver25"
os.makedirs(final_vbf_dir, exist_ok=True)
final_vbf = os.path.join(final_vbf_dir, "31667039UI.vbf")
shutil.copyfile(raw_vbf, final_vbf)

UNPACK_DIR = os.path.join(WORK_BASE, "vbf_unpack_verify")
shutil.rmtree(UNPACK_DIR, ignore_errors=True)
up = subprocess.run([VENV_PY, "-B", vbf_py, "unpack", final_vbf, UNPACK_DIR],
                    cwd=WORK_BASE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90)
assert up.returncode == 0, f"vbf unpack failed: {up.stdout.decode('utf-8', 'replace')}"

un_app = os.path.join(UNPACK_DIR, "HDD3", "Qt", "0x000000B9", "app")
assert os.path.isdir(un_app), f"unpacked app dir missing: {un_app} (contents: {os.listdir(UNPACK_DIR)})"

def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(65536), b""): h.update(ch)
    return h.hexdigest()

pkg_map = {}
for r, ds, fs in os.walk(PKG_DIR):
    for f in fs:
        p = os.path.join(r, f)
        pkg_map[os.path.relpath(p, PKG_DIR)] = sha_file(p)
un_map = {}
for r, ds, fs in os.walk(un_app):
    for f in fs:
        p = os.path.join(r, f)
        un_map[os.path.relpath(p, un_app)] = sha_file(p)
assert pkg_map == un_map, f"mismatch: only_pkg={set(pkg_map)-set(un_map)} only_un={set(un_map)-set(pkg_map)} changed={[k for k in set(pkg_map)&set(un_map) if pkg_map[k]!=un_map[k]]}"

ic1 = os.path.join(UNPACK_DIR, "SD", "Qt", "APPICON", "0x000000B9001.png")
ic2 = os.path.join(UNPACK_DIR, "SD", "Qt", "OTAICON", "0x000000B9001.png")
assert os.path.isfile(ic1) and sha_file(ic1) == sha_file(os.path.join(PKG_DIR, "app_pane.png")), f"icon1 check failed: exists={os.path.isfile(ic1)}"
assert os.path.isfile(ic2) and sha_file(ic2) == sha_file(os.path.join(PKG_DIR, "icon.png")), f"icon2 check failed: exists={os.path.isfile(ic2)}"

up_info = subprocess.run([VENV_PY, "-B", vbf_py, "info", final_vbf], cwd=WORK_BASE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
info_txt = up_info.stdout.decode("utf-8", "replace")
assert "'sw_version': 'UI'" in info_txt or '"sw_version": "UI"' in info_txt or "UI" in info_txt, info_txt[:400]

summary["vbf"] = {
    "path": final_vbf, "size": os.path.getsize(final_vbf), "sha256": sha_file(final_vbf),
    "unpacked_app_file_count": len(un_map), "unpacked_files": sorted(un_map.keys()),
    "vbf_info_head": info_txt[:500],
}
summary["all_green"] = True

# Screenshots for visual review (MUST pass visual check before delivery)
from PySide6.QtGui import QGuiApplication
_qapp = QGuiApplication([])
from PySide6.QtGui import QImage
SHOT_DIR = os.path.join(WORK_BASE, "shots_for_review")
shutil.rmtree(SHOT_DIR, ignore_errors=True)
os.makedirs(SHOT_DIR)
pick = ["start-full.png", "plug-full.png", "call-full.png", "settings.png", "start-test.png", "bad-test.png", "good-test.png", "start-sure.png", "start-tile.png", "live-tile.png", "play-tile.png"]
src_out = os.path.join(BUILD_DIR, "out")
for pn in pick:
    p = os.path.join(src_out, pn)
    assert os.path.exists(p), f"missing shot {p}"
    QImage(p).save(os.path.join(SHOT_DIR, pn.replace(".png", ".jpg")), "JPG", 92)

# Gate: do NOT mark .done until visual review passes separately
summary["visual_review_done"] = False
open(os.path.join(WORK_BASE, "ui_summary.json"), "w", encoding="utf-8").write(json.dumps(summary, ensure_ascii=False, indent=2))
print("AUTO_GATES_GREEN (visual review pending)")
print("VBF:", final_vbf, os.path.getsize(final_vbf), summary["vbf"]["sha256"])
print("BINS:", json.dumps(bin_info, indent=2))
print("REMAINING ENGLISH PHRASES:", eng_left)
print("CPP DIFF:\n" + "\n".join(cpp_diffs))
print("VBF INFO HEAD:\n" + info_txt[:500])