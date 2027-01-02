"""The pictures of ESO's skill effects, made small enough: export_effects.py OUTDIR ID:LARGEST ...   (the list comes from effects.py)"""
import sys,os,struct;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from depot import *
def smaller(d,most):
    """the same DDS without its largest steps"""
    h,w=struct.unpack_from('<II',d,12);mips=max(1,struct.unpack_from('<I',d,28)[0]);four=d[84:88];o=148 if four==b'DX10' else 128
    unit=8 if four in(b'DXT1',b'ATI1',b'BC4U') or four==b'DX10' and struct.unpack_from('<I',d,128)[0] in(71,72,80) else 16 if four.strip(b'\0') else 0
    size=lambda a,b:max(1,(a+3)//4)*max(1,(b+3)//4)*unit if unit else a*b*struct.unpack_from('<I',d,88)[0]//8
    skip=o
    while mips>1 and max(w,h)>most:skip+=size(w,h);w,h,mips=max(1,w//2),max(1,h//2),mips-1
    t=bytearray(d[:o]);struct.pack_into('<II',t,12,h,w);struct.pack_into('<I',t,20,size(w,h));struct.pack_into('<I',t,28,mips);return bytes(t)+d[skip:]
if __name__=='__main__':
    k,r=index();at={int(i):n for n,i in enumerate(k) if i<1<<32};os.makedirs(sys.argv[1],exist_ok=True);done=0;bad=[]
    for q in sys.argv[2:]:
        i,most=map(int,q.split(':'));d=decode(r[at[i]]) if i in at else b''
        if d[:4]!=b'DDS ':bad.append(i);continue
        open(f'{sys.argv[1]}/{i}.dds','wb').write(smaller(d,most));done+=1
    print(done,'pictures; not found',bad)
