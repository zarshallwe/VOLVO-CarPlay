import pathlib, shutil

WF = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final\work_final")
BK = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final\up_v31_src_backup_r3")
BK.mkdir(parents=True, exist_ok=True)
for rel in ["src/session.h", "src/paint.h"]:
    shutil.copy2(WF / rel, BK / (rel.replace("/", "_")))

sp = WF / "src/session.h"
st = sp.read_text(encoding="utf-8")
old_s = '''    // Main physical size scaled isotropically (748:856 = 144:164.6 -> 165): shrinks Dashboard cards ~10% so the map is taller.
    w.set(d,"widthPhysical",map?110u:144u); w.set(d,"heightPhysical",map?83u:165u);'''
new_s = '''    // Main physical size scaled isotropically to 175x200 mm (matches pixel aspect 748:856 within 0.14%).
    // iOS keeps controls at fixed physical size: wider physical mm makes Dashboard cards/icons/fonts ~24% smaller,
    // giving the map ~56-57% of height and cards ~35% (matches the comfortable reference photo). Pixel stream stays 748x856.
    w.set(d,"widthPhysical",map?110u:175u); w.set(d,"heightPhysical",map?83u:200u);'''
assert st.count(old_s) == 1, f"session.h old block count = {st.count(old_s)}"
st = st.replace(old_s, new_s)
sp.write_text(st, encoding="utf-8", newline="\n")

pp = WF / "src/paint.h"
pt = pp.read_text(encoding="utf-8")
old_p = '''            // Mild source UV overscan: x 23..725 of 748, y 12..849 of 856. Shrinks outer big corner radii to small
            // corners near 90 deg, keeps left turn arrow (src x>=35) and right green bar (src x<=726) intact,
            // and leaves Dock (src y 759..843) fully visible with 6px margin above bottom. Target rect unchanged.
            "attribute vec2 p; varying mediump vec2 uv; void main(){gl_Position=vec4(p,0.,1.);uv=(p*vec2(.5,-.5)+.5)*vec2(0.93850267,0.97780374)+vec2(0.03074866,0.01401869);}",'''
new_p = '''            // Strictly isotropic source UV overscan (us == vs = 0.97167056 -> src x 10.44..737.25, y 15.75..847.50,
            // exact 748:856 aspect ratio, zero horizontal stretch). Cuts outer black corner arcs down to tiny ~90-deg
            // corners while keeping right green bar (src x<=729, +8px margin) and Dock bottom icons (src y<=844) intact.
            "attribute vec2 p; varying mediump vec2 uv; void main(){gl_Position=vec4(p,0.,1.);uv=(p*vec2(.5,-.5)+.5)*vec2(0.97167056,0.97167056)+vec2(0.01395778,0.01839953);}",'''
assert pt.count(old_p) == 1, f"paint.h old block count = {pt.count(old_p)}"
pt = pt.replace(old_p, new_p)
pp.write_text(pt, encoding="utf-8", newline="\n")

# Re-read from disk and assert
st2 = sp.read_text(encoding="utf-8")
pt2 = pp.read_text(encoding="utf-8")
assert 'w.set(d,"widthPhysical",map?110u:175u); w.set(d,"heightPhysical",map?83u:200u);' in st2
assert 'vec2(0.97167056,0.97167056)+vec2(0.01395778,0.01839953)' in pt2
assert 'map?110u:144u' not in st2 and '0.93850267' not in pt2
print("session.h and paint.h written and verified on disk.")
print("Backup at:", BK)
