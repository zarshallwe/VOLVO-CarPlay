from pathlib import Path
import hashlib, difflib
BASE=Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
WORK=Path(r'<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38')
pairs=[('CORE',BASE/'carplay_core_vg_repo/backups_vj_before_vk/core',BASE/'carplay_core_vg_repo/backups_vk_before_vl'),('APP',WORK/'CarPlayUltra_VJ_App',WORK/'CarPlayUltra_VK_App')]
def tree(root):
    return {p.relative_to(root).as_posix():p for p in root.rglob('*') if p.is_file() and 'build' not in p.relative_to(root).parts}
def sh(p): return hashlib.sha256(p.read_bytes()).hexdigest()
out=[]
for label,a_root,b_root in pairs:
    a,b=tree(a_root),tree(b_root)
    changed=sorted(k for k in a.keys()&b.keys() if sh(a[k])!=sh(b[k]))
    added=sorted(b.keys()-a.keys()); removed=sorted(a.keys()-b.keys())
    out.append(f'{label} CHANGED={changed} ADDED={added} REMOVED={removed}')
    for k in changed:
        pa,pb=a[k],b[k]
        if Path(k).suffix.lower() not in ('.c','.h','.cpp','.qml','.conf','.txt','.py','.ini'): continue
        aa=pa.read_text(encoding='utf-8',errors='replace').splitlines(True)
        bb=pb.read_text(encoding='utf-8',errors='replace').splitlines(True)
        out.extend(difflib.unified_diff(aa,bb,fromfile=f'V51/{k}',tofile=f'V52/{k}',n=5))
p=BASE/'vj_v51_to_vk_v52.diff'
p.write_text(''.join(x if x.endswith('\n') else x+'\n' for x in out),encoding='utf-8')
print(str(p))
print(''.join(x if x.endswith('\n') else x+'\n' for x in out[:450]))
