import os, sys, json, time, hashlib, shutil, subprocess, struct, types, datetime, re

PY = sys.executable
VROOT = r"<LOCAL_USER>\AppData\Local\Temp\lys_work_023"
WORK = r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work"
sys.path.insert(0, os.path.join(VROOT, "ihu"))
import vbf

LOGDIR = os.path.join(WORK, "uh_renamed_logs")
os.makedirs(LOGDIR, exist_ok=True)
PROGRESS = os.path.join(WORK, "uh_rename_progress.json")
SUMMARY_JSON = os.path.join(WORK, "uh_rename_summary.json")
DONE_FILE = os.path.join(WORK, "rebuild_uh_rename.done")

summary = {"started_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "steps": {}, "all_green": False}

def write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)

def stage(name, status, detail=""):
    summary["current_stage"] = name
    write_json(PROGRESS, {"stage": name, "status": status, "detail": detail, "time": time.time()})
    print(f"[STAGE] {name}: {status} {detail}", flush=True)

def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()

def sha256_file(p):
    return sha256_bytes(open(p, "rb").read())

def run_test(name, args, cwd, timeout=300, env_extra=None):
    t0 = time.time()
    env = os.environ.copy()
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["PYTHONIOENCODING"] = "utf-8"
    env["LYSVIEW_LOGO"] = "volvo"
    if env_extra:
        env.update(env_extra)
    try:
        r = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout)
        dt = round(time.time() - t0, 2)
        out = (r.stdout or "") + ("\n[STDERR]\n" + r.stderr if r.stderr else "")
        logp = os.path.join(LOGDIR, name + ".log")
        with open(logp, "w", encoding="utf-8") as f:
            f.write(out)
        tail = out.strip().splitlines()[-15:]
        ok = (r.returncode == 0)
        summary["steps"][name] = {"passed": ok, "rc": r.returncode, "wall_s": dt, "log": logp, "tail": tail}
        stage(name, "PASS" if ok else "FAIL", f"rc={r.returncode} wall={dt}s")
        return ok, r.stdout, r.stderr
    except Exception as e:
        dt = round(time.time() - t0, 2)
        summary["steps"][name] = {"passed": False, "error": repr(e), "wall_s": dt}
        stage(name, "ERROR", repr(e))
        return False, "", repr(e)

try:
    # ---------- Step 0: pre-build sanity ----------
    stage("precheck", "RUNNING")
    for p in (os.path.join(VROOT, "build.py"), os.path.join(VROOT, "app.conf"), os.path.join(VROOT, "view", "main.cpp"), os.path.join(VROOT, "service", "boot.c")):
        assert os.path.isfile(p), "missing " + p
    app_conf = open(os.path.join(VROOT, "app.conf"), encoding="utf-8").read()
    assert "ViewProcess     = LysviewUH.exe" in app_conf
    assert "ServiceProcess1 = LysviewBootUH.exe" in app_conf
    assert "Version         = 24" in app_conf
    assert "VersionName     = 0.6.2-uh" in app_conf
    main_cpp = open(os.path.join(VROOT, "view", "main.cpp"), encoding="utf-8").read()
    boot_c = open(os.path.join(VROOT, "service", "boot.c"), encoding="utf-8").read()
    assert 'L"LysviewUH_Alive"' in main_cpp and 'L"LysviewUG_Alive"' not in main_cpp
    assert 'L"LysviewUH_Alive"' in boot_c and 'L"LysviewUG_Alive"' not in boot_c
    summary["steps"]["precheck"] = {"passed": True}

    # ---------- Step 1: clean foreground build ----------
    t_build_start = time.time()
    ok, b_out, b_err = run_test("build_usb_UH", [PY, "-B", os.path.join(VROOT, "build.py"), "usb", "UH"], VROOT, timeout=240)
    assert ok, "build.py usb UH failed"
    b_dir = os.path.join(VROOT, "build", "usb")
    vbfs = [f for f in os.listdir(b_dir) if f.lower().endswith(".vbf")]
    assert len(vbfs) == 1, f"expected 1 vbf in build/usb, got {vbfs}"
    built_vbf = os.path.join(b_dir, vbfs[0])

    # Stability check (two hashes 1.5s apart)
    h1 = sha256_file(built_vbf)
    m1 = os.path.getmtime(built_vbf)
    time.sleep(1.5)
    h2 = sha256_file(built_vbf)
    m2 = os.path.getmtime(built_vbf)
    assert h1 == h2 and m1 == m2, "built VBF changed after build completed (background writer?)"

    # Fresh EXE check in build/pkg
    pkg_exe_uh = os.path.join(VROOT, "build", "pkg", "LysviewUH.exe")
    pkg_exe_svc = os.path.join(VROOT, "build", "pkg", "LysviewBootUH.exe")
    assert os.path.isfile(pkg_exe_uh) and os.path.isfile(pkg_exe_svc), "renamed EXEs missing in build/pkg"
    assert os.path.getmtime(pkg_exe_uh) >= t_build_start - 2.0, "LysviewUH.exe not freshly compiled in this run"
    assert not os.path.exists(os.path.join(VROOT, "build", "pkg", "LysviewUG.exe")), "old LysviewUG.exe still in build/pkg"

    # ---------- Step 2: write clean-named deliverables & verify UNPACKED final VBF ----------
    stage("vbf_unpack_verify", "RUNNING")
    deliver_dir = r"<LOCAL_USER>\Desktop\UH_Ver24"
    os.makedirs(deliver_dir, exist_ok=True)
    deliver_vbf = os.path.join(deliver_dir, "31667039UH.vbf")
    shutil.copyfile(built_vbf, deliver_vbf)

    proj_dir = r"<LOCAL_USER>\Doubao\chats\2026-12-28\new-chat-54"
    os.makedirs(proj_dir, exist_ok=True)
    proj_vbf = os.path.join(proj_dir, "31667039UH.vbf")
    shutil.copyfile(built_vbf, proj_vbf)

    raw = open(deliver_vbf, "rb").read()
    hdr, fields, modules, payload = vbf.check(raw)  # raises on any CRC/size/offset mismatch
    assert 'sw_part_number = "31667039"' in hdr
    assert 'sw_version = "UH"' in hdr
    assert "data_format_identifier = 0x10" in hdr
    assert "ecu_address = 0x1201" in hdr

    unpk = os.path.join(WORK, "uh_renamed_unpack")
    shutil.rmtree(unpk, ignore_errors=True)
    vbf.cmd_unpack(types.SimpleNamespace(vbf=deliver_vbf, out=unpk))

    all_unp = []
    for root, _ds, fs in os.walk(unpk):
        for f in fs:
            full = os.path.join(root, f)
            rel = os.path.relpath(full, unpk).replace("/", "\\")
            all_unp.append((rel, full, open(full, "rb").read()))
    assert len(all_unp) == 21, f"expected 21 unpacked files, got {len(all_unp)}"

    # 0 occurrences of running UG exe filenames anywhere in unpacked target tree
    rel_lower = [rel.lower() for rel, _, _ in all_unp]
    assert not any("lysviewug.exe" in r or "lysviewbootug.exe" in r for r in rel_lower), "UG exe name leaked into VBF destinations!"

    app_prefix = "hdd3\\qt\\0x000000b9\\app\\"
    app_files = [(rel, full, data) for rel, full, data in all_unp if rel.lower().startswith(app_prefix)]
    assert len(app_files) == 18, f"expected 18 app files, got {len(app_files)}"

    # 1:1 exact path-set and byte-hash parity with build/pkg
    pkg_root = os.path.join(VROOT, "build", "pkg")
    pkg_map = {}
    for root, _ds, fs in os.walk(pkg_root):
        for f in fs:
            full = os.path.join(root, f)
            r = os.path.relpath(full, pkg_root).lower()
            pkg_map[r] = sha256_file(full)
    unp_map = {rel[len(app_prefix):].lower(): hashlib.sha256(data).hexdigest() for rel, _full, data in app_files}
    assert unp_map == pkg_map, f"app tree mismatch vs build/pkg: extra={set(unp_map)-set(pkg_map)} missing={set(pkg_map)-set(unp_map)}"

    def get_app(suffix):
        want = (app_prefix + suffix.replace("/", "\\").lower()).lower()
        for rel, full, data in app_files:
            if rel.lower() == want:
                return data
        raise AssertionError("app file missing: " + suffix)

    m_bytes = get_app("ManifestFile.ini")
    m_txt = m_bytes.decode("utf-16")
    def mval(k):
        mm = re.search(r'^[ \t]*' + re.escape(k) + r'[ \t]*=[ \t]*"?([^"\r\n;]+)"?', m_txt, re.M)
        return mm.group(1).strip() if mm else None
    assert mval("ApplicationVersion") == "24", mval("ApplicationVersion")
    assert mval("ViewProcessName") == "LysviewUH.exe", mval("ViewProcessName")
    assert mval("ServiceProcessName1") == "LysviewBootUH.exe", mval("ServiceProcessName1")
    assert mval("BuildVersion") == "v0.6.2-uh", mval("BuildVersion")
    assert mval("PackageID") == "0x000000B9"

    lv = get_app("LysviewUH.exe")
    svc = get_app("LysviewBootUH.exe")
    for blob, nm in ((lv, "LysviewUH.exe"), (svc, "LysviewBootUH.exe")):
        pe = struct.unpack_from("<I", blob, 0x3c)[0]
        machine = struct.unpack_from("<H", blob, pe + 4)[0]
        magic = struct.unpack_from("<H", blob, pe + 24)[0]
        assert machine == 0x1c2 and magic == 0x10B, f"{nm} bad PE machine={machine:x} magic={magic:x}"
    assert sha256_bytes(lv) == sha256_file(pkg_exe_uh)
    assert sha256_bytes(svc) == sha256_file(pkg_exe_svc)
    assert b"UH-V24" in lv
    assert b"b7e6c5a0-2222-4000-8000-000000000002" in lv
    assert "LysviewUH_Alive".encode("utf-16le") in lv and "LysviewUG_Alive".encode("utf-16le") not in lv
    assert "LysviewUH_Alive".encode("utf-16le") in svc and "LysviewUG_Alive".encode("utf-16le") not in svc

    qml = get_app("qml\\main.qml").decode("utf-8-sig")
    assert 'property string buildTag: "UH-V24"' in qml
    for mk in ('property string brandNotice: ""', 'property string fullNoticeText: ""', 'property string disclaimerTextContent: ""'):
        assert qml.count(mk) == 1, "marker issue: " + mk
    assert "card111" in qml and "111读数" in qml
    assert get_app("data\\boot.off") == b"UG validation: manual start only\n"

    vbf_size = len(raw)
    vbf_mtime = datetime.datetime.fromtimestamp(os.path.getmtime(deliver_vbf)).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    vbf_sha = sha256_bytes(raw)
    assert sha256_file(proj_vbf) == vbf_sha

    summary["vbf"] = {
        "size": vbf_size, "mtime": vbf_mtime, "sha256": vbf_sha,
        "sw_part_number": "31667039", "sw_version": "UH", "ApplicationVersion": 24,
        "unpacked_files_total": len(all_unp), "unpacked_app_files": len(app_files),
        "old_running_exe_names_present": False,
        "ViewProcessName": mval("ViewProcessName"), "ServiceProcessName1": mval("ServiceProcessName1"),
        "LysviewUH_exe_size": len(lv), "LysviewUH_exe_sha256": sha256_bytes(lv),
        "LysviewBootUH_exe_size": len(svc), "LysviewBootUH_exe_sha256": sha256_bytes(svc),
        "paths": [deliver_vbf, proj_vbf, built_vbf],
    }
    summary["steps"]["vbf_unpack_verify"] = {"passed": True}
    write_json(SUMMARY_JSON, summary)

    # ---------- Step 3: offline test suites (never run S10 / S11) ----------
    suites = [
        ("test_host_logic", [PY, "-B", os.path.join(VROOT, "tests", "test_host_logic.py")], VROOT, 240),
        ("test_boot_exec", [PY, "-B", os.path.join(VROOT, "tests", "test_boot_exec.py")], VROOT, 120),
        ("test_core_suite", [PY, "-B", os.path.join(WORK, "test_core_suite.py")], WORK, 180),
        ("test_stub_unicorn", [PY, "-B", os.path.join(WORK, "test_stub_unicorn.py")], WORK, 180),
        ("test_paint111_pixels", [PY, "-B", os.path.join(WORK, "test_paint111_pixels.py")], WORK, 120),
    ]
    for name, args, cwd, to in suites:
        run_test(name, args, cwd, timeout=to)
        write_json(SUMMARY_JSON, summary)

    # E2E S1..S9 explicitly (never 10 or 11), fresh report filename
    e2e_rep = os.path.join(WORK, "e2e_s1_s9_uh_renamed.json")
    if os.path.exists(e2e_rep):
        os.remove(e2e_rep)
    t_e2e = time.time()
    ok_e2e, _, _ = run_test("e2e_S1_S9", [PY, "-B", os.path.join(WORK, "test_host_e2e.py"), "1,2,3,4,5,6,7,8,9", "e2e_s1_s9_uh_renamed.json"], WORK, timeout=240)
    if ok_e2e and os.path.isfile(e2e_rep):
        rep = json.load(open(e2e_rep, encoding="utf-8"))
        sc = rep.get("scenarios", [])
        e2e_ok = (rep.get("all_passed") is True and len(sc) == 9 and all(x.get("passed") for x in sc) and os.path.getmtime(e2e_rep) >= t_e2e - 1)
        summary["e2e_report"] = {"path": e2e_rep, "all_passed": rep.get("all_passed"), "scenarios": len(sc), "wall_s": rep.get("wall_clock_total_s"), "ok": e2e_ok}
        if not e2e_ok:
            summary["steps"]["e2e_S1_S9"]["passed"] = False
    else:
        summary["steps"]["e2e_S1_S9"] = {"passed": False, "error": "report missing or subprocess failed"}
    summary["steps"]["e2e_S1_S9_report_verified"] = {"passed": bool(summary.get("e2e_report", {}).get("ok"))}

    # ---------- Step 4: only if all green, sync backup folder & handoff docs ----------
    all_green = (
        summary["steps"].get("vbf_unpack_verify", {}).get("passed") is True
        and all(summary["steps"].get(k, {}).get("passed") is True for k in
                ("build_usb_UH", "test_host_logic", "test_boot_exec", "test_core_suite", "test_stub_unicorn", "test_paint111_pixels"))
        and summary.get("e2e_report", {}).get("ok") is True
    )
    summary["all_green"] = all_green

    if all_green:
        stage("update_backup", "RUNNING")
        bk = r"<LOCAL_USER>\Desktop\Lysview_111核心代码与发现备份"
        if os.path.isdir(bk):
            shutil.copyfile(deliver_vbf, os.path.join(bk, "31667039UH.vbf"))
            # overwrite our own previously broken VBF in backup so no future AI/user can grab it by mistake
            old_bk_vbf = os.path.join(bk, "Lysview_v0.6.2-uh.vbf")
            if os.path.isfile(old_bk_vbf):
                shutil.copyfile(deliver_vbf, old_bk_vbf)
            shutil.copyfile(os.path.join(VROOT, "view", "main.cpp"), os.path.join(bk, "01_核心源码_view", "main.cpp"))
            shutil.copyfile(os.path.join(VROOT, "app.conf"), os.path.join(bk, "04_构建配置", "app.conf"))
            shutil.copyfile(os.path.join(VROOT, "service", "boot.c"), os.path.join(bk, "04_构建配置", "service_boot.c"))
            shutil.copyfile(os.path.join(VROOT, "service", "boot_qt.cpp"), os.path.join(bk, "04_构建配置", "service_boot_qt.cpp"))
            shutil.copyfile(e2e_rep, os.path.join(bk, "03_测试与证伪证据", "e2e_s1_s9_uh_renamed.json"))

            fix_note = f"""# UH 首次包“数据无法读取”根因与改名修复说明（以此版为准）

## 结论
首版交付的 `Lysview_v0.6.2-uh.vbf`（SHA256 `dc1b477e6db357231992304c9e92a0bf370b4323c907f25d129cc3a367e67d85`，203092 B）**已作废、勿装**。
它沿用了车上正在运行的 UG 进程名 `LysviewUG.exe` / `LysviewBootUG.exe`：
- `LysviewBootUG.exe` 是 QtArbiter 常驻服务（`service/boot_qt.cpp` 主线程 `QCoreApplication::exec()` 不退出，即使 `boot.off` 让 `boot_run()` 返回）；
- 按 `vbf.py` 字母序打包时 `LysviewBootUG.exe` 排第 1 个写入；车机原厂 software download 覆盖正在运行的 exe 时失败，报 `"could not be read, check the USB memory"`（中文“数据无法读取”），排在后面的 `ManifestFile.ini` 与 `qml\\main.qml` 完全不写盘（与 SPAppstore `docs/car-install.md:157-160` 实测记录一致，也符合本项目 `VBF版本后缀台账.md:28` “每版更换新 exe 文件名避免旧进程锁死”的既有规则）。
- 这也证明车里始终跑 `UG-V23` 不是 UH 逻辑问题，而是 UH 从未被写进磁盘。

## 修复后正式包（唯一推荐装车文件）
- 文件名：`31667039UH.vbf`（纯英文名，符合台账统一命名 `31667039<XX>.vbf`）
- 路径①（桌面交付夹）：`{deliver_vbf}`
- 大小：**{vbf_size}** 字节
- SHA-256：`{vbf_sha}`
- 生成/落盘时间：`{vbf_mtime}`
- VBF 头：`sw_part_number="31667039"`、`sw_version="UH"`（车上仍是 `UG`，UH 未写盘成功，按台账“未装上不跳号、紧接下一顺位”规则继续用 `UH`）
- 清单（UTF-16LE）：`ApplicationVersion = 24`、`ViewProcessName = "LysviewUH.exe"`、`ServiceProcessName1 = "LysviewBootUH.exe"`、`BuildVersion = "v0.6.2-uh"`
- Alive 互斥事件：`main.cpp` 与 `boot.c` 同步改为 `LysviewUH_Alive`（二进制实测含 `LysviewUH_Alive` 且不含 `LysviewUG_Alive`）
- 包内 **完全不含** `LysviewUG.exe` / `LysviewBootUG.exe`（旧 UG 文件留在磁盘但不再被新 Manifest 引用，新 EXE 均为磁盘上不存在的新文件名，安装时不存在覆盖运行中 exe 的锁冲突；其余文件均为非内存映射锁定的数据/QML/图片/ini）
- `data\\boot.off` 保留（自启关闭）；Volvo 铁标 Logo；无 5 行群友免责文字；无运行日志/诊断导出/三指手势。

## 本次验证结果（全绿）
- `build.py usb UH` 退出码 0，构建后 1.5s 两次哈希一致，无后台写入。
- 最终交付文件 `31667039UH.vbf` 独立 `vbf.check()` + 解包断言全过（共 21 个解包文件 = 18 app + 1 data placeholder + 2 图标；全部 CRC16/CRC32/偏移校验通过；两个 EXE 均为 PE32 ARM Thumb-2 `0x1c2`）。
- 离线套件：`test_host_logic.py`、`test_boot_exec.py`、`test_core_suite.py`、`test_stub_unicorn.py`、`test_paint111_pixels.py` 全部退出码 0。
- 111 真机 DLL Unicorn 端到端 S1–S9（显式只跑 1–9，不含 S10/S11）全过，报告：`03_测试与证伪证据\\e2e_s1_s9_uh_renamed.json`（`all_passed=true`）。

## 装车与回滚要点
- 安装：U 盘根目录只放这一个 `31667039UH.vbf`（FAT32，移走其它所有 `.vbf` 及隐藏 `._*.vbf`），在车机原生桌面下插 U 盘走软件下载/安装。
- **装完后务必重启一次车机（IHU 断电重启）再手动点 Lysview 图标**：让 QtArbiter 重新读取新 `ManifestFile.ini`，释放并停掉内存里旧 `LysviewUG.exe` / `LysviewBootUG.exe` 进程。
- 成功标志：面板右上角 **`UH-V24`**，按钮为 `111独立流·不改仪表设置` / `自启已关闭（手动启动）`，下方有 `111读数①②③` 卡片，`读数③` 末尾为 `111画=`（不再是 `裁剪=`）。
- 日常使用：手动点开 Lysview 看到 `UH-V24` 后，点面板 `"退回车机界面"` 回原生桌面，再手动点开原生 `CarPlay` 地图；此时中控不走 Lysview 小窗（不会出现“较小画面”提示和灰边）。倒车/来电让位保留未动；`user_paused_dim` 恒为 0（`plane_user_pause()` 全工程无调用点），退回车机界面不会把 111 卡在让位。
- 回滚：在面板点 `"退回车机界面"` 或物理 Home（倒车/来电本身即 YIELD 让位）；如需彻底回到 UG，卸载 `Lysview`（`PackageID=0x000000B9`）或重装原厂卸载/商店原版即可（所有补丁只在 `DiPO.exe` 运行内存，不改磁盘原厂 DLL/EXE；本包自启关闭，重启车机后旧内存补丁自然清零）。不要点 `"只读提取 CarPlay 组件到 U 盘"` 旧按钮。
"""
            with open(os.path.join(bk, "UH_安装失败根因与修复说明.md"), "w", encoding="utf-8") as f:
                f.write(fix_note)

            handoff_path = os.path.join(bk, "HANDOFF_交接文档.md")
            if os.path.isfile(handoff_path):
                old = open(handoff_path, encoding="utf-8").read()
                upd = f"\n\n---\n\n## 【最新更新，优先看本节】UH 独立新进程名重打完成（替代首版 `Lysview_v0.6.2-uh.vbf`）\n\n- 首版 `Lysview_v0.6.2-uh.vbf`（SHA256 `dc1b477e...67d85`）因漏改 `app.conf` 进程名（仍为 `LysviewUG.exe`/`LysviewBootUG.exe`）覆盖车上运行中的常驻 QtArbiter 服务失败，车机报“数据无法读取”，一个字节都没写入车机磁盘（详见根目录《UH_安装失败根因与修复说明.md》）。\n- 现正式包统一命名 **`31667039UH.vbf`**：SHA256 `{vbf_sha}`，大小 `{vbf_size}` 字节，`sw_version=\"UH\"`、`ApplicationVersion=24`、`ViewProcessName=\"LysviewUH.exe\"`、`ServiceProcessName1=\"LysviewBootUH.exe\"`，Alive 事件改为 `LysviewUH_Alive`。包内已完全不包含 UG 两个旧 EXE 文件名。\n- 最终包独立解包核验 + `test_host_logic`/`test_boot_exec`/`test_core_suite`/`test_stub_unicorn`/`test_paint111_pixels` 全过；111 E2E S1–S9 全过，新报告 `03_测试与证伪证据/e2e_s1_s9_uh_renamed.json`（S10/S11 未跑）。\n- 安装后**必须重启一次车机**让 QtArbiter 读新 Manifest 并释放旧进程，首开确认面板为 `UH-V24` + `111读数①②③`。\n"
                with open(handoff_path, "w", encoding="utf-8") as f:
                    f.write(old + upd)

            # regenerate SHA256SUMS.txt for all files in backup except itself
            lines = []
            for root, _ds, fs in sorted(os.walk(bk)):
                for fn in sorted(fs):
                    if fn == "SHA256SUMS.txt":
                        continue
                    full = os.path.join(root, fn)
                    rel = os.path.relpath(full, bk).replace(os.sep, "/")
                    lines.append(f"{sha256_file(full)}  {rel}")
            with open(os.path.join(bk, "SHA256SUMS.txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
            summary["backup_updated"] = True
            summary["backup_file_count"] = len(lines) + 1

    write_json(SUMMARY_JSON, summary)
    with open(DONE_FILE, "w", encoding="utf-8") as f:
        f.write("EXIT=" + ("0" if all_green else "1") + "\n")
    sys.exit(0 if all_green else 1)

except Exception as e:
    import traceback
    summary["fatal_error"] = traceback.format_exc()
    summary["all_green"] = False
    write_json(SUMMARY_JSON, summary)
    with open(DONE_FILE, "w", encoding="utf-8") as f:
        f.write("EXIT=1\nFATAL=" + repr(e) + "\n")
    raise
