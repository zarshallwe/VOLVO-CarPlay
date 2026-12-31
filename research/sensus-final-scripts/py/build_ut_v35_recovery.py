import os,re,sys,json,hashlib,pathlib,subprocess,shutil,zipfile,importlib.util
R=pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
SRC=R/'work_final_UQ_before_UR'; W=R/'work_UT_V35_recovery'
VPY=r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
sha=lambda p:hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
spec=importlib.util.spec_from_file_location('bp',str(R/'build_v30_4point_packages.py'));bp=importlib.util.module_from_spec(spec);spec.loader.exec_module(bp);VBF_PY=bp.VBF_PY
assert not W.exists(),f'refuse overwrite {W}'
shutil.copytree(SRC,W)
# Only install-visible identity changes. Every functional C/C++ source stays byte-identical to UQ.
qp=W/'qml/main.qml';q=qp.read_text(encoding='utf-8');assert q.count('property string version: "V32"')==1
qp.write_text(q.replace('property string version: "V32"','property string version: "V35"',1),encoding='utf-8')
ap=W/'app.conf';a=ap.read_text(encoding='utf-8');assert a.count('Version = 43')==1
ap.write_text(a.replace('Version = 43','Version = 35',1),encoding='utf-8')
for p in (SRC/'src').rglob('*'):
    if p.is_file():assert p.read_bytes()==(W/p.relative_to(SRC)).read_bytes(),p.relative_to(SRC)
assert (W/'build.py').read_bytes()==(SRC/'build.py').read_bytes()
s=(W/'src/session.h').read_text(encoding='utf-8');d=(W/'src/dim.h').read_text(encoding='utf-8');dec=(W/'src/decoder.h').read_text(encoding='utf-8')
assert 'map?110u:175u' in s and 'map?83u:200u' in s
assert s.count('maneuverLayout=topAligned')>=2 and 'changeMapZoomLevel' not in s and 'map_link' not in s
assert 'mapSuggestAt' in s and 'area(168,8,304,414)' in s
assert '0.9625' in d and 'dim_edge::apply(motion.pixels)' in d and 'k<2?0x2601:0x812F' in d
assert 'CP_CLUSTER_RX' not in dec
print('RECOVERY SOURCE GATES PASS: all src byte-identical to UQ',flush=True)
# Compile the UQ functional path under the next sequential install identity UT/V35.
env=dict(os.environ,CP_EXE_TAG='UT',CP_HOST_FIX='1',CP_TILE_NAME='carplay ultra')
r=subprocess.run([sys.executable,'-X','utf8',str(W/'build.py')],cwd=str(W),env=env,capture_output=True,text=True,timeout=300)
print(r.stdout[-1800:]);print(r.stderr[-3000:]);assert r.returncode==0
allowed=['-nostdinc++','shared.h','boot.h','places.h','touch','clean','knocks']
warn=[x for x in (r.stdout+'\n'+r.stderr).splitlines() if 'warning:' in x.lower()]
for x in warn:assert any(a in x for a in allowed),x
bins=R/'ut_v35_recovery_bins';assert not bins.exists();bins.mkdir()
for n in ('CarPlayUT.exe','CarPlayUTRx.exe'):
    p=W/'out/package'/n;assert p.is_file() and p.read_bytes()[:2]==b'MZ';shutil.copy2(p,bins/n)
view=(bins/'CarPlayUT.exe').read_bytes();rx=(bins/'CarPlayUTRx.exe').read_bytes()
assert 'CarPlayUTRx.exe'.encode('utf-16-le') in view
assert b'maneuverLayout=topAligned' in rx and b'showETA=yes' in rx and b'suggestUI' in rx
assert b'changeMapZoomLevel' not in rx and b'zoomDirection' not in rx
assert b'0.9625' in rx and b'0.01875' in rx
assert b'uv=p*vec2(.5,-.5)+.5;' in view
print('ARM RECOVERY BUILD PASS',flush=True)
# Stage from known self assets, not from failed US.
B=R/'ut_v35_recovery_build';assert not B.exists();B.mkdir()
un=pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf')
assert sha(un)=='a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2'
ref=bp.unpack_vbf(un,B/'un_ref');st=B/'staging';shutil.copytree(ref,st)
for p in list(st.glob('*.exe')):p.unlink()
for n in ('CarPlayUT.exe','CarPlayUTRx.exe'):shutil.copy2(bins/n,st/n)
shutil.copyfile(W/'qml/main.qml',st/'qml/main.qml')
manifest=bp.make_manifest('carplay ultra',35,'v1.0.4-UT-V35-RECOVERY','CarPlayUT.exe');(st/'ManifestFile.ini').write_bytes(manifest)
st_files=sorted(p.relative_to(st).as_posix() for p in st.rglob('*') if p.is_file());assert len(st_files)==18
assert sorted(p.name for p in st.glob('*.exe'))==['CarPlayUT.exe','CarPlayUTRx.exe'] and not list(st.rglob('*Bt.exe'))
rawdir=B/'raw';rawdir.mkdir();rr=subprocess.run([VPY,'-B',VBF_PY,'pack',str(st),str(rawdir),'--part','31667039','--sw-version','UT','--app-version','v1.0.4-UT-V35-RECOVERY'],capture_output=True,text=True)
assert rr.returncode==0,(rr.stdout,rr.stderr);raw=list(rawdir.glob('*.vbf'));assert len(raw)==1;raw=raw[0]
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
assert bool(ls.property('visible')) is True
o.setProperty('playing',1);app.processEvents();assert bool(ls.property('visible')) is False
print('QML V35 RECOVERY WAKE MATRIX PASS')
'''
def qml_tests(app,label):
    out=B/f'qml_{label}';out.mkdir(parents=True,exist_ok=True)
    src=(W/'preview.py').read_text(encoding='utf-8');assert src.count("expected_ver = 'V30'")==1
    src=src.replace("expected_ver = 'V30'","expected_ver = 'V35'",1)
    src=(src.replace('base = Path(__file__).resolve().parent',f'base = Path(r"{app}")',1).replace("(base / 'out').mkdir(exist_ok=True)",f"out_dir = Path(r'{out}'); out_dir.mkdir(parents=True, exist_ok=True)",1).replace("base / f'out/test_{mode}_launch_mid.png'","out_dir / f'test_{mode}_launch_mid.png'",1).replace("str(base / 'out/test_tile.png')","str(out_dir / 'test_tile.png')",1))
    wp=out/'run_preview.py';wp.write_text(src,encoding='utf-8')
    r=subprocess.run([VPY,'-X','utf8',str(wp),'--test'],capture_output=True,text=True,env=dict(os.environ,QT_QPA_PLATFORM='offscreen'),timeout=120)
    print(label,'preview',r.stdout.strip()[-500:]);assert r.returncode==0 and r.stdout.strip().endswith('OK'),(r.stdout,r.stderr)
    mp=out/'wake.py';mp.write_text(MATRIX,encoding='utf-8');m=subprocess.run([VPY,'-X','utf8',str(mp),str(app)],capture_output=True,text=True,env=dict(os.environ,QT_QPA_PLATFORM='offscreen'),timeout=120)
    assert m.returncode==0 and 'QML V35 RECOVERY WAKE MATRIX PASS' in m.stdout,(m.stdout,m.stderr)
def verify(vbf,label):
    print('VERIFY',label,vbf,flush=True)
    sp=importlib.util.spec_from_file_location('vm_'+label,VBF_PY);vm=importlib.util.module_from_spec(sp);sp.loader.exec_module(vm)
    hdr,fields,mods,payload=vm.check(vbf.read_bytes());assert re.search(r'sw_version\s*=\s*"UT"\s*;',hdr)
    info=subprocess.run([VPY,'-B',VBF_PY,'info',str(vbf)],capture_output=True,text=True);assert info.returncode==0 and 'checksums, offsets and sizes all agree' in info.stdout
    root=B/f'verify_{label}';app=bp.unpack_vbf(vbf,root)
    assert len([p for p in root.rglob('*') if p.is_file()])==21
    rel=sorted(p.relative_to(app).as_posix() for p in app.rglob('*') if p.is_file());assert rel==st_files
    for x in rel:assert (app/x).read_bytes()==(st/x).read_bytes(),x
    mt=(app/'ManifestFile.ini').read_bytes()[2:].decode('utf-16-le')
    assert mt.count('"carplay ultra"')==38 and re.search(r'ApplicationVersion\s*=\s*35\b',mt)
    assert 'BuildVersion = "v1.0.4-UT-V35-RECOVERY"' in mt and 'ViewProcessName         = "CarPlayUT.exe"' in mt
    rx2=(app/'CarPlayUTRx.exe').read_bytes();assert b'maneuverLayout=topAligned' in rx2 and b'changeMapZoomLevel' not in rx2 and b'0.9625' in rx2
    assert 'property string version: "V35"' in (app/'qml/main.qml').read_text(encoding='utf-8')
    qml_tests(app,label);print(label,'RECOVERY VBF PASS',flush=True)
verify(raw,'raw')
desk=pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_回退恢复_UT_V35');assert not desk.exists();desk.mkdir()
dst=desk/'31667039UT.vbf';dst.write_bytes(raw.read_bytes())
zp=desk/'CarPlay_回退恢复_UT_V35.zip'
with zipfile.ZipFile(zp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:z.write(dst,arcname='31667039UT.vbf')
with zipfile.ZipFile(zp) as z:assert z.namelist()==['31667039UT.vbf'] and z.testzip() is None and hashlib.sha256(z.read('31667039UT.vbf')).hexdigest()==sha(dst)
verify(dst,'desktop_final')
protected=[pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_UQ_V32\31667039UQ.vbf'),pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_US_V34\CarPlay_ULTRA_US_V34.zip'),pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_Vocao_群友版_US_V34\CarPlay_Vocao_群友版_US_V34.zip')]
expected=['b68f6af152bd42df4265c41b284c45d8da8611d42198b42d00eea8c7ec423f2b','da3697412f34d1f5b818efb5e9a991d635f641102124fb0a2d9388d659d83cc8','674bb315566a5fc8170f52a7e76edbf6a2156682fd87ae1763ac000f33b51353']
for p,h in zip(protected,expected):assert sha(p)==h,p
result={'tag':'UT','version':35,'kind':'UQ functional rollback recovery candidate','src_byte_identical_to_uq':True,'wired_only':True,'vbf_path':str(dst),'vbf_size':dst.stat().st_size,'vbf_sha256':sha(dst),'zip_path':str(zp),'zip_size':zp.stat().st_size,'zip_sha256':sha(zp),'real_car_verified':False}
(R/'ut_v35_recovery_result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print('ALL_UT_V35_RECOVERY_PACKAGES_VERIFIED_OFFLINE');print(json.dumps(result,ensure_ascii=False,indent=2))
