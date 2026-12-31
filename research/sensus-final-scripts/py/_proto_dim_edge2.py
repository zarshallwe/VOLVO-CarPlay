import numpy as np
from PIL import Image
from pathlib import Path

P = Path(r"<LOCAL_USER>\AppData\Local\Temp\sensus_final")
W,H=640,480
raw=(P/'recon_4953_src.nv12').read_bytes()
Y0=np.frombuffer(raw[:W*H],dtype=np.uint8).reshape(H,W).copy()
UV0=np.frombuffer(raw[W*H:],dtype=np.uint8).reshape(H//2,W).copy()
U0=np.repeat(np.repeat(UV0[:,0::2],2,axis=1),2,axis=0)
V0=np.repeat(np.repeat(UV0[:,1::2],2,axis=1),2,axis=0)


def runs(ok, gap=8, minlen=1):
    best=None; start=None; last=None; g=0
    for i,v in enumerate(ok):
        if v:
            if start is None: start=i
            last=i; g=0
        elif start is not None:
            g+=1
            if g>gap:
                if last-start+1>=minlen and (best is None or last-start>best[1]-best[0]): best=(start,last)
                start=None; last=None; g=0
    if start is not None and last-start+1>=minlen and (best is None or last-start>best[1]-best[0]): best=(start,last)
    return best


def detect_capsule(top):
    ya,yb=(0,175) if top else (275,479)
    # Top: the dark navy body is much darker than the day map and remains dark at night.
    # Bottom: blue chroma separates the ETA glass from bright roads and green map areas.
    chroma=((U0.astype(int)-128)>=7)&((128-V0.astype(int))>=4)
    rowbody=(chroma&(Y0<155)) if top else (chroma&(Y0<218))
    colbody=(Y0<130) if top else rowbody
    rowok=np.zeros(H,dtype=bool)
    for y in range(ya,yb+1):
        xs=np.where(rowbody[y,55:585])[0]+55
        if len(xs)>=115 and xs[-1]-xs[0]>=235:
            rowok[y]=True
    yr=runs(rowok[ya:yb+1],gap=7,minlen=32 if top else 24)
    if not yr: return None,'no row run'
    y0,y1=ya+yr[0],ya+yr[1]
    rows=y1-y0+1
    colok=np.zeros(W,dtype=bool)
    for x in range(40,600):
        colok[x]=colbody[y0:y1+1,x].sum()*4>=rows
    xr=runs(colok,gap=10,minlen=235)
    if not xr: return None,f'no col run y={y0}..{y1}'
    x0,x1=xr
    x0=max(0,x0-8);x1=min(W-1,x1+8);ypad=14 if top else 8;y0=max(0,y0-ypad);y1=min(H-1,y1+ypad)
    area=(x1-x0+1)*(y1-y0+1)
    density=rowbody[y0:y1+1,x0:x1+1].sum()/area
    cx=(x0+x1)/2
    if density<0.32 or abs(cx-320)>95: return None,f'shape density={density:.2f} cx={cx}'
    return (x0,y0,x1,y1),f'density={density:.2f}'


def glyph_alpha(box):
    x0,y0,x1,y1=box;w=x1-x0+1;h=y1-y0+1
    chroma=((U0.astype(int)-128)>=7)&((128-V0.astype(int))>=4)
    vals=Y0[y0:y1+1,x0:x1+1][chroma[y0:y1+1,x0:x1+1]]
    bg=int(np.median(vals)) if len(vals) else 40
    den=max(36,245-bg)
    core=(Y0[y0:y1+1,x0:x1+1].astype(int)>=bg+den*55//100)
    seen=np.zeros((h,w),bool);sel=np.zeros((h,w),bool);kept=0
    for yy in range(h):
        for xx in range(w):
            if not core[yy,xx] or seen[yy,xx]:continue
            q=[(yy,xx)];seen[yy,xx]=True;k=0
            while k<len(q):
                cy,cx=q[k];k+=1
                for dy in (-1,0,1):
                    for dx in (-1,0,1):
                        if not(dx or dy):continue
                        ny,nx=cy+dy,cx+dx
                        if 0<=ny<h and 0<=nx<w and core[ny,nx] and not seen[ny,nx]:
                            seen[ny,nx]=True;q.append((ny,nx))
            ys=[v[0] for v in q];xs=[v[1] for v in q]
            bx0,bx1,by0,by1=min(xs),max(xs),min(ys),max(ys)
            touches=bx0<=2 or by0<=2 or bx1>=w-3 or by1>=h-3
            central=w*.07<(bx0+bx1)/2<w*.93 and h*.15<(by0+by1)/2<h*.85
            compact=(bx1-bx0+1)<w*.88 and (by1-by0+1)<h*.88
            if (not touches) and central and compact and len(q)>=3:
                for py,px in q:sel[py,px]=True
                kept+=1
    if not kept:return None,bg,'no glyph components'
    dil=sel.copy()
    for _ in range(2):
        n=dil.copy();n[1:,:]|=dil[:-1,:];n[:-1,:]|=dil[1:,:];n[:,1:]|=dil[:,:-1];n[:,:-1]|=dil[:,1:];dil=n
    soft=(Y0[y0:y1+1,x0:x1+1].astype(int)>bg+den*25//100)
    mask=soft&dil
    ys,xs=np.where(mask)
    if not len(xs):return None,bg,'empty alpha'
    gx0,gx1,gy0,gy1=int(xs.min()),int(xs.max()),int(ys.min()),int(ys.max())
    cw=gx1-gx0+1;ch=gy1-gy0+1
    if cw<38 or ch<9 or mask.sum()<90:return None,bg,f'too small {cw}x{ch}'
    full=np.clip((Y0[y0:y1+1,x0:x1+1].astype(int)-bg)*255/den,0,255).astype(np.uint8)
    full[~mask]=0
    return (full[gy0:gy1+1,gx0:gx1+1],(x0+gx0,y0+gy0,x0+gx1,y0+gy1)),bg,f'components={kept}'


def resize_area(a,outw,outh):
    h,w=a.shape
    out=np.zeros((outh,outw),dtype=np.uint8)
    for oy in range(outh):
        sy0=oy*h//outh;sy1=max(sy0+1,(oy+1)*h//outh)
        for ox in range(outw):
            sx0=ox*w//outw;sx1=max(sx0+1,(ox+1)*w//outw)
            out[oy,ox]=int(a[sy0:sy1,sx0:sx1].mean())
    return out

Y=Y0.copy();UV=UV0.copy()
results={}
for top in [True,False]:
    name='top' if top else 'bot'
    box,msg=detect_capsule(top)
    print(name,'capsule',box,msg)
    if not box: continue
    got,bg,msg2=glyph_alpha(box)
    print(name,'bg',bg,msg2, 'glyph',None if got is None else got[1])
    if got is None: continue
    a,gbox=got;ch,cw=a.shape
    maxw=164;maxh=56 if top else 18
    sp=min(maxw*100//cw,maxh*100//ch,100)
    outw=max(1,cw*sp//100);outh=max(1,ch*sp//100)
    small=resize_area(a,outw,outh)
    framew=max(104,outw+16);frameh=outh+(16 if top else 14)
    if framew%2:framew+=1
    fx0=(W-framew)//2;fx1=fx0+framew-1
    fy0=0 if top else H-frameh;fy1=fy0+frameh-1
    ox=fx0+(framew-outw)//2;oy=fy0+(frameh-outh)//2
    results[name]=dict(box=box,gbox=gbox,bg=bg,small=small,frame=(fx0,fy0,fx1,fy1),out=(ox,oy,outw,outh),scale=sp)
    print(name,'scale',sp,'small',outw,outh,'frame',results[name]['frame'])

# Restore original capsule rectangles by interpolating the real map on the SAME rows
# immediately to their left and right. No vertical block copy: navigation markers and
# road labels must never be duplicated.
for top in [True,False]:
    name='top' if top else 'bot'
    if name not in results:continue
    r=results[name];x0,y0,x1,y1=r['box']
    for y in range(y0,y1+1):
        lya=max(0,y-1);lyb=min(H-1,y+1)
        lv=int(Y0[lya:lyb+1,max(0,x0-7):max(1,x0-2)].mean())
        rv=int(Y0[lya:lyb+1,min(W-1,x1+3):min(W,x1+8)].mean())
        for x in range(x0,x1+1):
            t=(x-x0)*255//max(1,x1-x0)
            val=(lv*(255-t)+rv*t+127)//255
            edge=min(x-x0,x1-x,y-y0,y1-y)
            a=min(255,max(0,edge*64))
            Y[y,x]=(int(Y0[y,x])*(255-a)+val*a+127)//255 if a<255 else val
    for vy in range(y0//2,y1//2+1):
        for x in range(x0&~1,x1+1,2):
            t=(x-x0)*255//max(1,x1-x0)
            for c in (0,1):
                lv=int(UV0[vy,(max(0,x0-7)&~1)+c:max(1,x0-2):2].mean())
                rv=int(UV0[vy,(min(W-1,x1+3)&~1)+c:min(W,x1+8):2].mean())
                UV[vy,x+c]=(lv*(255-t)+rv*t+127)//255

for top in [True,False]:
    name='top' if top else 'bot'
    if name not in results:continue
    r=results[name];fx0,fy0,fx1,fy1=r['frame'];ox,oy,outw,outh=r['out'];small=r['small']
    Y[fy0:fy1+1,fx0:fx1+1]=0
    UV[fy0//2:fy1//2+1,fx0:fx1+1]=128
    Y[oy:oy+outh,ox:ox+outw]=(small.astype(np.uint16)*245//255).astype(np.uint8)
    UV[oy//2:(oy+outh-1)//2+1,ox:ox+outw]=128

out=Y.astype(np.uint8).tobytes()+UV.astype(np.uint8).tobytes()
(P/'_proto2_out.nv12').write_bytes(out)
# BT.601 full range RGB preview
u=UV0 # placeholder
UU=np.repeat(np.repeat(UV[:,0::2],2,axis=1),2,axis=0).astype(float)-128
VV=np.repeat(np.repeat(UV[:,1::2],2,axis=1),2,axis=0).astype(float)-128
yy=Y.astype(float)
rgb=np.stack([yy+1.402*VV,yy-0.344*UU-0.714*VV,yy+1.772*UU],axis=2)
rgb=np.clip(rgb,0,255).astype(np.uint8)
Image.fromarray(rgb).save(P/'_proto2_out.jpg',quality=88)
# Before/after small comparison
before=np.array(Image.open(P/'recon_4953_src_rgb.png').convert('RGB'))
combo=np.concatenate([before,rgb],axis=0)
Image.fromarray(combo).save(P/'_proto2_compare.jpg',quality=86)
print('wrote outputs',len(out))
