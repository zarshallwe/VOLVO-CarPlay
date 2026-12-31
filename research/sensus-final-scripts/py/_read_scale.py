import pathlib, re
f = 0x6144540380
print("Features bits set:", [i for i in range(64) if (f >> i) & 1])
for p in pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\DiPlay_src\DiPlay-main").rglob("*"):
    if p.suffix in (".kt", ".java", ".md") and p.is_file():
        if p.stat().st_size > 800000: continue
        t = p.read_text(encoding="utf-8", errors="ignore")
        if "displayScalePercent" in t and ("sanitize" in t or "compute" in t or "fun " in t or "scale" in t):
            if p.name in ("AirPlayDisplaySettings.kt", "CarPlayDisplayScale.kt", "CarPlayDisplayScaleTest.kt", "CarPlaySizeTest.kt", "AirPlayInfoPlistTest.kt", "SETTINGS.md"):
                print("=== FILE:", p)
                for line in t.splitlines():
                    if any(k in line for k in ["scale", "Scale", "Physical", "dpi", "Dpi", "DPI", "widthPixels", "assertEquals"]):
                        if len(line.strip()) < 180:
                            print(" ", line.strip())
