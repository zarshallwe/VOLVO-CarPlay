# -*- coding: utf-8 -*-
import os, shutil, subprocess, hashlib, json

SF = r'<LOCAL_USER>\AppData\Local\Temp\sensus_final'
PD = os.path.join(SF, 'patch')

# 1. patch/src/mix.h: division by den (=2*16384^3 = 2^43) -> exact shift by 43 (no __rt_sdiv64 on ARM32)
mp = os.path.join(PD, 'src', 'mix.h')
m = open(mp, 'r', encoding='utf-8', newline='\n').read()
old = '''        const int64_t num=(int64_t)y1*2*U3 + poly, den=2*U3;
        return clamp16((num >= 0 ? num + den/2 : num - den/2) / den);'''
new = '''        const int64_t num=(int64_t)y1*2*U3 + poly, half=1LL<<42; // den = 2*U3 = 2^43: exact divide-by-power-of-two via shift only (no ARM32 64-bit div libcall)
        return clamp16(num >= 0 ? (num + half) >> 43 : -(((-num) + half) >> 43));'''
assert m.count(old) == 1, 'mix old count'
open(mp, 'w', encoding='utf-8', newline='\n').write(m.replace(old, new))

# 2. patch/apply_src.py: fitVideo 64-bit div -> 32-bit unsigned div (bounded inputs -> products fit in 32 bits)
ap = os.path.join(PD, 'apply_src.py')
a = open(ap, 'r', encoding='utf-8', newline='\n').read()
print('apply_src.py occurrences of (unsigned long long)ph:', a.count('(unsigned long long)ph'))
for i, line in enumerate(a.splitlines(), 1):
    if '(unsigned long long)' in line or 'void fitVideo()' in line:
        print(f'{i}: {line}')
