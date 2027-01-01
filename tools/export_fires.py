"""The effects that ESO ties to the things standing in a world: flames on torches, candles and hearths, smoke, sparks, drifting snow.
usage: export_fires.py CACHE WORLD ...     writes CACHE/WORLD/effects.json and their pictures into CACHE/fx. Run it after export_world.py.
A model's record (49) names a set of effects (66): one effect for each state the thing can be in; 1 is how it is as long as nobody does
anything to it. The effect (27) is a list of steps, and its steps of kind 3 (29) name a point on the model, how far above it, and the
particles. Those are either the newer kind, which tools/effects.py reads, or, for most of the old world, a file of their own (PSB2).
Such a file holds packed curves first and then one fixed record for every emitter. What the numbers in it mean was read off their values and
checked against the box that each record says its particles stay in: with "rise" as a pull upwards and "drag" as what slows them, the highest
particle ends where the box does, for torches, hearths and sparks alike. Emitters which only bend what is behind them are left out.
Two things are a guess: that the size of the point on the model does not make its effect bigger or smaller, and which way the flags go."""
import sys,os,re,json,struct
A=sys.argv[1:];sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from export_map import *;import effects as E;from export_effects import smaller
MORE={'portal':3709}     # effects that hang on no model in the world: the gate to Oblivion (set 5873, of the object 28963 "Oblivion Portal")
I=lambda d,o:struct.unpack_from('<I',d,o)[0]
def old(d,named):
    """every emitter of a PSB2 file, as effects.py would give it, and a few things more"""
    R=[]
    for m in re.finditer(rb'(?<=\0)([A-Za-z][A-Za-z0-9_ \-]{1,40})\0{200}',d):
        b=m.start();g=lambda o,k=1:[round(v,4) for v in struct.unpack_from(f'<{k}f',d,b+o)]
        if b+2700>len(d) or I(d,b+560)!=0x200 or not 0<I(d,b+564)<300:continue
        n=I(d,b+564);word=lambda o:d[b+o:d.index(b'\0',b+o)].decode('latin1')
        if 'Distortion' in word(832):continue
        W={}
        for o in(1088,1344,1600,1856):
            w=word(o).split()
            if len(w)==2 and re.fullmatch(r'-?[\d.]+',w[1]):W[w[0].lower()]=float(w[1])
        pic=named.get('/art/fx/texture/'+word(2372).replace('\\','/').split('/')[-1].lower())
        uv=[struct.unpack_from('<4f',d,b+2372+288*k+260) for k in range(n)];f=I(d,b+376);hi,lo=g(380,3),g(456,3)
        if not lo[1] and not lo[2]:hi,lo=[hi[0]]*3,[lo[0]]*3      # the same size all its life; what stands in the other fields then is always 4 and 0.01
        if not pic:print('no picture',word(2372));continue
        e=dict(pic=pic,life=g(360,2),speed=g(368,2),size=[v for k in range(3) for v in(hi[k],lo[k])]+g(392),rate=g(476)[0],burst=0,shape=d[b+504],room=g(484,3),
            colour=[g(288+16*k,4) for k in range(4)],when=g(352,2),tint=g(440,4),add=I(d,b+540)==6,drag=min(0,g(404)[0]),rise=g(480)[0],spin=g(400)[0],wide=g(408,2),
            bright=W.get('brightness',1),lit=[W.get('diffuselighting',0),W.get('sunlighting',0)],soft=W.get('softalphadepth',0),turned=f>>16&7,turn=[g(696+16*k,3) for k in range(3)],up=g(744,3),stir=g(760)[0],start=g(424)[0],spin_least=g(396)[0])
        if n>1:
            grid=[max(1,round(1/max(1e-3,abs(uv[0][k+2]-uv[0][k])))) for k in(0,1)]
            e|=dict(fps=g(536)[0] if f&6 else 0,frames=n,grid=grid,first=round(uv[0][0]*grid[0])+grid[0]*round(uv[0][1]*grid[1]),once=not f&4)
        elif [round(v,2) for v in uv[0]]!=[0,0,1,1] and uv[0][2]>uv[0][0]:e['part']=[round(v,4) for v in uv[0]]     # only a corner of the picture
        R.append(e)
    return R
def main(cache,worlds):
    M,S,T=table(49),table(66),{t:table(t) for t in(27,29,422,423)};named=files();u=E.u;most={};P={}
    def particles(j):
        if j in P:return P[j]
        b=T[29].get(j,b'');P[j]=None
        for o in range(118,min(len(b)-8,240)):
            if u(b,o)!=1:continue
            i=u(b,o+4)
            if i in T[422]:
                e=T[422][i];L=[E.emitter(T[423][v]) for v in(u(e,29+4*k) for k in range(u(e,25))) if v in T[423]];L=[x for x in L if x]
            elif i>20000 and row(i) is not None and (d:=decode(row(i)))[:4]==b'PSB2':L=old(d,named)
            else:continue
            nm=[m[1].decode() for m in re.finditer(rb'\0[\x04-\x20]([A-Za-z_][A-Za-z0-9_]{3,30})\0',b)]
            P[j]=(nm[0].lower() if nm else 'fx_node',[round(v,3) for v in struct.unpack_from('<3f',b,o-16)],L);break
        return P[j]
    def points(d):
        for mo in GR2(d).root.get('Models') or []:
            return {b['Name'].lower():np.linalg.inv(np.array(b['InverseWorldTransform'],float).reshape(4,4)) for b in(mo.get('Skeleton') or {}).get('Bones') or []}
        return {}
    for q in worlds:
        W=json.load(open(f'{cache}/{q}/world.json'));out={}
        f=f'{cache}/{q}/finds.json';found=[x['model'] for L in json.load(open(f))['nodes'].values() for x in L] if os.path.exists(f) else []
        for m in W['models']+[dict(id=i) for i in sorted(set(found)-{m['id'] for m in W['models']})]:
            b=M.get(m['id']);i=next((v for v in(u(b,o) for o in(33,37,41,45)) if v in S and sets(S[v]).get(1) in T[27]),0) if b else 0
            if not i:continue
            at=None
            for k,j in[(s[0],s[1]) for s in steps(T[27][sets(S[i])[1]])]:
                p=particles(j) if k==3 else None
                if not p or not p[2]:continue
                if at is None:at=points(decode(row(m['id'])))
                t=at.get(p[0]);t=at.get('fx_com') if t is None else t;t=np.eye(4) if t is None else t
                out.setdefault(m['id'],[]).append(dict(at=[round(float(v),3) for v in t[3,:3]+np.array(p[1])],of=j))
        more={n:dict(at=particles(j)[1],of=j) for n,j in MORE.items() if particles(j)}
        now={x['of']:particles(x['of'])[2] for v in list(out.values())+[[x] for x in more.values()] for x in v}
        json.dump(dict(models=out,more=more,effects=now),open(f'{cache}/{q}/effects.json','w'),separators=(',',':'))
        for L in now.values():
            for e in L:most[e['pic']]=max(most.get(e['pic'],0),256 if e.get('frames',1)<2 else 512 if e['frames']<9 else 1024)
        print('world',q,len(out),'kinds of things with effects,',len(now),'effects')
    os.makedirs(cache+'/fx',exist_ok=True);new=0
    for i,w in most.items():
        f=f'{cache}/fx/{i}.dds'
        if os.path.exists(f):continue
        d=decode(row(i)) if row(i) is not None else b'';j=d.find(b'DDS ',0,64)
        if j>=0:open(f,'wb').write(smaller(d[j:],w));new+=1
    print('pictures',len(most),'new',new)
def sets(b):return {u_(b,29+9*k):u_(b,33+9*k) for k in range(min(u_(b,25),12))}
def steps(x):return E.steps({0:{0:b'\0'*100+(1).to_bytes(4,'big')},27:{1:x}},0)
u_=E.u
if __name__=='__main__':main(A[0],[int(v) for v in A[1:]])
