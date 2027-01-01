"""ESO's sounds for the client: export_sounds.py OUTDIR SOUNDS.txt content/sounds.json      SOUNDS.txt comes from effects.py.
Reads the operator's own depot and English audio folder. The audio engine's banks hold trees: a tree branches on a name (what is swung, on what
one steps, which effect) down to files. A sound is every file below its name; with A&B in sounds.json, every file below both. Files are named by
number, and most are plain samples; those in the engine's own compressed form (music, speech) are left out. Needs ffmpeg."""
import sys,os,json,struct,zlib,collections,subprocess,random,ctypes;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import depot,numpy as np
from multiprocessing import Pool
GAME=os.path.dirname(depot.D);U=lambda b,o:struct.unpack_from('<I',b,o)[0]
KIND=np.dtype([('usz','<u4'),('csz','<u4'),('hash','<u4'),('off','<u4'),('arc','<u2'),('comp','<u2')])
def index(path):
    """the list of an archive: numbers and where each file is"""
    b=open(path,'rb').read();n=U(b,6)
    for p in(10+2*n,8,10):
        try:
            _,size=struct.unpack_from('<HI',b,p);p+=6;end=min(p+size,len(b));s=[]
            while p<end and not s:
                t=struct.unpack_from('>H',b,p)[0]
                if t==0:
                    p+=4
                    for _ in range(2):p+=4+struct.unpack_from('>I',b,p)[0]
                elif t in(3,4):
                    some=any(struct.unpack_from('>III',b,p+6));p+=18
                    if some:
                        for _ in range(3):z=struct.unpack_from('>I',b,p+4)[0];s.append(zlib.decompress(b[p+8:p+8+z]));p+=8+z
                else:break
            if s:break
        except(struct.error,zlib.error):pass
    a=np.frombuffer(s[0],'<u4');a=np.sort(a[(a>>30)==2]&0x3fffffff);return np.frombuffer(s[1],'<u8')[a],np.frombuffer(s[2],KIND)[a]
def read(base,r):
    u,c=int(r['usz']),int(r['comp'])
    with open(f"{base}{int(r['arc']):04d}.dat",'rb') as f:f.seek(int(r['off']));b=f.read(int(r['csz']))
    if c==0:return b
    if c==1:return zlib.decompress(b)
    o=ctypes.create_string_buffer(u+512);depot.L(b,ctypes.c_int(len(b)),o,ctypes.c_size_t(u),*[ctypes.c_size_t(0)]*10);return ctypes.string_at(o,u)
def words(b):
    """{number: name} of everything a tree can branch on"""
    N={}
    def table(o):
        n=U(b,o);o+=4
        for _ in range(n):h,k=struct.unpack_from('<IH',b,o);N[h]=b[o+6:o+6+k].decode('latin1');o+=7+k
        return o
    o=table(4);n=U(b,o);o+=4
    for _ in range(n):h,k=struct.unpack_from('<IH',b,o);N[h]=b[o+6:o+6+k].decode('latin1');o=table(o+7+k)
    return N
def number(s):
    h=2166136261
    for c in s.lower().encode():h=(h*16777619&0xffffffff)^c
    return h
class Banks:
    def __init__(s,banks):
        s.of,s.inside={},{};s.banks=banks
        for n,d in enumerate(banks):
            o=0;held=[]
            while o+8<=len(d):
                t,size=d[o:o+4],U(d,o+4);p=o+8
                if t==b'DIDX':held=[struct.unpack_from('<III',d,x) for x in range(p,p+size,12)]
                elif t==b'DATA':s.inside|={i:(n,p+at,k) for i,at,k in held}
                elif t==b'HIRC':
                    q=p+4
                    for _ in range(U(d,p)):k=U(d,q+1);s.of.setdefault(U(d,q+5),(d[q],d[q+9:q+5+k]));q+=5+k
                o=p+size
        boxes={i for i,(t,_) in s.of.items() if t in(5,6,7,9)};s.below=collections.defaultdict(list);s.at=collections.defaultdict(set)
        for i,(t,b) in s.of.items():
            if t in(2,5,6,7,9):
                up=next((v for o in range(14 if t==2 else 0,min(len(b)-3,90)) if (v:=U(b,o)) in boxes and v!=i),None)
                if up:s.below[up].append(i)
            if t==6:
                for o in range(len(b)-11):
                    v,n=struct.unpack_from('<II',b,o)
                    if 0<n<40 and v>1<<20 and o+8+4*n<=len(b):
                        w=struct.unpack_from(f'<{n}I',b,o+8)
                        if all(q in s.of for q in w):s.at[v].update(w)
    def files(s,i,deep=0):
        t,b=s.of.get(i,(0,b''))
        return [U(b,5)] if t==2 else [x for c in s.below[i] for x in s.files(c,deep+1)] if deep<9 else []
    def sound(s,h):return sorted({x for i in s.at.get(h,()) for x in s.files(i)})
def samples(d):
    """(numbers from -1 to 1 in a column for each ear, how many a second), or nothing when the file is in the engine's own form"""
    if d[:4]!=b'RIFF' or struct.unpack_from('<H',d,20)[0] not in(1,65534) or struct.unpack_from('<H',d,34)[0]!=16:return None
    ch,rate=struct.unpack_from('<HI',d,22);o=12
    while o+8<=len(d):
        k=U(d,o+4)
        if d[o:o+4]==b'data':a=np.frombuffer(d[o+8:o+8+k//2//ch*2*ch],'<i2').reshape(-1,ch)/32768;return (a,rate) if len(a)>200 else None
        o+=8+k+(k&1)
def loud(a,rate):
    """how loud its loudest tenth of a second is, in decibels"""
    n=max(1,min(len(a),rate//10));e=np.convolve((a**2).mean(1)[::8],np.ones(max(1,n//8))/max(1,n//8),'valid');return 10*np.log10(max(e.max(),1e-9))
def ogg(job):
    n,a,rate,out=job
    return n,subprocess.run(['ffmpeg','-v','error','-y','-f','s16le','-ar',str(rate),'-ac',str(a.shape[1]),'-i','-','-c:a','libvorbis','-q:a','3',f'{out}/{n}.ogg'],input=(a*32767).astype('<i2').tobytes(),capture_output=True).returncode==0
def main(out,wanted,basics,most=5):
    A=[];banks=[];names=None
    for base,mnf in((depot.D+'/eso',depot.D+'/eso.mnf'),(GAME+'/vo_en/esoaudioen',GAME+'/vo_en/esoaudioen.mnf')):
        k,r=depot.index() if base.startswith(depot.D) else index(mnf);hi=(k>>np.uint64(32)).astype(np.int64);lo=(k&np.uint64(0xffffffff)).astype(np.int64);A.append((base,hi,lo,r))
        for i in np.nonzero(np.isin(hi,[0x20000002,0x20000008,0x20000028]))[0]:
            d=read(base,r[i])
            if d[:4]==b'BKHD':banks.append(d)
            elif hi[i]==0x20000008 and lo[i]==3:names=words(d)
    K=Banks(banks);rnd=random.Random(1);pick=lambda v,n:sorted(rnd.sample(v,n)) if len(v)>n else v
    S={h:pick(K.sound(int(h,16)),most) for h in open(wanted).read().split()};loops={h for h in S if 'LOOP' in names.get(int(h,16),'')};own=json.load(open(basics))
    for key,how in own.items():
        S[key]=pick(sorted(set.intersection(*[set(K.sound(number(x))) for x in how.split('&')])),most*6)
        if 'LOOP' in how or key[:4]=='air_' and not key.endswith('life'):loops.add(key)
    want={x for v in S.values() for x in v};D={};os.makedirs(out,exist_ok=True)
    def keep(x,d):
        q=samples(d)
        if q:D[x]=(*q,loud(*q))
    for x in want:
        if x in K.inside and (e:=K.inside[x])[2]>64:keep(x,K.banks[e[0]][e[1]:e[1]+e[2]])
    left=want-set(D)
    for base,hi,lo,r in A:
        for i in np.nonzero(np.isin(lo,sorted(left))&(hi>=0x20000000)&(hi<0x40000000))[0]:
            if int(lo[i]) in left:keep(int(lo[i]),read(base,r[i]));left.discard(int(lo[i]))
    J={};G={}
    for key,v in S.items():
        # a name holds the main sound and quiet layers under it: here only one is heard at a time, so the quiet ones go. And each comes out about as loud as the rest
        v=[x for x in v if x in D]
        if not v:continue
        top=max(D[x][2] for x in v);v=pick([x for x in v if D[x][2]>top-9],most);J[key]=v;G[key]=round(float(np.clip(-14-top,*((-12,20) if key in own else (-6,8)))),1)
    good={x for v in J.values() for x in v};flat={x for k,v in J.items() if k[:3] not in('ui_','air') for x in v}
    with Pool(4) as p:good={n for n,ok in p.imap_unordered(ogg,[(x,D[x][0].mean(1,keepdims=True) if x in flat else D[x][0][:,:2],D[x][1],out) for x in good],8) if ok}
    json.dump({'files':{k:[f for f in v if f in good] for k,v in J.items()},'loops':sorted(k for k in loops if k in J),'gain':G},open(out+'/sounds.json','w'))
    print(len(J),'of',len(S),'sounds,',len(good),'files; silent basics:',[k for k in own if k not in J])
if __name__=='__main__':main(*sys.argv[1:4])
