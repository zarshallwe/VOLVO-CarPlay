import urllib.request, json, pathlib, base64

OUT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\livi_src")
OUT.mkdir(exist_ok=True)
HDR = {"User-Agent": "Mozilla/5.0 (CarPlayResearch)"}

def get_json(url):
    req = urllib.request.Request(url, headers=HDR)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))

def list_dir(path):
    try:
        items = get_json(f"https://api.github.com/repos/f-io/LIVI/contents/{path}")
        if isinstance(items, list):
            print(f"[DIR] {path}:", [(i["name"], i["type"]) for i in items])
            return items
    except Exception as e:
        print(f"[ERR] {path}: {e}")
    return []

for d in ["src/main", "src/main/carplay", "src/main/carplay/services", "src/main/carplay/services/utils", "src/main/carplay/protocol"]:
    list_dir(d)
