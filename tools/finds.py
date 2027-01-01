"""Things to find in one world: skyshards, books and gathering nodes.
usage: finds.py TABLES.pkl LANG.pkl SPOTS.json WORLD_DIR content/N.json        SPOTS: from find_spots.py; WORLD_DIR: cache/N
Adds "finds" to the content file (places and numbers only) and writes WORLD_DIR/finds.json: ESO's names, items, models and book texts. Keep that local.
A shelf is a place with several different books beside a bookcase; the others are single books. Pages people read out of their own bag are left out."""
import sys,json,os,math,struct,collections
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import local_quests as l
from crowd_spots import walk,ground
u=lambda b,o:int.from_bytes(b[o:o+4],'big')
WORN,ABOUT,TITLE,BODY=242841733,228378404,51188213,21337012
# the first tier of each material, as numbers of the item and of the thing in the world; every plant and rune can come up at any plant or rune spot.
# Mushrooms carry no name in the world's own list, so their models are given here (CFT_VEG_BlueEntolomaCap001 and so on)
MUSH={30148:63119,30149:63152,30151:182349,30152:182351,30153:182353,30154:182355,30155:182357,30156:182359}
NODE={'ore':[(808,17528)],'cloth':[(812,17570)],'wood':[(802,17556)],'water':[(883,17640)],
 'plant':[(i,None) for i in(*range(30148,30150),*range(30151,30157),30157,30158,30159,30160,30161,30162,30163,30164)],
 'rune':[(45855,17637),(45850,18506),(45831,17636),(45832,17636),(45833,17636)]}
def model(B,i):
    b=B.T[23].get(i)
    if not b:return 0
    m=u(b,115+4*(u(b,26)+u(b,30+4*u(b,26)))+4);m=B.T[84].get(m);return u(m,25) if m else 0
def medium(b):
    """what a book is written on: 1 paper 2 skin 3 rubbing 4 letter 5 note 6 scroll 7 stone 8 metal"""
    o=29
    for _ in range(2):o+=4+4*u(b,o)
    return u(b,o)
def pages(B):
    """table 505: what each kind of book looks like open: its picture, one page or two, where the words go, their colour and shadow (0-1)"""
    out={}
    for i,b in B.T[505].items():
        art,n,w,h,y,left,right=struct.unpack_from('>IBHHhhh',b,25);o=40;size=[];face=[]
        for _ in range(4):k=struct.unpack_from('>H',b,o)[0];face.append(b[o+4:o+2+k-1].decode());size.append(struct.unpack_from('>H',b,o+2+k)[0]);shade=u(b,o+4+k);o+=8+k
        out[i]={'art':art,'pages':n,'w':w,'h':h,'y':y,'left':left,'right':right,'face':face[0],'title':size[0],'body':size[2],'shadow':shade,'ink':[round(v,3) for v in struct.unpack_from('<4f',b,o+4)]}
    return out
def main(tables,lang,spots,world,content):
    B=l.Book(tables,lang);S=json.load(open(spots));W=json.load(open(world+'/world.json'));ids=[m['id'] for m in W['models']];mesh=[m['surfaces'][0]['mesh'] for m in W['models']]
    O=[o for o in struct.iter_unpack('<7f',open(world+'/objects.f32','rb').read())];cases=[o for o in O if 'ookcase' in mesh[int(o[0])]]
    title={}
    for (i,k),v in sorted(B.L[TITLE].items(),reverse=True):
        if k==0 and (i,0) in B.L[BODY]:title[v.split('^')[0]]=i
    names=collections.defaultdict(list)
    for (i,k),v in B.L[l.OBJ].items():
        if k==0 and i in B.T[23]:names[v.split('^')[0].lower()].append(i)
    F=collections.defaultdict(list);out={'items':{},'nodes':{},'books':{},'pages':pages(B),'skyshard':model(B,10798)}
    H=open(world+'/heights.f32','rb').read();side=round((len(H)//4)**.5)
    land=lambda s:round(struct.unpack_from('<f',H,4*(int(s[2]*(side-1)/int(W['height']))*side+int(s[0]*(side-1)/int(W['width']))))[0],1)
    here=lambda s:s[1] if s[1] is not None else s[4] if s[4] is not None else land(s)
    global WATER,SEA;WATER=W.get('sea_level') or WATER;SEA=WATER-.5
    sea=flooded(struct.unpack(f'<{side*side}f',H),side);in_sea=lambda s:int(s[2]*(side-1)/int(W['height']))*side+int(s[0]*(side-1)/int(W['width'])) in sea
    every=collections.Counter()
    for s in S['book']:
        for i,k in s[5]:every[i]+=k
    for s in S['skyshard']:
        if s[4] is None or s[1]>150:F['skyshard'].append([s[0],s[1],s[2]])         # the one inside the mine was moved out in front of it
    for s in S['book']:
        real=[(title[i],n) for i,n in s[5] if i in title and not i.startswith(('Crafting Motif','Racial Motif','Anthology','Good Travels'))]
        near=[(math.hypot(o[1]-s[0],o[3]-s[2]),o) for o in cases if any(y is not None and abs(o[2]-y)<4 for y in(s[1],s[4]))]
        near=min(near,default=(99,None),key=lambda q:q[0])
        if len(real)>=3 and near[0]<5:
            o=near[1];F['shelf'].append([round(o[1],1),round(o[2],1),round(o[3],1)])
        for i,n in real:
            t=B.name(TITLE,i)       # a book of its own: found only here, and it exists as a thing in the world
            if n>=2 and (len(real)<=2 or t in ONE or every[t]==n and t.lower() in names):
                F['book'].append([s[0],s[4] if s[4] is not None else here(s),s[2],i])
        for i,_ in real:
            if (i,0) in B.L[BODY]:out['books'][i]={'title':B.name(TITLE,i),'text':B.L[BODY][(i,0)].replace('\r',''),'medium':medium(B.T[151][i]),'model':next((m for q in names[B.name(TITLE,i).lower()] if (m:=model(B,q))),14989)}
    for k,v in NODE.items():
        F[k]=[[s[0],here(s),s[2]] for s in S[k] if here(s) is not None and not(s[4] is None and here(s)<SEA and in_sea(s))];out['nodes'][k]=[]
        for item,thing in v:
            n=B.name(WORN,item);thing=thing or next((q for q in names[n.lower()]+names['lush '+n.lower()] if model(B,q)),0)
            out['items'][f'eso{item}']={'name':n[:1].upper()+n[1:],'kind':'material','value':1,'text':B.text(ABOUT,item)}
            out['nodes'][k].append({'item':f'eso{item}','name':B.name(l.OBJ,thing).replace('Lush ','').replace('Rich ','') if thing else n,'model':MUSH.get(item) or (model(B,thing) if thing else 0)})
    F['fish'],out['nodes']['fish']=holes(S['fish'],H,side,W,walk(world+'/nav.bin')),[{'name':B.name(l.OBJ,37360),'model':model(B,37360),'bait':{'loot_worms_saltwater_bait':'loot_longfin','loot_chub_saltwater_bait':'loot_dhufish'}}]    # all of Bleakrock's water is salt; baits from eso-hub's table
    F['trove'],out['nodes']['trove']=[[s[0],here(s),s[2]] for s in S['trove']],[{'name':B.name(l.OBJ,20089),'model':model(B,20089)}]
    boxes=[[s[0],here(s),s[2]] for s in S['safebox']];out['safebox']=model(B,18832)
    json.dump(out,open(world+'/finds.json','w',encoding='utf8'),ensure_ascii=False,indent=1)
    t=open(content,encoding='utf8').read();i=t.find(' "finds": ')
    if i>0:t=t[:i]+t[t.index('\n',i)+1:]
    i=t.find(' "safeboxes": ')
    if i>0:t=t[:i]+t[t.index('\n',i)+1:]
    j=t.index(' "npcs":');t=t[:j]+' "finds": '+json.dumps(F)+',\n "safeboxes": '+json.dumps(boxes)+',\n'+t[j:];json.loads(t);open(content,'w',encoding='utf8').write(t)
    print({k:len(v) for k,v in F.items()},len(out['books']),'books');print({k:[(q['name'],q['model']) for q in v] for k,v in out['nodes'].items()},out['skyshard'])
def flooded(h,side):
    """Terrain points under the sea: below its level and joined to the edge of the world. Hollows it does not reach are dry (GameWorld._drain does the same)."""
    out={k for i in range(side) for k in(i,(side-1)*side+i,i*side,i*side+side-1) if h[k]<WATER};todo=list(out)
    while todo:
        k=todo.pop();x=k%side
        for n in(k-side,k+side,k-1 if x else -1,k+1 if x<side-1 else -1):
            if 0<=n<side*side and n not in out and h[n]<WATER:out.add(n);todo.append(n)
    return out
def holes(spots,H,side,W,floor):
    """The log has where anglers stood. Spots around one hole are put together, and the hole goes into water at least 0.6 m deep, a cast away from them all.
    One that cannot be reached from dry land is left out."""
    high=lambda x,z:struct.unpack_from('<f',H,4*(min(side-1,max(0,int(z*(side-1)/W['height'])))*side+min(side-1,max(0,int(x*(side-1)/W['width'])))))[0];left=sorted(spots,key=lambda s:-s[3]);out=[]
    while left:
        a=left[0];near=[s for s in left if math.hypot(s[0]-a[0],s[2]-a[2])<11];left=[s for s in left if s not in near];n=sum(s[3] for s in near)
        if n<4:continue
        cx,cz=(sum(s[k]*s[3] for s in near)/n for k in(0,2));best=None
        for r in range(0,21):
            for k in range(24 if r else 1):
                x,z=cx+r*math.sin(k*math.tau/24),cz+r*math.cos(k*math.tau/24);d=[math.hypot(s[0]-x,s[2]-z) for s in near]
                if max(high(x+i,z+j) for i in(-1.5,0,1.5) for j in(-1.5,0,1.5))>WATER-.6 or min(d)<3 and r<20:continue
                v=sum(abs(q-6)*s[3] for q,s in zip(d,near))/n
                if best is None or v<best[0]:best=(v,x,z,max(d))
        dry=best and any((g:=ground(floor,best[1]+r*math.sin(k*math.tau/16),best[2]+r*math.cos(k*math.tau/16),1)) and WATER-.5<g[1]<WATER+10 for r in range(0,11,2) for k in range(16))
        if best and not dry:continue
        if best and best[3]<19 and all(math.hypot(best[1]-o[0],best[2]-o[2])>9 for o in out):out.append([round(best[1],1),WATER,round(best[2],1)])
        elif not best or best[3]>=19:print('  no water by',a[:4],best)
    return out
WATER=100.0      # or what the world says
SEA=99.5         # Bleakrock's water stands about a metre higher; nobody gathers below it
ONE={'Contract Scroll','Dark Ministrations'}
if __name__=='__main__':main(*sys.argv[1:6])
