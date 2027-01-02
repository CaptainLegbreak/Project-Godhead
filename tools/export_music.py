"""ESO's own music for the lands that are here: export_music.py CACHE        Writes CACHE/music/NUMBER.ogg and CACHE/music.json.
Needs ffmpeg and, in $WW2OGG, the folder of a built ww2ogg (github.com/hcs64/ww2ogg).

ESO's list of names (file 3, see export_sounds.py words) has for every land the pieces for exploring and for fights: _Z_BLEAKROCK_AMBIENCES, _COMBATS,
and FANFARES_BLEAKROCK. Its music rules are in the bank 18 of the voice archive: one tree (type 12) leads from a piece's name to a list (type 13) of
parts (type 10), a part has tracks that sound together (11), a track a file and where in the part it starts.
A list is a tree, too: 30 bytes an entry, +0 part, +8 how many entries follow below, +12 -1 a part, 0 all in this order, 1 the next one each time,
2 all in random order, 3 one at random. A part's last mark is where the next one comes in, its own end may still ring on."""
import sys,os,json,struct,subprocess,tempfile,collections;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from multiprocessing import Pool
import numpy as np,depot,export_sounds as S
U=S.U;number=S.number;W=os.environ.get('WW2OGG','')
WORLDS={139:('Z_BLEAKROCK','FANFARES_BLEAKROCK'),140:('Z_BALFOYEN','FANFARES_BALFOYEN'),426:('Z_STROSMKAI','FANFARES_STROSMKAI')}  # by their names; lands without one stay silent
def groups(b):
    def skip(o):
        n=U(b,o);o+=4;L=[]
        for _ in range(n):k=struct.unpack_from('<H',b,o+4)[0];L.append(b[o+6:o+6+k].decode('latin1'));o+=7+k
        return o,L
    o,_=skip(4);n=U(b,o);o+=4;G={}
    for _ in range(n):k=struct.unpack_from('<H',b,o+4)[0];name=b[o+6:o+6+k].decode('latin1');o,G[name]=skip(o+7+k)
    return G
class Music:
    def __init__(s):
        s.base=(depot.D+'/eso',S.GAME+'/vo_en/esoaudioen');s.ix=(depot.index(),S.index(s.base[1]+'.mnf'));s.where={}
        for a,(k,r) in enumerate(s.ix):
            hi=(k>>np.uint64(32)).astype(np.int64);lo=(k&np.uint64(0xffffffff)).astype(np.int64)
            for i in np.nonzero((hi>=0x20000000)&(hi<0x40000000))[0]:s.where.setdefault((int(hi[i])&0xfff if a else -int(hi[i]&0xfff),int(lo[i])),(a,i))
        s.G=groups(s.raw(-8,3));s.B=S.Banks([s.raw(0x28,18)]);s.of=s.B.of;h=struct.pack('<I',number('MUSIC'));s.tree=next(b for t,b in s.of.values() if t==12 and h in b)
    def raw(s,kind,n):a,i=s.where[kind,n];return S.read(s.base[a],s.ix[a][1][i])
    def file(s,n):
        if n in s.B.inside:b,o,k=s.B.inside[n];return s.B.banks[b][o:o+k]
        return s.raw(-0x10,n)
    def piece(s,name):
        """-> where the tree leads: behind each name stand where to go, and 50 and 100 (weight and likelihood)"""
        h=struct.pack('<I',number(name));o=s.tree.find(h)
        while o>=0:
            v,w,p=struct.unpack_from('<IHH',s.tree,o+4)
            if (w,p)==(50,100) and v in s.of:return v
            o=s.tree.find(h,o+1)
    def plan(s,v):
        """-> nested [how, [entries]] with parts as numbers; only for lists with one"""
        b=s.of[v][1];c=next((c for c in range(1,80) if len(b)-30*c>4 and U(b,len(b)-30*c-4)==c),0);at=len(b)-30*c
        def entry(i):
            q,_,n,how=struct.unpack_from('<IIIi',b,at+30*i)
            if how==-1:return q,i+1
            L=[];i+=1
            for _ in range(n):x,i=entry(i);L.append(x)
            return [how,L],i
        return entry(0)[0] if c else None
    def part(s,q):
        b=s.of[q][1];end,out=struct.unpack_from('<d',b,len(b)-38)[0],struct.unpack_from('<d',b,len(b)-9)[0];T=[]
        for o in range(len(b)-3):
            t=U(b,o)
            if t in s.of and s.of[t][0]==11 and t not in [x[0] for x in T]:
                y=s.of[t][1];p=5+14*U(y,1);m=U(y,p);p+=4
                for _ in range(m):f=U(y,p+4);play,cut,cut2,dur=struct.unpack_from('<4d',y,p+12);T.append((t,f,play+cut,cut,dur+min(cut2,0)-max(cut,0)-0));p+=44
        return end,out,[x[1:] for x in T]
def mix(job):
    n,tracks,out=job
    with tempfile.TemporaryDirectory() as h:
        a=[];g=[]
        for j,(d,at,cut) in enumerate(tracks):
            f=f'{h}/{j}.wem';open(f,'wb').write(d)
            if struct.unpack_from('<H',d,20)[0]==0xffff:
                if subprocess.run([W+'/ww2ogg',f,'-o',f'{h}/{j}.ogg','--pcb',W+'/packed_codebooks_aoTuV_603.bin'],capture_output=True).returncode:return n,0
                f=f'{h}/{j}.ogg'
            a+=['-i',f];g.append(f'[{j}:a]aresample=48000,atrim=start={max(cut,0)/1000:.4f},asetpts=PTS-STARTPTS,adelay={max(0,round(at))}:all=1[t{j}]')
        x=';'.join(g)+';'+''.join(f'[t{j}]' for j in range(len(tracks)))+f'amix=inputs={len(tracks)}:normalize=0,volume={0.65 if len(tracks)>1 else 1},alimiter=limit=0.97[o]'
        q=subprocess.run(['ffmpeg','-v','error','-y',*a,'-filter_complex',x,'-map','[o]','-c:a','libvorbis','-q:a','3',f'{out}/{n}.ogg'],capture_output=True)
    return n,int(q.returncode==0)
def main(cache):
    M=Music();out=cache+'/music';os.makedirs(out,exist_ok=True);P={};J={'worlds':{},'pieces':{}}
    def add(name):
        if name in J['pieces']:return True
        v=M.piece(name);p=M.plan(v) if v else None
        if not p:return False
        J['pieces'][name]=p;todo=[p]
        while todo:
            x=todo.pop()
            if isinstance(x,list):todo+=x[1]
            else:P[x]=M.part(x)
        return True
    for w,(z,f) in WORLDS.items():J['worlds'][w]={'calm':[n for n in M.G[f'_{z}_AMBIENCES'] if add(n)],'fight':[n for n in M.G[f'_{z}_COMBATS'] if add(n)],'arrive':[f] if f in M.G['MUSIC'] and add(f) else []}
    J['cave']=[n for n in M.G['_CAVE_AMBIENCES'] if add(n)];J['cave_fight']=[n for n in M.G['_CAVE_COMBATS'] if add(n)];J['title']=[n for n in('PREGAME_00_DEFAULT',) if add(n)];J['death']=[n for n in('DEATH',) if add(n)]
    jobs=((q,[(M.file(f),at,cut) for f,at,cut,_ in t],out) for q,(_,_,t) in P.items() if t and not os.path.exists(f'{out}/{q}.ogg'));got={q for q in P if os.path.exists(f'{out}/{q}.ogg')}
    with Pool(3) as pool:
        for n,ok in pool.imap_unordered(mix,jobs,1):
            if ok:got.add(n)
    J['next']={q:round(P[q][1]/1000,3) for q in got};J['worlds']={str(k):v for k,v in J['worlds'].items()};json.dump(J,open(cache+'/music.json','w'));print(len(J['pieces']),'pieces,',len(got),'of',len(P),'parts;',{w:{k:len(x) for k,x in v.items()} for w,v in J['worlds'].items()})
if __name__=='__main__':main(sys.argv[1])
