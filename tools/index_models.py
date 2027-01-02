import sys,os,time,pickle;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from depot import *;from gr2 import *;from multiprocessing import Pool
k,r=index();fam,g,l,a,b=grid(k)
class L(GR2):
    def __init__(s,d):
        s.light=1;super().__init__(d)
    def obj(s,p,tp,dep):
        # shallow root walk only
        R={};o=p[1];b=s.sec[p[0]]
        for t,n,rr,w in s.typ(tp):
            if t==4:
                c,=struct.unpack_from('<i',b,o);x=s.ptr((p[0],o+4));R[n]=[s.ptr((x[0],x[1]+8*i)) for i in range(c)] if x else []
                R[n+'#']=rr
            o+=s.size(rr)*w if t==1 else SZ[t]*w
        return R
    def first(s,p,tp):
        """name (first string member) and arrays count"""
        o=p[1];nm=None;cnt={}
        for t,n,rr,w in s.typ(tp):
            q=(p[0],o)
            if t==8 and nm is None:nm=s.st(s.ptr(q))
            if t in(3,4):cnt[n]=struct.unpack_from('<i',s.sec[p[0]],o)[0]
            o+=s.size(rr)*w if t==1 else SZ[t]*w
        return nm,cnt
def dds():
    S=set()
    for lw in range(0,14):
        for lh in range(0,14):
            for bs in(8,16):
                t=0;w,h=1<<lw,1<<lh;f=[]
                while 1:
                    t+=max(1,(w+3)//4)*max(1,(h+3)//4)*bs;f.append(t)
                    if w==1 and h==1:break
                    w=max(1,w>>1);h=max(1,h>>1)
                S.update((f[-1]+128,f[0]+128,f[-1]+140))
    return S
def work(i):
    try:
        d=decode(r[i]);
        if d[:4].hex()!='e59b495e':return (int(k[i]),None)
        G=L(d);R=G.root;out=[]
        for q in('Meshes','Skeletons','TrackGroups','Animations'):
            v=[x for x in R.get(q,[]) if x];z=[G.first(x,R[q+'#']) for x in v[:12]];out.append((len(v),z))
        return (int(k[i]),out)
    except Exception as e:return (int(k[i]),repr(e)[:40])
if __name__=='__main__':
    S=np.array(sorted(dds()));F=sys.argv[1] if len(sys.argv)>1 else '/tmp/g/names3d.pkl';D=pickle.load(open(F,'rb')) if os.path.exists(F) else {}
    s=np.where((fam==0)&~np.isin(r['usz'],S)&(r['usz']>400)&(r['usz']<3e7))[0];s=s[np.lexsort((r['off'][s],r['arc'][s]))];J=[int(i) for i in s if int(k[i]) not in D];print('todo',len(J),'of',len(s));t=time.time()
    with Pool(4) as p:
        for x in p.imap_unordered(work,J,chunksize=64):
            D[x[0]]=x[1]
            if time.time()-t>150:p.terminate();break
    pickle.dump(D,open(F,'wb'));print('done',len(D))
