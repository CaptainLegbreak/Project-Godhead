"""Item pictures for the bag, from your own install.  usage: export_icons.py CACHE/ui [WORLD_DIR ...]
Every item of a world's loot.json and quests.json gets its own picture. Those of content/items.json have no number, so LIKE names them.
With skills.json (tools/skills.py) among the folders, every skill gets its picture too, as s<number>.dds."""
import sys;OUT,*WORLDS=sys.argv[1:];sys.argv=['x','0','x']
from export_world import *
from export_ui import rgba
import glob,json,os,struct
LIKE=dict(lockpick=30357,heal=62971,vigor=75364,simplebait=42877)
if __name__=='__main__':
    T,T88=table(4),table(88);os.makedirs(OUT+'/icons',exist_ok=True);u=lambda b,o:int.from_bytes(b[o:o+4],'big');n=0
    want={k:(i,0) for k,i in LIKE.items()}
    for w in WORLDS:
        for f in glob.glob(w+'/loot.json')+glob.glob(w+'/quests.json'):
            for k,v in json.load(open(f,encoding='utf8')).get('items',{}).items():want[k]=(v.get('picture',0),v.get('look',0))
    for k,(i,look) in want.items():
        b=T.get(i);tries=[u(b,141),u(b,len(b)-92),u(b,len(b)-91)] if b else []     # its place depends on the length of the record
        if look in T88:                                 # things people wear have the picture with their looks
            b=T88[look];o=25
            for _ in range(3):o+=4+55*u(b,o)
            tries.append(u(b,o+10))
        for a in tries:
            try:d=decode(row(a));j=d.find(b'DDS ',0,64);assert j>=0;open(f'{OUT}/icons/{k}.dds','wb').write(rgba(d[j:]));n+=1;break
            except Exception:pass
        else:print('no picture for',k,i,look,tries)
    if os.path.exists(OUT+'/icons/heal.dds'):       # no item with a number shows the blue one: the red one with red and blue changed about
        d=bytearray(open(OUT+'/icons/heal.dds','rb').read());d[128::4],d[130::4]=d[130::4],d[128::4];open(OUT+'/icons/spark.dds','wb').write(d)
    for f in (w for w in WORLDS if w.endswith('.json')):    # a skill's record names its picture some 232 bytes before its end: the nearest square one is it
        T0=table(0);done=0
        for i in {j['id'] for l in json.load(open(f,encoding='utf8'))['lines'] for s in l['skills'] for j in [s]+s.get('forms',[])+s.get('more',[])}:
            b=T0.get(i,b'');best=None
            for o in range(max(25,len(b)-420),len(b)-150):
                if best and abs(len(b)-o-232)>=best[0]:continue
                try:d=decode(row(u(b,o)));j=d.find(b'DDS ',0,64);h,w=struct.unpack_from('<II',d,j+12)
                except Exception:continue
                if j>=0 and h==w and h in(64,128):best=(abs(len(b)-o-232),d[j:])
            if best:open(f'{OUT}/icons/s{i}.dds','wb').write(rgba(best[1]));done+=1
        print(done,'skill pictures')
    os.makedirs(OUT+'/books',exist_ok=True)         # the open pages books are read from
    for w in WORLDS:
        if os.path.exists(w+'/finds.json'):
            for k,v in json.load(open(w+'/finds.json',encoding='utf8')).get('pages',{}).items():d=decode(row(v['art']));open(f'{OUT}/books/{k}.dds','wb').write(rgba(d[d.find(b'DDS ',0,64):]))
    print(n,'item pictures')
