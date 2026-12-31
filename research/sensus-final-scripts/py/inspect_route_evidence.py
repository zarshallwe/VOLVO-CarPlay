from pathlib import Path
import re

files = [
    Path(r'<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DiPO.exe'),
    Path(r'<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DipoClient.dll'),
]
needles = re.compile(r'route|guidance|maneuver|nowplaying|navigation|remaining|distance|iap2|accessory|instrument|eta', re.I)
for path in files:
    data = path.read_bytes()
    print(f'FILE {path} bytes={len(data)}')
    hits = []
    for enc, pattern in [('ascii', rb'[\x20-\x7e]{4,}'), ('utf-16le', rb'(?:[\x20-\x7e]\x00){4,}')]:
        for m in re.finditer(pattern, data):
            raw = m.group()
            text = raw.decode(enc, errors='replace')
            if needles.search(text):
                hits.append((m.start(), enc, text[:500]))
    for off, enc, text in sorted(hits):
        print(f'{off:08x} {enc:7s} {text}')
    for value, name in [(0x5200, 'StartRouteGuidanceUpdates'), (0x5201, 'RouteGuidanceUpdate'), (0x5202, 'ManeuverUpdate'), (0x5000, 'StartNowPlayingUpdates'), (0x5001, 'NowPlayingUpdate')]:
        be = value.to_bytes(2, 'big')
        le = value.to_bytes(2, 'little')
        be_hits = [m.start() for m in re.finditer(re.escape(be), data)]
        le_hits = [m.start() for m in re.finditer(re.escape(le), data)]
        print(f'MSG {name} 0x{value:04x}: BE offsets={be_hits[:40]} LE offsets={le_hits[:40]}')
    print()
