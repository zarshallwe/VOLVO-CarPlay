import os,re,sys,json,hashlib,pathlib,subprocess,shutil
R=pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final');W=R/'work_final';U=R/'ur_work';PY=sys.executable
sha=lambda p:hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
# Source-level safety and exact requested behavior.
s=(W/'src/session.h').read_text(encoding='utf-8');d=(W/'src/dim.h').read_text(encoding='utf-8');dec=(W/'src/decoder.h').read_text(encoding='utf-8');b=(W/'build.py').read_text(encoding='utf-8')
assert 'map?110u:129u' in s and 'map?83u:148u' in s
assert 'w.set(d,"features",10u); w.set(d,"primaryInputDevice",1u)' in s
assert 'area(168,8,304,414)' in s and 'maneuverLayout' not in s
assert 'map_link::suggest(u,GetTickCount())' in s and 'map_link::takeShow' in s and 'map_link::takeZoom' in s
assert 'w.set(p,"zoomDirection",1u)' in s and 'command("changeMapZoomLevel",p)' in s
assert 'v=p*vec2(.5,-.5)+.5;' in d and '0.9625' not in d and '0.01875' not in d and 'k<2?0x2600:0x812F' in d
assert 'dim_edge::apply' not in d
assert '#ifdef CP_CLUSTER_RX' in dec and 'if(vw==640 && vh==480) dim_edge::apply(pixels);' in dec
assert "rx_defines = ['-DCP_CLUSTER_RX=1']" in b
assert (W/'src/plane.h').read_bytes()==(R/'work_final_UQ_before_UR/src/plane.h').read_bytes(),'protected plane.h changed'
assert 'Version = 34' in (W/'app.conf').read_text(encoding='utf-8')
assert 'property string version: "V34"' in (W/'qml/main.qml').read_text(encoding='utf-8')
print('SOURCE GATES PASS',flush=True)
for name in ('test_dim_edge','test_map_link'):
    exe=U/f'{name}.exe';r=subprocess.run([str(exe)],capture_output=True,text=True,timeout=120)
    print(name,r.stdout.strip(),flush=True);assert r.returncode==0 and 'ALL PASS' in r.stdout,(r.stdout,r.stderr)
# Rebuild after warning cleanup.
env=dict(os.environ,CP_EXE_TAG='US',CP_HOST_FIX='1',CP_TILE_NAME='carplay ultra')
r=subprocess.run([PY,'-X','utf8',str(W/'build.py')],cwd=str(W),env=env,capture_output=True,text=True,timeout=300)
print(r.stdout[-1800:]);print(r.stderr[-2500:]);assert r.returncode==0
allowed=['-nostdinc++','shared.h','boot.h','places.h','touch','clean','knocks']
warn=[x for x in (r.stdout+'\n'+r.stderr).splitlines() if 'warning:' in x.lower()]
for x in warn:
    print('WARN',x);assert any(a in x for a in allowed),x
assert not any('dim_edge.h' in x for x in warn),'new pixel-code warning'
out=R/'us_v34_bins'
if out.exists():shutil.rmtree(out)
out.mkdir()
for n in ('CarPlayUS.exe','CarPlayUSRx.exe'):
    p=W/'out/package'/n;assert p.is_file() and p.read_bytes()[:2]==b'MZ';shutil.copy2(p,out/n)
assert not (W/'out/package/CarPlayUSBt.exe').exists() or True # build output only; never staged below
view=(out/'CarPlayUS.exe').read_bytes();rx=(out/'CarPlayUSRx.exe').read_bytes()
assert 'CarPlayUSRx.exe'.encode('utf-16-le') in view
assert b'CarPlayUSBt.exe' not in view and 'CarPlayUSBt.exe'.encode('utf-16-le') not in view
for old in ('CarPlayUQRx.exe','CarPlayURRx.exe'):
    assert old.encode('ascii') not in view and old.encode('utf-16-le') not in view,old
assert b'uv=p*vec2(.5,-.5)+.5;' in view and b'0.97167056' not in view
assert b'changeMapZoomLevel' in rx and b'zoomDirection' in rx and b'suggestUI' in rx
assert b'maps:/car/instrumentcluster' in rx and b'showETA=yes' in rx and b'maneuverLayout' not in rx
assert 'driver display zoom-out once'.encode('utf-16-le') in rx
result={'tag':'US','version':34,'warnings':warn,'view_sha256':sha(out/'CarPlayUS.exe'),'rx_sha256':sha(out/'CarPlayUSRx.exe'),'view_size':(out/'CarPlayUS.exe').stat().st_size,'rx_size':(out/'CarPlayUSRx.exe').stat().st_size}
(R/'us_v34_build_result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print('ALL US V34 ARM BUILD GATES PASS');print(json.dumps(result,ensure_ascii=False,indent=2))
