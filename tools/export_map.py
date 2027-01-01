"""ESO's own maps for the map window (M), from your own install.  usage: export_map.py CACHE WORLD ...   e.g. export_map.py cache 139 140 300
Run export_world.py for a world first. Needs $ESO_DEPOT and $OOZ_LIB like the other tools. Nothing it writes belongs in the repository.

CACHE/WORLD/map.json:
  {"maps": [{"id", "name", "kind": "zone" | "town" | "dungeon", "rect": [x, z, width, depth] in metres of that world, "grid": [across, down], "art": "stonefalls/bleakrock_base"}],
   "pois": [{"id", "name", "pos": [x, z], "icon": "poi_town", "shrine": true for a wayshrine, "quests": what is to be done there}]}
CACHE/ui/maps/ART_N.dds are the squares a map is put together from, CACHE/ui/maps/poi/ the signs of its places.

The depot names its pictures in file 0xffffff (ZOSFT): three groups of compressed blocks, where the last block of the second group
lists (u32 file number, u32 place of the name, u64 hash) and the names stand behind the first byte after everything compressed."""
import sys,os;_a=sys.argv[1:];sys.argv=['x','0','x']
from export_world import *
NAMES=0xffffff;PLACE,MAP=10860933,267200725                 # kinds of text: names of places of interest, names of maps
KIND={2:'town',3:'dungeon'}
u4=lambda b,o:int.from_bytes(b[o:o+4],'big');i4=lambda b,o:struct.unpack_from('>i',b,o)[0]
def files():
    """{name: file number} of everything in the depot that has a name."""
    d=decode(row(NAMES));assert d[:5]==b'ZOSFT';p=0;B=[]
    while (j:=d.find(b'\x78\x9c',p))>=0:
        o=zlib.decompressobj()
        try:B.append(o.decompress(d[j:]));p=len(d)-len(o.unused_data)
        except zlib.error:p=j+2
    t=np.frombuffer(B[5],np.dtype([('i','<u4'),('o','<u4'),('h','<u8')]));s=p+4
    return {d[s+int(q['o']):d.index(b'\0',s+int(q['o']))].decode('latin1').lower():int(q['i']) for q in t}
def ground(w):
    """Where a world lies on ESO's great map: (zone number, scale, x, z). A metre of it is 100 x scale units there."""
    for i,x in table(50).items():
        if u4(x,45)!=w:continue
        for o in range(100,len(x)-20):
            f,=struct.unpack_from('<f',x,o)
            if x[o-1]==1 and x[o:o+4]==x[o+4:o+8] and .02<f<2.5 and 0<abs(i4(x,o+8))<9e6 and abs(i4(x,o+12))<9e6:return i,f,i4(x,o+8),i4(x,o+12)
def maps(zone,f,ox,oz):
    """The map of a zone and the towns and dungeons that have one of their own within it."""
    R=[];main=None;T=table(72)
    for a,y in T.items():
        n=struct.unpack_from('>H',y,25)[0];q=27+n
        if len(y)<q+38:continue
        # grid, width, depth, west, north, zone (none on the map of a part), the map it is a part of, kind
        R.append((a,y[27:q].decode('latin1').lower(),list(y[q+1:q+3]),[i4(y,q+13),i4(y,q+17),i4(y,q+5),i4(y,q+9)],u4(y,q+21),u4(y,q+30),u4(y,q+34),y[q+3]))
    main=next((m for m in R if m[4]==zone and m[7]==2),None) or next((m for m in R if m[4]==zone),None)
    if not main:return []
    put=lambda r:[round(v,2) for v in((r[0]-ox)/100/f,(r[1]-oz)/100/f,r[2]/100/f,r[3]/100/f)]
    return [dict(id=main[0],kind='zone',rect=put(main[3]),grid=main[2],art=main[1])]+[
        dict(id=m[0],kind=KIND[m[6]],rect=put(m[3]),grid=m[2],art=m[1]) for m in R if m[4]==0 and m[5]==main[0] and m[6] in KIND]
def pois(zone,N,V):
    P=[]
    for i,b in table(74).items():
        # the zone stands just behind the pictures: the hollow sign, the full one and, for a wayshrine, the glowing one
        for o in range(46,min(len(b)-20,90)):
            a=V.get(u4(b,o),'');c=V.get(u4(b,o+4),'')
            if a.endswith('_incomplete.dds') and c.endswith('_complete.dds') and '/poi/' in a:
                if zone in(u4(b,k) for k in(o+12,o+16)) and N.get(i):P.append(dict(id=i,name=N[i],quests=[u4(b,46+4*j) for j in range(u4(b,42))],pos=[i4(b,34)/100,i4(b,38)/100],icon=os.path.basename(c)[:-len('_complete.dds')],shrine='wayshrine' in c))
                break
    return sorted(P,key=lambda p:p['id'])
def picture(i,to):
    d=decode(row(i));j=d.find(b'DDS ',0,64)
    if j<0:raise ValueError('not a picture')
    os.makedirs(os.path.dirname(to),exist_ok=True);open(to,'wb').write(d[j:])
def main(out,worlds):
    F=files();V={i:n for n,i in F.items()};N=english(PLACE);M=english(MAP)
    for w in worlds:
        g=ground(w)
        if not g:print(w,'has no place on the great map');continue
        L=[]
        for m in maps(*g):
            m['name']=M.get(m['id'],'');n=m['grid'][0]*m['grid'][1];T=[F.get(f"/art/maps/{m['art']}_{i}.dds") for i in range(n)]
            if not n or None in T:print('  no pictures for',m['art']);continue
            for i,t in enumerate(T):picture(t,f"{out}/ui/maps/{m['art']}_{i}.dds")
            L.append(m)
        P=pois(g[0],N,V)
        for s in {p['icon'] for p in P}:
            for e in('_complete','_incomplete')+(('_glow',) if 'wayshrine' in s else ()):
                t=F.get(f'/esoui/art/icons/poi/{s}{e}.dds')
                if t:picture(t,f'{out}/ui/maps/poi/{s}{e}.dds')
        os.makedirs(f'{out}/{w}',exist_ok=True);json.dump(dict(maps=L,pois=P),open(f'{out}/{w}/map.json','w'),separators=(',',':'))
        print(w,[(m['name'],m['kind']) for m in L],len(P),'places of interest')
if __name__=='__main__':main(_a[0],[int(w) for w in _a[1:]])
