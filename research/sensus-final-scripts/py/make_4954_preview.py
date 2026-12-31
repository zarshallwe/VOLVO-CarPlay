from pathlib import Path
from PIL import Image
root = Path(r'<LOCAL_USER>\AppData\Local\Temp\sensus_final')
im = Image.open(root / 'img4954.jpg').convert('RGB')
print(im.size)
im.thumbnail((1200, 1600))
im.save(root / 'img4954_preview.jpg', quality=88)
