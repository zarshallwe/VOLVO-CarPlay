import numpy as np
from pathlib import Path
P=Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W,H=640,480
raw=(P/'recon_4953_src.nv12').read_bytes()
Y=np.frombuffer(raw[:W*H],dtype=np.uint8).reshape(H,W)
UV=np.frombuffer(raw[W*H:],dtype=np.uint8).reshape(H//2,W)
U=np.repeat(np.repeat(UV[:,0::2],2,axis=1),2,axis=0)
V=np.repeat(np.repeat(UV[:,1::2],2,axis=1),2,axis=0)
regions={
 'top_left_body':(125,30,180,60),
 'top_mid_body':(200,35,250,55),
 'top_right_body':(475,40,510,70),
 'top_text':(300,70,460,115),
 'top_arrow':(185,55,270,125),
 'bot_body':(145,380,250,398),
 'bot_text':(180,402,485,425),
}
for name,(x0,y0,x1,y1) in regions.items():
    yy=Y[y0:y1+1,x0:x1+1].ravel();uu=U[y0:y1+1,x0:x1+1].ravel();vv=V[y0:y1+1,x0:x1+1].ravel()
    print('\n',name,(x0,y0,x1,y1))
    for label,arr in [('Y',yy),('U',uu),('V',vv)]:
        print(label,'p5/25/50/75/95',np.percentile(arr,[5,25,50,75,95]).round(1).tolist())
    bright=yy>180
    if bright.sum():
        print('bright n',int(bright.sum()),'U p5/50/95',np.percentile(uu[bright],[5,50,95]).round(1).tolist(),'V',np.percentile(vv[bright],[5,50,95]).round(1).tolist())
# column blue statistics in known top capsule
for x in [120,140,160,180,200,220,240,260,280,320,400,480,520]:
    yy=Y[30:125,x];uu=U[30:125,x];vv=V[30:125,x]
    blue=((uu.astype(int)-128)>=7)&((128-vv.astype(int))>=4)&(yy<155)
    dark=yy<110
    print('col',x,'blue',int(blue.sum()),'dark',int(dark.sum()),'Ymed',int(np.median(yy)),'Umed',int(np.median(uu)),'Vmed',int(np.median(vv)))
