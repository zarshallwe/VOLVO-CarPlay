from pathlib import Path
import shutil, hashlib, json
R=Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
src=R/'work_final'; dst=R/'work_final_UR_before_US_V34'
assert src.is_dir() and not dst.exists(), f'refuse overwrite {dst}'
shutil.copytree(src,dst)
files=[p for p in dst.rglob('*') if p.is_file()]
assert len(files)==len([p for p in src.rglob('*') if p.is_file()])
for rel in ('src/session.h','src/dim_edge.h','src/map_link.h','src/receiver.cpp','qml/main.qml','app.conf'):
    assert (src/rel).read_bytes()==(dst/rel).read_bytes(),rel
old=Path(r'<LOCAL_USER>\Desktop\CarPlay_纯有线仪表修复_UR_V33\31667039UR.vbf')
sha=hashlib.sha256(old.read_bytes()).hexdigest()
assert sha=='b3db43c684a8bf90d8441629456d7dc5031bc181aae7ca1f19d94ca34129cb03'
result={'backup':str(dst),'files':len(files),'ur_vbf_sha256':sha}
(R/'ur_before_us_backup_result.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,indent=2))
