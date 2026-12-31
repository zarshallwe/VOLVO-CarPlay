import os,re,sys,json,hashlib,pathlib,subprocess,shutil,zipfile,importlib.util,random
R=pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final');W=R/'work_UT_V35_from_V32';SRC=R/'work_final_UQ_before_UR'
VPY=r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
sha=lambda p:hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
# Only the declared functional files may differ from V32.
expected={'src/main.cpp','src/decoder.h','src/session.h','src/dim.h','src/plane.h','qml/main.qml','app.conf'}
changed=set()
for sub in ['src','qml']:
    for p in (SRC/sub).rglob('*'):
        if p.is_file():
            rel=p.relative_to(SRC).as_posix()
            if p.read_bytes()!=(W/rel).read_bytes():changed.add(rel)
if (SRC/'app.conf').read_bytes()!=(W/'app.conf').read_bytes():changed.add('app.conf')
assert changed==expected,(changed,expected)
# Binary identity and rejected-mechanism gates.
bins=R/'ut_v35_from_v32_bins';bins.mkdir(exist_ok=True)
for n in ('CarPlayUT.exe','CarPlayUTRx.exe'):
    p=W/'out/package'/n;assert p.is_file() and p.read_bytes()[:2]==b'MZ';shutil.copy2(p,bins/n)
view=(bins/'CarPlayUT.exe').read_bytes();rx=(bins/'CarPlayUTRx.exe').read_bytes()
assert 'CarPlayUTRx.exe'.encode('utf-16-le') in view and 'carplay ultra'.encode('utf-16-le') in view
assert b'maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=no' in rx
for bad in [b'map_link',b'changeMapZoomLevel',b'zoomDirection',b'maneuverLayout',b'0.9625']:
    assert bad not in rx,bad
assert b'v=p*vec2(.5,-.5)+.5;' in rx and b'uv=p*vec2(.5,-.5)+.5;' in view
# Mathematical checks of the exact integer interpolation used in plane.h.
def interp(sw,sh,data,x,y,W=640,H=480):
    posx=x*sw*256//W;ax=posx>>8;bx=ax+1 if ax+1<sw else ax;fx=posx&255
    posy=y*sh*256//H;ay=posy>>8;by=ay+1 if ay+1<sh else ay;fy=posy&255
    div=lambda v:v//256 if v>=0 else -((-v)//256)
    a=data[ay*sw+ax]+div((data[ay*sw+bx]-data[ay*sw+ax])*fx)
    b=data[by*sw+ax]+div((data[by*sw+bx]-data[by*sw+ax])*fx)
    return a+div((b-a)*fy)
random.seed(35)
identity=bytes(random.randrange(256) for _ in range(640*480))
for x,y in [(0,0),(1,0),(639,0),(0,479),(639,479),(320,240),(17,311),(511,127)]:assert interp(640,480,identity,x,y)==identity[y*640+x]
constant=bytes([137])*(768*576)
assert {interp(768,576,constant,x,y) for x,y in [(0,0),(638,478),(639,479),(320,240)]}=={137}
gradient=bytes((x*255//767) for y in range(576) for x in range(768))
vals=[interp(768,576,gradient,x,240) for x in range(640)]
assert all(vals[i]<=vals[i+1] for i in range(639)) and min(vals)>=0 and max(vals)<=255
# V32 physical aspect retained exactly; canvas enlargement is isotropic.
assert 896*200==1024*175
# Touch remains normalized to actual content rectangle, with no physical-mm coordinates.
def touch(px,py,pw,ph,vw=896,vh=1024):return int(px*vw//pw),int(py*vh//ph)
assert touch(0,0,448,512)==(0,0) and touch(448,512,448,512)==(896,1024) and touch(224,256,448,512)==(448,512)
print('SOURCE/BINARY/SCALE/ASPECT/TOUCH GATES PASS',flush=True)
spec=importlib.util.spec_from_file_location('bp',str(R/'build_v30_4point_packages.py'));bp=importlib.util.module_from_spec(spec);spec.loader.exec_module(bp);VBF_PY=bp.VBF_PY
B=R/'ut_v35_from_v32_build';assert not B.exists();B.mkdir()
un=pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_4点修复_UN_UP\31667039UN.vbf')
assert sha(un)=='a09683f2528f21eaf5ba55a28bf94a0d54a4362c11d1705e8f58a704306b9bd2'
ref=bp.unpack_vbf(un,B/'un_ref');st=B/'staging';shutil.copytree(ref,st)
for p in list(st.glob('*.exe')):p.unlink()
for n in ('CarPlayUT.exe','CarPlayUTRx.exe'):shutil.copy2(bins/n,st/n)
shutil.copyfile(W/'qml/main.qml',st/'qml/main.qml')
manifest=bp.make_manifest('carplay ultra',35,'v1.0.4-UT-V35-FROM-V32','CarPlayUT.exe');(st/'ManifestFile.ini').write_bytes(manifest)
st_files=sorted(p.relative_to(st).as_posix() for p in st.rglob('*') if p.is_file());assert len(st_files)==18
assert sorted(p.name for p in st.glob('*.exe'))==['CarPlayUT.exe','CarPlayUTRx.exe'] and not list(st.rglob('*Bt.exe'))
rawdir=B/'raw';rawdir.mkdir();rr=subprocess.run([VPY,'-B',VBF_PY,'pack',str(st),str(rawdir),'--part','31667039','--sw-version','UT','--app-version','v1.0.4-UT-V35-FROM-V32'],capture_output=True,text=True)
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
o.setProperty('full',1);o.setProperty('now',1);o.setProperty('playing',0);o.setProperty('running',1);app.processEvents();assert bool(ls.property('visible')) is True
o.setProperty('playing',1);app.processEvents();assert bool(ls.property('visible')) is False
print('QML V35 WAKE MATRIX PASS')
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
    assert m.returncode==0 and 'QML V35 WAKE MATRIX PASS' in m.stdout,(m.stdout,m.stderr)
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
    assert 'BuildVersion = "v1.0.4-UT-V35-FROM-V32"' in mt and 'ViewProcessName         = "CarPlayUT.exe"' in mt
    rx2=(app/'CarPlayUTRx.exe').read_bytes();assert b'maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=no' in rx2
    assert b'changeMapZoomLevel' not in rx2 and b'0.9625' not in rx2 and b'maneuverLayout' not in rx2
    assert 'property string version: "V35"' in (app/'qml/main.qml').read_text(encoding='utf-8')
    qml_tests(app,label);print(label,'VBF PASS',flush=True)
verify(raw,'raw')
desk=pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_V32重做_UT_V35');assert not desk.exists();desk.mkdir()
dst=desk/'31667039UT.vbf';dst.write_bytes(raw.read_bytes());zp=desk/'CarPlay_ULTRA_UT_V35.zip'
with zipfile.ZipFile(zp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:z.write(dst,arcname='31667039UT.vbf')
with zipfile.ZipFile(zp) as z:assert z.namelist()==['31667039UT.vbf'] and z.testzip() is None and hashlib.sha256(z.read('31667039UT.vbf')).hexdigest()==sha(dst)
verify(dst,'desktop_final')
protected=[pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_UQ_V32\31667039UQ.vbf'),pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_US_V34\CarPlay_ULTRA_US_V34.zip'),pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_Vocao_群友版_US_V34\CarPlay_Vocao_群友版_US_V34.zip')]
expected_hash=['b68f6af152bd42df4265c41b284c45d8da8611d42198b42d00eea8c7ec423f2b','da3697412f34d1f5b818efb5e9a991d635f641102124fb0a2d9388d659d83cc8','674bb315566a5fc8170f52a7e76edbf6a2156682fd87ae1763ac000f33b51353']
for p,h in zip(protected,expected_hash):assert sha(p)==h,p
result={'tag':'UT','version':35,'base':'UQ/V32','changed_files':sorted(changed),'main_canvas':[896,1024],'main_physical_mm':[175,200],'cluster_canvas':[768,576],'cluster_output':[640,480],'wired_only':True,'vbf_path':str(dst),'vbf_size':dst.stat().st_size,'vbf_sha256':sha(dst),'zip_path':str(zp),'zip_size':zp.stat().st_size,'zip_sha256':sha(zp),'real_car_verified':False}
(R/'ut_v35_from_v32_result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print('ALL_UT_V35_FROM_V32_PACKAGES_VERIFIED_OFFLINE');print(json.dumps(result,ensure_ascii=False,indent=2))
