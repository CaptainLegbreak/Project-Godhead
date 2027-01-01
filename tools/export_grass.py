"""The grass and small plants of a world, as ESO has them.
usage: export_grass.py CACHE WORLD ...     writes CACHE/WORLD/grass.bin and CACHE/fx/grass.dds. Run it after export_world.py.
Chunk 8 of a ground tile is a map of 64 x 64 cells. Each holds no plant (255) or one: its number on the sheet, and how big it is, 0-255 for
one to three metres. The sheet is one for the whole game, 4 plants wide and 8 high. No table found so far names it; it is the only picture of that
shape in the depot with 32 plants on it, and plant 19, nearly all there is on Bleakrock, is grass with snow on it.
grass.bin: 6 bytes for each plant: cell from the west, cell from the north (16 bits), number, size."""
import sys,os
A=sys.argv[1:];sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from export_world import *
SHEET=11011
def main(cache,worlds):
    for q in worlds:
        R=[]
        for i in np.where((fam==0x40)&(g==q)&(l==1))[0]:
            d=decode(r[i]);C={d[10+9*j]:struct.unpack_from('<II',d,11+9*j) for j in range(d[9])}
            if not C.get(8,(0,0))[1]:continue
            m=plane(d,C[8][0]);z,x=np.nonzero((m[...,0]!=255)&(m[...,0]<32));o=np.zeros(len(z),np.dtype([('x','<u2'),('z','<u2'),('n','u1'),('s','u1')]))
            o['x']=x+int(a[i])*64;o['z']=z+int(b[i])*64;o['n']=m[z,x,0];o['s']=m[z,x,1];R.append(o)
        o=np.concatenate(R) if R else np.zeros(0,'u1');open(f'{cache}/{q}/grass.bin','wb').write(o.tobytes());print('world',q,len(o),'plants',sorted(collections.Counter(o['n'].tolist()).items(),key=lambda v:-v[1])[:6] if len(o) else '')
    f=cache+'/fx/grass.dds'
    if not os.path.exists(f):os.makedirs(cache+'/fx',exist_ok=True);d=decode(row(SHEET));open(f,'wb').write(d[d.find(b'DDS ',0,64):])
if __name__=='__main__':main(A[0],[int(v) for v in A[1:]])
