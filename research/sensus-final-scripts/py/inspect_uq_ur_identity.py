from pathlib import Path
import importlib.util,re,hashlib,json,subprocess,shutil
R=Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
VPY=r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
VBF=r'<LOCAL_USER>\AppData\Local\Temp\lys_work_023\ihu\vbf.py'
spec=importlib.util.spec_from_file_location('vbf',VBF);vm=importlib.util.module_from_spec(spec);spec.loader.exec_module(vm)
root=R/'identity_uq_ur';shutil.rmtree(root,ignore_errors=True);root.mkdir()
results={}
for tag,path in [('UQ',Path(r'<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_UQ_V32\31667039UQ.vbf')),('UR',Path(r'<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_UR_V33\31667039UR.vbf'))]:
    hdr,fields,mods,payload=vm.check(path.read_bytes())
    app=root/tag
    run=subprocess.run([VPY,'-B',VBF,'unpack',str(path),str(app)],capture_output=True,text=True)
    assert run.returncode==0,(run.stdout,run.stderr)
    app=app/'HDD3/Qt/0x000000B9/app'
    mb=(app/'ManifestFile.ini').read_bytes()[2:].decode('utf-16-le')
    qml=(app/'qml/main.qml').read_text(encoding='utf-8')
    exes=sorted(p.name for p in app.glob('*.exe'))
    view=next(p for p in exes if not p.endswith('Rx.exe'))
    embedded=sorted(set(x.decode('utf-16-le') for x in re.findall(rb'(?:C\x00a\x00r\x00P\x00l\x00a\x00y\x00U\x00.\x00(?:R\x00x\x00)?\x00?\x00?\x00e\x00x\x00e\x00)',(app/view).read_bytes())))
    results[tag]={
      'file':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
      'sw_version':re.findall(r'sw_version\s*=\s*"([^"]+)"',hdr),
      'manifest_version':re.findall(r'ApplicationVersion\s*=\s*(\d+)',mb),
      'build_version':re.findall(r'BuildVersion\s*=\s*"([^"]+)"',mb),
      'view_process':re.findall(r'ViewProcessName\s*=\s*"([^"]+)"',mb),
      'qml_version':re.findall(r'property string version:\s*"([^"]+)"',qml),
      'exes':exes,'embedded_view_receiver':embedded,
    }
print(json.dumps(results,ensure_ascii=False,indent=2))
(R/'uq_ur_identity.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
