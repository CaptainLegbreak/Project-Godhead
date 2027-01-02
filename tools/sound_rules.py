"""How loud ESO plays each sound and how it fades with distance: sound_rules.py CACHE/sounds.json content/sounds.json      after export_sounds.py
Both stand in the audio engine's banks: every node of a tree may add a volume, and the nearest one that names a curve of distance decides it.
Adds to sounds.json "gain" (decibels, all volumes from the file up to the last bus) and "fade" ([metres, share of the loudness, kind of line] ...; a sound without
one is equally loud everywhere). What the engine changes while playing (a volume tied to a game value) is not in it."""
import sys,os,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from export_sounds import *
def node(K,i):
    """(bus, parent, {number of a setting: its four bytes}) of a node; setting 0 and 6 are volumes, 70 the curve of distance"""
    t,b=K.of[i]
    if t in(7,8) and t==8:bus,par,o=0,U(b,0),4
    else:
        o=14 if t==2 else 0;n=b[o+1];o+=2+(1+7*n if n else 0);n=b[o+1];o+=2+6*n+1;bus,par=U(b,o),U(b,o+4);o+=9
    n=b[o];return bus,par,{k:b[o+1+n+4*j:o+5+n+4*j] for j,k in enumerate(b[o+1:o+1+n])}
def curve(K,i):
    """loudness against distance: the first list of points kept as decibels"""
    b=K.of[i][1]
    for o in range(4,len(b)-15):
        n=struct.unpack_from('<H',b,o+1)[0]
        if b[o]==2 and 1<n<20 and o+3+12*n<=len(b):
            q=[struct.unpack_from('<ffI',b,o+3+12*j) for j in range(n)]
            if q[0][0]==0 and all(x[2]<10 for x in q) and all(q[j][0]<=q[j+1][0] for j in range(n-1)):return [[round(d,2),round(max(0.0,1+v),4),k] for d,v,k in q]
def way(K,i):
    """(decibels, curve) for a file's node"""
    v=0.0;far=None;bus=0;seen=set()
    while i in K.of and i not in seen:
        seen.add(i)
        try:b,par,p=node(K,i)
        except(IndexError,struct.error):break
        for k in(0,6,5):
            if k in p and len(p[k])==4:
                f=struct.unpack('<f',p[k])[0]
                if -50<f<25:v+=f   # lower: silent until the game turns it up
        if far is None and 70 in p and K.of.get(U(p[70],0),(0,))[0]==14:far=U(p[70],0)
        bus=bus or b;i=par if par in K.of else bus;bus=0 if i==bus else bus
    return v,far
def main(book,basics):
    B=[]
    for base,mnf in((depot.D+'/eso',''),(GAME+'/vo_en/esoaudioen',GAME+'/vo_en/esoaudioen.mnf')):
        k,r=index(mnf) if mnf else depot.index();hi=(k>>np.uint64(32)).astype(np.int64)
        for i in np.nonzero(np.isin(hi,[0x20000002,0x20000008,0x20000028]))[0]:
            d=read(base,r[i])
            if d[:4]==b'BKHD':B.append(d)
    K=Banks(B);J=json.load(open(book));own=json.load(open(basics));G={};F={}
    def under(i,deep=0):return [i] if K.of[i][0]==2 else [x for c in K.below[i] for x in under(c,deep+1)] if deep<9 else []
    def nodes(h):return {x for i in K.at.get(h,()) for x in under(i)}
    for key,files in J['files'].items():
        N=set.intersection(*[nodes(number(x)) for x in own[key].split('&')]) if key in own else nodes(int(key,16));N=[x for x in N if U(K.of[x][1],5) in files]
        if not N and key in own:N=[x for q in own[key].split('&') for x in nodes(number(q)) if U(K.of[x][1],5) in files]
        W=[way(K,x) for x in N]
        if not W:continue
        G[key]=round(sorted(v for v,_ in W)[len(W)//2],1);c=collections.Counter(f for _,f in W).most_common(1)[0][0]
        if c:F[key]=curve(K,c)
    J['gain']=G;J['fade']={k:v for k,v in F.items() if v};json.dump(J,open(book,'w'));print(len(G),'of',len(J['files']),'sounds;',len(J['fade']),'fade with distance');return J
if __name__=='__main__':main(*sys.argv[1:3])
