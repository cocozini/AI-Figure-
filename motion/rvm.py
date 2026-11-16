import onnxruntime as ort, numpy as np, sys, time
from PIL import Image
model=sys.argv[1]; ratio=float(sys.argv[2]); frames=[int(x) for x in sys.argv[3].split(',')] if len(sys.argv)>3 else list(range(1,326))
so=ort.SessionOptions(); so.intra_op_num_threads=4
s=ort.InferenceSession(f'models/{model}',so,providers=['CPUExecutionProvider'])
CUTS={214,301,314}  # 1-based first frame of each new shot
rec=[np.zeros([1,1,1,1],np.float32)]*4
dr=np.array([ratio],np.float32)
# warm-up: run first frames of each shot twice so recurrent state settles
t0=time.time()
for i in frames:
    if i in CUTS: rec=[np.zeros([1,1,1,1],np.float32)]*4
    src=np.asarray(Image.open(f'frames/{i:04d}.png').convert('RGB'),np.float32).transpose(2,0,1)[None]/255
    n_iter = 3 if (i==1 or i in CUTS) else 1
    for _ in range(n_iter):
        fgr,pha,*rec=s.run(None,{'src':src,'r1i':rec[0],'r2i':rec[1],'r3i':rec[2],'r4i':rec[3],'downsample_ratio':dr})
    Image.fromarray((pha[0,0]*255).clip(0,255).astype(np.uint8)).save(f'rvm/{i:04d}.png')
    if i%25==0: print(i, round(time.time()-t0,1), flush=True)
print('done')
