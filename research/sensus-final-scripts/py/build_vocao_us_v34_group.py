import os,re,sys,json,shutil,zipfile,hashlib,pathlib,subprocess,importlib.util,io
from PIL import Image,ImageDraw,ImageFont
R=pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final');W=R/'work_final';VPY=r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
spec=importlib.util.spec_from_file_location('bp',str(R/'build_v30_4point_packages.py'));bp=importlib.util.module_from_spec(spec);spec.loader.exec_module(bp);VBF_PY=bp.VBF_PY
sha=lambda p:hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
SELF_DIR=pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_US_V34')
SELF_VBF=SELF_DIR/'31667039US.vbf';SELF_ZIP=SELF_DIR/'CarPlay_ULTRA_US_V34.zip'
protected={str(SELF_VBF):'db490a0141638bfd137ef8b2ddcac363d05a7e4ab1f08a57c5adf5938817ba4c',str(SELF_ZIP):'da3697412f34d1f5b818efb5e9a991d635f641102124fb0a2d9388d659d83cc8'}
for p,h in protected.items():assert sha(p)==h,p
LOGO=W/'assets/brand_vocao_centered.png';LOGO_SHA='a989f7a87e6ea6c243fb1c91516444c1b3128d62fb277bab8387ec999bc22d33';SIG_SHA='c6760341cc92743f6fae3f1e846e2881004c1fef8fbf92df08344572231d361c'
assert sha(LOGO)==LOGO_SHA
assert 'Version = 34' in (W/'app.conf').read_text(encoding='utf-8')
assert 'property string version: "V34"' in (W/'qml/main.qml').read_text(encoding='utf-8')
# Recheck the unchanged functional host tests before cross-building the group View.
for name in ('test_dim_edge','test_map_link'):
    r=subprocess.run([str(R/'ur_work'/f'{name}.exe')],capture_output=True,text=True,timeout=120)
    print(name,r.stdout.strip(),flush=True);assert r.returncode==0 and 'ALL PASS' in r.stdout,(r.stdout,r.stderr)
# Only View needs rebuilding: CP_TILE_NAME is compiled into it. Rx remains the verified wired US build.
env=dict(os.environ,CP_EXE_TAG='US',CP_HOST_FIX='1',CP_TILE_NAME='carplay vocao')
r=subprocess.run([VPY,'-X','utf8',str(W/'build.py')],cwd=str(W),env=env,capture_output=True,text=True,timeout=300)
print(r.stdout[-1800:]);print(r.stderr[-1800:]);assert r.returncode==0
warn=[x for x in (r.stdout+'\n'+r.stderr).splitlines() if 'warning:' in x.lower()]
allowed=['-nostdinc++','shared.h','boot.h','places.h','touch','clean','knocks']
for x in warn:assert any(a in x for a in allowed),x
B=R/'vocao_us_v34_group_build'
if B.exists():shutil.rmtree(B)
B.mkdir(parents=True)
GROUP_VIEW=W/'out/package/CarPlayUS.exe';assert GROUP_VIEW.is_file()
view=GROUP_VIEW.read_bytes();rx=(R/'us_v34_bins/CarPlayUSRx.exe').read_bytes()
assert 'carplay vocao'.encode('utf-16-le')+b'\x00\x00' in view
assert 'carplay ultra'.encode('utf-16-le') not in view
assert 'CarPlayUSRx.exe'.encode('utf-16-le') in view and 'CarPlayUSBt.exe'.encode('utf-16-le') not in view
assert b'uv=p*vec2(.5,-.5)+.5;' in view
assert b'changeMapZoomLevel' in rx and b'zoomDirection' in rx and b'suggestUI' in rx
print('GROUP ARM VIEW PASS: tile=carplay vocao, Rx=CarPlayUSRx.exe, no BT helper staged',flush=True)
# Start from the actual double-verified self US package, then alter only group identity/artwork/notice.
ref_app=R/'us_v34_pack_build/verify_desktop_final/HDD3/Qt/0x000000B9/app'
st=B/'staging';shutil.copytree(ref_app,st)
shutil.copy2(GROUP_VIEW,st/'CarPlayUS.exe')
(st/'qml/brand_logo.png').write_bytes(LOGO.read_bytes());(st/'qml/brand.ini').write_bytes(b'GM')
manifest=bp.make_manifest('carplay vocao',34,'CarPlayVocao-US-V34','CarPlayUS.exe');(st/'ManifestFile.ini').write_bytes(manifest)
notice=st/'NOTICE.txt';base_notice=notice.read_text(encoding='utf-8').rstrip()
group_notice='carplay vocao 群友版：作者免费发布，谨防付费倒卖。仅供个人学习研究；车机刷写存在风险，使用者须自行备份并承担风险。与 Volvo、Apple 无隶属或官方授权关系；分发与修改须遵守原项目许可证。'
notice.write_text(base_notice+'\n\n'+group_notice+'\n',encoding='utf-8')
# Add a crisp JL badge at the lower-right edge; base icon pixels are preserved outside the badge.
def add_jl(src,dst):
    im=Image.open(src).convert('RGBA');S=im.width;assert im.height==S and S in (80,84,176)
    k=4;ov=Image.new('RGBA',(S*k,S*k),(0,0,0,0));d=ImageDraw.Draw(ov)
    bw=round(S*.35);bh=round(S*.24);margin=round(S*.055)
    x0=S-bw-margin;y0=S-bh-margin;x1=S-margin;y1=S-margin
    d.rounded_rectangle([x0*k,y0*k,x1*k,y1*k],radius=max(3,round(S*.045*k)),fill=(245,245,245,255))
    font=ImageFont.truetype(r'C:\Windows\Fonts\arialbd.ttf',round(S*.165*k))
    box=d.textbbox((0,0),'JL',font=font);tw=box[2]-box[0];th=box[3]-box[1]
    tx=(x0+x1)*k/2-tw/2-box[0];ty=(y0+y1)*k/2-th/2-box[1]
    d.text((tx,ty),'JL',font=font,fill=(5,5,5,255))
    ov=ov.resize((S,S),Image.Resampling.LANCZOS)
    out=Image.alpha_composite(im,ov);out.save(dst)
    # Every badge must contain both a visible white badge and dark JL strokes.
    pixels=list(out.crop((x0,y0,x1,y1)).getdata())
    assert any(r>220 and g>220 and b>220 and a>200 for r,g,b,a in pixels)
    assert any(r<60 and g<60 and b<60 and a>200 for r,g,b,a in pixels)
for name in ('icon.png','app_pane.png','mini.png','tile.png','tile_icon.png'):
    add_jl(ref_app/name,st/name)
# Visual contact sheet for independent inspection before packaging.
sheet=Image.new('RGB',(1000,460),(28,30,34));d=ImageDraw.Draw(sheet);font=ImageFont.truetype(r'C:\Windows\Fonts\arial.ttf',22)
x=35
for name in ('icon.png','mini.png','tile.png','tile_icon.png'):
    im=Image.open(st/name).convert('RGBA');big=im.resize((im.width*2,im.height*2),Image.Resampling.NEAREST)
    sheet.paste(big,(x,80),big);d.text((x,40),name,font=font,fill=(240,240,240));x+=big.width+35
d.text((35,395),'carplay vocao  |  JL lower-right badge  |  US / V34',font=font,fill=(220,220,220))
sheet.save(B/'icon_preview.png')
if os.environ.get('VOCAO_PREVIEW_ONLY')=='1':
    print('VOCAO_GROUP_PREVIEW_READY',B/'icon_preview.png',flush=True);sys.exit(0)
st_files=sorted(p.relative_to(st).as_posix() for p in st.rglob('*') if p.is_file());assert len(st_files)==18
assert sorted(p.name for p in st.glob('*.exe'))==['CarPlayUS.exe','CarPlayUSRx.exe'] and not list(st.rglob('*Bt.exe'))
# Pack wired-only group VBF.
rawdir=B/'raw';rawdir.mkdir();cmd=[VPY,'-B',VBF_PY,'pack',str(st),str(rawdir),'--part','31667039','--sw-version','US','--app-version','CarPlayVocao-US-V34']
r=subprocess.run(cmd,capture_output=True,text=True);assert r.returncode==0,(r.stdout,r.stderr)
raw=list(rawdir.glob('*.vbf'));assert len(raw)==1;raw=raw[0]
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
print('QML V34 GROUP WAKE MATRIX ALL PASS')
'''
def qml_tests(app,root,label):
    out=B/f'qml_{label}';out.mkdir(parents=True,exist_ok=True)
    src=(W/'preview.py').read_text(encoding='utf-8');assert src.count("expected_ver = 'V30'")==1
    src=src.replace("expected_ver = 'V30'","expected_ver = 'V34'",1)
    src=(src.replace('base = Path(__file__).resolve().parent',f'base = Path(r"{app}")',1).replace("(base / 'out').mkdir(exist_ok=True)",f"out_dir = Path(r'{out}'); out_dir.mkdir(parents=True, exist_ok=True)",1).replace("base / f'out/test_{mode}_launch_mid.png'","out_dir / f'test_{mode}_launch_mid.png'",1).replace("str(base / 'out/test_tile.png')","str(out_dir / 'test_tile.png')",1))
    wp=out/'run_preview.py';wp.write_text(src,encoding='utf-8')
    rr=subprocess.run([VPY,'-X','utf8',str(wp),'--test'],capture_output=True,text=True,env=dict(os.environ,QT_QPA_PLATFORM='offscreen'),timeout=120)
    print(label,'preview',rr.stdout.strip()[-500:]);assert rr.returncode==0 and rr.stdout.strip().endswith('OK'),(rr.stdout,rr.stderr)
    mp=out/'wake.py';mp.write_text(MATRIX,encoding='utf-8');m=subprocess.run([VPY,'-X','utf8',str(mp),str(app)],capture_output=True,text=True,env=dict(os.environ,QT_QPA_PLATFORM='offscreen'),timeout=120)
    assert m.returncode==0 and 'QML V34 GROUP WAKE MATRIX ALL PASS' in m.stdout,(m.stdout,m.stderr)
    assert len([p for p in root.rglob('*') if p.is_file()])==21

def verify(vbf,label):
    print('VERIFY',label,vbf,flush=True)
    sp=importlib.util.spec_from_file_location('vm_'+label,VBF_PY);vm=importlib.util.module_from_spec(sp);sp.loader.exec_module(vm)
    hdr,fields,mods,payload=vm.check(vbf.read_bytes());assert re.search(r'sw_version\s*=\s*"US"\s*;',hdr) and re.search(r'sw_part_number\s*=\s*"31667039"\s*;',hdr)
    info=subprocess.run([VPY,'-B',VBF_PY,'info',str(vbf)],capture_output=True,text=True);assert info.returncode==0 and 'checksums, offsets and sizes all agree' in info.stdout,(info.stdout,info.stderr)
    root=B/f'verify_{label}';shutil.rmtree(root,ignore_errors=True)
    app=bp.unpack_vbf(vbf,root);assert len([p for p in root.rglob('*') if p.is_file()])==21
    rel=sorted(p.relative_to(app).as_posix() for p in app.rglob('*') if p.is_file());assert rel==st_files and len(rel)==18
    for x in rel:assert (app/x).read_bytes()==(st/x).read_bytes(),x
    assert sorted(p.name for p in app.glob('*.exe'))==['CarPlayUS.exe','CarPlayUSRx.exe'] and not list(app.rglob('*Bt.exe')) and not list(app.rglob('SensusCarPlay*.exe'))
    vb=(app/'CarPlayUS.exe').read_bytes();rb=(app/'CarPlayUSRx.exe').read_bytes()
    assert 'carplay vocao'.encode('utf-16-le')+b'\x00\x00' in vb and 'carplay ultra'.encode('utf-16-le') not in vb
    assert 'CarPlayUSRx.exe'.encode('utf-16-le') in vb and 'CarPlayUSBt.exe'.encode('utf-16-le') not in vb
    assert sha(app/'CarPlayUSRx.exe')=='b09d15f9213c87b1ec3baae6e8ae24bb0f51e9f64a33b4afc147fa56693cc2b2'
    assert (app/'qml/brand.ini').read_bytes()==b'GM' and sha(app/'qml/brand_logo.png')==LOGO_SHA and sha(app/'qml/signature.png')==SIG_SHA
    qml=(app/'qml/main.qml').read_text(encoding='utf-8');assert 'property string version: "V34"' in qml and 'carplay ultra' not in qml and 'Volvo' not in qml and '沃尔沃' not in qml
    mb=(app/'ManifestFile.ini').read_bytes();assert mb==manifest and mb.startswith(b'\xff\xfe') and b'\r' not in mb
    mt=mb[2:].decode('utf-16-le');vals=re.findall(r'^\s*ApplicationName\s*=\s*(".*")',mt,re.M)
    assert len(vals)==38 and set(vals)=={'"carplay vocao"'} and 'carplay ultra' not in mt
    assert re.search(r'ApplicationVersion\s*=\s*34\b',mt) and 'BuildVersion = "CarPlayVocao-US-V34"' in mt and 'ViewProcessName         = "CarPlayUS.exe"' in mt
    nt=(app/'NOTICE.txt').read_text(encoding='utf-8');assert '作者免费发布，谨防付费倒卖' in nt and '车机刷写存在风险' in nt and 'No warranty' in nt
    sd=root/'SD';assert sorted(p.relative_to(sd).as_posix() for p in sd.rglob('*') if p.is_file())==['Qt/APPICON/0x000000B9001.png','Qt/OTAICON/0x000000B9001.png']
    assert (sd/'Qt/APPICON/0x000000B9001.png').read_bytes()==(app/'app_pane.png').read_bytes()
    assert (sd/'Qt/OTAICON/0x000000B9001.png').read_bytes()==(app/'icon.png').read_bytes()
    for name in ('icon.png','app_pane.png','mini.png','tile.png','tile_icon.png'):
        im=Image.open(app/name).convert('RGBA')
        for rr,gg,bb,aa in im.getdata():assert rr==gg==bb,(name,rr,gg,bb)
    qml_tests(app,root,label);print(label,'GROUP VBF + names + vocao + JL + QML PASS',flush=True)
verify(raw,'raw')
desk=pathlib.Path(r'<LOCAL_USER>\Desktop\CarPlay_Vocao_群友版_US_V34');assert not desk.exists(),f'refuse overwrite {desk}';desk.mkdir(parents=True)
dst=desk/'31667039US.vbf';dst.write_bytes(raw.read_bytes());assert sha(dst)==sha(raw)
zp=desk/'CarPlay_Vocao_群友版_US_V34.zip'
with zipfile.ZipFile(zp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:z.write(dst,arcname='31667039US.vbf')
with zipfile.ZipFile(zp) as z:assert z.namelist()==['31667039US.vbf'] and z.testzip() is None and hashlib.sha256(z.read('31667039US.vbf')).hexdigest()==sha(dst)
verify(dst,'desktop_final')
for p,h in protected.items():assert sha(p)==h,p
result={'edition':'group','appname':'carplay vocao','tag':'US','version':34,'build_version':'CarPlayVocao-US-V34','wired_only':True,'vocao_logo_sha256':LOGO_SHA,'jl_icons':['icon.png','app_pane.png','mini.png','tile.png','tile_icon.png'],'vbf_path':str(dst),'vbf_size':dst.stat().st_size,'vbf_sha256':sha(dst),'zip_path':str(zp),'zip_size':zp.stat().st_size,'zip_sha256':sha(zp),'group_view_sha256':sha(st/'CarPlayUS.exe'),'rx_sha256':sha(st/'CarPlayUSRx.exe')}
(R/'vocao_us_v34_group_result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
ledger=pathlib.Path(r'<LOCAL_USER>\Desktop\Volvo_V90CC_DIM_Nav_Project\docs\VBF版本后缀台账.md');old=ledger.read_bytes();assert b'## US / V34 group vocao' not in old
sec=(f'\r\n---\r\n\r\n## US / V34 group vocao（2026-12-29，群友版）\r\n\r\n- 基于US/V34纯有线功能包，ApplicationVersion=34与sw_version=US不变；BuildVersion=CarPlayVocao-US-V34。\r\n- Manifest 38处ApplicationName及View内CP_TILE_NAME均为carplay vocao；vocao原版居中Logo（SHA256 {LOGO_SHA}），brand.ini=GM。\r\n- icon/app_pane/mini/tile/tile_icon右下角统一加JL标识，SD商店与OTA图标同步；NOTICE加入免费发布、谨防倒卖、许可证与刷写风险声明。\r\n- 仅View因磁贴名称重编，Rx与自用US逐字节一致；不含Bt程序。真实帧、跟随状态机、QML预览/唤醒、raw与桌面VBF双解包均通过。\r\n- VBF `{result["vbf_size"]}` B，SHA256 `{result["vbf_sha256"]}`；ZIP `{result["zip_size"]}` B，SHA256 `{result["zip_sha256"]}`。自用Volvo US/V34包哈希未变。\r\n')
ledger.write_bytes(old+sec.encode('utf-8'));assert ledger.read_bytes().startswith(old)
print('ALL_US_V34_VOCAO_GROUP_PACKAGES_VERIFIED');print(json.dumps(result,ensure_ascii=False,indent=2))
