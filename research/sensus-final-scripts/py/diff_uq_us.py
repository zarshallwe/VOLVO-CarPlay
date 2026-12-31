from pathlib import Path
import difflib, hashlib, json
root=Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
a=root/'work_final_UQ_before_UR'
b=root/'work_final'
out=[]
summary=[]
for rel in ['src/main.cpp','src/receiver.cpp','qml/main.qml','src/dim_pure_wired.h','src/dim_navigation.h','src/dipo_client.h','src/dipo_client.cpp']:
    pa,pb=a/rel,b/rel
    if not pa.exists() or not pb.exists():
        summary.append({'file':rel,'a_exists':pa.exists(),'b_exists':pb.exists()})
        continue
    ba,bb=pa.read_bytes(),pb.read_bytes()
    if ba==bb:
        summary.append({'file':rel,'identical':True})
        continue
    ta=ba.decode('utf-8','replace').splitlines(True)
    tb=bb.decode('utf-8','replace').splitlines(True)
    d=list(difflib.unified_diff(ta,tb,fromfile='UQ/'+rel,tofile='US/'+rel,n=5))
    summary.append({'file':rel,'identical':False,'diff_lines':len(d),'a_sha':hashlib.sha256(ba).hexdigest(),'b_sha':hashlib.sha256(bb).hexdigest()})
    out.extend(d)
(root/'uq_us_key.diff').write_text(''.join(out),encoding='utf-8')
(root/'uq_us_key_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False,indent=2))
