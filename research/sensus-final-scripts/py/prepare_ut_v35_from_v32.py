from pathlib import Path
import shutil,hashlib,json
R=Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
S=R/'work_final_UQ_before_UR'; W=R/'work_UT_V35_from_V32'
assert not W.exists(),f'refuse overwrite {W}'
shutil.copytree(S,W)
def edit(rel,old,new,count=1):
    p=W/rel;s=p.read_text(encoding='utf-8');assert s.count(old)==count,(rel,s.count(old),old[:120])
    p.write_text(s.replace(old,new,count),encoding='utf-8')
# Identity only in UI/build input; installation identity is applied during compile/pack.
edit('qml/main.qml','property string version: "V32"','property string version: "V35"')
edit('app.conf','Version = 43','Version = 35')
# Main: DiPlay-style larger isotropic canvas for smaller native controls. Physical mm stays V32.
edit('src/main.cpp','SCREEN_W = 768, SCREEN_H = 1024','SCREEN_W = 896, SCREEN_H = 1024')
edit('src/decoder.h','enum : U { Width=768,Height=1024 };','enum : U { Width=896,Height=1024 };')
edit('src/session.h','enum : unsigned { Width=748, Height=856, MapWidth=640, MapHeight=480 };','enum : unsigned { Width=896, Height=1024, MapWidth=768, MapHeight=576 };')
edit('src/session.h','maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=no&maneuverLayout=topAligned','maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=no',2)
edit('src/session.h','static unsigned mapSuggestAt=0,mapSuggestDone=0;\n','')
old='''            // Third-party navigation announces its instrument-cluster URL with suggestUI. Acknowledge first,
            // then coalesce requests and apply our known full-parameter URL later in step() (no recursive command).
            static plist::Reader pr;
            if(pr.open(r.body,r.size)) {
                char type[24]={};
                if(pr.text(pr.get(pr.root(),"type"),type,sizeof type) && plist::length(type)==9 && !memcmp(type,"suggestUI",9)) {
                    const Ref urls=pr.get(pr.get(pr.root(),"params"),"urls");
                    for(unsigned i=0;i<pr.items(urls) && i<8;i++) {
                        char u[160]={};
                        if(pr.text(pr.item(urls,i),u,sizeof u) && begins(u,plist::length(u),"maps:/car/instrumentcluster")) {
                            mapSuggestAt=GetTickCount()|1u;
                            ihu_log(L"[events] phone suggested the instrument cluster");
                            break;
                        }
                    }
                }
            }
'''
new='''            // DiPlay v0.2.22 keeps the second display on its native initialURL. The phone owns
            // cruise/navigation content. Do not chase suggestUI with map_link, URL switches or camera zoom.
'''
edit('src/session.h',old,new)
edit('src/session.h','clock_.phone=Address{}; mapAsked=mapTries=0; mapWake.reset(); mapSuggestAt=mapSuggestDone=0;','clock_.phone=Address{}; mapAsked=mapTries=0; mapWake.reset();')
old='''    if(mapSuggestAt && events.line!=None && status->now && (int)(t-mapSuggestAt)>=350) {
        mapSuggestAt=0;
        if(t-mapSuggestDone>=15000u) { mapSuggestDone=t; askMapTarget(); wholePicture(MapId); }
    } else if(events.line==None || !status->now) mapSuggestAt=0;
    switch(mapWake.tick(events.line!=None && status->now,screen[1].count,t)) {
'''
new='''    // DiPlay starts/repairs the cluster only after the first main picture. Until then, leave 111 alone.
    switch(mapWake.tick(events.line!=None && status->now && status->main>0,screen[1].count,t)) {
'''
edit('src/session.h',old,new)
edit('src/session.h','map ? area(168,8,304,414) : area(0,0,wide,high)','map ? area(202,10,364,496) : area(0,0,wide,high)')
# Raw native card path: no pixel detector/inpainting. GL path covers full frame and filters linearly.
edit('src/dim.h','#include "dim_edge.h"\n','')
edit('src/dim.h','v=(p*vec2(.5,-.5)+.5)*vec2(0.9625,0.9625)+vec2(0.01875,0.01875);','v=p*vec2(.5,-.5)+.5;')
edit('src/dim.h','for(U k=0;k<4;k++) TexParameteri(0xDE1,0x2800+k,k<2?0x2601:0x812F);','for(U k=0;k<4;k++) TexParameteri(0xDE1,0x2800+k,k<2?0x2601:0x812F);')
old='''        if(motion.vw==640 && motion.vh==480) dim_edge::apply(motion.pixels);
        good=plane::draw(motion.pixels,motion.vw,motion.vh,Top,Lines);
'''
new='''        // Native iPhone map + glass cards stay untouched. plane scales the complete 768x576
        // source isotropically to the 640x480 Volvo window; no crop, card detector or inpainting.
        good=plane::draw(motion.pixels,motion.vw,motion.vh,Top,Lines);
'''
edit('src/dim.h',old,new)
# Generalize V32's 1:1 NV12 painter into aspect-preserving complete-frame resampling.
old='''// ---- the picture: NV12, full range, BT.601. Source and plane are both exactly 640x480.
// Zero overscan: colL[x]=x, colC[x/2]=x and sr=r, hence one source pixel per physical pixel with no crop,
// resampling or stretching. Every buffer row is written on every frame.
enum : U { SrcX0=0, SrcY0=0, SrcW=640, SrcH=480 };
static void paint(U i,const Byte *p,U top,U lines) {
    (void)top; (void)lines;
    static U line[W] __attribute__((aligned(64)));        // the display's memory is slow to write in small pieces
    static U colL[W],colC[W/2];
    static Byte clip[768]; static int rv[256],gv[256],gu[256],bu[256];
    if(!clip[767]) {
        for(int k=0;k<768;k++) { clip[k]=(Byte)(k<256 ? 0 : k>511 ? 255 : k-256); if(k<256) { const int c=k-128; rv[k]=1436*c/1024; gv[k]=-731*c/1024; gu[k]=-352*c/1024; bu[k]=1815*c/1024; } }
        for(U x=0;x<W;x++) colL[x]=SrcX0+(x*SrcW)/W;
        for(U x=0;x<W;x+=2) { const U s=SrcX0+((x*SrcW)/W); colC[x/2]=s&~1u; }
    }
    for(U r=0;r<H;r++) {
        const U sr=SrcY0+(r*SrcH)/H;
        const Byte *y=p+sr*W,*c=p+(H+sr/2)*W;
        for(U x=0,ci=0;x<W;x+=2,++ci) {
            const U cc=colC[ci];
            const int red=rv[c[cc+1]]+256,green=gv[c[cc+1]]+gu[c[cc]]+256,blue=bu[c[cc+1]]+256;
            const U lx0=colL[x],lx1=colL[x+1],l0=y[lx0],l1=y[lx1];
            line[x]=0xff000000u|(U)clip[l0+red]<<16|(U)clip[l0+green]<<8|clip[l0+blue];
            line[x+1]=0xff000000u|(U)clip[l1+red]<<16|(U)clip[l1+green]<<8|clip[l1+blue];
        }
        copyAligned(mem[i]+r*W*4,line,sizeof line);
    }
    full[i]=true;
}
'''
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
                const U top=a[ax]+((a[bx]-a[ax])*fx_>>8), bot=b[ax]+((b[bx]-b[ax])*fx_>>8);
                const int lum=(int)(top+((bot-top)*fy>>8));
                line[xx]=0xff000000u|(U)clip[lum+red]<<16|(U)clip[lum+green]<<8|clip[lum+blue];
            }
        }
        copyAligned(mem[i]+r*W*4,line,sizeof line);
    }
    full[i]=true;
}
'''
edit('src/plane.h',old,new)
edit('src/plane.h','    if(stop || w!=W || h!=H) return giveUp(L"not a picture for this display",w,h);','    if(stop || w<16 || h<16 || w>896 || h>1024 || (w|h)&1) return giveUp(L"not a picture for this display",w,h);')
edit('src/plane.h','    paint(next,picture,top,lines);','    paint(next,picture,w,h);')
# Cross-cutting guards against every rejected US mechanism.
alltxt='\n'.join(p.read_text(encoding='utf-8',errors='ignore') for p in (W/'src').glob('*') if p.is_file())
for forbidden in ['map_link.h','changeMapZoomLevel','zoomDirection','mapSuggestAt','dim_edge::apply','129u:','148u;']:
    assert forbidden not in alltxt,forbidden
s=(W/'src/session.h').read_text();assert 'map?110u:175u' in s and 'map?83u:200u' in s
assert 'status->main>0' in s and 'MapWidth=768' in s and 'Height=1024' in s
assert 'maneuverLayout' not in s and 'suggestUI' not in s.split('display(Node *to,bool map)')[1].split('#define FINGER')[0]
result={'source':str(W),'base':'UQ/V32','tag':'UT','version':35,'main_canvas':[896,1024],'main_physical_mm':[175,200],'cluster_canvas':[768,576],'cluster_output':[640,480],'native_cluster_url':'maps:/car/instrumentcluster?showCompass=no&showETA=yes&showSpeedLimit=no','forbidden_absent':['map_link','auto zoom','suggestUI switching','dim_edge','129x148']}
(R/'ut_v35_from_v32_prepare.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
