"""Where NPCs stand, from UESP's log of player sightings.
usage: crowd_spots.py LOCATIONS.csv MAP maps.json zones.json ZONE WALK.bin OUT.json
LOCATIONS.csv is the file a person downloads from the UESP log viewer (record=location, filter=zone, format=csv).
Each row is where a player stood when an NPC was under their crosshair, 0..1 on the zone map, so an NPC is where
sightings gather. Checked on eight people whose spots were recorded in 3D: 1 to 3.5 m off.
MAP, ZONE: name and zone number of the zone map in table 72 (see map_scale.py). WALK.bin: main.gd --bake=1 --from=... --out=...
OUT: {name: {"npc": uesp id, "seen": n, "spots": [[x, y, z, weight], ...]}}, strongest first; spots nobody can walk to have y null."""
import csv,json,math,struct,sys,collections
import numpy as np
def gather(P,w,rad,n=60,frac=.04):
    """Strongest gatherings of weighted points, each at least 1.8 radii from the ones before."""
    out=[];first=None;P=P.copy();w=w.copy()
    while len(out)<n and len(P):
        cnt=collections.Counter()
        for k,v in zip(map(tuple,np.floor(P/(rad/2)).astype(int)),w):cnt[k]+=v
        ctr=(np.array(cnt.most_common(1)[0][0])+.5)*rad/2
        for _ in range(6):
            s=np.hypot(*(P-ctr).T)<rad
            if not s.any():break
            ctr=(P[s]*w[s,None]).sum(0)/w[s].sum()
        m=float(w[s].sum()) if s.any() else 0
        first=first or m
        if m<=0 or m<first*frac:break
        out.append((float(ctr[0]),float(ctr[1]),m));k=np.hypot(*(P-ctr).T)>=rad*1.8;P,w=P[k],w[k]
    return out
def walk(path):
    b=open(path,'rb').read();return {(x,z):y/10 for x,z,y in struct.iter_unpack('<hhi',b[4:])}
def ground(C,x,z,r=5):
    best=None
    for i in range(-r,r+1):
        for j in range(-r,r+1):
            c=(math.floor(x)+i,math.floor(z)+j)
            if c in C and (best is None or i*i+j*j<best[0]):best=(i*i+j*j,c)
    return best and (best[1][0]+.5,C[best[1]],best[1][1]+.5)
def main(src,mp,maps,zones,zone,nav,out):
    w,h,l,t=json.load(open(maps))[mp][1];_,f,ox,oy=json.load(open(zones))[zone][:4];C=walk(nav);D=collections.defaultdict(list)
    for r in csv.DictReader(open(src,encoding='utf8')):
        if r['type']=='npc' and r['name'] and r['rawX']:D[r['name'],int(r['npcId'])].append(((l-ox+float(r['rawX'])*w)/f/100,(t-oy+float(r['rawY'])*h)/f/100,math.sqrt(int(r['count'] or 1))))
    O={}
    for (n,i),v in sorted(D.items(),key=lambda q:len(q[1])):  # the commonest wins a shared name
        a=np.array(v);S=[]
        for x,z,m in gather(a[:,:2],a[:,2],4 if len(v)<1500 else 8):
            g=ground(C,x,z);S.append([round(g[0],1),round(g[1],1),round(g[2],1),round(m,1)] if g else [round(x,1),None,round(z,1),round(m,1)])
        O[n]=dict(npc=i,seen=len(v),spots=S)
    json.dump(O,open(out,'w'));print(len(O),'names,',sum(len(o['spots']) for o in O.values()),'spots,',sum(s[1] is not None for o in O.values() for s in o['spots']),'on walkable ground')
if __name__=='__main__':main(*sys.argv[1:8])
