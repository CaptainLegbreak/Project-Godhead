"""Which file of the voice archive holds which recording: find(CACHE, wanted) -> {recording: file number}.

The archive names a file by 64 bits made from a text: recording number, then the kind of voice, m or f and two digits. The upper 32 bits are
Bernstein's hash (times 33, plus the letter), so for one kind of voice they are  hash(number) * 33^k + constant. The constants are learned once by
letting ESO's list of how long each recording lasts meet the lengths of all files: a true constant turns up hundreds of times, a wrong one hardly
ever. A file is only taken when its length fits to the millisecond; then nothing is ambiguous. CACHE/speech_index.pkl keeps what was learned."""
import os,struct,pickle,collections,numpy as np,depot,export_sounds as S
M=1<<32
def bern(s):
    h=0
    for c in str(s):h=(h*33+ord(c))%M
    return h
def learn():
    base=S.GAME+'/vo_en/esoaudioen';k,r=S.index(base+'.mnf');hi=(k>>np.uint64(32)).astype(np.int64);lo=(k&np.uint64(0xffffffff)).astype(np.int64)
    i=np.nonzero((hi==0x20000028)&(lo==9))[0][0];d=S.read(base,r[i]);names=np.frombuffer(d,[('n','<u4'),('h','<u8')],offset=12,count=(len(d)-12)//12);top={int(n):int(h)>>32 for n,h in names}
    k2,r2=depot.index();i=np.nonzero((k2>>np.uint64(32)==0x20000008)&((k2&np.uint64(0xffffffff))==14))[0][0];d=S.read(depot.D+'/eso',r2[i]);o=d.index(b'>')+9
    last={int(a):int(b) for a,b in np.frombuffer(d[o:o+(len(d)-o)//8*8],'<u4').reshape(-1,2)}
    J=np.nonzero(hi==0x20000130)[0];F={};open_={}
    for i in J[np.lexsort((r['off'][J],r['arc'][J]))]:
        a=int(r['arc'][i]);f=open_.get(a) or open_.setdefault(a,open(f'{base}{a:04d}.dat','rb'));f.seek(int(r['off'][i]));h=f.read(48);F[int(lo[i])]=round(struct.unpack_from('<I',h,44)[0]*1000/struct.unpack_from('<I',h,24)[0])
    vs=np.array(sorted(last));dv=np.array([last[v] for v in vs]);ln=np.array([len(str(v)) for v in vs]);nu=np.array([bern(v) for v in vs],'u8')
    fn=np.array(sorted(n for n in F if n in top));fd=np.array([F[n] for n in fn]);ft=np.array([top[n] for n in fn],'u8');o=np.argsort(fd,kind='stable');sd=fd[o];a=np.searchsorted(sd,dv,'left');c=np.searchsorted(sd,dv,'right')-a
    vi=np.repeat(np.arange(len(vs)),c);fi=o[np.repeat(a,c)+np.arange(c.sum())-np.repeat(np.cumsum(c)-c,c)];C=[]
    for l in range(1,7):
        m=ln[vi]==l;x,y=vi[m],fi[m]
        for n in range(3,40):
            q,t=np.unique((ft[y]-nu[x]*pow(33,n,M)%M)%M,return_counts=True);C+=[(l,n,int(u)) for u in q[t>=(6 if l==6 else 4)]]
    return {'kinds':C,'last':last,'files':{n:(top[n],F[n]) for n in F if n in top}}
def find(cache,wanted):
    f=cache+'/speech_index.pkl'
    if not os.path.exists(f):pickle.dump(learn(),open(f,'wb'))
    I=pickle.load(open(f,'rb'));H=collections.defaultdict(list);by=collections.defaultdict(list);R={}
    for n,(t,ms) in I['files'].items():H[t].append((n,ms))
    for l,n,q in I['kinds']:by[l].append((pow(33,n,M),q))
    for v in wanted:
        g={n for w,q in by[len(str(v))] for n,ms in H.get((bern(v)*w+q)%M,()) if abs(ms-I['last'].get(v,-9))<=1}
        if len(g)==1:R[v]=g.pop()
    return R
def known(cache):return pickle.load(open(cache+'/speech_index.pkl','rb'))['last'] if os.path.exists(cache+'/speech_index.pkl') else {}
if __name__=='__main__':
    import sys;find(sys.argv[1],[]);I=pickle.load(open(sys.argv[1]+'/speech_index.pkl','rb'));print(len(I['kinds']),'kinds of voices,',len(I['last']),'recordings,',len(find(sys.argv[1],I['last'])),'found')
