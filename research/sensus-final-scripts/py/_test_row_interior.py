import numpy as np
from pathlib import Path
from PIL import Image
P=Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W,H=640,480
raw=(P/'recon_4953_src.nv12').read_bytes();Y=np.frombuffer(raw[:W*H],dtype=np.uint8).reshape(H,W).astype(np.int32)
UV=np.frombuffer(raw[W*H:],dtype=np.uint8).reshape(H//2,W);U=np.repeat(np.repeat(UV[:,0::2],2,1),2,0);V=np.repeat(np.repeat(UV[:,1::2],2,1),2,0)
for name,(x0,y0,x1,y1),bg in [('top',(117,23,522,134),45),('bot',(135,376,535,458),182)]:
    body=(Y<130) if name=='top' else (((U.astype(int)-128)>=7)&((128-V.astype(int))>=4)&(Y<218))
    den=245-bg;th=bg+den*55//100
    glyph=np.zeros((H,W),bool);inside=np.zeros((H,W),bool)
    for y in range(y0,y1+1):
        xs=np.where(body[y,x0:x1+1])[0]+x0
        if len(xs)<30:continue
        l,r=int(xs[0]),int(xs[-1])
        if r-l<70:continue
        l+=5;r-=5
        inside[y,l:r+1]=True
        glyph[y,l:r+1]=Y[y,l:r+1]>=th
    ys,xs=np.where(glyph)
    print(name,'th',th,'n',len(xs),'bbox',None if not len(xs) else (xs.min(),ys.min(),xs.max(),ys.max()))
    if len(xs):
        rc=glyph.sum(1);cc=glyph.sum(0);yr=np.where(rc>=3)[0];xr=np.where(cc>=3)[0]
        print('  proj bbox',(xr.min(),yr.min(),xr.max(),yr.max()),'x percentiles',np.percentile(xs,[0,1,5,95,99,100]).tolist(),'y',np.percentile(ys,[0,1,5,95,99,100]).tolist())
    vis=np.zeros((H,W,3),dtype=np.uint8);vis[inside]=[40,40,40];vis[glyph]=[255,255,255]
    Image.fromarray(vis[y0:y1+1,x0:x1+1]).resize(((x1-x0+1)*2,(y1-y0+1)*2),Image.Resampling.NEAREST).save(P/f'_{name}_row interior.png')
