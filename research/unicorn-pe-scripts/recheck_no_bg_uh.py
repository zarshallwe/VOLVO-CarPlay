import os, subprocess, hashlib, datetime, json

def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(65536), b""):
            h.update(c)
    return h.hexdigest()

# 1) Check for any running python/build processes (read-only)
r = subprocess.run(["powershell", "-NoProfile", "-Command",
    "Get-CimInstance Win32_Process -Filter \"Name like '%python%' or Name like '%zig%'\" | Select-Object ProcessId, Name, CommandLine | ConvertTo-Json -Compress"],
    capture_output=True, text=True)
print("Running python/zig processes raw:", r.stdout.strip() or "NONE")

# 2) Check interrupted Tee log
tee_log = r"<LOCAL_USER>\AppData\Local\Temp\lys_work_023\build_uh_build.log"
if os.path.isfile(tee_log):
    st = os.stat(tee_log)
    print("Tee log mtime:", datetime.datetime.fromtimestamp(st.st_mtime).isoformat())
    print("Tee log content:\n", open(tee_log, encoding="utf-8", errors="replace").read())
else:
    print("Tee log not found")

paths = [
    r"<LOCAL_USER>\AppData\Local\Temp\lys_work_023\build\usb\Lysview_v0.6.2-uh.vbf",
    r"<LOCAL_USER>\Desktop\Lysview_111核心代码与发现备份\Lysview_v0.6.2-uh.vbf",
    r"<LOCAL_USER>\Doubao\chats\2026-12-28\new-chat-52\Lysview_v0.6.2-uh.vbf",
]
shas = [sha256(p) for p in paths]
sts = [os.stat(p) for p in paths]
print("\n=== Fresh hash check (after process check) ===")
for p, s, st in zip(paths, shas, sts):
    print(f"{p}\n  size={st.st_size}  mtime={datetime.datetime.fromtimestamp(st.st_mtime).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]}\n  SHA256={s}")
assert len(set(shas)) == 1, "Three copies no longer identical!"
# Ensure stable across 2 seconds
import time
time.sleep(2)
shas2 = [sha256(p) for p in paths]
assert shas == shas2, "File changed during verification!"
print("Stable across 2s, all 3 identical. SHA256 =", shas[0])

# Also verify LysviewUG.exe in unpacked VBF == current build/pkg & build/view exe
exe_un = r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work\uh_vbf_unpack_verify\HDD3\Qt\0x000000B9\app\LysviewUG.exe"
exe_pkg = r"<LOCAL_USER>\AppData\Local\Temp\lys_work_023\build\pkg\LysviewUG.exe"
exe_obj = r"<LOCAL_USER>\AppData\Local\Temp\lys_work_023\build\view\LysviewUG.exe"
for label, p in (("unpacked_from_VBF", exe_un), ("build/pkg", exe_pkg), ("build/view", exe_obj)):
    if os.path.isfile(p):
        print(f"  LysviewUG.exe [{label}] size={os.path.getsize(p)} sha256={sha256(p)} mtime={datetime.datetime.fromtimestamp(os.path.getmtime(p)).isoformat()}")

# Fix handoff build timeline line to be 100% exact and refresh SHA256SUMS
bak = r"<LOCAL_USER>\Desktop\Lysview_111核心代码与发现备份"
hp = os.path.join(bak, "HANDOFF_交接文档.md")
t = open(hp, encoding="utf-8").read()
t = t.replace(
    "- 生成开始 / 结束时间：`2026-12-28 23:37:39.892` / `2026-12-28 23:37:44.093`。",
    "- 构建时间线（如实说明）：用户批准的前台重编开始于 `23:37:39.892`、于 `23:37:44.093` 完成（rc=0）；此前曾被新消息打断的一次同命令后台子进程在同一源码上晚约 9.8 秒跑完第二轮 `package()+usb()`，于 `2026-12-28 23:37:53.905` 最后写入 `build\\usb` 产物。两次运行均在全部源码修复（最后 C 修改 `23:06:17`）之后，源码完全相同；最终 VBF 内 `LysviewUG.exe` 哈希与 `build/pkg` 一致。已确认无残留后台编译进程，以下三份副本均为该 `23:37:53.905` 最终文件且字节完全一致。"
)
open(hp, "w", encoding="utf-8").write(t)

sums = []
for root, dirs, files in os.walk(bak):
    for fn in sorted(files):
        if fn == "SHA256SUMS.txt": continue
        p = os.path.join(root, fn)
        sums.append(f"{sha256(p)}  {os.path.relpath(p, bak)}")
open(os.path.join(bak, "SHA256SUMS.txt"), "w", encoding="utf-8").write("\n".join(sums) + "\n")
print("Updated HANDOFF timeline and SHA256SUMS.txt. Backup file count:", len(sums) + 1)
