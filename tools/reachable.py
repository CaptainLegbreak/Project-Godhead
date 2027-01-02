"""Can a player get to everything? Compares all places of a world with the ground one can really walk on (walk.bin, written by --walkable=1).
usage: reachable.py cache/N content/N.json"""
import sys,json,struct,collections,math
def main(world,content):
    G=collections.defaultdict(list)
    for x,z,y,_ in struct.iter_unpack('<hhhH',open(world+'/walk.bin','rb').read()):G[x,z].append(y/10)
    def off(p,r=9):
        best=99
        for i in range(-r,r+1):
            for j in range(-r,r+1):
                for y in G.get((math.floor(p[0])+i,math.floor(p[2])+j),()):
                    if abs(y-p[1])<3:best=min(best,math.hypot(math.floor(p[0])+i+.5-p[0],math.floor(p[2])+j+.5-p[2]))
        return best
    C=json.load(open(content,encoding='utf8'));P=[]
    for n in C['npcs']:P.append(('person',n['name'],n['pos'],3))
    for c in C['creatures']:P.append(('foe' if c.get('hostile') else 'animal',c['name'],c['pos'],3))
    for k,v in C['finds'].items():
        for q in v:P.append((k,'',q,12 if k=='fish' else 3.5))
    for k in('chests','safeboxes'):
        for q in C.get(k,[]):P.append((k,'',q,3.5))
    for q in json.load(open(world+'/quests.json',encoding='utf8'))['quests']:
        for i,s in enumerate(q['stages']):
            for t in s.get('things',[]):
                a=t.get('at') or t.get('pos');P.append(('quest',f"{q['id']} step {i} {t.get('name','')}",a if len(a)==3 else [a[0],s.get('y',0),a[1]],3.2))
            if 'at' in s:a=s['at'];P.append(('quest',f"{q['id']} step {i}",a if len(a)==3 else [a[0],s.get('y'),a[1]],3.2))
    n=collections.Counter();bad=collections.defaultdict(list)
    for k,name,p,near in P:
        n[k]+=1
        if p[1] is None:
            ys=[y for i in range(-3,4) for j in range(-3,4) for y in G.get((math.floor(p[0])+i,math.floor(p[2])+j),())];ok=bool(ys);d=0
        else:d=off(p,13);ok=d<=near
        if not ok:bad[k].append((name,[round(v,1) if v else v for v in p[:3]],round(d,1)))
    print({k:f'{v-len(bad[k])}/{v}' for k,v in n.items()})
    for k,v in bad.items():print(k);[print('  ',*q) for q in v[:40]]
if __name__=='__main__':main(*sys.argv[1:3])
