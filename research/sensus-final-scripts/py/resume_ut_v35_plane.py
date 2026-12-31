from pathlib import Path
import json
R=Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final');W=R/'work_UT_V35_from_V32'
p=W/'src/plane.h';s=p.read_text(encoding='utf-8')
start=s.index('// ---- the picture: NV12, full range, BT.601.')
end=s.index('static bool giveUp(',start)
new='''// ---- the picture: NV12, full range, BT.601. The whole source is fitted to 640x480.
// 640x480 remains the exact V32 1:1 path. A larger same-aspect source (768x576) is bilinearly
// downsampled for smaller native cards/map features, without crop, stretching or pixel inpainting.
static void paint(U i,const Byte *p,U sw,U sh) {
    static U line[W] __attribute__((aligned(64)));
    static U x0[W],x1[W],fx[W],cx[W/2],cachedW,cachedH;
    static Byte clip[768]; static int rv[256],gv[256],gu[256],bu[256];
    if(!clip[767]) {
        for(int k=0;k<768;k++) { clip[k]=(Byte)(k<256 ? 0 : k>511 ? 255 : k-256); if(k<256) { const int c=k-128; rv[k]=1436*c/1024; gv[k]=-731*c/1024; gu[k]=-352*c/1024; bu[k]=1815*c/1024; } }
    }
    if(cachedW!=sw || cachedH!=sh) {
        for(U x=0;x<W;x++) {
            const U pos=x*sw*256/W, a=pos>>8; x0[x]=a; x1[x]=a+1<sw?a+1:a; fx[x]=pos&255;
        }
        for(U x=0;x<W/2;x++) cx[x]=((x*(sw/2)/(W/2))<<1);
        cachedW=sw; cachedH=sh;
    }
    for(U r=0;r<H;r++) {
        const U pos=r*sh*256/H, sy0=pos>>8, sy1=sy0+1<sh?sy0+1:sy0, fy=pos&255;
        const Byte *a=p+sy0*sw,*b=p+sy1*sw,*c=p+sw*sh+(sy0/2)*sw;
        for(U x=0,ci=0;x<W;x+=2,++ci) {
            const U cc=cx[ci];
            const int red=rv[c[cc+1]]+256,green=gv[c[cc+1]]+gu[c[cc]]+256,blue=bu[c[cc+1]]+256;
            for(U k=0;k<2;k++) {
                const U xx=x+k, ax=x0[xx],bx=x1[xx],fx_=fx[xx];
                const int top=a[ax]+(a[bx]-a[ax])*(int)fx_/256;
                const int bot=b[ax]+(b[bx]-b[ax])*(int)fx_/256;
                const int lum=top+(bot-top)*(int)fy/256;
                line[xx]=0xff000000u|(U)clip[lum+red]<<16|(U)clip[lum+green]<<8|clip[lum+blue];
            }
        }
        copyAligned(mem[i]+r*W*4,line,sizeof line);
    }
    full[i]=true;
}
'''
s=s[:start]+new+s[end:]
s=s.replace('    if(stop || w!=W || h!=H) return giveUp(L"not a picture for this display",w,h);','    if(stop || w<16 || h<16 || w>896 || h>1024 || (w|h)&1) return giveUp(L"not a picture for this display",w,h);',1)
s=s.replace('    paint(next,picture,top,lines);','    paint(next,picture,w,h);',1)
assert 'paint(next,picture,w,h)' in s and 'w>896' in s and 'SrcW' not in new
p.write_text(s,encoding='utf-8')
# Update stale comments to describe the actual negotiated geometry.
p=W/'src/session.h';s=p.read_text(encoding='utf-8')
a=s.index('    // Main physical size scaled isotropically');b=s.index('    w.set(d,"widthPhysical"',a)
s=s[:a]+'''    // V32 physical size retained. Main 896x1024 has exactly the same 175:200 aspect;
    // the larger isotropic canvas asks iOS for smaller native Dashboard controls (DiPlay CarPlayUiScale).
    // Cluster 768x576 is the 120% same-aspect stream, completely resampled to the 640x480 window.
'''+s[b:]
s=s.replace('    // Measured UP geometry: turn top=originY-6 and ETA bottom=originY+safeH+54. originY=8, safeH=414 therefore\n    // puts them at source rows 2 and 476; dim_edge bridges the remaining 2/3 rows to the native black frames.\n','    // Safe area scales with the complete 111 canvas (V32 168,8,304,414 -> 202,10,364,496).\n')
p.write_text(s,encoding='utf-8')
alltxt='\n'.join(p.read_text(encoding='utf-8',errors='ignore') for p in (W/'src').glob('*') if p.is_file())
for forbidden in ['map_link.h','changeMapZoomLevel','zoomDirection','mapSuggestAt','dim_edge::apply']:
    assert forbidden not in alltxt,forbidden
assert 'map?110u:175u' in s and 'map?83u:200u' in s and 'status->main>0' in s
assert 'maneuverLayout' not in s and 'map_link' not in s
result={'source':str(W),'base':'UQ/V32','tag':'UT','version':35,'main_canvas':[896,1024],'main_physical_mm':[175,200],'cluster_canvas':[768,576],'cluster_output':[640,480],'native_cluster_url':'maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=no','native_pixels_untouched':True,'first_main_frame_gate':True}
(R/'ut_v35_from_v32_prepare.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
