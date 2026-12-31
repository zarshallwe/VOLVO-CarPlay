"""Verify VoCao VZ/V67 group VBF and package VBF + Chinese installation guide."""
from pathlib import Path
import hashlib
import json
import re
import shutil
import subprocess
import zipfile

BASE = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
WORK = Path(r'<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38')
VPY = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
VBF_PY = BASE / 'carplay_core_vz_group_repo/ihu/vbf.py'
APP = WORK / 'VoCaoCarplay_VZ_App'
VBF = APP / 'build/usb/CarPlayU_v1.0.4-VZ-V67.vbf'
UN = BASE / 'vz_v67_group_unpack_check'
DELIV = Path(r'<LOCAL_USER>\Desktop\VoCao_Carplay_VZ_V67_群友版')
NAME = '31667039VZ.vbf'
DOC = '安装教程与注意事项.txt'
ZIP = DELIV / 'VoCao_Carplay_VZ_V67_群友版_31667039VZ.zip'
RECEIPT = BASE / 'vz_v67_group_package_receipt.json'


def sh(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def run(args):
    r = subprocess.run(args, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('RUN', ' '.join(map(str, args)))
    print(r.stdout[-5000:])
    if r.returncode:
        print(r.stderr[-8000:])
        raise RuntimeError(args)
    return r.stdout


def main():
    assert VBF.is_file() and VBF_PY.is_file()
    info = run([VPY, '-X', 'utf8', str(VBF_PY), 'info', str(VBF)])
    assert 'sw_version               "VZ"' in info and 'sw_part_number           "31667039"' in info
    assert 'checksums, offsets and sizes all agree' in info
    if UN.exists():
        shutil.rmtree(UN)
    run([VPY, '-X', 'utf8', str(VBF_PY), 'unpack', str(VBF), str(UN)])
    files = [p for p in UN.rglob('*') if p.is_file()]
    assert len(files) == 20, len(files)
    ua = UN / 'HDD3/Qt/0x000000B9/app'
    payload = sorted(p.relative_to(ua).as_posix() for p in ua.rglob('*') if p.is_file())
    expected = sorted([
        'VoCaoCarplayVZ.exe', 'ManifestFile.ini', 'app_pane.png', 'icon.png', 'mini.png', 'tile_icon.png',
        'qml/main.qml', 'qml/vocao_logo.png', 'qml/map_on.png', 'qml/map_off.png', 'qml/signature.png',
        'licenses/GPL-2.0.txt', 'licenses/openihu.txt', 'licenses/carplay-core.txt',
        'licenses/ffmpeg-COPYING.LGPLv2.1', 'licenses/ffmpeg-CREDITS', 'licenses/NOTICE.txt'])
    assert payload == expected, payload
    for p in ua.rglob('*'):
        if p.is_file():
            assert p.read_bytes() == (APP / 'build/pkg' / p.relative_to(ua)).read_bytes(), p
    assert not list(ua.rglob('brand_logo.png'))
    assert not list(ua.rglob('*CarPlayUltra*')) and not list(ua.rglob('*CarPlayVY*'))

    qml = (ua / 'qml/main.qml').read_text(encoding='utf-8')
    for text in ('VoCao Carplay', 'VZ-V67', 'VZ · V67', '开源免费软件 · 仅供交流 · 严禁转卖',
                 '本作品为个人兴趣开源软件，与沃尔沃汽车公司无关',
                 '刷写、安装及行车使用过程中的一切风险由使用者自行承担',
                 'vocao_logo.png', 'map_on.png', 'map_off.png', 'signature.png'):
        assert text in qml, text
    for bad in ('VoCao CarPlay', 'brand_logo.png', 'CarPlay Ultra', 'probeOpen', 'probeText', 'command(20', 'VO-V56', 'VN-V55'):
        assert bad not in qml, bad

    manifest = (ua / 'ManifestFile.ini').read_bytes()[2:].decode('utf-16-le')
    names = re.findall(r'^\s*ApplicationName\s*=\s*"([^"]*)"', manifest, re.M)
    assert names and set(names) == {'VoCao Carplay'}, (len(names), set(names))
    assert 'CarPlay Ultra' not in manifest
    assert 'ApplicationVersion      = 67' in manifest
    assert 'BuildVersion = "v1.0.4-VZ-V67"' in manifest
    assert 'ViewProcessName         = "VoCaoCarplayVZ.exe"' in manifest

    group = WORK / 'VoCaoCarplay_VN_App'
    assert sh(group / 'icon.png') == sh(APP / 'icon.png')
    for name in ('app_pane.png', 'icon.png', 'mini.png', 'tile_icon.png'):
        assert sh(ua / name) == sh(group / 'build/pkg' / name), name
    assert sh(ua / 'qml/vocao_logo.png') == sh(group / 'qml/vocao_logo.png')

    shots = BASE / 'vz_v67_group_ui_check'
    if shots.exists():
        shutil.rmtree(shots)
    ui = run([VPY, '-X', 'utf8', str(BASE / 'test_vz_group_ui.py'), str(ua), str(shots)])
    assert 'VZ_GROUP_QML_RENDER_OK' in ui

    if DELIV.exists():
        assert not list(DELIV.iterdir()), f'delivery folder not empty: {DELIV}'
    DELIV.mkdir(parents=True, exist_ok=True)
    target = DELIV / NAME
    shutil.copyfile(VBF, target)
    assert sh(target) == sh(VBF)
    vbf_hash = sh(target)
    tutorial = f'''VoCao Carplay 群友版 VZ/V67 安装教程与注意事项
=====================================================
开源免费软件 · 仅供交流 · 严禁转卖

一、安装包内容
1. {NAME}：车机安装文件。
2. {DOC}：本教程，留在电脑或手机查看，不需要复制进车机 U 盘。
3. VBF 大小：{target.stat().st_size} 字节。
4. VBF SHA256：{vbf_hash}

二、先核对设备条件
1. 本包用于 2019 款沃尔沃 V90CC Sensus 纯有线 CarPlay 环境，按 ihu 3.2 项目构建。
2. 方向盘播放/暂停补丁有 BuildID 和机器码保护：仅在匹配的 DiPO BuildID 0x4971FD1F 上写入；另一已知 3.2 版本 0x0F5D5C05 及不匹配环境不会强行写入。不能把所有 ihu 3.2 版本都视为完全相同。
3. 中控 CarPlay 与仪表高德导航是两件事：
   - 高德仪表导航需要 iPhone 12 及以上机型、iOS 17.4 及以上，建议使用最新 iOS 和最新高德地图。
   - iPhone 11 不支持高德 CarPlay 仪表导航；可能只显示位置图而不能进入导航，这不是本安装包未装好。
   - 是否显示到达时间、剩余时间、剩余距离等内容由手机和高德输出，车机不能保证所有字段始终同时出现。
4. 使用可靠的有线数据线。本版本为纯有线方案，不依赖蓝牙音频。

三、安装步骤
1. 先保留已经验证可用的 VK/V52 稳定包及原有回滚方式，不要只保留这一个新包。
2. 解压 ZIP，按上面的 SHA256 核对 VBF，确认文件完整。
3. 使用此前已经确认能安装 VBF 的 U 盘和文件系统。U 盘根目录只放 {NAME}，不要同时放其他 VBF，也不要放在文件夹里。
4. 车辆停在安全位置，刷写前断开 iPhone。按你此前安装 VBF 的同一车机入口操作；刷写过程中不要断电、不要拔 U 盘、不要操作车机或驾驶车辆。
5. 安装完成后，在应用商店/应用列表确认名称为 VoCao Carplay，界面版本为 VZ · V67。
6. 重新连接 iPhone，点击 VOCAO 标志进入 CarPlay；左下角小圆按钮只用于开关仪表地图。
7. 使用符合条件的高德导航检查仪表；地图底图日夜外观仍由手机/高德自动决定，本包不强制整幅地图夜间模式。

四、首次安装重点检查
1. 中控能否正常进入和退出 CarPlay，物理 Home 是否保持正常。
2. 仪表是否能显示高德导航画面；若使用 iPhone 11，请先排除手机支持门槛，不要直接归因于车机包。
3. 方向盘播放/暂停是否有效；使用一段时间后再次检查。
4. 转向卡、ETA、地图、签名和左下按钮是否完整，文字是否被裁切。

五、已有更新版本、失败与回滚
1. 如果车机提示“已有更新版本”或类似信息，停止重复刷写，不要靠修改文件名绕过版本检查。记录车机当前版本和本包 VZ/V67。
2. 如果车上已经安装 WA/V68 或更新版本，车机可能拒绝 VZ/V67；不要强行降级。
3. 如果安装或启动异常，按此前验证过的回滚流程恢复 VK/V52；不要不断电强刷，不要混用其他版本的 VBF。
4. 本群友包已经过源码范围、七项 ARM 回归、VBF 解包和界面渲染检查，但尚未完成你的实车验收，不等于所有车辆环境都已验证。

六、开源与风险说明
1. 本作品为个人兴趣开源软件，与沃尔沃汽车公司、Apple、高德无关。
2. 开源免费，仅供技术交流，严禁转卖。
3. 刷写、安装及行车使用过程中的一切风险由使用者自行承担；刷写前备份，行驶中不要操作车机或手机。
'''
    doc_path = DELIV / DOC
    doc_path.write_text(tutorial, encoding='utf-8-sig', newline='\r\n')
    with zipfile.ZipFile(ZIP, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.write(target, NAME)
        z.write(doc_path, DOC)
    with zipfile.ZipFile(ZIP) as z:
        assert z.namelist() == [NAME, DOC] and z.testzip() is None
        assert z.read(NAME) == target.read_bytes() and z.read(DOC) == doc_path.read_bytes()
    receipt = {
        'edition': 'VoCao Carplay 群友版', 'version': 'VZ/V67', 'vbf': str(target),
        'vbf_size': target.stat().st_size, 'vbf_sha256': vbf_hash,
        'guide': str(doc_path), 'guide_sha256': sh(doc_path),
        'zip': str(ZIP), 'zip_size': ZIP.stat().st_size, 'zip_sha256': sh(ZIP),
        'unpacked_files': len(files), 'application_names': len(names),
        'arm_regression': ['vhmap', 'vhflow', 'mapback', 'mapwrong', 'mapdeaf', 'keyfix', 'keyfix_new'],
        'qml_render': ['full', 'half'], 'real_car': 'not tested',
    }
    RECEIPT.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    print('VZ_GROUP_PACK_OK', json.dumps(receipt, ensure_ascii=False))


if __name__ == '__main__':
    main()
