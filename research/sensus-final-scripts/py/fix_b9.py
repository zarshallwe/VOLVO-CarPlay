import pathlib, subprocess

p = pathlib.Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final\apply_vd_B.py')
s = p.read_text(encoding='utf-8')
start = s.rfind('reps.append(', 0, s.index('if(plist::length(t)==9'))
b = s.index('\n', s.index("coalesced 1 s cluster forceKeyFrame (shared debounce)", start))  # find end of reps block
# simpler: find exact marker after the old block
endmark = "            return ok200;\n        }'''))"
endpos = s.index(endmark, start) + len(endmark)
old_block = s[start:endpos]
new_block = (
    "reps.append(('''            ihu_log(L\"[control]   suggestUI: 200 OK, coalesced cluster keyframe in 1s\");''',\n"
    "'''            ihu_log(L\"[control]   suggestUI: 200 OK, luka direct showUI+keyframe scheduled\");'''))"
)
s = s[:start] + new_block + s[endpos:]
p.write_text(s, encoding='utf-8')
print('rep9 simplified OK; old block len=', len(old_block))

py = r'<LOCAL_USER>\AppData\Local\Temp\lys_build_venv\Scripts\python.exe'
r = subprocess.run([py, str(p)], capture_output=True, text=True)
print(r.stdout)
print(r.stderr)
raise SystemExit(r.returncode)
