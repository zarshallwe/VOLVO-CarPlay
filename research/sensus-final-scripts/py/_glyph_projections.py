import numpy as np
from pathlib import Path
from PIL import Image
P=Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
W,H=640,480
raw=(P/'recon_4953_src.nv12').read_bytes();Y=np.frombuffer(raw[:W*H],dtype=np.uint8).reshape(H,W)
for name,(x0,y0,x1,y1),bg in [('top',(117,23,522,134),45),('bot',(135,376,535,458),182)]:
    den=245-bg
    strong=Y[y0:y1+1,x0:x1+1].astype(int)>=bg+den*2//3
    print('\n',name,'shape',strong.shape,'n',strong.sum())
    for axis,label in [(1,'rows'),(0,'cols')]:
        cnt=strong.sum(axis=axis)
        inds=np.where(cnt>=3)[0]
        # contiguous runs, no bridging
        runs=[]
        if len(inds):
            s=pr=int(inds[0])
            for v in inds[1:]:
                v=int(v)
                if v>pr+1:runs.append((s,pr,int(cnt[s:pr+1].max())));s=v
                pr=v
            runs.append((s,pr,int(cnt[s:pr+1].max())))
        print(label,runs)
    # save mask crop enlarged
    Image.fromarray((strong*255).astype(np.uint8)).resize(((x1-x0+1)*2,(y1-y0+1)*2),Image.Resampling.NEAREST).save(P/f'_{name}_strong.png')
# small before-after crops
for f in ['recon_4953_src_rgb.png','_proto2_out.jpg']:
    im=Image.open(P/f).convert('RGB')
    top=im.crop((80,0,560,180));bot=im.crop((80,330,560,480))
    combo=Image.new('RGB',(960,330),(0,0,0));combo.paste(top.resize((960,360)),(0,0))
    combo.thumbnail((800,800));combo.save(P/(f.split('.')[0]+'_top_small.png'))
