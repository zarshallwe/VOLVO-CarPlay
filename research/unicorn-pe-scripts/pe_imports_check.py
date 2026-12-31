import struct

for path in (
    r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DipoClient.dll",
    r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DiPO.exe",
    r"<LOCAL_USER>\AppData\Local\Temp\lys_work_023\view\carplay.c" if False else r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work\DiPO.exe",
):
    d = open(path, "rb").read()
    pe = struct.unpack_from("<I", d, 0x3C)[0]
    opt = pe + 24
    nsec = struct.unpack_from("<H", d, pe + 6)[0]
    optsz = struct.unpack_from("<H", d, pe + 20)[0]
    magic = struct.unpack_from("<H", d, opt)[0]
    dd = opt + (96 if magic == 0x10B else 112)
    imp_rva, _ = struct.unpack_from("<II", d, dd + 8)
    secs = []
    for i in range(nsec):
        s = opt + optsz + i * 40
        vsz, va, rsz, rptr = struct.unpack_from("<IIII", d, s + 8)
        secs.append((va, max(vsz, rsz), rptr))

    def r2o(rva):
        for va, sz, rp in secs:
            if va <= rva < va + sz:
                return rp + (rva - va)
        return None

    off = r2o(imp_rva)
    print("==", path.split("\\")[-1])
    while True:
        oft, ts, fc, name_rva, ft = struct.unpack_from("<IIIII", d, off)
        if not name_rva:
            break
        no = r2o(name_rva)
        dll = d[no:d.index(b"\0", no)].decode("latin1")
        if "WS2" in dll.upper() or "DIPO" in dll.upper() or "COREDLL" in dll.upper():
            names = []
            t = r2o(oft if oft else ft)
            while True:
                v = struct.unpack_from("<I", d, t)[0]
                if not v:
                    break
                if not (v & 0x80000000):
                    no2 = r2o(v)
                    names.append(d[no2 + 2:d.index(b"\0", no2 + 2)].decode("latin1"))
                t += 4
            if "WS2" in dll.upper() or "DIPO" in dll.upper():
                print(" ", dll, "->", ", ".join(names) if names else "(ordinal-only)")
        off += 20
