import os, sys, shutil, struct, subprocess
from pathlib import Path

WF = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final\work_final')
ROOT = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
VPY = Path(r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe')
EXEDIR = ROOT / 'exename_build'


def sh(cmd, env_extra=None, cwd=None):
    env = os.environ.copy()
    for k in ('CP_EXE_TAG', 'CP_HOST_FIX', 'CP_TILE_NAME'):
        env.pop(k, None)
    if env_extra:
        env.update(env_extra)
    r = subprocess.run([str(x) for x in cmd], env=env, cwd=str(cwd) if cwd else None, capture_output=True, text=True)
    if r.returncode != 0:
        print('COMMAND FAILED:', cmd)
        print(r.stdout[-6000:])
        print(r.stderr[-12000:])
        raise SystemExit(r.returncode)
    return r.stdout


def strip_ts(b):
    assert len(b) > 64 and b[:2] == b'MZ'
    e = struct.unpack_from('<I', b, 0x3C)[0]
    return b[:e + 8] + b'\x00\x00\x00\x00' + b[e + 12:]


def eq_except_ts(a, b):
    ba, bb = Path(a).read_bytes(), Path(b).read_bytes()
    return len(ba) == len(bb) and strip_ts(ba) == strip_ts(bb)


print('=== STEP 1: Host C++ unit test of cpflow.h ===')
# Locate zig c++ via venv python -m ziglang
out_exe = ROOT / 'test_cpflow.exe'
cmd = [str(VPY), '-m', 'ziglang', 'c++', '-std=c++17', '-O1', '-Wall', '-Wextra',
       '-I', str(WF), str(ROOT / 'test_cpflow.cpp'), '-o', str(out_exe)]
# zig targets native by default (x86_64-windows)
sh(cmd)
r = subprocess.run([str(out_exe)], capture_output=True, text=True)
print(r.stdout.strip())
assert r.returncode == 0 and 'ALL' in r.stdout and 'PASSED' in r.stdout, (r.returncode, r.stdout, r.stderr)

print('=== STEP 2: Default build regression vs baseline (0 byte diff except COFF TimeDateStamp) ===')
base_dir = EXEDIR / 'baseline'
print('baseline files:', sorted(p.name for p in base_dir.iterdir()))
sh([str(VPY), 'build.py'], cwd=WF)
for name in ('SensusCarPlay.exe', 'SensusCarPlayReceiver.exe', 'SensusCarPlayBluetooth.exe'):
    built = WF / 'out' / 'package' / name
    ref = base_dir / name
    assert built.exists() and ref.exists(), (built, ref)
    ok = eq_except_ts(built, ref)
    print(f'  {name}: size={built.stat().st_size}, equal_except_TimeDateStamp={ok}')
    assert ok, f'BASELINE REGRESSION FAILED on {name}!'

print('=== STEP 3: Dedicated cross-builds UN (carplay ultra) and UP (carplay vocao) ===')
baseline_rx = (base_dir / 'SensusCarPlayReceiver.exe').read_bytes()
baseline_bt = base_dir / 'SensusCarPlayBluetooth.exe'
for tag, tile, rx_old_check in [('UN', 'carplay ultra', True), ('UP', 'carplay vocao', True)]:
    env = {'CP_EXE_TAG': tag, 'CP_HOST_FIX': '1', 'CP_TILE_NAME': tile}
    out = sh([str(VPY), 'build.py'], env_extra=env, cwd=WF)
    src_app = WF / 'out' / 'package'
    dst_dir = EXEDIR / tag
    if dst_dir.exists():
        shutil.rmtree(dst_dir)
    dst_dir.mkdir(parents=True)
    view_n, rx_n, bt_n = f'CarPlay{tag}.exe', f'CarPlay{tag}Rx.exe', f'CarPlay{tag}Bt.exe'
    for n in (view_n, rx_n, bt_n):
        p = src_app / n
        assert p.exists() and p.stat().st_size > 40000, f'missing built {n}'
        shutil.copy2(p, dst_dir / n)

    v_b = (dst_dir / view_n).read_bytes()
    r_b = (dst_dir / rx_n).read_bytes()

    # View EXE assertions: dedicated Rx/Bt names & CP_TILE_NAME present, default CP_RX_EXE replaced (own View name lives in Manifest ViewProcessName)
    assert rx_n.encode('utf-16-le') in v_b, 'View missing new Rx exe name'
    assert bt_n.encode('utf-16-le') in v_b, 'View missing new Bt exe name'
    assert 'SensusCarPlayReceiver.exe'.encode('utf-16-le') in v_b, 'cpflow old-receiver cleanup matcher should be present in View'
    assert tile.encode('utf-16-le') in v_b, f'View missing CP_TILE_NAME {tile}'
    tile_standalone = tile.encode('utf-16-le') + b'\x00\x00'
    assert tile_standalone in v_b
    # L"SensusCarPlay" standalone literal is legitimately present because wall.h (WFP firewall filter name) is linked into View.
    # Verify wall.h is untouched and CP_TILE_NAME standalone literal IS present (used by describe()).
    wall_p = WF / 'src' / 'wall.h'
    assert wall_p.read_bytes() == (Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_src_104\klusekP-SensusCarPlay-Source-be23a72') / 'src' / 'wall.h').read_bytes(), 'wall.h must be identical to pristine source!'
    has_orig_tile = ('SensusCarPlay\x00').encode('utf-16-le') in v_b
    print(f'  [{tag}] View size={len(v_b)}, wall.h pristine=True, WFP name present={has_orig_tile}, CP_TILE_NAME verified in v_b=True')

    # Rx EXE assertions: differs from baseline (finder updated), still has global mutex name, and has borrowed-factory log text
    assert not eq_except_ts(dst_dir / rx_n, base_dir / 'SensusCarPlayReceiver.exe'), 'Rx should differ with CP_HOST_FIX finder logic!'
    mutex_name = 'SensusCarPlayReceiverRun'
    assert (mutex_name.encode('utf-16-le') in r_b) or (mutex_name.encode('ascii') in r_b), 'Receiver lost SensusCarPlayReceiverRun mutex name!'
    assert (b'factory receiver id borrowed' in r_b) or ('factory receiver id borrowed'.encode('utf-16-le') in r_b), 'New finder borrow log string not compiled into Receiver!'
    # Ensure CP_HOST_FIX was NOT passed to Bluetooth EXE: byte-identical (except TimeDateStamp) to baseline Bluetooth!
    bt_same = eq_except_ts(dst_dir / bt_n, baseline_bt)
    print(f'  [{tag}] Rx size={len(r_b)}, Bt identical_except_ts={bt_same}')
    assert bt_same, f'Bt EXE for {tag} unexpectedly differs from baseline!'

print('ALL COMPILE & REGRESSION GATES PASSED')
