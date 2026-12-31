from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
p=Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final\v63_eta_reference_1219.jpg')
im=Image.open(p).convert('RGB')
im.thumbnail((1428,1428),Image.Resampling.LANCZOS)
d=ImageDraw.Draw(im)
f=ImageFont.truetype(r'C:\Windows\Fonts\arial.ttf',16)
for x in range(0,im.width,100):
    d.line((x,0,x,im.height),fill=(255,60,60),width=1)
    d.text((x+2,4),str(x),font=f,fill=(255,255,0))
for y in range(0,im.height,100):
    d.line((0,y,im.width,y),fill=(255,60,60),width=1)
    d.text((2,y+2),str(y),font=f,fill=(255,255,0))
out=p.with_name('v63_eta_coordinate_grid.jpg')
im.save(out,quality=92)
print(out,im.size,Image.open(p).size)
