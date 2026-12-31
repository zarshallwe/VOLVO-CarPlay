import urllib.request, json, pathlib

OUT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\livi_src")
OUT.mkdir(exist_ok=True)
HDR = {"User-Agent": "Mozilla/5.0 (CarPlayResearch)"}

def get_json(url):
    req = urllib.request.Request(url, headers=HDR)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))

def walk(path, depth=0):
    if depth > 5: return
    items = get_json(f"https://api.github.com/repos/f-io/LIVI/contents/{path}")
    if not isinstance(items, list): return
    for it in items:
        p = it["path"]
        if it["type"] == "dir":
            if any(k in p.lower() for k in ["carplay", "livi", "airplay", "protocol", "crate", "src"]):
                walk(p, depth+1)
        else:
            if p.endswith((".rs", ".md")) and any(k in p.lower() for k in ["info", "stack", "nav", "screen", "hid", "display", "livi-link", "protocol", "timing"]):
                dest = OUT / p.replace("/", "__")
                req = urllib.request.Request(it["download_url"], headers=HDR)
                with urllib.request.urlopen(req, timeout=20) as r:
                    dest.write_bytes(r.read())
                print("saved", p, dest.stat().st_size)

for top in ["native", "docs"]:
    try: walk(top)
    except Exception as e: print("err", top, e)
