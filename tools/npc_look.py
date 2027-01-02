"""What an NPC looks like, read from the depot.  look(npc id) -> race, sex, shape, hair, colours and outfit.
Table 8 NPC (+119 appearance, +251.. look) -> table 6 (+25 body) -> table 7 body: lists of hair, hair colours, skin tones, beards, eyes...
Table 136 look: outfit @59 and 11 picks into those lists. Table 124 outfit: slots of (three dyes, garment options). Table 81: colours.
"""
import struct,re,zlib,numpy as np
u=lambda y,o:struct.unpack_from('>I',y,o)[0]
ROW={61:('Skeleton','M'),1:('Breton','M'),46:('Breton','F'),22:('Altmer','M'),37:('Altmer','F'),23:('Orc','M'),45:('Orc','F'),24:('Dunmer','M'),40:('Dunmer','F'),25:('Nord','M'),41:('Nord','F'),26:('Redguard','M'),42:('Redguard','F'),27:('Bosmer','M'),39:('Bosmer','F'),28:('Khajiit','M'),43:('Khajiit','F'),29:('Argonian','M'),44:('Argonian','F'),425:('Imperial','M'),427:('Imperial','F')}
MARK=bytes.fromhex('000000c80000000004000000001d')  # fixed bytes a little before posture and look
LISTS={0:'hair',1:'hair_colour',2:'skin',3:'beard',9:'eye',10:'age',11:'brow'}
class Dye(list):
    """a colour that also knows what it does to the shine: [how much of the shine's red, green, blue stays, of its glow, sharpness, rim]"""
    more=None
def dye_of(y):
    """table 81: +29 colour, +45 the shine's colour, +57 glow, +61 how sharp, +65 rim. Cloth has no sharpness and a wide rim, leather a little, metal much"""
    if y is None:return None
    v=np.frombuffer(y[29:69],'<f4').astype(float);c=Dye(round(q,3) for q in v[:3]);c.more=[round(float(12.92*q if q<=.0031308 else 1.055*q**(1/2.4)-.055),4) for q in v[4:7]]+[round(q,3) for q in v[7:10]];return c
class Looks:
    def __init__(s,table):
        s.T={t:table(t) for t in(6,7,8,81,88,124,136)};s._b={}
    def body(s,t):
        """the body record's lists; every entry is words + one flag byte"""
        if t in s._b:return s._b[t]
        y=s.T[7][t];o=25;R=[]
        for w in(1,3,1,1,1,1,1,1,1,2,1,1,1):
            n=u(y,o);assert n<200;R.append([tuple(u(y,o+4+i*(4*w+1)+4*j) for j in range(w)) for i in range(n)]);o+=4+n*(4*w+1)
        o+=4+16*u(y,o)
        def presets(o):
            n=u(y,o);o+=4;P=[]
            for _ in range(n):
                k,a,b=u(y,o),*struct.unpack_from('<2f',y,o+4);o+=12
                for _ in range(2):o+=4+4*u(y,o)
                P.append((k,round(a,3),round(b,3)))
            return P,o
        try:B,o=presets(o);F,o=presets(o)
        except Exception:B=F=[]
        s._b[t]=R,B,F;return s._b[t]
    def picks(s,q):
        y=s.T[136].get(q)
        if y is None:return None
        try:
            if y[63-3:63]!=b'\0\0\0' and y[63]>20:return None
            n=y[66] if False else y[63+3];o=67+6*n;R=[]
            for _ in range(11):
                c=u(y,o);o+=4;r=[]
                if c>50:return None
                for _ in range(c):
                    n_=u(y,o+1)
                    if n_>100:return None
                    r+=[u(y,o+5+4*i) for i in range(n_)];o+=17+4*n_
                R.append(r)
            return u(y,59),R
        except (struct.error,IndexError):return None
    def slots(s,t):
        y=s.T[124][t];o=25;S=[]
        while o+16<=len(y) and len(S)<12:
            d=[u(y,o+4*i) for i in range(3)];n=u(y,o+12);o+=16
            if n>80 or o+17*n>len(y):break
            S.append((d,[[u(y,o+17*q+4*i) for i in range(4)] for q in range(n)]));o+=17*n
        return S
    def colour(s,t):
        return dye_of(s.T[81].get(t))
    def look(s,npc,seed=None):
        y=s.T[8].get(npc)
        if y is None or len(y)<280:return None
        n=u(y,26);m=u(y,30+4*n) if n<30 else 99;ap=u(y,119+4*(n+m)) if m<30 else 0  # quests offered and finished come first
        if ap not in s.T[6]:return None
        t7=u(s.T[6][ap],25)
        if t7 not in ROW:return None
        L,B,F=s.body(t7);h=(npc if seed is None else seed)*2654435761>>7&0xffffff
        p=None
        a=y.find(MARK)
        for o in [a+47] if a>0 else range(243,275,4):
            if u(y,o)>500 and u(y,o) in s.T[136]:p=s.picks(u(y,o)) or p
        outfit,R=p or (0,[[]]*11)
        def pick(i,lst,most):
            r=[v for v in R[i] if v<len(lst)];return lst[r[h%len(r)]] if r else (lst[h%min(most,len(lst))] if most and lst else None)
        race,sex=ROW[t7];hc=pick(4,L[1],6);first=lambda e:e[0] if e else 0
        d=dict(npc=npc,race=race,sex=sex,outfit=outfit,known=p is not None,hair=first(pick(2,L[0],8)),beard=first(pick(3,L[3],0)),brow=first(pick(10,L[11],5)),
            hair_dye=[s.colour(q) for q in hc] if hc else None,skin_dye=s.colour(first(pick(5,L[2],3))),eye_dye=s.colour(first(pick(6,L[9],4))),build=pick(0,B,3),face=pick(1,F,16),wear=[])
        for dyes,opt in (s.slots(outfit) if outfit in s.T[124] else []):
            opt=[q for q in opt if q[0] in s.T[88]]
            if opt:g=opt[h%len(opt)];d['wear'].append([g[0],[s.colour(g[1+i] or dyes[i]) for i in range(3)]])
        return d
if __name__=='__main__':
    import sys,os;ids=[int(a) for a in sys.argv[1:]];_a=sys.argv;sys.argv=['x','0','x'];_h=os.path.dirname(os.path.abspath(__file__));exec(open(_h+'/export_world.py').read().split("if __name__")[0]);sys.argv=_a
    K=Looks(table);NN=english(8290981)
    for i in ids:print(NN.get(i),K.look(i))
