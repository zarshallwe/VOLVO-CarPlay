import urllib.request, json, time, pathlib

H = {"User-Agent": "Mozilla/5.0"}
OUT = pathlib.Path(r"<LOCAL_USER>\AppData\Local\Temp\livi_src")
OUT.mkdir(exist_ok=True)

def gj(u):
    for _ in range(5):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=20).read().decode())
        except Exception:
            time.sleep(2)
    return []

def download(url, dest):
    for _ in range(5):
        try:
            data = urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=20).read()
            dest.write_bytes(data)
            print("ok", dest.name, len(data))
            return
        except Exception as e:
            time.sleep(2)
    print("fail", dest.name)

cs = gj("https://api.github.com/repos/f-io/LIVI/contents/native/crates")
print("crates:", [c["name"] for c in cs])
for c in cs:
    n = c["name"]
    if any(k in n for k in ("cp", "carplay", "livi")) and n not in ("livi-aa-stack",):
        src = gj(c["url"] + "/src")
        for s in src:
            if s["type"] == "dir" and s["name"] in ("carplay", "cp", "protocol", "airplay", "nav"):
                sub = gj(s["url"])
                for ss in sub:
                    if ss["type"] == "file" and ss["name"].endswith(".rs"):
                        download(ss["download_url"], OUT / f"{n}__{s['name']}__{ss['name']}")
            elif s["type"] == "file" and s["name"].endswith(".rs"):
                download(s["download_url"], OUT / f"{n}__{s['name']}")
