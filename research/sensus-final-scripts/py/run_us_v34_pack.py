import os,re,sys,json,shutil,zipfile,hashlib,pathlib,subprocess,importlib.util
R=pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final');W=R/'work_final';VPY=r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
spec=importlib.util.spec_from_file_location('bp',str(R/'build_v30_4point_packages.py'));bp=importlib.util.module_from_spec(spec);spec.loader.exec_module(bp);VBF_PY=bp.VBF_PY
sha=lambda p:hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
LOGO='4f40985233e62b9c471a056ca48bb5ce8156576570501b3381a581fd6d9d5630';SIG='c6760341cc92743f6fae3f1e846e2881004c1fef8fbf92df08344572231d361c'
un=pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf');up=pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_画布卡片微调_UP_V31\CarPlay_ULTRA_UP_V31.zip');uq=pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_UQ_V32\31667039UQ.vbf')
assert sha(un)=='a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2';assert sha(uq)=='b68f6af152bd42df4265c41b284c45d8da8611d42198b42d00eea8c7ec423f2b'
ur=pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_UR_V33\31667039UR.vbf')
assert sha(ur)=='b3db43c684a8bf90d8441629456d7dc5031bc181aae7ca1f19d94ca34129cb03'
protected={str(p):sha(p) for p in (un,up,uq,ur)}
B=R/'us_v34_pack_build'
if B.exists():shutil.rmtree(B)
B.mkdir(parents=True)
ref=bp.unpack_vbf(un,B/'un_ref');assert len([p for p in ref.rglob('*') if p.is_file()])==19
assert (ref/'qml/brand.ini').read_bytes()==b'SL' and sha(ref/'qml/brand_logo.png')==LOGO
st=B/'staging';shutil.copytree(ref,st)
for p in list(st.glob('*.exe')):p.unlink()
exes=['CarPlayUS.exe','CarPlayUSRx.exe']
for n in exes:shutil.copy2(R/'us_v34_bins'/n,st/n)
shutil.copyfile(W/'qml/main.qml',st/'qml/main.qml')
manifest=bp.make_manifest('carplay ultra',34,'v1.0.4-US-V34','CarPlayUS.exe');(st/'ManifestFile.ini').write_bytes(manifest)
st_files=sorted(p.relative_to(st).as_posix() for p in st.rglob('*') if p.is_file());assert len(st_files)==18
assert sorted(p.name for p in st.glob('*.exe'))==sorted(exes) and not list(st.rglob('*Bt.exe'))
preserved=0
for rel in st_files:
    if rel in ('ManifestFile.ini','qml/main.qml') or rel.endswith('.exe'):continue
    assert (st/rel).read_bytes()==(ref/rel).read_bytes(),rel;preserved+=1
assert preserved==14
print('STAGING PASS: 18 files, wired-only, Volvo/<local-user> assets preserved',flush=True)
rawdir=B/'raw';rawdir.mkdir();r=subprocess.run([VPY,'-B',VBF_PY,'pack',str(st),str(rawdir),'--part','31667039','--sw-version','US','--app-version','v1.0.4-US-V34'],capture_output=True,text=True)
assert r.returncode==0,(r.stdout,r.stderr);raw=list(rawdir.glob('*.vbf'));assert len(raw)==1;raw=raw[0]
MATRIX=r'''
import sys
from pathlib import Path
from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem
app=QGuiApplication(sys.argv);eng=QQmlEngine();qml=Path(sys.argv[1])/'qml/main.qml'
c=QQmlComponent(eng,QUrl.fromLocalFile(str(qml)));assert c.status()==QQmlComponent.Ready,[e.toString() for e in c.errors()]
o=c.create();assert o is not None
ls=next(x for x in o.findChildren(QQuickItem) if x.objectName()=='launchScreen')
o.setProperty('full',1);o.setProperty('now',1);o.setProperty('playing',0);o.setProperty('running',1);app.processEvents()
assert bool(ls.property('visible')) is True and o.property('hint')=='正在唤醒主屏 CarPlay 画面…'
o.setProperty('playing',1);app.processEvents();assert bool(ls.property('visible')) is False and o.property('hint')==''
o.setProperty('now',0);o.setProperty('playing',0);o.setProperty('running',0);app.processEvents();assert bool(ls.property('visible')) is True
print('QML V34 WAKE MATRIX ALL PASS')
'''
def qml_tests(app,root,label):
    out=B/f'qml_{label}';out.mkdir(parents=True,exist_ok=True)
    src=(W/'preview.py').read_text(encoding='utf-8');assert src.count("expected_ver = 'V30'")==1
    src=src.replace("expected_ver = 'V30'","expected_ver = 'V34'",1)
    src=(src.replace('base = Path(__file__).resolve().parent',f'base = Path(r"{app}")',1).replace("(base / 'out').mkdir(exist_ok=True)",f"out_dir = Path(r'{out}'); out_dir.mkdir(parents=True, exist_ok=True)",1).replace("base / f'out/test_{mode}_launch_mid.png'","out_dir / f'test_{mode}_launch_mid.png'",1).replace("str(base / 'out/test_tile.png')","str(out_dir / 'test_tile.png')",1))
    wp=out/'run_preview.py';wp.write_text(src,encoding='utf-8')
    r=subprocess.run([VPY,'-X','utf8',str(wp),'--test'],capture_output=True,text=True,env=dict(os.environ,QT_QPA_PLATFORM='offscreen'),timeout=120)
    print(label,'preview',r.stdout.strip()[-500:]);assert r.returncode==0 and r.stdout.strip().endswith('OK'),(r.stdout,r.stderr)
    mp=out/'wake.py';mp.write_text(MATRIX,encoding='utf-8');m=subprocess.run([VPY,'-X','utf8',str(mp),str(app)],capture_output=True,text=True,env=dict(os.environ,QT_QPA_PLATFORM='offscreen'),timeout=120)
    assert m.returncode==0 and 'QML V34 WAKE MATRIX ALL PASS' in m.stdout,(m.stdout,m.stderr)
    assert len([p for p in root.rglob('*') if p.is_file()])==21

def verify(vbf,label):
    print('VERIFY',label,vbf,flush=True)
    sp=importlib.util.spec_from_file_location('vm_'+label,VBF_PY);vm=importlib.util.module_from_spec(sp);sp.loader.exec_module(vm)
    hdr,fields,mods,payload=vm.check(vbf.read_bytes());assert re.search(r'sw_version\s*=\s*"US"\s*;',hdr) and re.search(r'sw_part_number\s*=\s*"31667039"\s*;',hdr)
    info=subprocess.run([VPY,'-B',VBF_PY,'info',str(vbf)],capture_output=True,text=True);assert info.returncode==0 and 'checksums, offsets and sizes all agree' in info.stdout,(info.stdout,info.stderr)
    root=B/f'verify_{label}'
    if root.exists():shutil.rmtree(root)
    app=bp.unpack_vbf(vbf,root);assert len([p for p in root.rglob('*') if p.is_file()])==21
    rel=sorted(p.relative_to(app).as_posix() for p in app.rglob('*') if p.is_file());assert rel==st_files and len(rel)==18
    for x in rel:assert (app/x).read_bytes()==(st/x).read_bytes(),x
    assert sorted(p.name for p in app.glob('*.exe'))==sorted(exes) and not list(app.rglob('*Bt.exe')) and not list(app.rglob('SensusCarPlay*.exe'))
    for n in exes:assert (app/n).read_bytes()==(R/'us_v34_bins'/n).read_bytes()
    assert (app/'qml/brand.ini').read_bytes()==b'SL' and sha(app/'qml/brand_logo.png')==LOGO and sha(app/'qml/signature.png')==SIG
    qml_text=(app/'qml/main.qml').read_text(encoding='utf-8')
    assert 'property string version: "V34"' in qml_text and 'property string version: "V33"' not in qml_text and 'property string version: "V32"' not in qml_text
    mb=(app/'ManifestFile.ini').read_bytes();assert mb==manifest and mb.startswith(b'\xff\xfe') and b'\r' not in mb
    mt=mb[2:].decode('utf-16-le');assert mt.count('"carplay ultra"')==38
    assert re.search(r'ApplicationVersion\s*=\s*34\b',mt) and 'BuildVersion = "v1.0.4-US-V34"' in mt
    assert 'ViewProcessName         = "CarPlayUS.exe"' in mt and '0x000000B9' in mt and '0x000000E9' not in mt and 'ServiceProcessName' not in mt
    assert 'v1.0.4-UR-V33' not in mt and 'v1.0.4-UQ-V32' not in mt and 'CarPlayUR.exe' not in mt and 'CarPlayUQ.exe' not in mt
    view=(app/'CarPlayUS.exe').read_bytes();rx=(app/'CarPlayUSRx.exe').read_bytes()
    assert 'CarPlayUSRx.exe'.encode('utf-16-le') in view and 'CarPlayUSBt.exe'.encode('utf-16-le') not in view
    for old in ('CarPlayUQRx.exe','CarPlayURRx.exe'):
        assert old.encode('ascii') not in view and old.encode('utf-16-le') not in view,old
    assert b'uv=p*vec2(.5,-.5)+.5;' in view
    assert b'v=p*vec2(.5,-.5)+.5;' in rx and b'0.9625' not in rx and b'0.01875' not in rx
    assert b'changeMapZoomLevel' in rx and b'zoomDirection' in rx and b'suggestUI' in rx and b'maneuverLayout' not in rx
    assert len([p for p in (root/'HDD3/Qt/0x000000B9/data').rglob('*') if p.is_file()])==1
    sd=root/'SD';assert sorted(p.relative_to(sd).as_posix() for p in sd.rglob('*') if p.is_file())==['Qt/APPICON/0x000000B9001.png','Qt/OTAICON/0x000000B9001.png']
    qml_tests(app,root,label);print(label,'VBF + 21 files + manifest + binaries + QML PASS',flush=True)
verify(raw,'raw')
desk=pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_US_V34');assert not desk.exists(),f'refuse overwrite {desk}';desk.mkdir(parents=True)
dst=desk/'31667039US.vbf';dst.write_bytes(raw.read_bytes());assert sha(dst)==sha(raw)
zp=desk/'CarPlay_ULTRA_US_V34.zip'
with zipfile.ZipFile(zp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:z.write(dst,arcname='31667039US.vbf')
with zipfile.ZipFile(zp) as z:
    assert z.namelist()==['31667039US.vbf'] and z.testzip() is None and hashlib.sha256(z.read('31667039US.vbf')).hexdigest()==sha(dst)
verify(dst,'desktop_final')
for p,h in protected.items():assert sha(p)==h,p
result={'tag':'US','version':34,'wired_only':True,'app_files':18,'vbf_files':21,'vbf_path':str(dst),'vbf_size':dst.stat().st_size,'vbf_sha256':sha(dst),'zip_path':str(zp),'zip_size':zp.stat().st_size,'zip_sha256':sha(zp),'view_sha256':sha(R/'us_v34_bins/CarPlayUS.exe'),'rx_sha256':sha(R/'us_v34_bins/CarPlayUSRx.exe')}
(R/'us_v34_delivery_result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
ledger=pathlib.Path(r'<LOCAL_USER>\Desktop\Volvo_V90CC_DIM_Nav_Project\docs\VBF版本后缀台账.md');old=ledger.read_bytes();assert b'## US / V34' not in old
sec=(f'\r\n---\r\n\r\n## US / V34（2026-12-29，自用纯有线稳定候选版）\r\n\r\n- UR/V33被安装器拒绝；递增US/V34并同步全部内部识别，排除登记版本差异；ApplicationVersion=34，sw_version=US，BuildVersion=v1.0.4-US-V34。\r\n- 111 解码后统一像素处理，EGL/plane 两路径同时生效；顶框180x49（仅高度缩20%）、底框122x31，黑底白字刘海式圆角贴边。全幅UV、GL_NEAREST、640x480；plane.h与改码前逐字节一致。\r\n- 中控物理尺寸恢复129x148，像素流748x856不变；111采纳suggestUI真实URL、去抖去重，稳定出帧后每个URL生命周期仅zoomDirection=1一次；safeArea保持UQ，不强制箭头下移。\r\n- 真实重建帧/夜间/无卡/消失恢复及协议状态机测试全过；ARM无新增警告；raw与桌面VBF双解包均21文件、app 18文件，QML预览和唤醒矩阵通过。\r\n- 本包针对安装器拒绝递增并核验全部内部身份；不含蓝牙链路和剩余公里数，不编造数值；蓝线联动、缩放幅度及高德实际表现仍需实车验收，故称稳定候选版。\r\n- VBF `{result["vbf_size"]}` B，SHA256 `{result["vbf_sha256"]}`；ZIP `{result["zip_size"]}` B，SHA256 `{result["zip_sha256"]}`。\r\n')
ledger.write_bytes(old+sec.encode('utf-8'));assert ledger.read_bytes().startswith(old)
shutil.copy2(zp,R/'CarPlay_ULTRA_US_V34.zip')
print('ALL_US_V34_PACKAGES_VERIFIED');print(json.dumps(result,ensure_ascii=False,indent=2))
