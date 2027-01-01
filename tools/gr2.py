"""Minimal reader for uncompressed 64-bit little-endian Granny v7 containers (self-describing type tree)."""
import struct,ctypes,os,numpy as np
_o1=None
def oodle1(b,n,s0,s1):
    global _o1
    if _o1 is None:_o1=ctypes.CDLL(os.environ.get('OODLE1_LIB','/tmp/liboodle1.so')).oodle1
    o=ctypes.create_string_buffer(n+1024);src=ctypes.create_string_buffer(b+b'\0'*64)
    if _o1(src,len(b),o,n,s0,s1)<n:raise ValueError('oodle1')
    return ctypes.string_at(o,n)
SZ={9:68,10:4,11:1,12:1,13:1,14:1,15:2,16:2,17:2,18:2,19:4,20:4,21:2,22:8,2:8,3:12,4:12,5:16,7:20,8:8,6:0}
FM={10:'<f4',11:'i1',12:'u1',13:'i1',14:'u1',15:'<i2',16:'<u2',17:'<i2',18:'<u2',19:'<i4',20:'<u4',21:'<f2'}
class GR2:
    def __init__(s,d):
        assert d[:16].hex()=='e59b495e6f631f141e13eba990beedc4'
        v,tot,crc,so,sc,ts,to,rs,ro=struct.unpack_from('<IIIIIIIII',d,32);assert v==7
        H=[struct.unpack_from('<11I',d,32+so+44*i) for i in range(sc)];s.sec=[]
        for h in H:
            if h[0] not in(0,2) and h[2]: raise ValueError('compressed section %d'%h[0])
            q=d[h[1]:h[1]+h[2]];s.sec.append(oodle1(q,h[3],h[5],h[6]) if h[0]==2 and h[2] else q.ljust(h[3],b'\0'))
        s.fix=[{} for _ in H]
        for i,h in enumerate(H):
            for j in range(h[8]):
                a,b,c=struct.unpack_from('<III',d,h[7]+12*j);s.fix[i][a]=(b,c)
        s.tc={};s.root=s.obj((rs,ro),(ts,to),0)
    def ptr(s,p): return s.fix[p[0]].get(p[1])
    def st(s,p):
        if p is None:return None
        b=s.sec[p[0]];return b[p[1]:b.index(b'\0',p[1])].decode('latin1')
    def typ(s,p):
        if p in s.tc:return s.tc[p]
        L=s.tc[p]=[];o=p[1];b=s.sec[p[0]]
        while True:
            t,=struct.unpack_from('<I',b,o)
            if t==0 or t>22:break
            w,=struct.unpack_from('<i',b,o+20);L.append((t,s.st(s.ptr((p[0],o+4))),s.ptr((p[0],o+12)),max(1,w)));o+=44
        return L
    def size(s,tp): return sum((s.size(r) if t==1 else SZ[t])*w for t,n,r,w in s.typ(tp))
    def arr(s,p,tp,n):
        """homogeneous numeric struct array -> dict of arrays"""
        T=s.typ(tp);z=s.size(tp);dt=[];o=0;N=[];F=[];O=[]
        for t,nm,r,w in T:
            N.append(nm);F.append((FM[t],(w,)));O.append(o);o+=SZ[t]*w
        a=np.frombuffer(s.sec[p[0]],np.dtype(dict(names=N,formats=F,offsets=O,itemsize=z)),n,p[1]);return a
    def obj(s,p,tp,dep):
        R={};o=p[1];b=s.sec[p[0]]
        if dep>11:return R
        for t,n,r,w in s.typ(tp):
            q=(p[0],o)
            if t==1: R[n]=s.obj(q,r,dep+1);o+=s.size(r)*w;continue
            if t in FM:
                a=np.frombuffer(b,FM[t],w,o);R[n]=a[0].item() if w==1 else a.tolist()
            elif t==8:R[n]=s.st(s.ptr(q))
            elif t==9:f=struct.unpack_from('<I16f',b,o);R[n]=f
            elif t==2:
                x=s.ptr(q);R[n]=s.obj(x,r,dep+1) if x and r else None
            elif t==5:
                a=s.ptr(q);x=s.ptr((p[0],o+8));R[n]=s.obj(x,a,dep+1) if x and a else None
            elif t in(3,7):
                e=o+8 if t==7 else o;c,=struct.unpack_from('<i',b,e);x=s.ptr((p[0],e+4));y=s.ptr(q) if t==7 else r
                if c and x and y:
                    T=s.typ(y)
                    if all(u[0] in FM for u in T):R[n]=s.arr(x,y,c)
                    else:
                        z=s.size(y);R[n]=[s.obj((x[0],x[1]+z*i),y,dep+1) for i in range(c)]
                else:R[n]=[]
            elif t==4:
                c,=struct.unpack_from('<i',b,o);x=s.ptr((p[0],o+4));R[n]=[]
                if x:
                    for i in range(c):
                        y=s.ptr((x[0],x[1]+8*i));R[n].append(s.obj(y,r,dep+1) if y else None)
            o+=SZ[t]*w
        return R
