import urllib.request, json, pathlib, time

H = {"User-Agent": "Mozilla/5.0"}
OUT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\livi_src\cp")
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://api.github.com/repos/f-io/LIVI/contents/native/crates/livi-cp/src"

def fetch_json(url):
    req = urllib.request.Request(url, headers=H)
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read().decode())

def fetch_bin(url):
    req = urllib.request.Request(url, headers=H)
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.read()

items = fetch_json(BASE)
targets = []
for s in items:
    if s["type"] == "file" and s["name"] in ("info.rs", "stack.rs", "ui_sync.rs", "vehicle_state.rs", "hid.rs", "manager.rs", "airplay.rs", "lib.rs", "rtsp.rs"):
        targets.append((s["name"], s["download_url"]))
    elif s["type"] == "dir" and s["name"] in ("stack", "airplay", "vehicle_state"):
        try:
            for ss in fetch_json(s["url"]):
                if ss["type"] == "file" and ss["name"].endswith(".rs"):
                    targets.append((f"{s['name']}/{ss['name']}", ss["download_url"]))
        except Exception as e:
            print("list err", s["name"], e, flush=True)

for rel, u in targets:
    t = time.time()
    try:
        data = fetch_bin(u)
        dest = OUT / (rel.replace("/", "__"))
        dest.write_bytes(data)
        print(f"OK {rel} {len(data)}B {time.time()-t:.2f}s", flush=True)
    except Exception as e:
        print(f"SKIP {rel} {e}", flush=True)
