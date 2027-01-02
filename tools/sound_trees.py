"""How ESO builds each sound out of its files: sound_trees.py CACHE content/sounds.json      after export_sounds.py; $WW2OGG as in export_music.py
A swing is a few files one over the other, each picked from several, a little louder or quieter, higher or lower and earlier or later every time.
What the player does has a mix of its own (events named ..._PLAYERMIX). All of it stands in the audio engine's banks; here it goes to
CACHE/sounds.json "trees": {key: {"any": tree, "mine": tree, "end": tree, "fade": [seconds to come in, to go]}} and "lines": {number: how it fades with distance}. A tree is
  [0, file, decibels, [less, more], cents, [less, more], seconds of delay, [less, more], line, 1 if it goes round]
  [1, [trees], [weights]]  one of them       [2, [trees]]  all at once       [4, [trees], [weights], how, seconds]  one after the other, without end:
  how 0 end to end, 1 and 2 one fades into the next, 3 with a pause, 5 a new one every so often.
Decibels are all volumes from the file up to the last bus. What the engine changes by a value of the game while it plays is not in it."""
import sys,os,json,struct,collections,subprocess,tempfile;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from multiprocessing import Pool
import numpy as np,depot,export_sounds as S,sound_rules as R
U=S.U;W=os.environ.get('WW2OGG','')
def params(b,o):
    """-> (bus, parent, {setting: float}, {setting: number}, {setting: (less, more)}) of a node whose common part begins at o"""
    n=b[o+1];o+=2+(1+7*n if n else 0);n=b[o+1];o+=2+6*n+1;bus,par=U(b,o),U(b,o+4);o+=9;n=b[o];k=b[o+1:o+1+n];q=o+1+n
    F={x:struct.unpack_from('<f',b,q+4*j)[0] for j,x in enumerate(k)};I={x:U(b,q+4*j) for j,x in enumerate(k)};o=q+4*n;n=b[o]
    return bus,par,F,I,{x:struct.unpack_from('<2f',b,o+1+n+8*j) for j,x in enumerate(b[o+1:o+1+n])}
class Trees:
    def __init__(s,banks):
        s.B=S.Banks(banks);s.of=s.B.of;s.par={};s.kids=collections.defaultdict(list);boxes={i for i,(t,_) in s.of.items() if t in(5,6,7,9)}
        for i,(t,b) in s.of.items():
            if t in(2,5,6,7,9):
                try:s.par[i]=params(b,14 if t==2 else 0)
                except(IndexError,struct.error):continue
                if s.par[i][1] in boxes:s.kids[s.par[i][1]].append(i)
        s.at=collections.defaultdict(list);s.sw={}
        for i,(t,b) in s.of.items():
            if t==6 and i in s.par:
                s.sw[i]=s.switch(i)
                for v,w in s.sw[i][1].items():s.at[v]+=[x for x in w if x not in s.at[v]]
        s.event=collections.defaultdict(set);name=None
        for i,(t,b) in s.of.items():
            if t==4:
                for a in struct.unpack_from(f'<{b[0]}I',b,1):
                    if a in s.of and s.of[a][0]==3 and s.of[a][1][1]==4:s.event[U(s.of[a][1],2)].add(i)
        s.leaf={};s.fades=collections.defaultdict(dict)  # node -> {4: seconds it takes to come in, 1: to go}
        for t,b in s.of.values():
            if t==3 and b[1] in(1,4) and (n:=b[7])<8 and 16 in b[8:8+n]:s.fades[U(b,2)].setdefault(b[1],U(b,8+n+4*b[8:8+n].index(16))/1000)
    def switch(s,i):
        """-> (what it goes by when nothing is said, {value: nodes})"""
        b=s.of[i][1];M={};K=set(s.kids[i]);std=0
        for o in range(9,len(b)-4):
            n=U(b,o)
            if 0<n==len(K) and o+4+4*n<=len(b) and set(struct.unpack_from(f'<{n}I',b,o+4))==K:std=U(b,o-5);break
        for o in range(len(b)-11):
            v,n=struct.unpack_from('<II',b,o)
            if 0<n<60 and v>1<<20 and o+8+4*n<=len(b):
                w=struct.unpack_from(f'<{n}I',b,o+8)
                if all(q in s.of for q in w):M.setdefault(v,list(w))
        return std,M
    def leaves(s,i,d=0):
        if i not in s.leaf:s.leaf[i]=({i} if i in s.par else set()) if s.of[i][0]==2 else {x for c in s.kids[i] for x in s.leaves(c,d+1)} if d<14 else set()
        return s.leaf[i]
    def up(s,i):
        while i in s.par:yield i;i=s.par[i][1]
    def bus(s,i):
        v=0;seen=set()
        while i in s.of and i not in seen:seen.add(i);b=s.of[i][1];z=4 if U(b,0) else 8;n=b[z];v+=sum(struct.unpack_from('<f',b,z+1+n+4*j)[0] for j,k in enumerate(b[z+1:z+1+n]) if k in(0,5,6));i=U(b,0)
        return v
    def list(s,i):
        """-> ([(node, weight)], (goes round, how the next one follows, seconds, one after the other)) of a type 5"""
        b=s.of[i][1]
        for n in range(1,300):
            o=len(b)-8*n-2
            if o<30:break
            if struct.unpack_from('<H',b,o)[0]==n:
                v=[struct.unpack_from('<Ii',b,o+2+8*j) for j in range(n)]
                if all(x in s.of for x,_ in v):
                    for m in range(1,n+60):
                        q=o-4-4*m
                        if q>24 and U(b,q)==m and all(x in s.of for x in struct.unpack_from(f'<{m}I',b,q+4)):
                            h=struct.unpack_from('<HHHfffH4B',b,q-24);return v,(h[0]==0,h[7],h[3]/1000,bool(h[10]&8))
                    return v,(False,0,0,False)
        return [(x,50000) for x in s.kids[i]],(False,0,0,False)
    def tree(s,i,want,L,acc):
        """want: the values that are said; L: files that may sound; acc: what the nodes above add"""
        if not s.leaves(i)&L:return None
        t=s.of[i][0];bus,_,F,I,G=s.par[i];v,lo,hi,c,cl,ch,d,dl,dh,far,b0=acc;g=lambda k:G.get(k,(0,0))
        v+=F.get(0,0)+F.get(24,0);lo+=g(0)[0];hi+=g(0)[1];c+=F.get(2,0);cl+=g(2)[0];ch+=g(2)[1];d+=F.get(59,0);dl+=g(59)[0];dh+=g(59)[1];acc=(v,lo,hi,c,cl,ch,d,dl,dh,far,b0)
        if t==2:
            b=s.of[i][1];return [0,U(b,5),round(v,1),[round(lo,1),round(hi,1)],round(c),[round(cl),round(ch)],round(d,3),[round(dl,3),round(dh,3)],far or 0,int(I.get(58,1)==0)]
        if t==5:
            v_,(rnd,how,secs,on)=s.list(i);K=[(x,w) for n,w in v_ if (x:=s.tree(n,want,L,acc))]
            if not K:return None
            T=[x for x,_ in K];w_=[w/50000 for _,w in K]
            return [4,T,w_,how,round(secs,2)] if rnd and on else T[0] if len(T)==1 else [1,T,w_]
        if t==6:
            std,M=s.sw[i];n=next((M[h] for h in want if h in M),None)
            if n is None:n=M.get(std) or next((w for w in M.values() if any(s.leaves(x)&L for x in w)),[])
        else:n=s.kids[i]
        K=[x for q in n if q in s.par and (x:=s.tree(q,want,L,acc))];return K[0] if len(K)==1 else [2,K] if K else None
    def top(s,i,want,L):
        """everything above the node where to begin counts, too"""
        a=[0]*11;P=list(s.up(i))[1:];bus=0;far=0
        for q in [i]+P:
            F,I,G=s.par[q][2:];bus=bus or s.par[q][0]
            if not far and 70 in I and I[70] in s.of and s.of[I[70]][0]==14:far=I[70]
            if q!=i:
                for n,k in enumerate((0,2,59)):a[3*n]+=F.get(k,0)+(F.get(24,0) if k==0 else 0);a[3*n+1]+=G.get(k,(0,0))[0];a[3*n+2]+=G.get(k,(0,0))[1]
        a[9]=far;return s.tree(i,want,L,tuple(a)),bus
    def key(s,how,names):
        H=[int(how,16)] if '&' not in how and len(how)==8 and how not in names and all(c in '0123456789abcdef' for c in how) else [S.number(x) for x in how.split('&')]
        sets=[set().union(*[s.leaves(i) for i in s.at[h]]) if s.at[h] else s.leaves_of_event(h) for h in H];L=set.intersection(*sets) if sets else set()
        if not L:return {}
        roots=collections.OrderedDict()
        for x in sorted(L):
            p=list(s.up(x));e=next((q for q in reversed(p) if q in s.event),None) or next((q for q in reversed(p) if any(q in s.at[h] for h in H)),p[-1]);roots.setdefault(e,set()).add(x)
        out={}
        for e,l in roots.items():
            n={s.names.get(a,'') for a in s.event.get(e,())};t,_=s.top(e,H,l)
            if not t:continue
            s.fix(t,e);mine=any('PLAYERMIX' in a for a in n);both=mine and any(a and 'PLAYERMIX' not in a and 'STOP' not in a for a in n)
            if n and all('3D' in a for a in n if 'AMBIENCE' in a) and any('AMBIENCE' in a for a in n):continue  # from a place of its own, which a map would have to name
            if any('ENDERS' in a for a in n):out.setdefault('end',[]).append(t);continue
            for w in(['any','mine'] if both else ['mine'] if mine else ['any']):out.setdefault(w,[]).append(t)
        out={k:v[0] if len(v)==1 else [2,v] for k,v in out.items()}
        F=[next((s.fades[q][w] for x in sorted(L) for q in s.up(x) if w in s.fades.get(q,{})),0) for w in(4,1)]
        if out and any(F):out['fade']=F
        if 'any' not in out and 'mine' in out:out['any']=out['mine']
        if out.get('mine')==out.get('any') :out.pop('mine',None)
        return out
    def leaves_of_event(s,h):return set().union(*[s.leaves(U(s.of[a][1],2)) for a in struct.unpack_from(f'<{s.of[h][1][0]}I',s.of[h][1],1) if a in s.of and U(s.of[a][1],2) in s.par]) if h in s.of and s.of[h][0]==4 else set()
    def fix(s,t,e):
        """puts the volume of the buses, and the nearest line of distance, into each file"""
        if t[0]:[s.fix(x,e) for x in t[1]];return
        for x in s.byfile[t[1]]:
            p=list(s.up(x))
            if e in p:
                t[2]=round(t[2]+s.bus(next((s.par[q][0] for q in p if s.par[q][0]),0)),1);t[8]=next((s.par[q][3][70] for q in p if 70 in s.par[q][3] and s.of.get(s.par[q][3][70],(0,))[0]==14),0);return
def files(t):return [t[1]] if not t[0] else [f for x in t[1] for f in files(x)]
def turn(job):
    n,d,mono,out=job;q=S.samples(d)
    with tempfile.TemporaryDirectory() as h:
        if q:a,rate=q;src=['-f','s16le','-ar',str(rate),'-ac',str(a.shape[1]),'-i','-'];inp=(a*32767).astype('<i2').tobytes()
        elif d[:4]==b'RIFF' and struct.unpack_from('<H',d,20)[0]==0xffff and W:
            open(h+'/a.wem','wb').write(d)
            if subprocess.run([W+'/ww2ogg',h+'/a.wem','-o',h+'/a.ogg','--pcb',W+'/packed_codebooks_aoTuV_603.bin'],capture_output=True).returncode:return n,0
            src=['-i',h+'/a.ogg'];inp=b''
        else:return n,0
        return n,int(subprocess.run(['ffmpeg','-v','error','-y',*src,*(['-ac','1'] if mono else ['-ac','2']),'-c:a','libvorbis','-q:a','3',f'{out}/{n}.ogg'],input=inp,capture_output=True).returncode==0)
def main(cache,basics):
    A=[];banks=[];names={}
    for base,mnf in((depot.D+'/eso',''),(S.GAME+'/vo_en/esoaudioen',S.GAME+'/vo_en/esoaudioen.mnf')):
        k,r=S.index(mnf) if mnf else depot.index();hi=(k>>np.uint64(32)).astype(np.int64);lo=(k&np.uint64(0xffffffff)).astype(np.int64);A.append((base,hi,lo,r))
        for i in np.nonzero(np.isin(hi,[0x20000002,0x20000008,0x20000028]))[0]:
            d=S.read(base,r[i])
            if d[:4]==b'BKHD':banks.append(d)
            elif hi[i]==0x20000008 and lo[i]==3:names=S.words(d)
    T=Trees(banks);T.names=names;T.byfile=collections.defaultdict(list)
    for i in T.par:
        if T.of[i][0]==2:T.byfile[U(T.of[i][1],5)].append(i)
    J=json.load(open(cache+'/sounds.json'));own=json.load(open(basics));G={};N=set(own)
    for key in dict.fromkeys([*J['files'],*own]):
        t=T.key(own.get(key,key),N)
        if t:G[key]=t
    each=lambda t:[x for w,x in t.items() if w!='fade'];F={f:0 for t in G.values() for x in each(t) for f in files(x)};flat={f for k,t in G.items() if k[:3] not in('ui_','air') for x in each(t) for f in files(x)};out=cache+'/sound';left={f for f in F if not os.path.exists(f'{out}/{f}.ogg')};D={}
    for f in left:
        if f in T.B.inside:n,o,z=T.B.inside[f];D[f]=T.B.banks[n][o:o+z] if z>64 else b''
    for base,hi,lo,r in A:
        for i in np.nonzero(np.isin(lo,sorted(left))&(hi>=0x20000000)&(hi<0x40000000)&(hi!=0x20000320))[0]:
            if len(D.get(int(lo[i]),b''))<=64 or int(r['usz'][i])>len(D[int(lo[i])]):D[int(lo[i])]=S.read(base,r[i])
    with Pool(4) as p:bad={n for n,ok in p.imap_unordered(turn,[(f,d,f in flat,out) for f,d in D.items() if d],8) if not ok}
    good={f for f in F if f not in bad and os.path.exists(f'{out}/{f}.ogg')}
    def prune(t):
        if not t[0]:return t if t[1] in good else None
        K=[(x,(t[2][j] if t[0]!=2 else 1)) for j,y in enumerate(t[1]) if (x:=prune(y))]
        return None if not K else [t[0],[x for x,_ in K],*([[w for _,w in K]] if t[0]!=2 else []),*t[3:]]
    G={k:{w:p for w,x in t.items() if (p:=x if w=='fade' else prune(x))} for k,t in G.items()};G={k:t for k,t in G.items() if 'any' in t};C={c for t in G.values() for x in each(t) for c in cs(x)}
    J['trees']=G;J['lines']={str(c):l for c in C if c and (l:=R.curve(T.B,c))};json.dump(J,open(cache+'/sounds.json','w'))
    print(len(G),'of',len(J['files']),'sounds as trees,',sum('mine' in t for t in G.values()),'with a mix for the player,',len(good),'of',len(F),'files,',len(J['lines']),'lines; without:',[k for k in J['files'] if k not in G][:12])
def cs(t):return [t[8]] if not t[0] else [c for x in t[1] for c in cs(x)]
if __name__=='__main__':main(*sys.argv[1:3])
