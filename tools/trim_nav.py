"""Keeps creatures out of walls: the grids they walk on (nav, nav_below, nav_above) lose every cell a player can't get to, and gain the ground around homes
that had none. Also writes walk_parts.bin.   usage: trim_nav.py cache/N content/N.json      after --bake=1 and --walkable=1"""
import sys,json,struct,collections,math
def load(p):b=open(p,'rb').read();return {(x,z):y for x,z,y in struct.iter_unpack('<hhi',b[4:])}
def parts(world):
    """walk_parts.bin: for every node of walk.bin the number of the piece of ground it belongs to; pieces are only joined by doors."""
    N=list(struct.iter_unpack('<hhhH',open(world+'/walk.bin','rb').read()));at=collections.defaultdict(list);up=list(range(len(N)))
    for i,(x,z,y,_) in enumerate(N):at[x,z].append(i)
    def top(i):
        while up[i]!=i:up[i]=up[up[i]];i=up[i]
        return i
    for i,(x,z,y,k) in enumerate(N):
        for d,(a,b) in enumerate(((1,0),(-1,0),(0,1),(0,-1))):
            if k>>d&1 and at.get((x+a,z+b)):
                j=min(at[x+a,z+b],key=lambda j:abs(N[j][2]-y))
                if abs(N[j][2]-y)<30:up[top(i)]=top(j)
    open(world+'/walk_parts.bin','wb').write(struct.pack(f'<{len(N)}i',*map(top,range(len(N)))));n=collections.Counter(map(top,range(len(N))));print('  pieces of ground:',n.most_common(9))
def main(world,content,far=40):
    G=collections.defaultdict(list)
    for x,z,y,k in struct.iter_unpack('<hhhH',open(world+'/walk.bin','rb').read()):G[x,z].append((y,k))
    parts(world)
    L={n:load(f'{world}/{n}.bin') for n in('nav','nav_below','nav_above')};had={n:len(c) for n,c in L.items()}
    for n,c in L.items():
        for at in list(c):
            y=min((q[0] for q in G.get(at,())),key=lambda v:abs(v-c[at]),default=None)
            if y is None or abs(y-c[at])>15:del c[at]
    lost=[]
    for s in json.load(open(content,encoding='utf8'))['creatures']:
        x,y,z=s['pos'];at=(math.floor(x),math.floor(z));y=y*10
        def fits(c):return any(abs(c.get((at[0]+i,at[1]+j),1e9)-y)<25 for i in(-1,0,1) for j in(-1,0,1))
        if any(fits(c) for c in L.values()):continue
        start=min(((abs(q[0]-y)+10*math.hypot(i,j),(at[0]+i,at[1]+j),q[0]) for i in range(-3,4) for j in range(-3,4) for q in G.get((at[0]+i,at[1]+j),())),default=None)
        if not start or start[0]>45:lost.append(s['name']);continue
        seen={start[1]:start[2]};todo=[start[1]]
        while todo:
            a=todo.pop();links=next(k for v,k in G[a] if v==seen[a])
            for d,(i,j) in enumerate(((1,0),(-1,0),(0,1),(0,-1))):
                b=(a[0]+i,a[1]+j)
                if links>>d&1 and b not in seen and math.dist(b,at)<far and G.get(b):
                    v=min((q[0] for q in G[b]),key=lambda v:abs(v-seen[a]))
                    if abs(v-seen[a])<9:seen[b]=v;todo.append(b)
        n=max(L,key=lambda n:sum(b not in L[n] or abs(L[n][b]-v)<15 for b,v in seen.items()));print('  ground for',s['name'],s['pos'],len(seen),'cells in',n)
        for b,v in seen.items():L[n].setdefault(b,v)
    for n,c in L.items():open(f'{world}/{n}.bin','wb').write(b'NAV1'+b''.join(struct.pack('<hhi',*k,v) for k,v in sorted(c.items())))
    print({n:f'{had[n]} -> {len(c)}' for n,c in L.items()},'no ground:',lost)
if __name__=='__main__':main(*sys.argv[1:3])
