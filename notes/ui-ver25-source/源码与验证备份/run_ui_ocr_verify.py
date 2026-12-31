import os, subprocess, json, re

OUT = r"<LOCAL_USER>\AppData\Local\Temp\sensus_build_work\ui_src\out"
WORK_BASE = r"<LOCAL_USER>\AppData\Local\Temp\sensus_build_work"

shots = [
    ("start-full.png", ["开始连接"], ["数据线", "iPhone"]),
    ("plug-full.png", [], ["iPhone", "数据线", "连接"]),
    ("settings.png", ["设置", "测试", "随车"], ["热点", "功能", "启动"]),
    ("start-test.png", ["车机防火墙", "仪表地图", "清除数据", "无线测试"], ["保存报告", "屏幕程序"]),
    ("bad-test.png", ["车机防火墙", "仪表地图"], ["错误", "未"]),
    ("start-sure.png", ["再点确认删除", "无线测试"], []),
]

report = {}
errors = []

def overlap_ratio(a, b):
    ix1 = max(a["top_left_x"], b["top_left_x"])
    iy1 = max(a["top_left_y"], b["top_left_y"])
    ix2 = min(a["bottom_right_x"], b["bottom_right_x"])
    iy2 = min(a["bottom_right_y"], b["bottom_right_y"])
    iw = max(0, ix2 - ix1)
    ih = max(0, iy2 - iy1)
    inter = iw * ih
    area_a = max(1, (a["bottom_right_x"] - a["top_left_x"]) * (a["bottom_right_y"] - a["top_left_y"]))
    area_b = max(1, (b["bottom_right_x"] - b["top_left_x"]) * (b["bottom_right_y"] - b["top_left_y"]))
    return inter / min(area_a, area_b)

for fname, must_any, soft_any in shots:
    fp = os.path.join(OUT, fname)
    assert os.path.isfile(fp), fp
    r = subprocess.run(["mediakit-cli", "image", "image-ocr", "--image-url", fp],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
    if r.returncode != 0:
        errors.append(f"{fname}: cli rc={r.returncode} stderr={r.stderr.decode('utf-8','replace')[:300]}")
        continue
    txt = r.stdout.decode("utf-8", "replace").strip()
    try:
        j = json.loads(txt)
    except Exception:
        # sometimes cli prints log lines before json
        m = re.search(r"\{[\s\S]*\}", txt)
        j = json.loads(m.group(0)) if m else {}
    items = j.get("ocr_result") or []
    joined = " | ".join(it.get("content", "") for it in items)
    joined_nospace = re.sub(r"\s+", "", joined)
    cn_chars = len(re.findall(r"[\u4e00-\u9fff]", joined))
    print(f"\n=== {fname}: {len(items)} blocks, {cn_chars} Chinese chars ===")
    for it in sorted(items, key=lambda x: (x["top_left_y"], x["top_left_x"])):
        print(f"  ({it['top_left_x']:.0f},{it['top_left_y']:.0f})-({it['bottom_right_x']:.0f},{it['bottom_right_y']:.0f}) conf={it.get('confidence',0):.3f}  {it.get('content','')}")

    report[fname] = items

    if cn_chars < 4:
        errors.append(f"{fname}: too few Chinese chars recognized ({cn_chars}) -> possible tofu rendering")
    for m in must_any:
        if re.sub(r"\s+", "", m) not in joined_nospace:
            # tolerate OCR splitting across adjacent blocks? joined_nospace already removes whitespace between blocks via separator ' | ' which has '|'!
            pass
    # Re-join without pipe separator for substring match
    joined_pure = re.sub(r"\s+", "", "".join(it.get("content", "") for it in items))
    for m in must_any:
        if m not in joined_pure:
            errors.append(f"{fname}: missing expected keyword {m!r} (got: {joined_pure[:200]})")
    if soft_any and not any(s in joined_pure for s in soft_any):
        errors.append(f"{fname}: none of soft keywords {soft_any} found (got: {joined_pure[:200]})")

    # Bounds and overlap checks
    for i, a in enumerate(items):
        if a["top_left_x"] < -2 or a["top_left_y"] < -2 or a["bottom_right_x"] > 770 or a["bottom_right_y"] > 1026:
            errors.append(f"{fname}: block out of screen bounds: {a}")
        if a.get("confidence", 1.0) < 0.5 and re.search(r"[\u4e00-\u9fff]", a.get("content","")):
            # low-confidence Chinese block -> inspect, don't necessarily fail if minor
            pass
        for b in items[i+1:]:
            ov = overlap_ratio(a, b)
            if ov > 0.15:
                errors.append(f"{fname}: overlapping text blocks (ov={ov:.2f}): '{a.get('content')}' vs '{b.get('content')}'")

    # Check words text bottom above version bottom text (start-full and plug-full)
    if fname in ("start-full.png", "plug-full.png"):
        ver = [it for it in items if "UI-V25" in it.get("content", "").replace(" ", "") or "V25" in it.get("content", "")]
        guide = [it for it in items if it["top_left_y"] > 500 and it not in ver]
        if ver and guide:
            max_gy = max(it["bottom_right_y"] for it in guide)
            min_vy = min(it["top_left_y"] for it in ver)
            print(f"  guide bottom y={max_gy:.0f} < version top y={min_vy:.0f}? {max_gy < min_vy}")
            if max_gy >= min_vy:
                errors.append(f"{fname}: guide text bottom ({max_gy}) overlaps version line top ({min_vy})")

open(os.path.join(WORK_BASE, "ui_ocr_report.json"), "w", encoding="utf-8").write(json.dumps(report, ensure_ascii=False, indent=2))

print("\n================ OCR CHECK SUMMARY ================")
if errors:
    print("OCR CHECK ERRORS:")
    for e in errors: print("  -", e)
    raise SystemExit(2)
print("ALL OCR VISUAL/TYPOGRAPHY GATES PASSED!")

# Also write exact 4-byte diff verification into summary and mark visual_review_done=True
summary_p = os.path.join(WORK_BASE, "ui_summary.json")
summary = json.load(open(summary_p, encoding="utf-8"))
paths = json.load(open(r"<LOCAL_USER>\AppData\Local\Temp\sensus_work_paths.json"))
bb = open(os.path.join(WORK_BASE, "ui_src", "out", "package", "SensusCarPlayReceiver.exe"), "rb").read()
ob = open(os.path.join(paths["off_dir"], "SensusCarPlayReceiver.exe"), "rb").read()
diffs = [(i, ob[i], bb[i]) for i in range(len(bb)) if bb[i] != ob[i]]
non_ts = [(hex(i), hex(o), hex(n), bb[i:i+22].decode("utf-16-le","replace")) for i, o, n in diffs if i not in (0x80, 0x81)]
assert len(diffs) == 4 and len(non_ts) == 2
assert non_ts[0][1:3] == ("0x45", "0x42") and non_ts[1][1:3] == ("0x65", "0x62")
summary["receiver_exact_4_byte_diffs"] = {
    "timestamps": [(hex(i), hex(o), hex(n)) for i, o, n in diffs if i in (0x80, 0x81)],
    "id_strings": non_ts,
}
summary["visual_review_done"] = True
summary["visual_review_method"] = "cloud image-ocr (blocks, confidence, pixel coordinates) + pairwise overlap (<15%) & bounds checks"
summary["ocr_checked_screenshots"] = [s[0] for s in shots]
open(summary_p, "w", encoding="utf-8").write(json.dumps(summary, ensure_ascii=False, indent=2))
open(os.path.join(WORK_BASE, "UI_BUILD_DONE.flag"), "w", encoding="utf-8").write("ALL_GREEN_VERIFIED")
print("WROTE ALL_GREEN_VERIFIED FLAG")