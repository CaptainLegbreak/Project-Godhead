"""Everything a player can put on, for dressing while the game runs.  usage: export_wardrobe.py PEOPLE_DIR ITEMS.json ... (loot.json, quests.json)
Writes wardrobe.json/.bin and tex/wear_*.png beside the people. A garment is, per sex: other body parts it needs (a shin that fits a boot), pieces
of its own, and pictures laid over the skin in ESO's own dye. The dye: garment -> table 221 (a list of sets, the first is the lowest material)
-> table 105 (three colours) -> table 81. Points keep their shaping bones, so scripts/tailor.gd can fit them to any race and build."""
import sys,os,json
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from export_person import *
from npc_look import u
STARTER=[3046,3047,3126,3048]           # what export_front.py puts on a new character
def dyes(T,g):
    b=T[88][g];o=25
    for _ in range(3):o+=4+55*u(b,o)
    v=T[221].get(u(b,o+6))
    if v is None or not u(v,25):return None
    s=T[105].get(u(v,29));c=[T[81].get(u(s,25+4*k)) for k in range(3)] if s is not None else []
    return [[round(float(q),3) for q in struct.unpack_from('<3f',x,29)] if x is not None else None for x in c] or None
def main(out,files):
    T={t:table(t) for t in(80,81,88,105,221)};P=parts();want=list(STARTER)
    for f in files:want+=[v['look'] for v in json.load(open(f,encoding='utf8')).get('items',{}).values() if v.get('look') and not v.get('weapon')]
    blob=bytearray();mesh={};names={};G={};PARTS={'M':{},'F':{}};RIGS={x:segs(skeleton(decode(row(RIG[x])))) for x in 'MF'}
    def add(sex,fid,nm):
        k=f'{sex}{fid}'
        if k in mesh or not fid:return k if fid else None
        mesh[k]=[]
        for mn,V,uv,ix,bn,j,w,bi,bw,nn in mesh_data(fid,nm,*RIGS[sex]):
            al=np.array([names.setdefault(n,len(names)) for n in bn] or [0]);o=len(blob)
            blob.extend(V.tobytes()+nn.tobytes()+uv.astype('<f4').tobytes()+bi.astype('<i4').tobytes()+bw.astype('<f4').tobytes()+ix.tobytes()+al[j].astype('<i4').tobytes()+w.astype('<f4').tobytes())
            mesh[k].append([o,len(V),len(ix)])
        return k
    def part(sex,rg,g):
        n=PART[rg];PARTS[sex].setdefault(str(rg),{})[str(g)]=add(sex,P[sex][n].get(g,P[sex][n].get(0)),n)
    for sex in 'MF':
        for rg in BODY:
            if rg!=31:part(sex,rg,0)
    for g in dict.fromkeys(want):
        if g not in T[88]:continue
        E=entries(T[88][g]);c=dyes(T,g) or PLAIN;G[str(g)]={}
        for fi,sex in enumerate('MF'):
            q={'use':{},'mesh':[],'layers':[]}
            for w in E:
                if w[0] in PART and w[2]<5000 and w[2] in P[sex][PART[w[0]]] and w[0]!=14:q['use'][str(w[0])]=w[2];part(sex,w[0],w[2])
                m=w[4+fi] or w[4]
                if m>40000:q['mesh'].append([w[0],add(sex,m,'extra%d'%w[0])])
                t=w[6+fi] or w[6]
                if t in T[80] and w[0] in RECT and w[0]!=28:
                    f=f'wear_{g}_{t}.png';im=layer(u(T[80][t],25),c,u(T[80][t],37));im.save(f'{out}/tex/{f}');split(f'{out}/tex/{f[:-4]}',u(T[80][t],25),u(T[80][t],29),u(T[80][t],33));q['layers'].append([w[0],f,*RECT[w[0]]])
            q['hat']=any(w[0] in(8,42) and (w[4+fi] or w[4])>40000 for w in E);G[str(g)][sex]=q
        print(g,c,'M',G[str(g)]['M']['use'],len(G[str(g)]['M']['mesh']),'pieces',len(G[str(g)]['M']['layers']),'pictures')
    json.dump(dict(starter=STARTER,hem=HEM,bones=list(names),mesh=mesh,parts=PARTS,garments=G),open(out+'/wardrobe.json','w'));open(out+'/wardrobe.bin','wb').write(blob);print(len(G),'garments',len(mesh),'meshes',len(blob)>>20,'MB')
if __name__=='__main__':main(sys.argv[1],sys.argv[2:])
