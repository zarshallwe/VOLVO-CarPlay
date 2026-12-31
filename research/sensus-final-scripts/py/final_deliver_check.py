"""Final end-to-end verification directly on the delivered desktop VBF files, then update ledger append-only."""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
VBF_PY = r'<LOCAL_USER>\AppData\Local\Temp\lys_work_023\ihu\vbf.py'
BASE = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
WF = BASE / 'work_final'
DELIV = Path(r'<LOCAL_USER>\Desktop\CarPlay_Ultra_最终测试包')
LEDGER = Path(r'<LOCAL_USER>\Desktop\Volvo_V90CC_DIM_Nav_Project\docs\VBF版本后缀台账.md')

SELF_VBF = DELIV / 'carplay ultra（自用版）.vbf'
GROUP_VBF = DELIV / 'carplay ultra（群友稳定版）.vbf'
SELF_SHA = '6920e5ba179185a4791418e2d999ed407add18919c6aefbfe353b890076d4671'
GROUP_SHA = 'c48b0e414a2aa7494652455e35a983a8da690e76a98bb9f9c83124d9edc09647'


def shaf(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    assert DELIV.exists()
    assert shaf(SELF_VBF) == SELF_SHA
    assert shaf(GROUP_VBF) == GROUP_SHA

    spec = importlib.util.spec_from_file_location('vbfmod', VBF_PY)
    vbfmod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vbfmod)

    fresh_root = BASE / 'desktop_deliv_recheck'
    if fresh_root.exists():
        shutil.rmtree(fresh_root)
    fresh_root.mkdir()

    expected_app_ver = {'self': ('28', 'UL', 'SL'), 'group': ('29', 'UM', 'GM')}
    unpack_apps = {}
    for key, vbf_p in [('self', SELF_VBF), ('group', GROUP_VBF)]:
        raw = vbf_p.read_bytes()
        hdr_t, flds, mods_t, pay_t = vbfmod.check(raw)
        sw_ver = re.search(r'sw_version\s*=\s*([^;]+);', hdr_t).group(1).strip().strip('"')
        sw_part = re.search(r'sw_part_number\s*=\s*([^;]+);', hdr_t).group(1).strip().strip('"')
        exp_ver, exp_tag, exp_brand = expected_app_ver[key]
        assert sw_ver == exp_tag and sw_part == '31667039', (sw_ver, sw_part)

        ir = subprocess.run([VPY, '-B', VBF_PY, 'info', str(vbf_p)], capture_output=True, text=True)
        assert ir.returncode == 0 and 'checksums, offsets and sizes all agree' in ir.stdout

        un = fresh_root / key
        ur = subprocess.run([VPY, '-B', VBF_PY, 'unpack', str(vbf_p), str(un)], capture_output=True, text=True)
        assert ur.returncode == 0, (ur.stdout, ur.stderr)

        up_files = [p for p in un.rglob('*') if p.is_file()]
        assert len(up_files) == 22, (key, len(up_files))
        app_dir = un / 'HDD3' / 'Qt' / '0x000000B9' / 'app'
        unpack_apps[key] = app_dir

        mtxt = (app_dir / 'ManifestFile.ini').read_bytes()[2:].decode('utf-16-le')
        assert 'ApplicationName         = "carplay ultra"' in mtxt
        assert all(m.group(1) == '"carplay ultra"' for m in re.finditer(r'^\s*ApplicationName\s*=\s*(".*")', mtxt, re.M))
        assert f'ApplicationVersion      = {exp_ver}' in mtxt
        assert '0x000000E9' not in mtxt and not (app_dir / 'app.conf').exists()
        assert (app_dir / 'qml' / 'brand.ini').read_bytes() == exp_brand.encode()
        assert shaf(app_dir / 'qml' / 'signature.png') == 'c6760341cc92743f6fae3f1e846e2881004c1fef8fbf92df08344572231d361c'
        if key == 'self':
            assert shaf(app_dir / 'qml' / 'brand_logo.png') == 'f2e8ca339592151292ffb7e55956f879d026fda5129e80eaa2fe3c389344640c'
        else:
            assert shaf(app_dir / 'qml' / 'brand_logo.png') == 'bf739b9ed94b224457d84b2509dd10ff06cf2069e89e8062324fbbd99479df02'
            assert '免责声明' not in (app_dir / 'qml' / 'main.qml').read_text(encoding='utf-8')
            assert 'volvo' not in (app_dir / 'qml' / 'main.qml').read_text(encoding='utf-8').lower()

        # Run full QML interaction gate inside fresh desktop unpack
        src = (WF / 'preview.py').read_text(encoding='utf-8')
        out_d = fresh_root / f'{key}_shots'
        src = (src.replace('base = Path(__file__).resolve().parent', f'base = Path(r"{app_dir}")', 1)
                  .replace("(base / 'out').mkdir(exist_ok=True)", f"out_dir = Path(r'{out_d}'); out_dir.mkdir(parents=True, exist_ok=True)", 1)
                  .replace("base / f'out/test_{mode}_launch_mid.png'", "out_dir / f'test_{mode}_launch_mid.png'", 1)
                  .replace("str(base / 'out/test_tile.png')", "str(out_dir / 'test_tile.png')", 1))
        wpy = fresh_root / f'test_{key}.py'
        wpy.write_text(src, encoding='utf-8')
        env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
        rr = subprocess.run([VPY, '-X', 'utf8', str(wpy), '--test'], capture_output=True, text=True, env=env)
        assert rr.returncode == 0 and rr.stdout.strip().endswith('OK'), (key, rr.stdout, rr.stderr)
        # Unpack dir must still have exactly 22 files (tests wrote outside)
        assert len([p for p in un.rglob('*') if p.is_file()]) == 22
        print(f'DESKTOP {key} VBF: info OK, check OK, 22 files OK, unpack QML --test OK')

    # Cross-check EXEs equal work_final compiled EXEs (code body identical to previous 48k UL)
    old_ul_app = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final\ul_um_build\unpack\UL\HDD3\Qt\0x000000B9\app')
    for exe in ('SensusCarPlay.exe', 'SensusCarPlayReceiver.exe', 'SensusCarPlayBluetooth.exe'):
        b = (unpack_apps['self'] / exe).read_bytes()
        assert b == (unpack_apps['group'] / exe).read_bytes()
        assert b[0x200:] == (old_ul_app / exe).read_bytes()[0x200:], f'{exe} code body differs from verified 48k UL'

    # Protected older packages untouched
    rec = json.loads((BASE / 'ul_um_build' / 'protected_old.json').read_text(encoding='utf-8'))
    for pstr, sha in rec.items():
        assert shaf(Path(pstr)) == sha
    prev_dir = Path(r'<LOCAL_USER>\Desktop\SensusCarPlay_48k_Final')
    assert shaf(prev_dir / 'SensusCarPlay（自用版）.vbf') == '5dd4027c457c97ac7f37e736aedd83ef0fb5def7c1d265637d780192db78d553'
    assert shaf(prev_dir / 'SensusCarPlay（群友稳定版）.vbf') == '456aedac172f7eead1da49be1e367e4fbce40471dc56f09d7ac814c4c2a2e09e'

    # Append-only ledger update preserving encoding & CRLF
    orig_b = LEDGER.read_bytes()
    assert orig_b[:3] != b'\xef\xbb\xbf' and b'\r\n' in orig_b
    orig_text = orig_b.decode('utf-8')
    assert orig_text.count('\r\n') == orig_text.count('\n'), 'ledger has lone LF; preserve CRLF convention'
    assert not orig_b.endswith(b'\r\n\r\n\r\n')

    section = (
        '\r\n---\r\n\r\n'
        '## UL / UM（2026-12-29 未装车复用重建）— `carplay ultra` 极简黑白呼吸 Logo 最终测试版（当前交付版）\r\n\r\n'
        '- **复用依据**：用户明确确认 `UJ`、`UK`、上一轮 `UL`、`UM` 均未装上车，车上仍为 `UI`（ApplicationVersion=25）。按台账规则“只须严格高于车上已装版本、未装车字母可复用”，本次继续用 `UL`（自用，ApplicationVersion=28）与 `UM`（群友稳定版，ApplicationVersion=29）。\r\n'
        '- **重要作废旧包**：上一轮同字母但不同内容的 `SensusCarPlay_48k_Final\\SensusCarPlay（自用版）.vbf`（SHA256 `5dd4027c457c97ac7f37e736aedd83ef0fb5def7c1d265637d780192db78d553`）与 `SensusCarPlay（群友稳定版）.vbf`（SHA256 `456aedac172f7eead1da49be1e367e4fbce40471dc56f09d7ac814c4c2a2e09e`）以及更早未装的 `UJ`/`UK` **全部作废、不要上车安装**。因 `sw_version` 相同，混装同字母不同内容包会被安装器按同版本处理；两版本次安装包统一放在桌面新文件夹 `CarPlay_Ultra_最终测试包` 中，旧文件夹原样保留未覆盖。\r\n'
        f'- **自用版**：文件名 `carplay ultra（自用版）.vbf`，大小 `{SELF_VBF.stat().st_size}` B，SHA256 `{SELF_SHA}`；`sw_version="UL"`、`sw_part_number="31667039"`、`ApplicationVersion=28`、`BuildVersion="CarPlayUltra-UL-V28"`、`brand.ini=b"SL"`、`brand_logo.png` 为原版 Volvo 白铁标（440×440，SHA256 `f2e8ca339592151292ffb7e55956f879d026fda5129e80eaa2fe3c389344640c`）。\r\n'
        f'- **群友稳定版**：文件名 `carplay ultra（群友稳定版）.vbf`，大小 `{GROUP_VBF.stat().st_size}` B，SHA256 `{GROUP_SHA}`；`sw_version="UM"`、`sw_part_number="31667039"`、`ApplicationVersion=29`、`BuildVersion="CarPlayUltra-UM-V29"`、`brand.ini=b"GM"`、`brand_logo.png` 为 `vocao` 专属徽标（440×440，SHA256 `bf739b9ed94b224457d84b2509dd10ff06cf2069e89e8062324fbbd99479df02`），QML 源码已完全移除免责声明及 Volvo/沃尔沃 字样。\r\n'
        '- **商店与图标**：GOLD B9 模板全部 38 处 `ApplicationName`（`[Common]` + 37 语言段）均改为 `"carplay ultra"`；`LegacyName="SensusCarPlay"`、`ViewProcessName="SensusCarPlay.exe"`、`PackageID=0x000000B9`、`PartNumber="49000185AA"`、TTS 段保持不变。`app_pane.png`/`icon.png`（84×84）、`mini.png`（80×80）、`tile.png`/`tile_icon.png`（176×176）与 SD `APPICON`/`OTAICON` 全部替换为官方 CarPlay 矢量原图生成的纯黑白图标（`colored_px=0`，保留 Sensus 120/176 透明边距），不再含旧灰绿加号。\r\n'
        '- **极简启动页**：纯黑底 `#000000`；仅 3 个视觉元素——中央大呼吸 Logo（1.8s+1.8s InOutSine，opacity 1.0↔0.62 + scale 1.0↔1.055，`playing` 或切后台即停并复位 1.0）、右上角小灰版本号（自用 `V28（自用版）`、群友 `V29（群友稳定版）`）、底部正中 <local-user> 手写小签名 `qml/signature.png`（358×148，宽 108，SHA256 `c6760341cc92743f6fae3f1e846e2881004c1fef8fbf92df08344572231d361c`）。无进入/停止钮、无齿轮、无设置页、无状态测试页、无日志/U盘导出/无线测试/清数据/复制组件/昼夜/音频切换按钮。点 Logo 发 `probe(1)+wantsFullScreen()` 并带 500ms 防抖（绝不含 `probe(3)` 停止或 `probe(2/4/5/6)`）。正常静置页仅在 `libraries=1` 首装拷库、`running=4` 启动失败、`problem!=0` 未连接时显示一行小灰提示，平时完全隐藏。\r\n'
        '- **内核零改动证明**：`work_final` 下全部 `.cpp/.h` 源码 SHA256 与上一轮 VM `OVERALL BAD=0` 48k 音频验证版 `applied_fingerprints.json` 一致；重编的 3 个 ARM EXE 与上轮 UL 的 EXE 从偏移 `0x200` 起所有代码/数据段字节 100% 相同（仅 PE COFF `TimeDateStamp` 4 字节随编译时间不同）。非全屏小窗触摸映射 `0x1000000+x+y*1024+bits*0x100000` 原样保留。\r\n'
        '- **验证结果**：`preview.py --test` 源码级全过；两版 VBF `vbfmod.check`、`vbf.py info`（`checksums, offsets and sizes all agree`）、独立目录 `vbf.py unpack` 精确 22 文件、逐文件哈希/Manifest UTF-16LE 无 CR/无 E9/SD 图标一致/占位文件精确内容全部通过；在桌面交付 `.vbf` 全新解包目录内再次独立子进程跑 `preview.py --test`（含两版 `brandMode` 切换、呼吸动画实测变化与停复位、点 Logo 防抖与运行中不发停止码、非 Logo 区域乱点零响应、playing 后无覆盖物、无引擎告警、触摸 letterbox 映射）全部 `OK`；VBF 解包目录真实 `QQuickView` 渲染两相位预览图人工目检通过。仅能实车确认项：商店名称与图标缓存刷新（必要时重启车机/休眠刷新）、呼吸帧感与 48k 实听。\r\n'
    )
    new_b = orig_b + section.encode('utf-8')
    assert new_b.startswith(orig_b) and new_b[:3] != b'\xef\xbb\xbf'
    assert b'\n' not in new_b.replace(b'\r\n', b'')
    LEDGER.write_bytes(new_b)
    assert LEDGER.read_bytes() == new_b
    print('LEDGER_UPDATED_OK bytes:', len(orig_b), '->', len(new_b))

    print('FINAL_REPORT')
    print('SELF :', SELF_VBF.name, SELF_VBF.stat().st_size, SELF_SHA)
    print('GROUP:', GROUP_VBF.name, GROUP_VBF.stat().st_size, GROUP_SHA)
    print('ALL_FINAL_DELIVER_CHECKS_PASSED')


if __name__ == '__main__':
    main()
