"""Doors of one world, from ESO's own table 172.  usage: eso_doors.py TABLES.pkl LANG.pkl WORLD OUTDIR
TABLES, LANG: see eso_tables.py. A door is two places, each with its world, position (cm), facing and name; most rooms and caves lie in the same world as the
land above them, deep under it. Writes OUTDIR/doors.json: [{id, ends: [{pos, yaw, to, in, room}]}], where `to` is what the door says on that side and
`in` is whether that side is a room or cave: its room number (table 92) differs from the one most doors open out of.
Doors into another world are left out and counted. Read by the server (server/eso_world.py) and the client (scripts/things.gd)."""
import sys,json,pickle,struct,collections
TEXT=164009093
def ends(b):
    for o in(33,74):
        w,x,y,z=struct.unpack_from('>4i',b,o);yield w,[round(v/100,2) for v in(x,y,z)],round(struct.unpack_from('<f',b,o+16)[0],1),struct.unpack_from('>I',b,o+29)[0]
def main(tables,lang,world,out):
    T=pickle.load(open(tables,'rb'))[172];L=pickle.load(open(lang,'rb'))[TEXT];D=[];away=0;world=int(world)
    for i,b in sorted(T.items()):
        e=list(ends(b));here=[q[0]==world for q in e]
        if all(here):D.append(dict(id=i,ends=[dict(pos=p,yaw=a,to=L.get((i,k),'').split('^')[0]) for k,(_,p,a,_r) in enumerate(e)],rooms=[q[3] for q in e]))
        elif any(here):away+=1
    out_=collections.Counter(r for d in D for r in d['rooms']).most_common(1)[0][0] if D else 0
    for d in D:
        for e,r in zip(d['ends'],d.pop('rooms')):e['in'],e['room']=r!=out_,r
    json.dump(D,open(out+'/doors.json','w',encoding='utf8'),indent=0,ensure_ascii=False);print(len(D),'doors,',away,'more lead to other worlds:',', '.join(sorted({e['to'] for d in D for e in d['ends']})))
if __name__=='__main__':main(*sys.argv[1:])
