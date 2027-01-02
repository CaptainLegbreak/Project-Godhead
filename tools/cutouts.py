"""Pictures of the simplest kind (DXT1) may have holes: in some of their blocks the fourth colour means "nothing here". Vulkan, as Godot uses it, paints those holes
black, so leaves become black cards. This gives such pictures a see-through part of their own (DXT5), with the same colours; all others stay as they are.
usage: cutouts.py FOLDER ...      every .dds below; or holes(bytes) from another tool, before it writes a picture"""
import sys,os,struct
import numpy as np
def holes(d):
    if d[:4]!=b'DDS ' or d[84:88]!=b'DXT1':return d
    b=np.frombuffer(d,'<u4',(len(d)-128)//8*2,128).reshape(-1,2);c0,c1=b[:,0]&0xffff,b[:,0]>>16;three=c0<=c1
    x=(b[:,1:]>>np.arange(0,32,2,dtype='u4'))&3;gone=(x==3)&three[:,None]
    h,w=struct.unpack_from('<II',d,12)
    if gone[:max(1,w//4*(h//4))].mean()<.003:return d     # a few dots in something solid are only its darkest black
    # three-colour blocks: 0, 1, the middle, nothing. DXT5 always has four: the middle becomes the nearer of its two between
    out=np.zeros((len(b),16),'u1');A=np.where(gone,1,0).astype('u8')    # alpha block: 255 and 0, three bits for each dot
    bits=(A<<(np.arange(16,dtype='u8')*3)).sum(1).astype('<u8');out[:,0]=255;out[:,1]=0;out[:,2:8]=bits.view('u1').reshape(-1,8)[:,:6]
    # holes take the colour of the middle, so that no dark seam shows at the edge of a leaf
    y=np.where(gone,2,x);z=(y<<np.arange(0,32,2,dtype='u4')).sum(1).astype('<u4');col=np.stack([b[:,0],z],1).astype('<u4');out[:,8:]=col.view('u1').reshape(-1,8)
    h=bytearray(d[:128]);h[84:88]=b'DXT5'
    if struct.unpack_from('<I',h,8)[0]&0x80000:struct.pack_into('<I',h,20,struct.unpack_from('<I',h,20)[0]*2)
    return bytes(h)+out.tobytes()
if __name__=='__main__':
    n=k=0
    for top in sys.argv[1:]:
        for p,_,F in os.walk(top):
            for f in F:
                if not f.endswith('.dds'):continue
                with open(os.path.join(p,f),'rb') as h:
                    if h.read(88)[84:]!=b'DXT1':continue
                    h.seek(0);d=h.read()
                n+=1;e=holes(d)
                if e is not d:
                    k+=1
                    with open(os.path.join(p,f),'wb') as h:h.write(e)
    print(n,'simple pictures,',k,'of them had holes')
