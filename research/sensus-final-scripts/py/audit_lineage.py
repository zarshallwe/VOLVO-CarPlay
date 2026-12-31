import os, hashlib
R = r'<LOCAL_USER>\AppData\Local\Temp\sensus_final'
for name, d in [('UQ','work_final_UQ_before_UR'),('UY','work_UY_V40_final'),('UZ','work_UZ_V41_final'),('VA','work_VA_V42_final'),('VB','work_VB_V43_final')]:
    s = os.path.join(R, d, 'src')
    fh = open(os.path.join(s, 'finder.h'), 'rb').read()
    dh = open(os.path.join(s, 'dim.h'), 'rb').read()
    sh = open(os.path.join(s, 'session.h'), encoding='utf-8', errors='replace').read()
    print(name,
          'finder', hashlib.md5(fh).hexdigest()[:8],
          'connFails=', b'connFails' in fh,
          'bonjourFatal=', b'bonjourFatal' in fh,
          'factoryMacAssign=', b'memcpy(pairing::me.mac,factory' in fh,
          '| dim_edge_call=', b'dim_edge::apply' in dh,
          '| altScreenExt=', '"altScreen"' in sh,
          '| MapUrl=', [l.strip() for l in sh.splitlines() if l.startswith('static const char MapUrl[]')])
