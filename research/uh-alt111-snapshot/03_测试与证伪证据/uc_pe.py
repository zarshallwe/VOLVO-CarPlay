# Reusable Unicorn ARM PE harness for DipoClient.dll
import struct
from unicorn import *
from unicorn.arm_const import *
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB

def emu_code_lo(emu):
    return emu.base

class ArmPeEmu:
    def __init__(self, path, base=0x10000000, heap_base=0x70000000, heap_size=64 * 1024 * 1024):
        self.path = path
        self.data = open(path, "rb").read()
        b = self.data
        self.pe_off = struct.unpack_from("<I", b, 0x3C)[0]
        pe = self.pe_off
        self.nsec = struct.unpack_from("<H", b, pe + 6)[0]
        optsz = struct.unpack_from("<H", b, pe + 20)[0]
        opt = pe + 24
        self.imagebase = struct.unpack_from("<I", b, opt + 28)[0]
        self.sizeofimg = struct.unpack_from("<I", b, opt + 56)[0]
        self.entry_rva = struct.unpack_from("<I", b, opt + 16)[0]
        self.secs = []
        for i in range(self.nsec):
            nm, vs, va, rs, ro = struct.unpack_from("<8sIIII", b, opt + optsz + 40 * i)
            self.secs.append((nm.rstrip(b"\0").decode(), vs, va, rs, ro))
        self.base = base
        self.delta = (base - self.imagebase) & 0xFFFFFFFF

        self.mu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        img_map_size = (self.sizeofimg + 0xFFFF) & ~0xFFFF
        self.mu.mem_map(base, img_map_size, UC_PROT_ALL)
        # headers
        hdr_sz = struct.unpack_from("<I", b, opt + 60)[0]
        self.mu.mem_write(base, b[:hdr_sz])
        for nm, vs, va, rs, ro in self.secs:
            if rs > 0 and ro + rs <= len(b):
                self.mu.mem_write(base + va, b[ro:ro + rs])

        # apply relocations if base != imagebase (DataDirectory starts at opt+96 for PE32, opt+112 for PE32+)
        opt_magic = struct.unpack_from("<H", b, opt)[0]
        dd_base_off = opt + (96 if opt_magic == 0x10B else 112)
        rel_rva, rel_sz = struct.unpack_from("<II", b, dd_base_off + 5 * 8)
        if self.delta and rel_rva and rel_sz:
            p = base + rel_rva
            end = p + rel_sz
            while p < end:
                page_rva, blk_sz = struct.unpack_from("<II", self.mu.mem_read(p, 8))
                if blk_sz < 8:
                    break
                cnt = (blk_sz - 8) // 2
                for j in range(cnt):
                    e = struct.unpack_from("<H", self.mu.mem_read(p + 8 + 2 * j, 2))[0]
                    rtype, roff = e >> 12, e & 0xFFF
                    if rtype == 3:  # HIGHLOW
                        va = base + page_rva + roff
                        val = struct.unpack_from("<I", self.mu.mem_read(va, 4))[0]
                        self.mu.mem_write(va, struct.pack("<I", (val + self.delta) & 0xFFFFFFFF))
                    elif rtype in (0,):
                        pass
                    else:
                        raise RuntimeError(f"unsupported reloc type {rtype} at {p:#x}")
                p += blk_sz

        # stack & heap
        self.stack_base = 0x60000000
        self.stack_size = 16 * 1024 * 1024
        self.sp_init = self.stack_base + self.stack_size - 0x10000
        self.mu.mem_map(self.stack_base, self.stack_size, UC_PROT_ALL)
        self.heap_base = heap_base
        self.heap_size = heap_size
        self.mu.mem_map(heap_base, heap_size, UC_PROT_ALL)
        self.heap_cur = heap_base
        self.heap_allocs = {}
        self.free_calls = []
        self.malloc_calls = []

        self.hook_mem_invalid = self.mu.hook_add(UC_HOOK_MEM_INVALID, self._on_invalid)
        from collections import deque
        self.trace_ring = deque(maxlen=80)
        self.trace_ring_ref = self.trace_ring
        self.mu.hook_add(UC_HOOK_CODE, self._rec_trace, begin=self.base, end=self.base + 0x1000000)
        self.ret_sentinel = 0xDEAD0000
        self.mu.hook_add(UC_HOOK_CODE, self._on_ret, begin=self.ret_sentinel, end=self.ret_sentinel)
        self.mu.reg_write(UC_ARM_REG_SP, self.sp_init)

        # WinCE ordinal IAT emulation: IAT entries with value 0x80000xxx point into coredll ordinals.
        self.imp_base = 0x50000000
        self.mu.mem_map(self.imp_base, 0x10000, UC_PROT_ALL)
        self.mu.mem_write(self.imp_base, struct.pack("<I", 0xe12fff1e) * (0x10000 // 4))  # bx lr in every slot
        self.ordinals = {}          # ordinal -> set of iat slot VAs
        self.imp_handlers = {}      # ordinal -> fn(emu) -> ret_val_in_r0
        self.imp_log = []
        self._setup_iat_hooks()
        self._install_default_crt()

        self.md = Cs(CS_ARCH_ARM, CS_MODE_ARM)

    def va_to_off(self, va):
        rva = va - self.imagebase
        for _, vs, v, rs, ro in self.secs:
            if v <= rva < v + max(vs, rs):
                return rva - v + ro
        return None

    def _on_invalid(self, uc, access, address, size, value, user):
        pc = uc.reg_read(UC_ARM_REG_PC)
        lr = uc.reg_read(UC_ARM_REG_LR)
        self.last_invalid = (access, address, size, value, pc, lr)
        print(f"[INVALID MEM] access={access} addr={address:#x} size={size} val={value:#x} PC={pc:#x} LR={lr:#x}")
        return False

    def _on_ret(self, uc, address, size, user):
        uc.emu_stop()

    def malloc(self, n, align=16):
        n = (max(n, 1) + align - 1) & ~(align - 1)
        p = self.heap_cur
        self.heap_cur += n + 16
        if self.heap_cur >= self.heap_base + self.heap_size - 0x1000:
            raise MemoryError("emu heap exhausted")
        self.heap_allocs[p] = (n, b"\xA5" * 16)
        self.mu.mem_write(p + n, b"\xA5" * 16)
        return p

    def check_heap_canaries(self):
        bad = []
        for p, (n, guard) in self.heap_allocs.items():
            got = bytes(self.mu.mem_read(p + n, 16))
            if got != guard:
                bad.append(hex(p))
        return bad

    def call(self, va, args=(), count=5_000_000, thumb=False, extra_stack=None):
        sp = self.sp_init
        # keep sp 8-byte aligned
        st = list(args[4:])
        if extra_stack:
            st += list(extra_stack)
        if len(st) % 2 == 1:
            st.append(0)
        sp -= 4 * len(st)
        self.mu.reg_write(UC_ARM_REG_SP, sp)
        for i, v in enumerate(st):
            self.mu.mem_write(sp + 4 * i, struct.pack("<I", v & 0xFFFFFFFF))
        for i in range(min(4, len(args))):
            self.mu.reg_write([UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3][i], args[i] & 0xFFFFFFFF)
        self.mu.reg_write(UC_ARM_REG_LR, self.ret_sentinel)
        self.mu.reg_write(UC_ARM_REG_CPSR, (self.mu.reg_read(UC_ARM_REG_CPSR) & ~0x20) | (0x20 if thumb else 0))
        start = (va & ~1) | (1 if thumb else 0)
        self.mu.reg_write(UC_ARM_REG_LR, (self.ret_sentinel | 1) if thumb else self.ret_sentinel)
        self.trace_ring.clear()
        try:
            self.mu.emu_start(start, self.ret_sentinel, count=count)
        except UcError as e:
            pc = self.mu.reg_read(UC_ARM_REG_PC)
            self._dump_trace()
            raise RuntimeError(f"emu_start failed {e} at PC={pc:#x} LR={self.mu.reg_read(UC_ARM_REG_LR):#x}") from e
        pc = self.mu.reg_read(UC_ARM_REG_PC)
        if (pc & ~1) != (self.ret_sentinel & ~1):
            self._dump_trace()
            raise RuntimeError(f"call did not return cleanly, PC={pc:#x} (instruction cap hit?)")
        return self.mu.reg_read(UC_ARM_REG_R0)

    def _rec_trace(self, uc, address, size, user):
        self.trace_ring.append((address, uc.reg_read(UC_ARM_REG_CPSR) & 0x20))

    def _dump_trace(self):
        md_t = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
        md_a = Cs(CS_ARCH_ARM, CS_MODE_ARM)
        md_t.skipdata = True; md_a.skipdata = True
        for addr, tbit in self.trace_ring:
            try:
                raw = bytes(self.mu.mem_read(addr, 4))
            except Exception:
                continue
            m = list(md_t.disasm(raw, addr, 1)) if tbit else list(md_a.disasm(raw, addr, 1))
            s = f"{m[0].mnemonic} {m[0].op_str}" if m else "??"
            print(f"  {'T' if tbit else 'A'} {addr:#x}: {s}")

    def read_u32(self, va):
        return struct.unpack_from("<I", self.mu.mem_read(va, 4))[0]

    def write_u32(self, va, v):
        self.mu.mem_write(va, struct.pack("<I", v & 0xFFFFFFFF))

    def _setup_iat_hooks(self):
        from unicorn import UC_HOOK_CODE
        # find IAT range from PE data directory import or scan .rdata/.data for 0x80000xxx ordinals
        for _, vs, va, rs, ro in self.secs:
            if not (self.base + va <= self.base + 0xa3000 and self.base + va + max(vs, rs) >= self.base + 0xa1000):
                continue
            start_va = self.base + va
            for i in range(0, max(vs, rs) - 4, 4):
                a = start_va + i
                v = self.read_u32(a)
                if 0x80000000 <= v <= 0x8000ffff:
                    ordn = v & 0xffff
                    self.ordinals.setdefault(ordn, set()).add(a)
                    self.write_u32(a, self.imp_base + ordn * 4)
        self.mu.hook_add(UC_HOOK_CODE, self._on_import, begin=self.imp_base, end=self.imp_base + 0x10000)

    def _on_import(self, uc, address, size, user):
        ordn = (address - self.imp_base) // 4
        lr = uc.reg_read(UC_ARM_REG_LR)
        handler = self.imp_handlers.get(ordn)
        if handler is None:
            raise RuntimeError(f"unhandled ordinal 0x{ordn:x} (address={address:#x} imp_base={self.imp_base:#x} keys={sorted(hex(k) for k in self.imp_handlers.keys())}) called at LR={lr:#x} (args r0={uc.reg_read(UC_ARM_REG_R0):#x} r1={uc.reg_read(UC_ARM_REG_R1):#x} r2={uc.reg_read(UC_ARM_REG_R2):#x} r3={uc.reg_read(UC_ARM_REG_R3):#x})")
        ret = handler(self)
        if ret is not None:
            uc.reg_write(UC_ARM_REG_R0, ret & 0xFFFFFFFF)
        # Do NOT touch PC/CPSR here: the slot itself contains `bx lr` which returns natively.

    def read_cstr(self, va, maxlen=4096):
        out = bytearray()
        for i in range(maxlen):
            b = self.mu.mem_read(va + i, 1)
            if b == b"\0":
                break
            out += b
        return bytes(out)

    def write_cstr(self, s):
        if isinstance(s, str):
            s = s.encode("utf-8")
        p = self.malloc(len(s) + 1)
        self.mu.mem_write(p, s + b"\0")
        return p

    def _install_default_crt(self):
        def r(n):
            return lambda e: e.mu.reg_read([UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3][n])
        def calloc(e):
            a, b = r(0)(e), r(1)(e)
            n = a * b
            p = e.malloc(max(n, 1))
            e.mu.mem_write(p, b"\0" * n)
            return p
        def malloc1(e):
            n = r(0)(e)
            p = e.malloc(max(n, 1))
            e.mu.mem_write(p, b"\0" * min(n, 0x10000))
            return p
        def freef(e):
            return 0
        def memcpy(e):
            d, s, n = r(0)(e), r(1)(e), r(2)(e)
            if n and d and s:
                e.mu.mem_write(d, bytes(e.mu.mem_read(s, n)))
            return d
        def memset(e):
            d, c, n = r(0)(e), r(1)(e), r(2)(e)
            if n and d:
                e.mu.mem_write(d, bytes([c & 0xFF]) * n)
            return d
        def strlen(e):
            return len(e.read_cstr(r(0)(e)))

        # Known WinCE coredll ordinals observed in DipoClient.dll:
        self.imp_handlers[0x542] = calloc     # 0x1007d348 (calloc(count, size))
        self.imp_handlers[0x3fa] = freef      # 0x1007d358 (free(ptr))
        self.imp_handlers[0x414] = memcpy     # 0x1007d368 (memcpy(dst, src, n))
        self.imp_handlers[0x417] = memset     # 0x1007d378 (memset(dst, c, n))
        self.imp_handlers[0x42c] = strlen     # 0x1007d524 (strlen(s), verified at 0x1ccbc & 0x16858)
        self.imp_handlers[0x411] = malloc1    # 0x1007d4c4 (malloc(n), verified at 0x1fc94)
        def udivmod(e):
            div = e.mu.reg_read(UC_ARM_REG_R0)
            val = e.mu.reg_read(UC_ARM_REG_R1)
            if div == 0:
                e.mu.reg_write(UC_ARM_REG_R0, 0)
                e.mu.reg_write(UC_ARM_REG_R1, 0)
            else:
                e.mu.reg_write(UC_ARM_REG_R0, val // div)
                e.mu.reg_write(UC_ARM_REG_R1, val % div)
            return None
        self.imp_handlers[0x7d8] = udivmod    # ordinal 0x7d8: r0=divisor, r1=dividend -> r0=quot, r1=rem
        def interlocked_add(e):
            p = e.mu.reg_read(UC_ARM_REG_R0)
            delta = e.mu.reg_read(UC_ARM_REG_R1)
            old = e.read_u32(p)
            e.write_u32(p, (old + delta) & 0xffffffff)
            return old
        self.imp_handlers[0x5d3] = interlocked_add  # InterlockedExchangeAdd(ptr, delta) -> old value
        self.imp_handlers[0x5d4] = interlocked_add
        def memcmp(e):
            a, b, n = r(0)(e), r(1)(e), r(2)(e)
            ba = bytes(e.mu.mem_read(a, n)) if n else b""
            bb = bytes(e.mu.mem_read(b, n)) if n else b""
            return 0 if ba == bb else (1 if ba > bb else -1)
        self.imp_handlers[0x429] = memcmp    # ordinal 0x429: memcmp(a, b, n), 0 = equal (verified at 0x1f0f8)
        def realloc(e):
            oldp, n = r(0)(e), r(1)(e)
            np = e.malloc(max(n, 1))
            old_n = e.heap_allocs.get(oldp, (0, None))[0]
            cp = min(old_n, n)
            if oldp and cp > 0:
                e.mu.mem_write(np, bytes(e.mu.mem_read(oldp, cp)))
            if n > cp:
                e.mu.mem_write(np + cp, b"\0" * (n - cp))
            return np
        self.imp_handlers[0x41e] = realloc   # ordinal 0x41e: realloc(ptr, size), verified at 0x1dd54
