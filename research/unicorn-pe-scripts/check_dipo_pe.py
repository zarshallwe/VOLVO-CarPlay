import struct, os, re

W = r"<LOCAL_USER>\AppData\Local\Temp\lys_111_work"

def pe_info(path):
    b = open(path, "rb").read()
    pe = struct.unpack_from("<I", b, 0x3c)[0]
    machine, nsec, ts, symptr, nsym, optsz, chars = struct.unpack_from("<HHIIIHH", b, pe + 4)
    magic = struct.unpack_from("<H", b, pe + 24)[0]
    imgbase = struct.unpack_from("<I", b, pe + 52)[0]
    sizeof_img = struct.unpack_from("<I", b, pe + 80)[0]
    checksum = struct.unpack_from("<I", b, pe + 88)[0]
    print(f"=== {os.path.basename(path)} size={len(b)} machine=0x{machine:x} ts=0x{ts:x} chars=0x{chars:x} magic=0x{magic:x} imgbase=0x{imgbase:x} size_img=0x{sizeof_img:x} csum=0x{checksum:x}")
    sec_off = pe + 24 + optsz
    secs = []
    for i in range(nsec):
        o = sec_off + 40 * i
        name = b[o:o+8].split(b"\0")[0].decode("ascii", "ignore")
        vsz, va, rsz, rptr = struct.unpack_from("<IIII", b, o + 8)
        secs.append((name, va, vsz, rptr, rsz))
    def rva2off(rva):
        for name, va, vsz, rptr, rsz in secs:
            if va <= rva < va + max(vsz, rsz):
                return rptr + (rva - va)
        return None
    # data directories (PE32: import is index 1 at pe+24+104)
    imp_rva, imp_sz = struct.unpack_from("<II", b, pe + 24 + 104)
    dd2 = struct.unpack_from("<II", b, pe + 24 + 104 + 8*2)
    print(f"  import_dir rva=0x{imp_rva:x} sz={imp_sz}; delay/import-related dir[13]={dd2}")
    if imp_rva:
        off = rva2off(imp_rva)
        idx = 0
        while off is not None:
            oft, tds, fc, name_rva, ft = struct.unpack_from("<IIIII", b, off + 20*idx)
            if oft == 0 and name_rva == 0:
                break
            no = rva2off(name_rva)
            dllname = b[no:b.index(b"\0", no)].decode("ascii", "ignore") if no is not None else "?"
            # first 5 function names
            thunks = oft if oft else ft
            to = rva2off(thunks)
            fns = []
            for k in range(8):
                val = struct.unpack_from("<I", b, to + 4*k)[0]
                if val == 0:
                    break
                if val & 0x80000000:
                    fns.append(f"ord:{val & 0xffff}")
                else:
                    fo = rva2off(val & 0x7fffffff)
                    if fo is not None:
                        fn = b[fo+2:b.index(b"\0", fo+2)].decode("ascii", "ignore")
                        fns.append(fn)
            print(f"  IMPORT {dllname}: {fns[:8]}")
            idx += 1
    # string search for dll names
    print("  --- DLL name references in ASCII strings ---")
    for m in re.finditer(rb"[ -~]{5,}\.dll", b, re.I):
        s = m.group(0).decode("ascii", "ignore")
        if any(k in s.lower() for k in ("dipo", "play", "air", "sensus", "qt")):
            print(f"    ASCII @0x{m.start():x}: {s}")
    print("  --- DLL name references in UTF-16LE strings ---")
    for m in re.finditer(rb"(?:[ -~]\x00){5,}\x00", b):
        s = m.group(0)[:-1].decode("utf-16le", "ignore")
        if ".dll" in s.lower() and any(k in s.lower() for k in ("dipo", "play", "air")):
            print(f"    UTF16 @0x{m.start():x}: {s}")

pe_info(os.path.join(W, "DiPO.exe"))
pe_info(os.path.join(W, "DipoClient.dll"))
