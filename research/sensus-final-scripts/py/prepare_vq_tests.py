# -*- coding: utf-8 -*-
import pathlib
repo = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final\carplay_core_vq_repo")
src = repo / "tests" / "test_vp.py"
dst = repo / "tests" / "test_vq.py"
t = src.read_text(encoding="utf-8")

URL = "maps:/car/instrumentcluster?showETA=yes&maneuverLayout=topAligned&showSpeedLimit=no"
PRIME = "maps:/car/instrumentcluster?showETA=yes&maneuverLayout=rightAligned&showSpeedLimit=no"

old_safe = '''    check("VK: widened safeArea (128,2,384,474) flush to top/bottom frames, physical 140x105 mm (~116 dpi native smaller glyphs, 4:3 exact)",
          (v := screen["viewAreas"][0]) and (v["safeArea"]["originXPixels"], v["safeArea"]["originYPixels"], v["safeArea"]["widthPixels"], v["safeArea"]["heightPixels"]) == (128, 2, 384, 474) and v["safeArea"]["originXPixels"] + v["safeArea"]["widthPixels"]/2 == 320 and (screen["widthPhysical"], screen["heightPhysical"]) == (140, 105) and screen["initialViewArea"] == 0, screen)'''
new_safe = '''    check("VQ: UQ/V32 compact safeArea (168,8,304,414), physical 110x83 mm (the single-row black turn bar + ETA bar verified in the car)",
          (v := screen["viewAreas"][0]) and (v["safeArea"]["originXPixels"], v["safeArea"]["originYPixels"], v["safeArea"]["widthPixels"], v["safeArea"]["heightPixels"]) == (168, 8, 304, 414) and v["safeArea"]["originXPixels"] + v["safeArea"]["widthPixels"]/2 == 320 and (screen["widthPhysical"], screen["heightPhysical"]) == (110, 83) and screen["initialViewArea"] == 0, screen)'''
assert old_safe in t
t = t.replace(old_safe, new_safe)

old_url = '''    check("VP: U10 default topAligned + ETA URL verbatim",
          screen.get("initialURL") == "maps:/car/instrumentcluster?maneuverLayout=topAligned&showETA=yes", screen.get("initialURL"))'''
new_url = f'''    check("VQ: VK URL with showSpeedLimit=no restored verbatim",
          screen.get("initialURL") == "{URL}", screen.get("initialURL"))'''
assert old_url in t
t = t.replace(old_url, new_url)

old_panel = '(cp.get("widthPixels"), cp.get("heightPixels"), cp.get("widthPhysical"), cp.get("heightPhysical")) == (640, 480, 140, 105)'
new_panel = '(cp.get("widthPixels"), cp.get("heightPixels"), cp.get("widthPhysical"), cp.get("heightPhysical")) == (640, 480, 110, 83)'
assert old_panel in t
t = t.replace(old_panel, new_panel)

old_sh = '''    check("VP: U10 direct showUI exactly once with default URL; no Right prime and no loop",
          sh_urls == ["maps:/car/instrumentcluster?maneuverLayout=topAligned&showETA=yes"], sh_urls)'''
new_sh = f'''    check("VQ: VK Right->Center prime restored: prime goes first, then the topAligned URL; no loop",
          len(sh_urls) >= 2 and sh_urls[0] == "{PRIME}" and sh_urls[-1] == "{URL}" and len(set(sh_urls[1:])) == 1, sh_urls)'''
assert old_sh in t
t = t.replace(old_sh, new_sh)

dst.write_text(t, encoding="utf-8")
print("wrote", dst)
print("PREPARE_VQ_TESTS_OK")
