"""Brings worlds that were exported earlier up to date with export_world.ways (running water, mist, finer bumps, glow), without making their models anew.
Usage: python refresh_looks.py CACHE/WORLD [...]   (ESO_DEPOT as for export_world.py)"""
import sys,os,json
WORLDS=sys.argv[1:];sys.argv=['x','0','x'];sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from export_world import *
seen={}
def of(i):
    """Per surface, in convert's order: what ways() says, and whether the second picture was dropped."""
    if i in seen:return seen[i]
    x=row(i);S=[]
    for me in (GR2(decode(x)).root.get('Meshes') or []) if x is not None else []:
        vd=me['PrimaryVertexData'];tp=me['PrimaryTopology']
        if not vd or not len(vd['Vertices']) or not tp or not(len(tp['Indices16']) or len(tp['Indices'])):continue
        for G in tp['Groups']:
            if int(G['TriCount'][0])<1:continue
            mb=me['MaterialBindings'];mm=int(G['MaterialIndex'][0]);M=(mb[mm] or {}).get('Material') if mm<len(mb) else None;X={};o={}
            if M:
                for mp in M.get('Maps') or []:
                    z=int((((mp or {}).get('Map') or {}).get('Texture') or {}).get('ExtendedData',{}).get('FileIndex',0)) if mp else 0
                    if z:X[mp['Usage']]=z
                o=ways(M.get('ExtendedData') or {},X)
                if 'relief' in o and 'diffuse2' in X:o['diffuse2']=X['diffuse2']
            S.append((str(me['Name']),o))
    seen[i]=S;return S
for d in WORLDS:
    w=json.load(open(d+'/world.json'));n=bad=0;need=set()
    for m in w['models']:
        if not m.get('surfaces'):continue
        try:S=of(int(m['id']))
        except Exception as e:bad+=1;continue
        if [a for a,_ in S]!=[s['mesh'] for s in m['surfaces']]:bad+=1;continue
        for s,(_,o) in zip(m['surfaces'],S):
            if o:s.update(o);n+=1;need|={o[k] for k in('relief','diffuse2') if k in o}
    got=0
    for t in need:
        p=f'{d}/tex/{t}.dds'
        if not os.path.exists(p):
            x=row(t);b=decode(x) if x is not None else None;j=b.find(b'DDS ',0,64) if b else -1
            if j>=0:open(p,'wb').write(holes(b[j:]));got+=1
    open(d+'/world.json.new','w').write(json.dumps(w));os.replace(d+'/world.json.new',d+'/world.json');print(d,n,'surfaces,',got,'pictures,',bad,'models skipped')
