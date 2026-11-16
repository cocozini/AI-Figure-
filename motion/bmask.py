import glob,os,time
from rembg import remove,new_session
from PIL import Image
s=new_session('birefnet-general-lite')
t0=time.time()
for k,p in enumerate(sorted(glob.glob('frames/*.png'))):
    o='bmask/'+os.path.basename(p)
    if os.path.exists(o): continue
    remove(Image.open(p),session=s,only_mask=True).save(o)
    if k%25==0: print(k,round(time.time()-t0),flush=True)
print('done',flush=True)
