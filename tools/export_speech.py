"""ESO's own voices for what people say here: export_speech.py CACHE CONTENT_DIR PLAN.json ...      PLAN: real_quests.json, real_quests_140.json
Reads the operator's own depot and English voice folder. Only lines this game can show are taken. Writes CACHE/speech/NUMBER.ogg and
CACHE/speech.json: {the words as they are shown: number}. Needs ffmpeg and, in $WW2OGG, the folder of a built ww2ogg (github.com/hcs64/ww2ogg).

How words and recordings belong together (text length against recording length over the whole game gives how sure it is):
an entry is two lists (what the line names) and the recording. Table 8 (a person's greeting) after the greeting's arguments, 0.93; table 44 (conversation), 0.84;
table 95 (greeting during a quest) one for each variant, 0.82; table 113 (offer) one a page, 0.83; table 11 (handing in), 0.90; table 94 (remarks) a list from +25, 0.95; table 26 (subtitles) +37, 0.85."""
import sys,os,json,struct,subprocess,tempfile,collections;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from multiprocessing import Pool
import numpy as np,depot,export_sounds as S,local_quests as Q,voice_files
U=lambda y,o:int.from_bytes(y[o:o+4],'big') if o+4<=len(y) else 0
W=os.environ.get('WW2OGG','')
def files():
    """-> ({text kind: {(number, variant): words}}, {table: {row: bytes}}) straight from the depot, made when asked for"""
    import zlib
    k,r=depot.index();at={int(a):i for i,a in enumerate(k)}
    class T(dict):
        def __missing__(s,t):
            b=depot.decode(r[at[0x60<<56|t]]);n,=struct.unpack_from('>I',b,8);o=16;R={}
            for _ in range(n):
                c,=struct.unpack_from('>I',b,o+8);o+=12
                if c:y=zlib.decompress(b[o:o+c]);o+=c;R[U(y,0)]=y
            s[t]=R;return R
        def get(s,t,d=None):return s[t]
    fam,g,l,_,_=depot.grid(k);F=np.where(fam==0)[0];b=depot.decode(r[F[np.where(k[F].astype(np.int64)==0x1000014)[0][0]]]);c,=struct.unpack_from('>I',b,4);e=np.frombuffer(b,'>u4',4*c,8).reshape(c,4);z=8+16*c
    class L(dict):
        def __missing__(s,t):
            m=e[e[:,0]==t];s[t]={(int(x[2]),int(x[1])):b[z+int(x[3]):b.index(b'\0',z+int(x[3]))].decode('utf8','replace') for x in m};return s[t]
    return L(),T()
class Book(Q.Book):
    """notes every line that is asked for together with its recording"""
    def __init__(s,L,T,spoken):s.T,s.L=T,L;s.goal=Q.e.objectives(T);s.has=spoken;s.heard=collections.defaultdict(list);s.mute=[]
    def lists(s,y,to=400):
        """a count, then that many of: kinds and numbers of what the line names (two lists of one length), the recording"""
        for at in range(25,min(len(y)-15,to)):
            n,o,w=U(y,at),at+4,[]
            if not 0<n<40:continue
            for _ in range(n):
                a=U(y,o);b=U(y,o+4+4*a) if a<9 else -1
                if a!=b or any(not 0<U(y,o+4+4*q)<60 for q in range(a)):break
                o+=8+8*a;v=U(y,o);o+=4
                if o>len(y) or v and v not in s.has:break
                w.append(v)
            if len(w)==n and any(x>300 for x in w):return w
        return []
    def voice(s,t,i,k):
        try:
            if t==Q.HELLO:
                b=s.T[8][i];o=b.find(bytes.fromhex('0000803f'),25,260)+4
                if o<29 or k:return 0
                _,o=Q.e.arr(b,o);n=U(b,o);o+=4
                if n!=1:return 0
                _,o=Q.e.arr(b,o);_,o=Q.e.arr(b,o);return U(b,o)
            if t==Q.SAY:return s.lists(s.T[44][i],80)[0]
            if t==Q.MORE:y=s.T[95][i];w=s.lists(y[U(y,25)*4+4:]);return w[k] if k<len(w) else 0
            if t==Q.OFFER[1]:w=s.lists(s.T[113][i]);return w[k] if k<len(w) else 0
            if t==Q.END[0]:return s.lists(s.T[11][i],120)[0]
            if t==149328292:b=s.T[94][i];return U(b,37+12*k) if k<U(b,25)<40 else 0
        except(ValueError,KeyError,IndexError,struct.error):pass
        return 0
    def text(s,t,i,args=(),k=0):
        x=super().text(t,i,args,k)
        if x and t in(Q.HELLO,Q.SAY,Q.MORE,Q.OFFER[1],Q.END[0]):
            v=s.voice(t,i,k)
            if v in s.has:s.heard[x].append(v)
            else:s.mute.append((t,i,k,x))
        return x
def turn(job):
    n,d,out=job;t=struct.unpack_from('<H',d,20)[0]
    with tempfile.TemporaryDirectory() as h:
        f=h+'/a.wem';open(f,'wb').write(d)
        if t==0xffff:
            if subprocess.run([W+'/ww2ogg',f,'-o',h+'/a.ogg','--pcb',W+'/packed_codebooks_aoTuV_603.bin'],capture_output=True).returncode:return n,0
            f=h+'/a.ogg'
        q=subprocess.run(['ffmpeg','-v','error','-y','-i',f,'-ac','1','-c:a','libvorbis','-q:a','4',f'{out}/{n}.ogg'],capture_output=True)
    return n,int(q.returncode==0 and not q.stderr)
def main(cache,content,plans):
    L,T=files();base=S.GAME+'/vo_en/esoaudioen';k,r=S.index(base+'.mnf');hi=(k>>np.uint64(32)).astype(np.int64);lo=(k&np.uint64(0xffffffff)).astype(np.int64);J=np.nonzero(hi==0x20000130)[0];where=dict(zip(lo[J].tolist(),J.tolist()))
    voice_files.find(cache,[]);B=Book(L,T,voice_files.known(cache));people=json.load(open(content+'/people.json',encoding='utf8'))
    for p in plans:
        P=json.load(open(p,encoding='utf8'));pl=f"{content}/{P['world']}.json";Q.quests(B,P);Q.talk(B,people,sorted({n['npc'] for n in json.load(open(pl,encoding='utf8')).get('npcs',[]) if 'npc' in n}),P.get('later',()));Q.moods(B,P)
    talk=json.load(open(cache+'/talk.json',encoding='utf8'));law=set(talk.get('law',[]))
    for (i,j),x in L[149328292].items():
        if x in law and (v:=B.voice(149328292,i,j)) in B.has:B.heard[x].append(v)
    file=voice_files.find(cache,{v for l in B.heard.values() for v in l});words={x:f for x,l in B.heard.items() if (f:=next((file[v] for v in l if v in file),0))};lost=[x for x in B.heard if x not in words];out=cache+'/speech';os.makedirs(out,exist_ok=True);want=sorted(set(words.values()));got=set()
    jobs=((n,S.read(base,r[where[n]]),out) for n in want if not os.path.exists(f'{out}/{n}.ogg'));got={n for n in want if os.path.exists(f'{out}/{n}.ogg')}
    with Pool(4) as pool:got|={n for n,ok in pool.imap_unordered(turn,jobs,4) if ok}
    json.dump({x:n for x,n in words.items() if n in got},open(cache+'/speech.json','w',encoding='utf8'),ensure_ascii=False)
    print(len(words),'lines,',len(got),'of',len(want),'recordings;',len({x[3] for x in B.mute}-set(words)),'without a voice in ESO,',len(lost),'not found;',sum(len(set(v))>1 for v in B.heard.values()),'said by several')
    # how much of what the game shows has a voice
    for w in sorted({json.load(open(p))['world'] for p in plans}):
        f=f'{cache}/{w}/quests.json'
        if os.path.exists(f):
            A=[pg[0] for q in json.load(open(f,encoding='utf8'))['quests'] for pg in q.get('pages',[])+[g for st in q['stages'] for who in (st.get('who') or {}).values() for g in who.get('pages',[])]];print(w,'quest pages with a voice',sum(a in words for a in A),'of',len(A),[a[:60] for a in A if a not in words][:6])
    A=[l['say'] for l in talk['lines'].values() if l['say']]+[p['hi'] for g in('people','npcs') for p in talk[g].values() if p['hi']]+[m[3] for v in talk['moods'].values() for m in v];print('talk',sum(a in words for a in A),'of',len(A))
if __name__=='__main__':main(sys.argv[1],sys.argv[2],sys.argv[3:])
