"""ESO's own quests and conversations for one world, written for the local server and client from your own files.
usage: local_quests.py TABLES.pkl LANG.pkl content/real_quests.json content/people.json OUTDIR
TABLES, LANG: see eso_tables.py.
Writes OUTDIR/quests.json (read by the server beside content/quests.json) and OUTDIR/../talk.json (read by the client).
OUTDIR is the world's folder, cache/139.
The client files hold offers, steps, goals, places and endings but not what leads from one step to the next: that is server-only,
and content/real_quests.json supplies it. The output is ESO's text: keep it local."""
import sys,json,pickle,re,os,math,struct
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import eso_tables as e
u=e.i4 if hasattr(e,'i4') else lambda b,o:int.from_bytes(b[o:o+4],'big')
NPC,ITEM,OBJ,WORN=8290981,267697733,87370069,242841733
KIND={3:NPC,10:OBJ,15:ITEM}
OFFER=(249936564,3952276,20958740);STEP=103224356;GOAL=7949764;END=(116521668,121487972,232026500)
SAY,ASK,ANSWER,HELLO=200879108,228103012,204987124,165399380;MORE=55049764  # what somebody says while a step of a quest is on
class Book:
    def __init__(s,tables,lang):
        s.T=pickle.load(open(tables,'rb'));s.L=pickle.load(open(lang,'rb'));s.goal=e.objectives(s.T)
    def name(s,t,i):return re.sub(r'\^.*','',s.L[t].get((i,0),''))
    def args(s,b,most=6):
        """the first argument list in a record: as many kinds as values, each naming something"""
        for o in range(25,len(b)-12):
            n=u(b,o)
            if 1<=n<=most and o+8+8*n<=len(b) and u(b,o+4+4*n)==n:
                k=[u(b,o+4+4*j) for j in range(n)];v=[u(b,o+8+4*n+4*j) for j in range(n)]
                if all(q in KIND and s.name(KIND[q],w) for q,w in zip(k,v)):return [s.name(KIND[q],w) for q,w in zip(k,v)]
        return []
    def text(s,t,i,args=(),k=0):
        """a line with its <<1>> filled in; <<A:1>> and the like are grammar around the same names"""
        def put(m):
            n=int(m[1])-1;return args[n] if n<len(args) else '…'
        return re.sub(r'<<(?:[A-Za-z]+:)?(\d+)>>',put,s.L[t].get((i,k),'')).replace('\r','')
    def goal_text(s,g):
        p=s.goal[g];return s.text(GOAL,g,[s.name(KIND[k],v) if k in KIND else '' for k,v in zip(p[2],p[3])])
    def spot(s,g):
        """where the map marks a goal"""
        for m in s.goal[g][5]:
            b=s.T.get(437,{}).get(m)
            if b:return [round(int.from_bytes(b[o:o+4],'big',signed=True)/100,2) for o in (34,38,42)]
    def hellos(s,npc):
        """the questions one can ask: after a fixed 1.0 come modifiers, the greeting (arguments, voice line) and then these"""
        b=s.T[8][npc];o=b.find(bytes.fromhex('0000803f'),25,260)+4
        if o<29:return []
        _,o=e.arr(b,o);n=u(b,o);o+=4
        if n>1:return []
        if n:_,o=e.arr(b,o);_,o=e.arr(b,o);o+=4
        v,_=e.arr(b,o);return [c for c in v if c in s.T[44]]
    def leads(s,c):
        b=s.T[44][c]
        for p in range(80,len(b)-7):
            n=u(b,p)
            if 1<=n<=8 and p+4+4*n<=len(b):
                v=[u(b,p+4+4*j) for j in range(n)]
                if all(x>1000 and x in s.T[44] and x!=c for x in v):return v
        return []
ITEMS={}
def quests(B,plan):
    out=[]
    for q in plan['quests']:
        o=B.T[113][q['offer']];who=lambda i:B.name(NPC,i);a=B.args(o);pages=[]
        def offer(n,giver,hello=True):
            a=B.args(B.T[113][n]);P=[];hi=B.text(HELLO,giver,B.args(B.T[8][giver])) if giver and hello else '';k=0
            if hi:P.append([hi,B.text(OFFER[0],n,a)])
            while B.L[OFFER[1]].get((n,k)):P.append([B.text(OFFER[1],n,a,k),B.text(OFFER[2],n,a,k) or 'Accept']);k+=1
            return P
        def said(st):
            """the pages of one person's lines; with "hello" they greet first, "reply" is a line whose question ends it"""
            P=[];L=st.get('lines',[]);hi=B.text(HELLO,st['npc'],B.args(B.T[8][st['npc']]))
            for k,w in enumerate(W:=st.get('words',[])):P.append([B.text(MORE,w[0],k=w[1]),'Continue' if k+1<len(W) else B.text(ASK,L[0]) if L else 'Goodbye.'])
            if st.get('hello'):P.append([hi,B.text(ASK,L[0]) if L else 'Goodbye.'])
            for c,then in zip(L,L[1:]+[0]):
                last=B.text(ASK,st['reply']) if 'reply' in st and not then else B.text(ASK,then) or B.text(ANSWER,c) or ('Continue' if then else len(L)<2 and not st.get('hello') and B.text(ASK,c) or 'Goodbye.')
                P.append([B.text(SAY,c,B.args(B.T[44][c])) or hi,last])  # what one asks next, not a wrong guess
            return P
        pages=offer(q['offer'],q.get('giver'),q.get('hello',True))
        stages=[];journal=lambda st:B.text(STEP,st['step'],B.args(B.T[12][st['step']]))
        for st in q['stages']:
            gs=st.get('goals',[]);s={'kind':st['kind'],'journal':journal(st),'text':st['say'] if 'say' in st else '; '.join(dict.fromkeys(B.goal_text(g) for g in gs)) if gs else 'Kill '+who(st['npc'])}
            if st['kind']=='visit':p=st.get('at') or B.spot(gs[0]);s|={'at':[p[0],p[2]],'y':p[1],'radius':st['radius']}
            elif st['kind']=='kill':s|={k:st[k] for k in('kin','count','near')}
            elif st['kind']=='talk':s['who']={who(st['npc']):{'pages':said(st)}}
            elif st['kind']=='wait':s|={'at':st.get('at') or B.spot(gs[0]),'radius':st.get('radius',12),'seconds':st['seconds']}
            elif st['kind']=='gather':s|={'from':st['from'],'early':{who(w['npc']):{'pages':said(w)} for w in st.get('early',[])}}
            else:
                s['things']=[]
                for j,g in enumerate(gs):
                    p=B.goal[g];name=who(st['who']) if 'who' in st else B.name(OBJ,st['names'][j]) if 'names' in st else B.name(ITEM,st['item']) if 'item' in st else B.name(OBJ,st['object']) if 'object' in st else next((B.name(t,v) for t,l in((OBJ,p[4]),(ITEM,p[4]),(WORN,p[4])) for v in l if B.name(t,v)),'')
                    s['things'].append({'name':name,'verb':st['verb'],'at':st.get('at') or B.spot(g),'text':B.goal_text(g)}|({'look':st['look']} if 'look' in st else {})|{k:v for k,v in st.get('more',{}).get(str(g),{}).items()})
                if 'who_at' in st:s['who']={who(w['npc']):{'thing':gs.index(w['goal']),'pages':said(w)} for w in st['who_at']}
            stages.append(s)
        g,won,what=pay(B,q['quest'],plan.get('level',4));last={};words=[]
        for d in q['end'] if isinstance(q['end'],list) else [q['end']]:
            d=d if isinstance(d,dict) else {'end':d};n=d['end'];b=B.T[11][n];ea=B.args(b);to=who(d['npc']) if 'npc' in d else ea[0] if ea else who(q['giver'])
            # an ending names the person to talk to first and lists the names its own words use after that
            rest=[k for k in B.args(b[34+8+8*len(ea):].rjust(len(b),b'\0'))] if ea else [];P=[[B.text(END[0],n,rest or ea),'Complete Quest']]
            if 'npc' in d and B.text(HELLO,d['npc']):P.insert(0,[B.text(HELLO,d['npc'],B.args(B.T[8][d['npc']])),B.text(END[2],n,ea) or 'Continue'])
            words.append(B.text(END[1],n,ea));last[to]={'pages':P,'gold':g}|({'items':won} if won else {})
        stages.append({'kind':'talk','text':'\n'.join(dict.fromkeys(words)),'journal':B.text(STEP,q['last'],B.args(B.T[12][q['last']])) if 'last' in q else '','who':last});ITEMS.update(what)
        r={'id':q['id'],'name':B.name(52420949,q['quest']),'world':plan['world'],'giver':who(q['giver']) if 'giver' in q else '','offer':pages[-1][0],'button':pages[-1][1],'pages':pages,'accepted':'','waiting':B.text(MORE,q['waiting'][0],k=q['waiting'][1]) if 'waiting' in q else '','after':'','stages':stages}
        if 'found' in q:f=q['found'];r['giver']=who(f['npc']);r['found']={'kin':f['kin'],'name':who(f['npc']),'verb':f['verb'],'at':f['at']}
        r|={k:q[k] for k in('needs','bars','ahead') if k in q}
        if 'givers' in q:r['givers']={who(w['npc']):{'pages':said(w) if 'lines' in w else offer(w['offer'],w['npc'],False)}|({'needs':w['needs']} if 'needs' in w else {}) for w in q['givers']}
        out.append(r)
    return out
EQUIP={1:'head',2:'neck',3:'chest',4:'shoulders',5:'main',6:'two',7:'off',8:'waist',9:'legs',10:'feet',12:'ring',13:'hands'}
WEAPON={1:'axe',2:'hammer',3:'sword',4:'greatsword',5:'battle axe',6:'maul',8:'bow',9:'restoration staff',11:'dagger',12:'inferno staff',13:'ice staff',14:'shield',15:'lightning staff'}
def gear(B,item,level,style=0):
    """Where a thing is worn and what it is worth there, from ESO's own records: ItemDef (4) names a template (201: place, weapon kind, weight, looks
    per level), and GlobalItemDataDef (73) holds weapon damage and armor per level with a factor for each weapon kind and each place."""
    b=B.T[4].get(item);t=b and B.T[201].get(u(b,len(b)-53));out={}
    if not t or t[26] not in(1,2):return out
    place,kind,weight=EQUIP.get(t[25]),t[30],t[31];g=next(iter(B.T[73].values()));n=u(g,25);row=[u(g,29+32*level+4*k) for k in range(8)]
    o=29+32*n+4;F=struct.unpack_from('<16f',g,o);A=struct.unpack_from('<16f',g,o+4+64)
    if not place:return out
    if t[26]==1 and kind!=14:out={'power':round(row[0]*F[kind]),'weapon':WEAPON.get(kind,'')}
    elif kind==14:out={'armor':round(row[3]*A[3]*.62),'weapon':'shield'}         # a shield has no factor in the files; .62 of a heavy chest is what players measured at the top
    elif 1<=weight<=3:out={'armor':round(row[weight]*A[t[25]]),'weight':('light','medium','heavy')[weight-1]}
    v=B.T[104].get(u(t,53+4*(level-1))) if u(t,49)==50 else None    # one look per level, and that in the style of each people
    if v:
        n=u(v,29);made={u(v,33+8*k):u(v,37+8*k) for k in range(n) if 41+8*k<=len(v)};out['look']=made.get(style) or u(v,25)
    out['slot']=place
    return out|{'level':level}
def pay(B,quest,level):
    """(gold, {item: count}, {item: what it is}) for one quest. The gold for each level and the factors stand in GlobalQuestDataDef (47).
    Which number of a quest means which factor is told by UESP's quest pages: 3 average, 4 low, 5 high."""
    G=next(iter(B.T[47].values()));n=u(G,25);small,low,fair,high,top=struct.unpack_from('<5f',G,29+4*n)
    b=B.T[10][quest]
    try:
        o=e.words(b,27)+1
        for _ in range(3):_,o=e.arr(b,o)
    except ValueError:o=next(p for p in range(27,70) if u(b,p) in B.T[12] and u(b,p+4)==u(b,p+8)==0 and b[p+12]==50)  # a quest without a story of its own: no text, then its first step
    _,o=e.arr(b,o+4);k=u(b,o+5);o+=9;won,what={},{}
    for j in range(k):
        r=B.T[48][u(b,o+4+8*j)]
        for q in range(u(r,25)):
            i=u(r,33+18*q);name=B.name(WORN,i)
            if name:won[f'eso{i}']=r[29+18*q+9] or 1;what[f'eso{i}']={'name':name,'kind':'gear','value':0,'text':B.text(228378404,i),'picture':i}|gear(B,i,level)
    return int(u(G,29+4*level)*{3:fair,4:low,5:high}.get(b[o+8*k],fair)),won,what
def moods(B,plan):
    """{person: [[kind, quest, stage, words]]}. GreetingTableDef (95) holds what somebody says instead of their greeting while a step of a quest is on (1),
    a quest is on (2) or done (3). Nothing in the files says whose table it is: content/real_quests.json does, going by the words themselves."""
    at={};M={}
    for q in plan['quests']:
        for k,s in enumerate(q['stages']):at.setdefault(s['step'],[]).append((q['id'],k))
    ids={q['quest']:q['id'] for q in plan['quests']}
    for t,npc in plan.get('voices',{}).items():
        b=B.T[95][int(t)];o=len(b)
        for n in range(1,40):
            v=o-4-4*n;k=v-4-n
            if k>25 and u(b,v)==n==u(b,k):break
        else:continue
        for j in range(n):
            kind,x=b[k+4+j],u(b,v+4+4*j);say=B.text(MORE,int(t),[B.name(NPC,npc)],j)
            for q,s in at.get(x,[]) if kind==1 else [(ids[x],-1)] if kind in(2,3) and x in ids else []:
                if say:M.setdefault(B.name(NPC,npc),[]).append([kind,q,s,say])
    return {w:sorted(L,key=lambda r:r[0]) for w,L in M.items()}
def talk(B,people,here=(),later=()):
    """{NPC number: what they say first, and the questions a player can ask}, {conversation: [question, answer, where it leads]}"""
    P={};K={}
    def add(c):
        if c in K:return
        l=B.leads(c);K[c]=None;b=B.T[44][c];a=B.args(b[25:])
        K[c]={'ask':B.text(ASK,c,a),'say':B.text(SAY,c,a),'next':[[B.text(ANSWER,c,a,k) or B.text(ASK,n),n] for k,n in enumerate(l)]}
        p=b.find(c.to_bytes(4,'big'),60)  # its own number, with the quest and the step it belongs to a little before
        if p>0:
            q,st=u(b,p-24),u(b,p-20)
            if q in B.T[10]:K[c]['quest']=q
            if st in B.T[12] and st>9000:K[c]['step']=st
        for n in l:add(n)
    byname={}
    for (i,k),v in B.L[NPC].items():
        if k==0 and i in B.T[8]:byname.setdefault(v.split('^')[0],[]).append(i)
    for body,p in people.items():
        if 'npc' not in p:continue
        # one person has a record for each part of their story: the earliest nearby is how they are when a player first meets them
        n=p['npc'];same=[i for i in sorted(byname.get(B.name(NPC,n),[])) if abs(i-n)<400 and i<=n+10 or i==n]
        hi=next((i for i in same if B.L[HELLO].get((i,0))),None)
        cs=next((c for i in same if (c:=[c for c in B.hellos(i) if B.L[SAY].get((c,0)) and B.L[ASK].get((c,0)) and c not in later])),[])
        for c in cs:add(c)
        if hi or cs:P[B.name(NPC,n)]={'hi':B.text(HELLO,hi,B.args(B.T[8][hi])) if hi else '','ask':cs}
    # somebody who stands in several places during the story greets differently in each: those placements name their record
    N={}
    for i in here:
        cs=[c for c in B.hellos(i) if B.L[SAY].get((c,0)) and B.L[ASK].get((c,0)) and c not in later]
        for c in cs:add(c)
        N[i]={'hi':B.text(HELLO,i,B.args(B.T[8][i])),'ask':cs}
    return {'people':P,'npcs':N,'lines':{c:K[c] for c in K}}
def main(tables,lang,plan,people,out):
    B=Book(tables,lang);Q=quests(B,json.load(open(plan)));p=json.load(open(plan));place=os.path.join(os.path.dirname(os.path.abspath(plan)),f"{p['world']}.json");D=talk(B,json.load(open(people)),sorted({n['npc'] for n in json.load(open(place)).get('npcs',[]) if 'npc' in n}) if os.path.exists(place) else (),p.get('later',()));D['moods']=moods(B,p);os.makedirs(out,exist_ok=True)
    D['law']=[t for (i,k),t in sorted(B.L[149328292].items()) if k==0 and 2900<i<4300 and re.search(r'\b(pay|hand|collect|require|give|ask|get)\b.*\b(bounty|fine)\b',t) and not re.search(r"this one|walker|sithis|hatch|egg|river|water|fold|spine|<<|scale|runt|elf|almsivi|settle|paid|talk to|i collected|paying|be seen|woozy|insist|better give",t,re.I)]     # what guards say to those with a bounty
    old=os.path.join(os.path.dirname(os.path.abspath(out)),'talk.json')       # one file holds the talk of every world: this one's is laid over what is there
    if os.path.exists(old):
        D={k:({**was,**D[k]} if isinstance(D[k],dict) else D[k]) if (was:=json.load(open(old,encoding='utf8')).get(k)) is not None and k in D else D.get(k,was) for k in D}
    json.dump({'quests':Q,'items':ITEMS},open(out+'/quests.json','w',encoding='utf8'),ensure_ascii=False,indent=1);json.dump(D,open(os.path.dirname(os.path.abspath(out))+'/talk.json','w',encoding='utf8'),ensure_ascii=False,indent=1)
    print(len(Q),'quests,',len(D['people']),'people with words of their own,',len(D['lines']),'lines')
if __name__=='__main__':main(*sys.argv[1:])
