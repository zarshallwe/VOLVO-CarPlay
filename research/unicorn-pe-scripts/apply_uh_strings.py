import io, os

ROOT = r"<LOCAL_USER>\AppData\Local\Temp\lys_work_023"

def rep(rel, old, new, count=1):
    p = os.path.join(ROOT, rel)
    raw = open(p, "rb").read()
    bom = raw.startswith(b"\xef\xbb\xbf")
    t = raw.decode("utf-8-sig" if bom else "utf-8")
    got = t.count(old)
    assert got == count, (rel, old, "expected", count, "got", got)
    t = t.replace(old, new)
    open(p, "wb").write((b"\xef\xbb\xbf" if bom else b"") + t.encode("utf-8"))
    print("OK", rel, repr(old[:40]), "->", repr(new[:40]), "x", count)

# app.conf: keep process names LysviewUG.exe / LysviewBootUG.exe, bump Version 23->24 and VersionName
rep("app.conf", "Version         = 23             ; UG follows the UF-V22 build already installed on the car\nVersionName     = 0.6.1-ug",
                  "Version         = 24             ; UH follows UG (Version 23) already installed on the car\nVersionName     = 0.6.2-uh")

# build.py
rep("build.py", "开源免费版 · 禁止售卖倒卖  |  UG-V23 (0.6.1-ug)", "开源免费版 · 禁止售卖倒卖  |  UH-V24 (0.6.2-uh)")
rep("build.py", '("免费开源", f1, y_top + 3), ("UG-V23", f2,', '("免费开源", f1, y_top + 3), ("UH-V24", f2,')

# service comment tags (harmless comments kept consistent)
rep("service/boot_qt.cpp", "(UG-V23)", "(UH-V24)")
rep("service/boot.c", "(UG-V23)", "(UH-V24)")

# shell.cpp LOG tags (3 occurrences of UG-V23 literal)
rep("view/shell.cpp", "UG-V23", "UH-V24", count=3)

# tests version assertions
rep("tests/test_host_logic.py", "for UG (0.6.1-ug / UG-V23)", "for UH (0.6.2-uh / UH-V24)")
rep("tests/test_host_logic.py", 'ok(ver_line.split("=")[1].strip() == "23" and ver_line.split("=")[1].strip() == exp_v, "Manifest ApplicationVersion = 23 (matches app.conf)", ver_line)',
                                'ok(ver_line.split("=")[1].strip() == "24" and ver_line.split("=")[1].strip() == exp_v, "Manifest ApplicationVersion = 24 (matches app.conf)", ver_line)')
rep("tests/test_host_logic.py", 'ok(b"UG-V23" in lv, "LysviewUG.exe binary carries build tag UG-V23 for multi-round debugging")',
                                'ok(b"UH-V24" in lv, "LysviewUG.exe binary carries build tag UH-V24 for multi-round debugging")')
rep("tests/test_host_logic.py", 'print("--- 3. VBF package integrity & manifest checks (UG = Version 23) ---")',
                                'print("--- 3. VBF package integrity & manifest checks (UH = Version 24) ---")')

rep("tests/test_page.py", 'check("build tag UG-V23 shown on page", root.property("buildTag") == "UG-V23")',
                          'check("build tag UH-V24 shown on page", root.property("buildTag") == "UH-V24")')
rep("tests/test_page.py", '"Jason version brand notice shows open-source free + anti-resale + UG-V23 right under logo",',
                          '"Jason version brand notice shows open-source free + anti-resale + UH-V24 right under logo",')
rep("tests/test_page.py", '"开源免费" in bnotice and "禁止" in bnotice and "UG-V23" in bnotice',
                          '"开源免费" in bnotice and "禁止" in bnotice and "UH-V24" in bnotice')
print("ALL VERSION STRING REPLACEMENTS VERIFIED")
