import numpy as np
from pathlib import Path
from collections import deque
from PIL import Image
P=Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W,H=640,480
raw=(P/'recon_4953_src.nv12').read_bytes();Y=np.frombuffer(raw[:W*H],dtype=np.uint8).reshape(H,W).astype(np.int32)
UV=np.frombuffer(raw[W*H:],dtype=np.uint8).reshape(H//2,W);U=np.repeat(np.repeat(UV[:,0::2],2,1),2,0);V=np.repeat(np.repeat(UV[:,1::2],2,1),2,0)

def components(box,bg):
    x0,y0,x1,y1=box;w=x1-x0+1;h=y1-y0+1
    th=bg+(245-bg)*55//100
    strong=(Y[y0:y1+1,x0:x1+1]>=th)
    seen=np.zeros((h,w),bool);sel=np.zeros((h,w),bool);comps=[]
    for yy in range(h):
        for xx in range(w):
            if not strong[yy,xx] or seen[yy,xx]:continue
            q=[(yy,xx)];seen[yy,xx]=True;pts=[];k=0
            while k<len(q):
                cy,cx=q[k];k+=1;pts.append((cy,cx))
                for dy in (-1,0,1):
                    for dx in (-1,0,1):
                        if not (dx or dy):continue
                        ny,nx=cy+dy,cx+dx
                        if 0<=ny<h and 0<=nx<w and strong[ny,nx] and not seen[ny,nx]:
                            seen[ny,nx]=True;q.append((ny,nx))
            ys=[p[0] for p in pts];xs=[p[1] for p in pts]
            bx0,bx1,by0,by1=min(xs),max(xs),min(ys),max(ys)
            touches=bx0<=2 or by0<=2 or bx1>=w-3 or by1>=h-3
            # Reject borders / outside-map streaks. Real glyphs sit inside the capsule and are compact.
            central=(bx0+bx1)/2>w*.07 and (bx0+bx1)/2<w*.93 and (by0+by1)/2>h*.07 and (by0+by1)/2<h*.93
            compact=(bx1-bx0+1)<w*.88 and (by1-by0+1)<h*.88
            keep=(not touches and central and compact and len(pts)>=3)
            if keep:
                for py,px in pts:sel[py,px]=True
                comps.append((len(pts),(bx0+x0,by0+y0,bx1+x0,by1+y0)))
    # Dilate selected cores by 2 px and use a softer threshold for antialiasing.
    soft=(Y[y0:y1+1,x0:x1+1].astype(int)>bg+(245-bg)*25//100)
    dil=sel.copy()
    for _ in range(2):
        n=dil.copy()
        n[1:,:]|=dil[:-1,:];n[:-1,:]|=dil[1:,:];n[:,1:]|=dil[:,:-1];n[:,:-1]|=dil[:,1:]
        dil=n
    out=soft&dil
    ys,xs=np.where(out)
    print('components kept',len(comps),sorted(comps,reverse=True)[:25])
    print('alpha bbox',None if not len(xs) else (int(xs.min()+x0),int(ys.min()+y0),int(xs.max()+x0),int(ys.max()+y0)),'n',len(xs))
    vis=np.zeros((h,w,3),dtype=np.uint8);vis[strong]=[70,70,70];vis[sel]=[255,80,80];vis[out]=[255,255,255]
    Image.fromarray(vis).resize((w*2,h*2),Image.Resampling.NEAREST).save(P/f'_cc_{x0}_{y0}.png')
    return out,comps

print('TOP');components((111,22,525,135),45)
print('BOT');components((134,373,537,459),182)
