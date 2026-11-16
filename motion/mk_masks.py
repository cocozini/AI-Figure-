import glob,os
from rembg import remove,new_session
from PIL import Image
s=new_session('u2net_human_seg')
for p in sorted(glob.glob('frames/*.png')):
    o='masks/'+os.path.basename(p)
    if os.path.exists(o): continue
    remove(Image.open(p),session=s,only_mask=True).save(o)
print('done')
