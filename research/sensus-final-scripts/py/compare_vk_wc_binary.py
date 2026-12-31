from pathlib import Path
import hashlib, subprocess, json
BASE=Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
VPY=r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
VBF_PY=BASE/'carplay_core_wc_repo/ihu/vbf.py'
VK_VBF=Path(r'<LOCAL_USER>\Doubao\chats\2026-12-30\new-chat-38\CarPlayUltra_VK_App\build\usb\CarPlayU_v1.0.4-VK-V52.vbf')
UN=BASE/'vk_v52_original_for_wc_binary_compare'
WC=BASE/'wc_v70_unpack_check/HDD3/Qt/0x000000B9/app'
def sh(p): return hashlib.sha256(p.read_bytes()).hexdigest()
assert VK_VBF.is_file() and WC.is_dir() and not UN.exists()
r=subprocess.run([VPY,'-X','utf8',str(VBF_PY),'unpack',str(VK_VBF),str(UN)],capture_output=True,text=True,encoding='utf-8',errors='replace')
print(r.stdout[-5000:]); assert r.returncode==0 and 'sw_version               "VK"' in r.stdout
VK=UN/'HDD3/Qt/0x000000B9/app'
a=VK/'CarPlayVK.exe'; b=WC/'CarPlayWC.exe'
rel_a={p.relative_to(VK).as_posix():p for p in VK.rglob('*') if p.is_file()}
rel_b={p.relative_to(WC).as_posix():p for p in WC.rglob('*') if p.is_file()}
common=[]
for k,p in rel_a.items():
    if k in ('CarPlayVK.exe','ManifestFile.ini','qml/main.qml'): continue
    q=rel_b.get(k); assert q and p.read_bytes()==q.read_bytes(),k
    common.append(k)
result={'original_vbf':str(VK_VBF),'original_exe_sha256':sh(a),'wc_exe_sha256':sh(b),'exe_byte_identical':a.read_bytes()==b.read_bytes(),'other_identical_payload_files':len(common),'original_exe_size':a.stat().st_size,'wc_exe_size':b.stat().st_size}
print('VK_WC_BINARY_COMPARE',json.dumps(result,ensure_ascii=False))
(BASE/'vk_wc_binary_compare.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
