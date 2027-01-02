"""Everything the character creator can change, for putting a player's body together while the game runs (scripts/looks.gd).
usage: export_looks.py CACHE        needs index_models.py; writes CACHE/people/looks.json, looks.bin and looks/*.png

Table 78 race: +26 and +30 a man's and a woman's appearance (table 6) -> +25 body (table 7). These twenty bodies hold what players may choose: 24 hairs,
adornments, head and body markings, 20 colours of hair, skin and eyes, 20 eyebrows, 7 ages, in the order of ESO's own pages. Their sliders and presets stand
with the bodies of the townspeople (npc_look.py ROW), and so do the three heights.
Table 7 body: lists of hair, hair colours, skin colours, adornments, head markings, body markings, eye colours, ages and
eyebrows, in the order of ESO's own SI_CHARACTERAPPEARANCENAME texts; ten numbers, the first three being the smallest, usual and largest height;
the presets for the body and the face: a spot in the triangle, then which sliders there are and where each stands; then six skins, one for
each of the six named builds. Table 175 slider: +25 body or face, +37 which one (SI_CHARACTERSLIDERNAME), +42 the length of a text: base64 of a header and zlib of
  count, 1000000, count x (bone name, three counts, then that many keys of turn (radians), shift and size: where on the slider, x, y, z).
A slider moves, turns and sizes shaping bones in their own space, on top of the race's shape. Colours (table 81) are linear light."""
import sys,os,json,base64,zlib
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from export_person import *
from npc_look import Looks,Dye,ROW,u
from export_wardrobe import dyes
POSES={'body':('Muscular','Fat','Thin','Athletic','Stocky','Average'),'face':('Handsome','Soft','Angular','Rugged','Average')}
SKINS=('Muscular','Athletic','Thin','Average','Fat','Stocky')   # the order of the named poses, and so, we take it, of the six skins
KEY={1:'Breton',2:'Redguard',3:'Orc',4:'Dunmer',5:'Nord',6:'Argonian',7:'Altmer',8:'Bosmer',9:'Khajiit',10:'Imperial'}
def srgb(c):return [round(float(12.92*v if v<=.0031308 else 1.055*v**(1/2.4)-.055),4) for v in c] if c else None
def slider(y):
    n=u(y,42);b=base64.b64decode(y[46:46+n]);b=zlib.decompressobj().decompress(b[b.find(b'\x78\x9c'):]) if n else b'\0'*8
    c,=struct.unpack_from('<I',b);o=8;R=[]
    for _ in range(c):
        q,=struct.unpack_from('<I',b,o);nm=b[o+4:o+4+q].decode();o+=4+q;k=struct.unpack_from('<3I',b,o);o+=12;K=[]
        for m in k:K.append([[round(v,5) for v in struct.unpack_from('<4f',b,o+16*j)] for j in range(m)]);o+=16*m
        if nm:R.append([nm]+K)
    return dict(name=u(y,37),bones=R,start=round(struct.unpack_from('<f',y,46+n+1)[0],3) if len(y)>=46+n+5 else .5)
def body(y):
    """the part of the record after the lists"""
    o=25
    for w in(1,3,1,1,1,1,1,1,1,2,1,1,1):o+=4+u(y,o)*(4*w+1)
    n=u(y,o);high=[round(struct.unpack_from('<f',y,o+4+16*i)[0],3) for i in range(n)][:3];o+=4+16*n;P=[]
    for _ in range(2):
        n=u(y,o);o+=4;L=[]
        for _ in range(n):
            k,a,b=u(y,o),*struct.unpack_from('<2f',y,o+4);o+=12;c=u(y,o);ids=[u(y,o+4+4*i) for i in range(c)];o+=4+4*c;c=u(y,o);v=[round(x,3) for x in struct.unpack_from(f'<{c}f',y,o+4)];o+=4+4*c;L.append((k,a,b,ids,v))
        P.append(L)
    while not(u(y,o)==6 and u(y,o+28)==6):o+=1
    return high,P,[u(y,o+4+4*i) for i in range(6)]
def spot(kind,k,a,b):
    """a preset's place in the big triangle, as shares of its first two corners"""
    at=dict(Muscular=(1,0),Fat=(0,1),Thin=(0,0),Athletic=(.5,0),Stocky=(.5,.5),Average=(0,.5)) if kind=='body' else dict(Handsome=(1,0),Soft=(0,1),Angular=(0,0),Rugged=(0,.5),Average=(1/3,1/3))
    c=(BODY_TRI if kind=='body' else FACE_TRI)[k%4];return [round(float(a*at[c[0]][i]+b*at[c[1]][i]+(1-a-b)*at[c[2]][i]),4) for i in(0,1)]
def sort_out(out,garb):
    """Marks the layers that shade the skin instead of covering it: undyed pictures around middle grey (wrinkles, scars, dirt), which
    multiply by twice themselves. Masks that are all black say nothing and go; pictures of the whole sheet lie at its corner."""
    look={}
    def see(f):
        if f not in look:
            im=Image.open(f'{out}/looks/{f}.png').convert('RGBA');a=np.array(im);r=a[::2,::2,:3].reshape(-1,3).astype('f4');look[f]=im.size,np.median(r,0),float(r.std(0).max()),int(a[...,:3].max())
        return look[f]
    for q in garb.values():
        for x in 'MF':
            for l in q.get(x,{}).get('layers',[]):
                size,mid,rough,_=see(l[1])
                if l[2] and see(l[2])[3]<40:l[2]=0
                if size==(1024,512):l[3:5]=0,0
                l[5:]=[int(l[0] in(28,31) and not any(q['dye']) and 95<mid.min() and mid.max()<150 and rough<25)]
def main(cache):
    out=cache+'/people';os.makedirs(out+'/looks',exist_ok=True);T={t:table(t) for t in(6,7,78,79,80,81,88,105,175,221)};K=Looks(table);P=parts();blob=bytearray();names={};mesh={};garb={};saved={};used=set();races={}
    RIGS={x:(segs(skeleton(decode(row(RIG[x]))))) for x in 'MF'};BN={x:[b['name'] for b in skeleton(decode(row(RIG[x])))] for x in 'MF'};skull={}
    def pic(f):
        if f not in saved:
            try:
                if not os.path.exists(f'{out}/looks/{f}.png'):dds(f).save(f'{out}/looks/{f}.png',compress_level=1)
                saved[f]=f
            except Exception as e:print('no picture',f,e);saved[f]=0
        return saved[f]
    def add(sex,fid,nm,kind=''):
        k=f'{sex}{fid}{kind}'
        if k in mesh:return k
        mesh[k]=[];W,I,C=RIGS[sex]
        for mn,V,uv,ix,bn,j,w,bi,bw,nn in mesh_data(fid,nm,W,I,C):
            if nm=='Head':skull[sex,fid]=outside(V,ix)
            if kind=='hair':
                f_=np.array([re.search('brow|cheek|jaw|lip|lid|nose|eye|squint',n,re.I) is not None for n in BN[sex]]);bi=np.where(f_[bi],I['mshBn_head'],bi)
            if kind in('hair','beard') and skull.get((sex,P[sex]['Head'][0])):ix=outward(V,ix,*skull[sex,P[sex]['Head'][0]])
            al=np.array([names.setdefault(n,len(names)) for n in bn] or [0]);o=len(blob);used.update(bn)
            blob.extend(V.tobytes()+nn.tobytes()+uv.astype('<f4').tobytes()+bi.astype('<i4').tobytes()+bw.astype('<f4').tobytes()+ix.tobytes()+al[j].astype('<i4').tobytes()+w.astype('<f4').tobytes());mesh[k].append([o,len(V),len(ix)])
        return k
    def wear(g,sex):
        q=garb.setdefault(str(g),{'dye':[srgb(c) for c in dyes(T,g) or []],'dull':[c and c.more for c in dyes(T,g) or []]});fi='MF'.index(sex)
        if sex in q:return
        q[sex]=dict(mesh=[],layers=[])
        for w in entries(T[88][g]):
            m=w[4+fi] or w[4];t=w[6+fi] or w[6]
            if m>40000:
                try:q[sex]['mesh'].append([w[0],add(sex,m,'extra%d'%w[0],'hair' if w[0] in(6,60) else 'beard' if w[0]==58 else '')])
                except Exception as e:print('no model',g,m,e)
            if t in T[80] and w[0] in RECT:
                f=pic(u(T[80][t],25));k=u(T[80][t],37)
                if f and w[0]!=28:split(f'{out}/looks/{f}',f,u(T[80][t],29),u(T[80][t],33))
                if f:q[sex]['layers'].append([w[0],f,pic(k) if k else 0,*RECT[w[0]]])
    for sex in 'MF':add(sex,P[sex]['Head'][0],'Head')
    SL={}
    for t,(race,sex) in ROW.items():
        if race=='Skeleton':continue
        high,pre,_=body(T[7][t]);mine=u(T[6][u(T[78][next(i for i,k in KEY.items() if k==race)],26+4*'MF'.index(sex))],25);L,_,_=K.body(mine);skins=body(T[7][mine])[2];folk=K.body(t)[0];one=lambda l:[e[0] for e in l];R=dict(heights=high,skins=[])
        for s in skins:R['skins'].append(pic(u(T[79][s],25)));bare(f"{out}/looks/{R['skins'][-1]}",*(u(T[79][s],q) for q in(25,29,33)));R.setdefault('skin_masks',[]).append(pic(u(T[79][s],37)) if u(T[79][s],37) else 0)
        for nm,li in(('hair',0),('adornment',3),('head',7),('body',8),('age',10),('brow',11)):
            R[nm]=[];
            for g in one(L[li]):
                if g and g not in T[88]:continue
                if g:wear(g,sex)
                if not g or not (garb[str(g)][sex]['mesh'] or garb[str(g)][sex]['layers']):g=0
                R[nm].append(g)
        for nm,li in(('skin',2),('eye',9)):
            R[nm]=[]
            for g in one(L[li]):
                c=srgb(K.colour(g))
                if c:R[nm].append(c);R.setdefault(nm+'_dull',[]).append(K.colour(g).more)
        R['tint']=[];R['tint_dull']=[]
        for e in L[1]:
            c=[srgb(K.colour(q)) for q in e]
            if c[0]:R['tint'].append(c);R['tint_dull'].append([(K.colour(q) or Dye()).more for q in e])
        R['shown']={k:len(R[k]) for k in('hair','adornment','head','body','age','brow','skin','eye','tint')}
        head=3 if race=='Khajiit' else 2 if race=='Argonian' else 0;R['parts']=[add(sex,P[sex]['Head'][head],'Head')]
        if head:R['parts'].append(add(sex,P[sex]['Tail'][head],'Tail'))
        if race=='Orc':R['tusks']=add(sex,P[sex]['Tusks'][0],'Tusks')
        for nm,l in zip(('build','face'),pre):
            ids=l[0][3];R[nm]=dict(sliders=ids,presets=[spot('body' if nm=='build' else 'face',k,a,b)+[dict(zip(i,v)).get(q,.5) for q in ids] if i else spot('body' if nm=='build' else 'face',k,a,b) for k,a,b,i,v in l])
            for i in ids:SL[i]=slider(T[175][i])
        races[f'{race.lower()}_{sex.lower()}']=R;print(race,sex,{k:len(v) for k,v in R.items() if isinstance(v,list)},high)
    # the named shapes, only for the bones that something hangs on, and what those hang on
    SHAPES={}
    for sex in 'MF':
        N,pa,Lm,lab=shapes(sex);need=set();B=skeleton(decode(row(RIG[sex])))
        want=used|{b['name'].replace('mshBn','defBn') for b in B}|set(json.load(open(out+'/wardrobe.json'))['bones'])
        for i,n in enumerate(N):
            if n in want:
                while i>=0 and i not in need:need.add(i);i=pa[i]
        keep=sorted(need);at={i:j for j,i in enumerate(keep)};assert all(pa[i]<i for i in keep);poses={'':0};o=len(blob);rows=[Lm[0]]
        for race in {r for r,_ in ROW.values()}-{'Skeleton'}:
            for kind in POSES:
                for p in POSES[kind]:poses[f'{race.lower()} {kind} {p}']=len(rows);rows.append(blend(Lm,lab,race,kind,p,None))
        blob.extend(np.stack(rows)[:,keep][:,:,:,:3].astype('<f4').tobytes())
        face=[int(N[i].startswith(('H_','K_H_','A_H_')) or any(q in N[i] for q in('tusk','teeth','Lip_','earring'))) for i in keep]
        SHAPES[sex]=dict(off=o,bones=[N[i] for i in keep],up=[at.get(pa[i],-1) for i in keep],face=face,poses=poses,rig=[dict(name=b['name'],parent=b['parent'],pos=b['pos'],rot=b['rot'],inv=b['inv'].reshape(-1).tolist()) for b in B])
    old={}  # the four fixed looks there were before, so that characters made with them stay who they are
    if os.path.exists(cache+'/looks.json'):
        def where(l,v,put=None):
            if v in l:return l.index(v)
            if v in(None,0,[]):return 0
            l.append(put or v);return len(l)-1
        for key,s in json.load(open(cache+'/looks.json')).items():
            d=K.look(s['npc'],s['seed']);_,r,x,n=key.split('_');R=races[r+'_'+x];hd=[srgb(c) for c in d['hair_dye'] or [None]*3]
            for g in(d['hair'],s.get('beard'),d['brow']):
                if g and g in T[88]:wear(g,x.upper())
            old[key]=dict(hair=where(R['hair'],d['hair']),tint=where(R['tint'],hd) if hd[0] else 0,skin=where(R['skin'],srgb(d['skin_dye'])),eye=where(R['eye'],srgb(d['eye_dye'])),adornment=where(R['adornment'],s.get('beard') or 0) if x=='m' else 0,brow=where(R['brow'],d['brow']),build=spot('body',*d['build']),face=spot('face',*d['face']))
            for nm,m in(('tint',[(c or Dye()).more for c in d['hair_dye'] or []]),('skin',(d['skin_dye'] or Dye()).more),('eye',(d['eye_dye'] or Dye()).more)):
                if len(R[nm])>len(R[nm+'_dull']):R[nm+'_dull'].append(m)  # where() had to add this one
    sort_out(out,garb);json.dump(dict(bones=list(names),mesh=mesh,garb=garb,races=races,sliders=SL,shapes=SHAPES,old=old,skins=SKINS),open(out+'/looks.json','w'),default=float);open(out+'/looks.bin','wb').write(blob)
    print(len(garb),'things',len(mesh),'models',len(saved),'pictures',len(blob)>>20,'MB')
if __name__=='__main__':main(sys.argv[1])
