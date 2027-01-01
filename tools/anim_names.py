"""ESO's animation names -> depot files.  usage: anim_names.py ANFT_FILE body name [name ...]     (body: Breton_M, Breton_F, Wolf02 ...)
Depot file 0x1000000 ("ANFT") pairs a 64-bit hash with a file number. The hashed text is  body_name.gr2  in small letters:
upper half DJB2, lower half Bob Jenkins' 1996 hash started at 0xA8396 (both as published in github.com/exyorha/ESOData, MIT)."""
import struct,sys
M=0xffffffff
def djb2(s):
    h=0x1505
    for c in s:h=(33*h+c)&M
    return h
def jenkins(k):
    def mix(a,b,c):
        for x,y,z in((13,8,13),(12,16,5),(3,10,15)):
            a=(a-b-c&M)^c>>x;b=(b-c-a&M)^(a<<y&M);c=(c-a-b&M)^b>>z
        return a,b,c
    a=b=0x9e3779b9;c=0xA8396;n=len(k);i=0
    while n-i>=12:
        x,y,z=struct.unpack_from('<III',k,i);a,b,c=mix(a+x&M,b+y&M,c+z&M);i+=12
    t=k[i:]+bytes(12);c+=n;q=k[i:]
    x,y=struct.unpack_from('<II',t,0);z=int.from_bytes(q[8:11],'little')<<8
    return mix(a+x&M,b+y&M,c+z&M)[2]
def key(body,name):
    s=f'{body}_{name}.gr2'.lower().encode();return djb2(s)<<32|jenkins(s)
def load(path):
    d=open(path,'rb').read();n,=struct.unpack_from('<I',d,5);return dict(struct.unpack_from('<QQ',d,9+16*i) for i in range(n))
if __name__=='__main__':
    F=load(sys.argv[1])
    for n in sys.argv[3:]:print(n,F.get(key(sys.argv[2],n),'not found'))
