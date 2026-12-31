from pathlib import Path
import difflib, hashlib, json
root=Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
a=root/'work_final_UQ_before_UR'; b=root/'work_final'
files=['app.conf','build.py']
for sub in ['src','qml']:
    files += [str(p.relative_to(a)) for p in (a/sub).rglob('*') if p.is_file()]
    files += [str(p.relative_to(b)) for p in (b/sub).rglob('*') if p.is_file()]
files=sorted(set(files))
out=[]; summary=[]
for rel in files:
    pa,pb=a/rel,b/rel
    if not pa.exists() or not pb.exists():
        summary.append({'file':rel,'a_exists':pa.exists(),'b_exists':pb.exists()}); continue
    ba,bb=pa.read_bytes(),pb.read_bytes()
    if ba==bb: continue
    entry={'file':rel,'a_sha':hashlib.sha256(ba).hexdigest(),'b_sha':hashlib.sha256(bb).hexdigest()}
    try:
        ta=ba.decode('utf-8').splitlines(True); tb=bb.decode('utf-8').splitlines(True)
        d=list(difflib.unified_diff(ta,tb,fromfile='UQ/'+rel,tofile='US/'+rel,n=3))
        entry['diff_lines']=len(d); out.extend(d)
    except UnicodeDecodeError: entry['binary']=True
    summary.append(entry)
(root/'uq_us_tree.diff').write_text(''.join(out),encoding='utf-8')
(root/'uq_us_tree_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False,indent=2))
