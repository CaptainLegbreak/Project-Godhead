"""ESO's own skill effects for the client, from the operator's tables: which particles a skill lets out, where on the body and when.
usage: effects.py TABLES.pkl LANG.pkl STATS_DIR SKILLS.json FOES.json OUT.json PICTURES.txt SOUNDS.txt      PICTURES.txt: what to give to export_effects.py. Run it again
once the pictures are there (OUT's folder/fx), so that those which only bend the light behind them are left out.
An ability (0) names a sequence (27). Its steps of kind 3 are effects (29): bones and a bundle (422) of emitters (423). Each emitter is one fixed
record: a picture with its frames, how many a second, how long they live, how fast, how big and in what colours over their life. What the fields
mean was read off a thousand of them by their values; effects of the older kind, files of their own, and those with a model instead of a picture
are left out. Bundles, and steps of kind 4 and 37, also name a sound by a number; SOUNDS.txt lists them for export_sounds.py."""
import sys,os,csv,json,re,collections,struct
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import local_quests as l
u=lambda b,o:int.from_bytes(b[o:o+4],'big')
f=lambda b,o,n=1:[round(v,4) for v in struct.unpack_from(f'<{n}f',b,o)]
def steps(T,a):
    """(kind, number, moment, name of the moment, 0 while casting, 1 let go, 2 on whom it is about)"""
    x=T[27].get(u(T[0][a],100));o=38;r=[]
    for _ in range(min(u(x,34),99) if x else 0):
        if o+33>len(x):break
        n=int.from_bytes(x[o+9:o+11],'big');n=n if n<60 else 0
        r.append((x[o],u(x,o+1),x[o+5],x[o+11:o+11+n].decode('latin1').strip('\0'),x[o+13+n]));o+=33+n
    return r
MUTE=0x22c95b54
def sound(b,o):
    h=u(b,o)&0xffffffff;return '' if h in(MUTE,0) or h<1<<20 else f'{h:08x}'
def heard(T,k,i):
    """a step that is only heard"""
    b=T[{4:30,37:383}[k]].get(i);return sound(b,37 if k==4 else len(b)-165) if b else ''
def bundle(T,i):
    b=T[29].get(i)
    if not b:return None
    names=[m[1].decode() for m in re.finditer(rb'\x00[\x04-\x20]([A-Za-z_][A-Za-z0-9_]{3,30})\x00',b)];o=130+sum(map(len,names))
    if u(b,o)!=1 or u(b,o+4) not in T[422]:return None
    e=T[422][u(b,o+4)];return names[:max(1,len(names)//2)] if len(names)>1 else names,[u(e,29+4*k) for k in range(u(e,25))],sound(e,30+4*u(e,25)),f(b,29)[0] or (0 if b[33] else .1),f(b,25)[0]     # seconds: 0 for as long as the skill lasts; and how long after
def emitter(b):
    n,pic=u(b,30),u(b,26)
    if not 0<n<300 or not pic:return None
    P=34+24*n;c=next((o for o in range(P+270,P+300) if all(u(b,o+20*k)==4 for k in range(4))),0)
    if not c:return None
    c-=279;g=lambda r,k=1:f(b,(P if r<200 else c)+r,k)
    uv=[f(b,38+24*k,2)+f(b,50+24*k,2) for k in range(n)];wide=[round(1/max(1e-3,abs(uv[0][k+2]-uv[0][k]))) for k in(0,1)]
    # size: largest and smallest at birth, in between, at the end; when in between is
    e={'pic':pic,'life':g(178)+g(182),'speed':g(186,2),'size':g(203,7),'grows':b[c+202],'rate':g(56)[0],'burst':u(b,P+160),'shape':b[P+172],'room':g(128,3),
       'colour':[f(b,c+283+20*k,4) for k in range(4)],'when':g(359,2),'tint':f(b,c+371,4),'add':b[P+4]==9 or b[P+6]!=0,'drag':g(231)[0],'rise':g(235)[0],'spin':g(259)[0]}
    if n>1:e|={'fps':g(0)[0],'frames':n,'grid':wide}
    elif uv[0]!=[0,0,1,1]:e['part']=uv[0]
    if not 0<e['life'][1]<60 or max(map(abs,e['size'][:6]))>60:return None
    return e
def plain(where):
    """pictures to be seen, not the bluish maps that only bend what is behind them, nor blanks"""
    ok={}
    def look(p):
        if p not in ok:
            q=f'{where}/fx/{p}.dds';ok[p]=True
            if os.path.exists(q):
                from PIL import Image;import numpy as np
                a=np.asarray(Image.open(q).convert('RGBA').resize((64,64))).astype(float);w=a[...,3];s=a[w>40][:,:3] if (w>40).any() else a.reshape(-1,4)[:,:3];m=s.mean(0)
                ok[p]=not(w.mean()>240 or m[2]>170 and 80<m[0]<175 and 80<m[1]<175 and m[2]-max(m[0],m[1])>40)
        return ok[p]
    return look
def main(tables,lang,stats,skills,foes,out,pictures,sounds):
    B=l.Book(tables,lang);T=B.T;S=json.load(open(skills,encoding='utf8'));mine={};E={};full={}
    def find(q):
        if isinstance(q,dict):
            if 'parts' in q and 'cost' in q and 'id' in q:mine[q['id']]=q
            for v in q.values():find(v)
        elif isinstance(q,list):
            for v in q:find(v)
    find(S['lines']);then=collections.defaultdict(list)
    for r in csv.DictReader(open(stats+'/ability_effects.csv',encoding='utf8')):
        for x in r['sets_off'].split():k,j=x.split(':');then[int(r['id'])].append((int(k),int(j)))
    seen_=plain(os.path.dirname(out))
    def put(d,key,b):
        ids=[]
        for i in b[1]:
            if i not in full:full[i]=emitter(T[423][i]) if i in T[423] else None
            if full[i] and seen_(full[i]['pic']):E[i]=full[i];ids.append(i)
        row=[b[0],ids,b[3],b[4],b[2]]
        if (ids or b[2]) and not any(row in r for r in d.values()):d.setdefault(key,[]).append(row)
    def step(k,i):
        if k==3:return bundle(T,i)
        h=heard(T,k,i) if k in(4,37) else '';return ([],[],h,.1,0) if h else None
    def follow(a):
        d={}
        for k,i,at,name,phase in steps(T,a):
            b=step(k,i)
            if b:put(d,'last' if phase==2 or at==9 else 'cast' if phase==0 else 'go',b)
        seen={a};todo=[(j,1) for _,j in then[a]]
        while todo:
            j,deep=todo.pop(0)
            if j in seen or j not in T[0] or deep>3:continue
            seen.add(j);todo+=[(q,deep+1) for _,q in then[j]]
            for k,i,at,name,phase in steps(T,j):
                b=step(k,i)
                if b and len(d.get('hit',[]))+len(d.get('stay',[]))<8:put(d,'stay' if phase==2 or at==9 else 'hit',b)
        return d
    done={a:d for a in mine if (d:=follow(a))}
    for foe in json.load(open(foes,encoding='utf8')).values():
        for a in [m['id'] for m in foe['moves']]+([foe['blow']] if 'blow' in foe else []):
            if a not in done and (d:=follow(a)):done[a]=d
    H=sorted({r[4] for d in done.values() for v in d.values() for r in v if r[4]});open(sounds,'w').write(' '.join(H));print(len(H),'sounds')
    json.dump({'emitters':E,'skills':done},open(out,'w'),separators=(',',':'))
    need=collections.defaultdict(lambda:256)
    for e in E.values():need[e['pic']]=max(need[e['pic']],1024 if 'grid' in e else 256)
    open(pictures,'w').write(' '.join(f'{i}:{n}' for i,n in sorted(need.items())))
    print(len(mine),'skills,',len(done),'with effects,',len(E),'emitters,',len(need),'pictures');print(collections.Counter(k for d in done.values() for k in d))
if __name__=='__main__':main(*sys.argv[1:9])
