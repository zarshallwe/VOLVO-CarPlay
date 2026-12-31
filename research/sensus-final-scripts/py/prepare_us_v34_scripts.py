from pathlib import Path
import ast
R=Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W=R/'work_final'; B=R/'work_final_UR_before_US_V34'
# Only the two version files may differ from the protected UR source.
diffs=[]
for p in (W/'src').rglob('*'):
    if p.is_file():
        rel=p.relative_to(W)
        if p.read_bytes()!=(B/rel).read_bytes(): diffs.append(str(rel))
assert not diffs,diffs
assert (W/'app.conf').read_text(encoding='utf-8').count('Version = 34')==1
assert 'property string version: "V34"' in (W/'qml/main.qml').read_text(encoding='utf-8')

build=(R/'run_ur_build_gate.py').read_text(encoding='utf-8')
replacements=[
    ("CP_EXE_TAG='UR'","CP_EXE_TAG='US'"),
    ('Version = 33','Version = 34'),
    ('property string version: "V33"','property string version: "V34"'),
    ('ur_v33_bins','us_v34_bins'),('CarPlayUR','CarPlayUS'),
    ("'tag':'UR'","'tag':'US'"),("'version':33","'version':34"),
    ('ur_v33_build_result.json','us_v34_build_result.json'),
    ('ALL UR ARM BUILD GATES PASS','ALL US V34 ARM BUILD GATES PASS'),
]
for old,new in replacements:
    assert old in build,old
    build=build.replace(old,new)
assert 'CP_NAV_METADATA_ONLY' not in build and 'blue::run' not in build
bp=R/'run_us_v34_build_gate.py';bp.write_text(build,encoding='utf-8')

pack=(R/'run_ur_v33_pack.py').read_text(encoding='utf-8')
replacements=[
    ('ur_v33_pack_build','us_v34_pack_build'),('ur_v33_bins','us_v34_bins'),
    ('CarPlayUR','CarPlayUS'),('v1.0.4-UR-V33','v1.0.4-US-V34'),
    ("'carplay ultra',33,","'carplay ultra',34,"),
    ('QML V33','QML V34'),("expected_ver = 'V33'","expected_ver = 'V34'"),
    ('property string version: "V33"','property string version: "V34"'),
    (r'sw_version\s*=\s*"UR"\s*;',r'sw_version\s*=\s*"US"\s*;'),
    ("'--sw-version','UR'","'--sw-version','US'"),
    (r'ApplicationVersion\s*=\s*33\b',r'ApplicationVersion\s*=\s*34\b'),
    ('CarPlay_纯有线仪表修复_UR_V33','CarPlay_纯有线仪表修复_US_V34'),
    ('31667039UR.vbf','31667039US.vbf'),('CarPlay_ULTRA_UR_V33.zip','CarPlay_ULTRA_US_V34.zip'),
    ('ur_v33_delivery_result.json','us_v34_delivery_result.json'),
    ('## UR / V33','## US / V34'),('UR/V33','US/V34'),
    ('ApplicationVersion=33','ApplicationVersion=34'),('sw_version=UR','sw_version=US'),
    ("result={'tag':'UR','version':33","result={'tag':'US','version':34"),
    ('ALL_UR_V33_PACKAGES_VERIFIED','ALL_US_V34_PACKAGES_VERIFIED'),
    ('车上基线 UQ/V32，顺序递增 US/V34','UR/V33被安装器拒绝；递增US/V34并同步全部内部识别，排除登记版本差异'),
    ('ETA剩余公里数没有已证实的原生数据通道，本包不编造数值；','本包针对安装器拒绝递增并核验全部内部身份；不含蓝牙链路和剩余公里数，不编造数值；'),
]
for old,new in replacements:
    assert old in pack,old
    pack=pack.replace(old,new)
old='protected={str(p):sha(p) for p in (un,up,uq)}'
assert old in pack
new="ur=pathlib.Path(r'<LOCAL_USER>\\Desktop\\CarPlay_纯有线仪表修复_UR_V33\\31667039UR.vbf')\nassert sha(ur)=='b3db43c684a8bf90d8441629456d7dc5031bc181aae7ca1f19d94ca34129cb03'\nprotected={str(p):sha(p) for p in (un,up,uq,ur)}"
pack=pack.replace(old,new)
assert 'CarPlayUR' not in pack and 'ur_v33_bins' not in pack
pp=R/'run_us_v34_pack.py';pp.write_text(pack,encoding='utf-8')
ast.parse(bp.read_text(encoding='utf-8'));ast.parse(pp.read_text(encoding='utf-8'))
print('US V34 SCRIPTS PREPARED; SRC BYTE-IDENTICAL TO UR BACKUP')
print(bp);print(pp)
