import numpy as np
from pathlib import Path
from PIL import Image
P=Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W,H=640,480
raw=(P/'recon_4953_src.nv12').read_bytes();Y=np.frombuffer(raw[:W*H],dtype=np.uint8).reshape(H,W).astype(np.int32)
def box(mask,r):
    ii=np.zeros((H+1,W+1),dtype=np.int64);ii[1:,1:]=np.cumsum(np.cumsum(mask.astype(np.int64),0),1)
    y0=np.clip(np.arange(H)-r,0,H);y1=np.clip(np.arange(H)+r+1,0,H);x0=np.clip(np.arange(W)-r,0,W);x1=np.clip(np.arange(W)+r+1,0,W)
    s=ii[y1[:,None],x1[None,:]]-ii[y0[:,None],x1[None,:]]-ii[y1[:,None],x0[None,:]]+ii[y0[:,None],x0[None,:]]
    n=(y1-y0)[:,None]*(x1-x0)[None,:]
    return s,n
for name,(x0,y0,x1,y1),bg,r in [('top',(117,23,522,134),45,30),('bot',(135,376,535,458),182,20)]:
    white=Y>=198
    dark=Y<(bg+55 if name=='top' else bg+28)
    wc,n=box(white,r);dc,_=box(dark,r)
    wf=wc/n;df=dc/n
    ok=white&(wf>=.015)&(wf<=.78)&(df>=.20)
    mask=np.zeros((H,W),bool);mask[y0+4:y1-3,x0+4:x1-3]=True;ok &= mask
    ys,xs=np.where(ok)
    print(name,'n',len(xs),'bbox',None if not len(xs) else (xs.min(),ys.min(),xs.max(),ys.max()))
    # report row/col ranges with >=2 pixels, and 95th percentile bounds to reject stray rim pixels
    if len(xs):
        print('  percentiles x',np.percentile(xs,[0,1,2,5,95,98,99,100]).tolist(),'y',np.percentile(ys,[0,1,2,5,95,98,99,100]).tolist())
    vis=np.zeros((H,W),dtype=np.uint8);vis[ok]=255
    Image.fromarray(vis[y0:y1+1,x0:x1+1]).resize(((x1-x0+1)*2,(y1-y0+1)*2),Image.Resampling.NEAREST).save(P/f'_{name}_contrast.png')
