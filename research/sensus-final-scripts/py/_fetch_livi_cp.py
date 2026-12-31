import urllib.request, json, pathlib, time
from concurrent.futures import ThreadPoolExecutor

H = {"User-Agent": "Mozilla/5.0"}
OUT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\livi_src\cp")
OUT.mkdir(parents=True, exist_ok=True)

def fetch(url, binary=False):
    for _ in range(6):
        try:
            data = urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=25).read()
            return data if binary else json.loads(data.decode())
        except Exception:
            time.sleep(1)
    return None if binary else []

files = []
for crate in ["livi-cp", "livi-screen-stream"]:
    src = fetch(f"https://api.github.com/repos/f-io/LIVI/contents/native/crates/{crate}/src")
    for s in src:
        if s["type"] == "file" and s["name"].endswith(".rs"):
            files.append((f"{crate}__{s['name']}", s["download_url"]))
        elif s["type"] == "dir":
            sub = fetch(s["url"])
            for ss in sub:
                if ss["type"] == "file" and ss["name"].endswith(".rs"):
                    files.append((f"{crate}__{s['name']}__{ss['name']}", ss["download_url"]))

print("total files:", len(files))

def dl(item):
    name, url = item
    data = fetch(url, binary=True)
    if data:
        (OUT / name).write_bytes(data)
        return f"{name} ({len(data)})"
    return f"FAIL {name}"

with ThreadPoolExecutor(max_workers=12) as ex:
    for r in ex.map(dl, files):
        print(r)
