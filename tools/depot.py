import ctypes,struct,zlib,os
CACHE=os.environ.get('AMARANTH_CACHE','/tmp/g');OOZ=os.environ.get('OOZ_LIB','/tmp/libooz.so')
import numpy as np
D=os.environ.get('ESO_DEPOT',os.path.expanduser('~/mnt/The Elder Scrolls Online/depot'))
def index():
    if os.path.exists(CACHE+'/ix.npz'):
        z=np.load(CACHE+'/ix.npz');return z['k'],z['r']
    b=open(D+'/eso.mnf','rb').read();n=struct.unpack_from('<I',b,6)[0];p=10+2*n;_,ds=struct.unpack_from('<HI',b,p);p+=6;e=p+ds
    while p<e:
        t=struct.unpack_from('>H',b,p)[0]
        if t==0:
            p+=4
            for _ in range(2):p+=4+struct.unpack_from('>I',b,p)[0]
        elif t==3:
            c=struct.unpack_from('>III',b,p+6);p+=18
            if not any(c):continue
            s=[]
            for _ in range(3):
                u,z=struct.unpack_from('>II',b,p);s.append(zlib.decompress(b[p+8:p+8+z]));p+=8+z
            break
    s0=np.frombuffer(s[0],'<u4');a=np.sort(s0[(s0>>30)==2]&0x3fffffff);k=np.frombuffer(s[1],'<u8')[a]
    r=np.frombuffer(s[2],np.dtype([('usz','<u4'),('csz','<u4'),('hash','<u4'),('off','<u4'),('arc','<u2'),('comp','<u2')]))[a]
    np.savez(CACHE+'/ix.npz',k=k,r=r);return k,r
def grid(k):
    f=lambda s,m:((k>>np.uint64(s))&np.uint64(m)).astype(int);return f(56,255),f(37,0x7ffff),f(32,31),f(16,0xffff),f(0,0xffff)
L=ctypes.CDLL(OOZ).Ooz_Decompress
F={}
def decode(r):
    a=int(r['arc']);u=int(r['usz'])
    if a not in F:F[a]=open(f'{D}/eso{a:04d}.dat','rb',buffering=0)
    f=F[a];f.seek(int(r['off']));b=f.read(int(r['csz']));c=int(r['comp'])
    if c==0:return b
    if c==1:return zlib.decompress(b)
    o=ctypes.create_string_buffer(u+512);n=L(b,ctypes.c_int(len(b)),o,ctypes.c_size_t(u),*[ctypes.c_size_t(0)]*10)
    if n!=u:raise ValueError('ooz')
    return ctypes.string_at(o,u)
