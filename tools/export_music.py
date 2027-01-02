"""ESO's own music for the lands that are here: export_music.py CACHE        Writes CACHE/music/NUMBER.ogg and CACHE/music.json.
Needs ffmpeg and, in $WW2OGG, the folder of a built ww2ogg (github.com/hcs64/ww2ogg).

ESO's list of names (file 3, see export_sounds.py words) has for every land the pieces for exploring and for fights: _Z_BLEAKROCK_AMBIENCES, _COMBATS,
and FANFARES_BLEAKROCK. Its music rules are in the bank 18 of the voice archive: one tree (type 12) leads from a piece's name to a list (type 13) of
parts (type 10), a part has tracks that sound together (11), a track a file and where in the part it starts.
A list is a tree, too: 30 bytes an entry, +0 part, +8 how many entries follow below, +12 -1 a part, 0 all in this order, 1 the next one each time,
2 all in random order, 3 one at random, +16 how often (0: without end). A part's last mark is where the next one comes in, its own end may still ring on."""
import sys,os,json,struct,subprocess,tempfile,collections;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from multiprocessing import Pool
import math,numpy as np,depot,export_sounds as S;from sound_trees import params
U=S.U;number=S.number;W=os.environ.get('WW2OGG','')
TOGETHER=0.65
INTRO=('PREGAME_00_DEFAULT','PREGAME_01_LAUNCH','PREGAME_02_MORROWIND','PREGAME_03_SUMMERSET','PREGAME_04_ELSWEYR','PREGAME_05_GREYMOOR','PREGAME_06_BLACKWOOD','PREGAME_07_HIGHISLE','PREGAME_08_NECROM','PREGAME_09_GOLDROAD','PREGAME_10_SOLSTICE')  # ESO's setting "Intro Music": Default, then its chapters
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
        s.G=groups(s.raw(-8,3));s.B=S.Banks([s.raw(-8,1),s.raw(0x28,18)]);s.of=s.B.of;h=struct.pack('<I',number('MUSIC'));s.tree=next(b for t,b in s.of.values() if t==12 and h in b)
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
    def loud(s,v):
        """decibels of a piece: its own, its list's above it and those of every bus on the way out"""
        x=0;bus=0;i=v
        while i in s.of and s.of[i][0]!=8:b_,i,F,_,_=params(s.of[i][1],1);x+=F.get(0,0);bus=bus or b_
        while bus in s.of:b=s.of[bus][1];z=4 if U(b,0) else 8;n=b[z];x+=sum(struct.unpack_from('<f',b,z+1+n+4*j)[0] for j,k in enumerate(b[z+1:z+1+n]) if k in(0,5,6));bus=U(b,0)
        return x
    def beat(s,v):
        """how the music counts there: [seconds between two places where it may be left, the first one]; what has no own asks what it hangs on"""
        while v in s.of and s.of[v][0] in(10,12,13):
            b=s.of[v][1]
            for o in range(20,len(b)-30):
                n=U(b,o)
                if 1<=n<2000 and o+4+4*n+23<=len(b) and all(U(b,o+4+4*j) in s.of for j in range(n)):
                    z=o+4+4*n
                    if b[z+22]:return [round(x/1000,4) for x in struct.unpack_from('<dd',b,z)]
                    break
            v=params(b,1)[1]
        return [0,0]
    def rules(s):
        """what happens between two pieces: 449 rules, each [from], [to], seconds the old one fades, along which curve, when it begins
        (0 at once, 1 at the next beat(), 7 at the end of the part), seconds the new one takes to come in, the part played in between"""
        b=s.tree;o=next(o for o in range(20,200) if 100<U(b,o)<2000 and all(U(b,o+4+4*j) in s.of for j in range(U(b,o))));o+=4+4*U(b,o)+23;o+=4+24*U(b,o);R=[];c=U(b,o);o+=4
        def ids(o):n=U(b,o);return struct.unpack_from(f'<{n}I',b,o+4),o+4+4*n
        for _ in range(c):
            a,o=ids(o);z,o=ids(o);t,curve,_,when=struct.unpack_from('<iIiI',b,o);into=struct.unpack_from('<i',b,o+21)[0];o+=48;mid=0
            if b[o-1]:mid=U(b,o);o+=30
            R.append((a,z,[t/1000,curve,when,into/1000,mid]))
        return R
    def plan(s,v):
        """-> nested [how, [entries], how often: 0 without end] with parts as numbers"""
        b=s.of[v][1];c=next((c for c in range(1,80) if len(b)-30*c>4 and U(b,len(b)-30*c-4)==c),0);at=len(b)-30*c
        def entry(i):
            q,_,n,how,often=struct.unpack_from('<IIIiH',b,at+30*i)
            if how==-1:return (q if often==1 else [0,[q],often]),i+1
            L=[];i+=1
            for _ in range(n):x,i=entry(i);L.append(x)
            return [how,L,often],i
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
            kind=struct.unpack_from('<H',d,20)[0]
            if kind==0xfffe:  # not packed at all: the same numbers under a plain heading
                ch,rate=struct.unpack_from('<HI',d,22);o=12
                while d[o:o+4]!=b'data':o+=8+U(d,o+4)
                x=d[o+8:o+8+U(d,o+4)];open(f,'wb').write(b'RIFF'+struct.pack('<I',36+len(x))+b'WAVEfmt '+struct.pack('<IHHIIHH',16,1,ch,rate,rate*ch*2,ch*2,16)+b'data'+struct.pack('<I',len(x))+x)
            if kind==0xffff:
                if subprocess.run([W+'/ww2ogg',f,'-o',f'{h}/{j}.ogg','--pcb',W+'/packed_codebooks_aoTuV_603.bin'],capture_output=True).returncode:return n,0
                f=f'{h}/{j}.ogg'
            a+=['-i',f];g.append(f'[{j}:a]aresample=48000,atrim=start={max(cut,0)/1000:.4f},asetpts=PTS-STARTPTS,adelay={max(0,round(at))}:all=1[t{j}]')
        x=';'.join(g)+';'+''.join(f'[t{j}]' for j in range(len(tracks)))+f'amix=inputs={len(tracks)}:normalize=0,volume={TOGETHER if len(tracks)>1 else 1},alimiter=limit=0.97[o]'
        q=subprocess.run(['ffmpeg','-v','error','-y',*a,'-filter_complex',x,'-map','[o]','-c:a','libvorbis','-q:a','3',f'{out}/{n}.ogg'],capture_output=True)
    return n,int(q.returncode==0)
def main(cache):
    M=Music();out=cache+'/music';os.makedirs(out,exist_ok=True);P={};J={'worlds':{},'pieces':{},'rules':[],'change':{},'level':{},'beat':{}};at={'':0}
    def add(name):
        if name in J['pieces']:return True
        v=M.piece(name);p=M.plan(v) if v else None
        if not p:return False
        J['pieces'][name]=p;at[name]=v;todo=[p]
        while todo:
            x=todo.pop()
            if isinstance(x,list):todo+=x[1]
            else:P[x]=M.part(x)
        return True
    for w,(z,f) in WORLDS.items():J['worlds'][w]={'calm':[n for n in M.G[f'_{z}_AMBIENCES'] if add(n)],'fight':[n for n in M.G[f'_{z}_COMBATS'] if add(n)],'arrive':[f] if f in M.G['MUSIC'] and add(f) else []}
    J['cave']=[n for n in M.G['_CAVE_AMBIENCES'] if add(n)];J['cave_fight']=[n for n in M.G['_CAVE_COMBATS'] if add(n)];J['title']=[n for n in INTRO if add(n)];J['death']=[n for n in('DEATH',) if add(n)]
    R=M.rules();R=[(None if 0xffffffff in a else set(a),None if 0xffffffff in z else set(z),x) for a,z,x in R]
    for a,va in at.items():
        for z,vz in at.items():
            x=next((x for f,t,x in reversed(R) if (f is None or va in f) and (t is None or vz in t)),None)  # the last one that fits counts
            if a==z or not x:continue
            if x not in J['rules']:J['rules'].append(x)
            J['change'].setdefault(a,{})[z]=J['rules'].index(x)
            if x[4]:P[x[4]]=M.part(x[4])
    have=lambda q:os.path.exists(f'{out}/{q}.ogg') and os.path.getsize(f'{out}/{q}.ogg')>0
    jobs=((q,[(M.file(f),at_,cut) for f,at_,cut,_ in t],out) for q,(_,_,t) in P.items() if t and not have(q));got={q for q in P if have(q)}
    with Pool(3) as pool:
        for n,ok in pool.imap_unordered(mix,jobs,1):
            if ok:got.add(n)
    for q in got:
        J['level'][q]=round(M.loud(q)-(20*math.log10(TOGETHER) if len(P[q][2])>1 else 0),1);J['beat'][q]=M.beat(q)  # mix() made it quieter so that it fits into a file
    J['next']={q:round(P[q][1]/1000,3) for q in got};J['worlds']={str(k):v for k,v in J['worlds'].items()};json.dump(J,open(cache+'/music.json','w'));print(len(J['pieces']),'pieces,',len(got),'of',len(P),'parts;',len(J['rules']),'ways from one to the next')
if __name__=='__main__':main(sys.argv[1])
