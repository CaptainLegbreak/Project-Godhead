"""ESO's data tables under ESO's own names: abilities with their real numbers, scripted scenes, and a list of every table.
usage: eso_tables.py DEFS TABLES.pkl LANG.pkl OUT [ANFT]
  DEFS   ESOData/Directives/Database from github.com/exyorha/ESOData (MIT); names and field lists of a 2020 client
  TABLES research/world-map/db.py output, LANG {text table: {(record, index): text}} from the English language file
Later clients inserted and removed tables, so an old number is not today's number. RUN is the shift, found by checking which definition
reads every sampled record of a table to its last byte. ANFT: depot file 0x1000000, for the clip file of every named animation. The output is game data: keep it in cache/, never commit it."""
import sys,re,glob,struct,json,pickle,csv,os
RUN=[(0,0),(181,0),(183,-1),(205,-1),(210,-2),(243,-2),(251,-4),(259,-4),(261,-5),(300,-5),(302,-6),(311,-6),(323,-7),(342,-7),(345,-8),(366,-8),(374,-9),(376,-10),(381,-11),(415,-11),(417,-10),(419,-10)]
def names(defs):
    out={}
    for f in glob.glob(defs+'/**/*.dir',recursive=True):
        for m in re.finditer(r'^DEF (\d+) (\w+) VERSION',open(f,errors='replace').read(),re.M):
            i=int(m[1]);a=[r for r in RUN if r[0]<=i][-1];z=[r for r in RUN if r[0]>=i][0]
            if a[1]==z[1] or i in(a[0],z[0]):out[i+(z[1] if i==z[0] else a[1])]=m[2]
    out.setdefault(23,'InteractableObjectDef');return out
i4=lambda b,o:struct.unpack_from('>i',b,o)[0]
f4=lambda b,o:struct.unpack_from('<f',b,o)[0]
# where each number sits in an ability record (checked against known skills)
FIELDS=dict(cast_ms=45,channel_ms=49,value_min=53,value_max=57,range_cm=61,duration_ms=74,tick_ms=82,cost=86,radius_cm=90)
STAT={4:'max magicka',29:'max stamina',25:'spell damage',35:'weapon damage',7:'max health'}
def formula(b):
    """Damage or healing: pairs of (stat, factor) at the end of the record."""
    e=len(b)-8;r=[]
    while e>300 and b[e-5] in STAT:
        v=f4(b,e-4)
        if not 1e-4<v<50:break
        r.append((b[e-5],v));e-=5
    r=dict(r)
    return (round(r.get(35,r.get(25,0)),5),round(r.get(29,r.get(4,0)),5)) if len(r)>1 else ('','')
u=lambda b,o:int.from_bytes(b[o:o+4],'big')
def arr(b,o):
    n=u(b,o)
    if n>400 or o+4+4*n>len(b):raise ValueError('list')
    return [u(b,o+4+4*k) for k in range(n)],o+4+4*n
def words(b,o):return arr(b,arr(b,o)[1])[1]     # skip a text's arguments
def objectives(T):
    """Quest objectives: (kind, how many, argument kinds, arguments, targets, map markers)."""
    out={}
    for i,b in T[9].items():
        try:
            k,o=arr(b,30);v,o=arr(b,o);t,o=arr(b,o+4);_,o=arr(b,o);m,_=arr(b,o+2);out[i]=(b[25],u(b,26),k,v,t,m)
        except (ValueError,IndexError):pass
    return out
# objective kinds seen in the data; the numbers were matched to the game's own names by what they point at
KIND={1:'kill',2:'reach or free',5:'go to point',6:'collect quest item',8:'use object',9:'talk to',11:'use quest item on',16:'timer',17:'scripted',20:'enter area',21:'leave area',29:'capture keep',30:'have item',32:'pickpocket',33:'wear item',35:'defeat all',44:'craft',45:'deliver',69:'read'}
DO={0:'show or hide',1:'wait',2:'posture',4:'say',5:'gesture',7:'walk',8:'look or face',14:'effect'}
def path(b,o):
    """Walk: a list of (metres per second, stage mark, straight line?)."""
    n=u(b,o);r=[]
    for k in range(n):r.append((round(f4(b,o+4+14*k),2),u(b,o+8+14*k),bool(b[o+16+14*k])))
    return r
def more(T,L,out):
    text=lambda t:{i:v.split('^')[0] for (i,k),v in L[t].items() if k==0}
    ab,npc,item,quest,obj=(text(t) for t in(198758357,8290981,242841733,52420949,7949764))
    w=lambda n,h:(lambda c:(c.writerow(h.split()),c)[1])(csv.writer(open(f'{out}/{n}','w',newline='',encoding='utf8')))
    M={i:(b[25],i4(b,34)/100,i4(b,38)/100,i4(b,42)/100,u(b,58),u(b,62)) for i,b in T[437].items()}
    c=w('markers.csv','marker kind x_m y_m z_m world room')
    for i,m in M.items():
        if m[4]:c.writerow([i,*m])
    step_of={x:s for s,b in T[12].items() for x in arr(b,27)[0]}
    c=w('objectives.csv','objective step kind count targets text markers');O=objectives(T)
    for i,(k,n,_,_,t,m) in O.items():c.writerow([i,step_of.get(i,''),KIND.get(k,k),n,' '.join(map(str,t)),obj.get(i,''),' '.join(map(str,m))])
    def reward(r):
        b=T[48].get(r)
        if not b or u(b,25)>20:return ''
        return '; '.join(f"{b[29+18*k+9]} x {u(b,33+18*k)} {item.get(u(b,33+18*k),'?')}" for k in range(u(b,25)))
    c=w('quests.csv','quest name first_step level reward reward_size items')
    for i,b in T[10].items():
        try:
            o=words(b,27)+1
            for _ in range(3):_,o=arr(b,o)
            s=u(b,o);_,o=arr(b,o+4)
            if s not in T[12]:continue
            r=u(b,o+13);ok=r in T[48];c.writerow([i,quest.get(i,""),s,u(b,o+1),r if ok else "",b[o+17] if ok else "",reward(r)])
        except (ValueError,IndexError):pass
    lines,ln=text(96962005),{}
    c=w('skill_lines.csv','line name ability ability_name needs_rank progression');x=w('skill_line_xp.csv','line name total_experience_at_each_rank')
    for i,b in T[98].items():
        n=u(b,30);o=34
        for k in range(n):c.writerow([i,lines.get(i,''),u(b,o+27*k),ab.get(u(b,o+27*k),''),u(b,o+27*k+17),u(b,o+27*k+21) or ''])
        o=words(b,o+27*n)
        for q in range(o,min(o+60,len(b)-4)):
            try:y,_=arr(b,q)
            except ValueError:continue
            if len(y)>2 and y[0]>0 and y==sorted(set(y)):x.writerow([i,lines.get(i,''),*y]);break
    c=w('skill_ranks.csv','progression form ability name xp1 xp2 xp3 xp4')
    for i,b in T[170].items():
        a=u(b,29);v,o=arr(b,37);c.writerow([i,'base',a,ab.get(a,''),*v]);n=u(b,o);o+=4
        for k in range(n):a=u(b,o);v,o=arr(b,o+8);c.writerow([i,f'morph {k+1}',a,ab.get(a,''),*v])
    who={}
    for i,b in T[328].items():
        p,_=arr(b,30)
        if b[29]==1 and p:who[i]=npc.get(p[0],p[0])
    say=L[149328292];spot=lambda m:' '.join(f'{i4(T[302][m],o)/100:.1f}' for o in(25,29,33)) if m in T[302] else '?'
    c=w('scene_scripts.csv','scene order on_cue delay_ms who does numbers detail')
    for i,b in sorted(T[329].items(),key=lambda x:(u(x[1],25),x[0])):
        p,o=arr(b,34);k=b[29];d=''
        if k==4:d=next((say[(q,0)] for q in p[1:3] if (q,0) in say),'')
        if k==7:
            try:d=' > '.join(f'{spot(m)} @{v:g}' for v,m,_ in path(b,o+25))
            except (struct.error,IndexError):d=''
        c.writerow([u(b,25),i,u(b,o+3),u(b,30),who.get(u(b,o+7),u(b,o+7) or ''),DO.get(k,k),' '.join(map(str,p)),d])
    CUE={}
    c=w('scene_cues.csv','scene cue kind numbers')
    for i,b in sorted(T[330].items(),key=lambda x:(u(x[1],25),x[0])):c.writerow([u(b,25),i,b[29],' '.join(map(str,arr(b,30)[0]))])
    print(len(M),'markers;',len(O),'objectives;',len(T[98]),'skill lines;',len(T[329]),'stage directions')
def part(x):
    h=0
    for c in x:h=(33*h+c)&0xffffffff
    return h
NORDS=(25,41)  # table 7: the body of a Nord man and woman
def clip_lists(T):
    """Which clip a body plays for a standard move: {sex: {stance: {move: clip}}}, from the sets (table 40) and lists (table 39).
    A body names its set right after its face skeleton. Stances: 1 nothing drawn, 2 bare hands, 4 one-handed, 6 with a shield, 8 two
    weapons, 10 two-handed, 12 bow, 13 fire or ice staff, 17 lightning, 18 healing. A later list beats an earlier one: that is how
    women get l_idlefem. Clips with 1p in the name are for first person."""
    word=lambda b,o:b[o+2:o+2+int.from_bytes(b[o:o+2],'big')]
    def pairs(b):
        for m in re.finditer(rb'\0(.)([A-Za-z][\w .\-]+?)(?=\0\0)',b,re.S):
            v=word(b,m.end()+1)
            if len(m[2])==m[1][0] and re.fullmatch(rb'[A-Za-z][\w .\-]{2,}',v):yield m[2].decode().lower(),v.decode().lower()
    out={}
    for sex,name in(('M',b'\0\x08NordMale'),('F',b'\0\x0aNordFemale')):   # every playable race of a sex gives the same moves
        y=next(y for t in NORDS for y in[T[7][t]] if name in y);o=y.rfind(name)+len(name);b=T[40][u(y,o+1)];R=out[sex]={}
        for k in range(u(b,25)):
            l,stance=u(b,29+13*k),u(b,33+13*k);D=R.setdefault(stance,{})
            for move,c in pairs(T[39].get(l,b'')):
                if '1p_' not in c:D[move]=c
    return out
def hands(b,known):
    """What a posture puts in the left and the right hand (garments, table 88), read backwards from the three 1.0s near its end."""
    q=b.rfind(b'\0\0\x80\x3f'*3);best=[[],[]]
    for p in range(max(25,q-140),q):
        o=p;r=[]
        for _ in range(2):
            n=u(b,o);o+=4;l=[u(b,o+10*k) for k in range(n)] if n<4 else None
            if l is None or any(g not in known or b[o+10*k+4]>3 or b[o+10*k+9]>1 for k,g in enumerate(l)):break
            r.append(l);o+=10*n
        if len(r)==2 and u(b,o+4)<6 and q-(o+8+4*u(b,o+4))==23 and len(r[0]+r[1])>=len(best[0]+best[1]):best=r
    return best
MARK=re.compile(rb'\0\0\0\xc8....[\0-\x07]\0\0\0\0\x1d',re.S)  # numbers every NPC has a little before posture and look
def behaviour(T,L,out,anft):
    """How every NPC stands, moves and fidgets, with the clip files; and all animation names."""
    import anim_names as an
    F=an.load(anft);npc={i:v.split('^')[0] for (i,k),v in L[8290981].items() if k==0};seen={}
    def st(b,o):n=int.from_bytes(b[o:o+2],'big');return b[o+2:o+2+n].decode('latin1'),o+2+n
    def skip(b,o):
        n=u(b,o);o+=4
        if n>50:raise ValueError('list')
        for _ in range(n):_,o=st(b,o);o+=4
        return o
    def loose(b,o):
        while o<len(b)-4:
            n=int.from_bytes(b[o:o+2],'big')
            if 2<n<90 and re.fullmatch(rb'[A-Za-z][A-Za-z0-9_ .\-]+',b[o+2:o+2+n]) and len(b)>=o+2+n:yield b[o+2:o+2+n].decode();o+=2+n
            else:o+=1
    def clip(n,body='breton_m'):
        if not n:return ''
        f=F.get(an.key(body,n));
        if f:seen[(body,n.lower())]=f
        return f'{n}={f or "?"}'
    V={}
    for i,b in T[99].items():
        try:enter,o=st(b,25);o=skip(b,o)+1;loop,o=st(b,o);_,o=st(b,o);_,o=st(b,o);leave,o=st(b,o);o=skip(b,o)+1;walk,o=st(b,o)
        except ValueError:continue
        if not re.fullmatch(r'[\w .\-]*',enter+loop+leave+walk):continue     # a layout not understood yet
        fid=[];[fid.append(x) for x in loose(b,o) if x not in fid and x not in(loop,walk)];V[i]=(enter,loop,leave,walk,fid)
    with open(out+'/npc_postures.csv','w',newline='',encoding='utf8') as f:
        c=csv.writer(f);c.writerow('npc name posture greets turns_head turns_to_player enter loop leave walk others left right'.split());n=0
        for i,b in T[8].items():
            p=MARK.search(b,140);p=p.start() if p else 0
            q=T[97].get(u(b,p+31)) if p else None
            if not q or u(q,25) not in V:continue
            e,l,x,w,fid=V[u(q,25)];n+=1
            # switch 12 of an NPC without quests says it never turns; which field holds it was found by what it does to corpses
            stay=b[46]==1 if b[26:34]==bytes(8) else None
            c.writerow([i,npc.get(i,''),u(b,p+31),q[33],q[34],'' if stay is None else int(q[35] and not stay),*map(clip,(e,l,x,w)),' '.join(clip(z) for z in fid),*(' '.join(map(str,h)) for h in hands(T[99][u(q,25)],T[88]))])
    with open(out+'/moves.csv','w',newline='',encoding='utf8') as f:
        c=csv.writer(f);c.writerow('stance move men women'.split());K=clip_lists(T)
        for g in sorted(K['M']):
            for m in sorted({*K['M'][g],*K['F'].get(g,{})}):c.writerow([g,m,clip(K['M'][g].get(m,'')),clip(K['F'].get(g,{}).get(m,''))])
    with open(out+'/animations.csv','w',newline='',encoding='utf8') as f:
        c=csv.writer(f);c.writerow('body name file'.split());words=set();bodies={'breton_m'}
        for t in(39,99,106):
            for b in T[t].values():words.update(x.lower() for x in loose(b,25))
        for b in T[40].values():bodies.update(x.lower() for x in loose(b,25))
        k=0;tail=[(w_,pow(33,len(w_)+4,2**32),part((w_+'.gr2').encode())) for w_ in words];top={h>>32 for h in F}
        for s in sorted(bodies):
            h=an.djb2((s+'_').encode())
            for w_,m,q in tail:
                # the first half of the key is cheap to compute, so the full key is only made when that half exists
                if (h*m+q)&0xffffffff in top and (g:=F.get(an.key(s,w_))):c.writerow([s,w_,g]);k+=1
    print(n,'NPCs with a posture;',k,'of',len(F),'animation files named')
TYPES="""None Damage Heal Resurrect Blink Bonus RegisterTrigger SetTarget Threat Stun Snare Silence RemoveType SetCooldown CombatResource DamageShield MovePosition Knockback Charge
Immunity Intercept Reflection AreaEffect Deprecated2 CreateInventoryItem DamageLimit AreaTeleport Fear Trauma Stealth SeeStealth Flight Disorient Stagger SlowFall Jump Wind Summon Mount
Charm BladeTurn NonExistent NoKill NoAggro Dispel Vampire CreateInteractable ModifyCooldown Levitate Pacify ActionList Interrupt Block OffBalance Exhausted ModifyDuration Dodge ShowNon
Misdirect FreeCast SiegeCreate SiegeAreaEffect Defend FreeInteract ChangeAppearance AttackerReflect AttackerIntercept Disarm Parry PathLine DoubleFire FireProc Leap Reveal SiegePackUp
Recall GrantAbility Hide SetHotbar NoLockpick FillSoulGem SoulGemResurrect DespawnOverride UpdateDeathDialog Clairvoyance ClientFx AvoidDeath NonCombatBonus NoSeeTarget Deprecated
SetPersonality Basic RewindTime LightHeavyAttackOverride DerivedStatCache AvAReach RandomBranch MountBlock Deprecated3 HardDismount LinkTarget CustomTargetArea DamageTransfer
DisableItemSets FollowWaypointPath SetAimAtTarget FaceTarget LosMovePosition DisableClientTurning DamageImmune StopMoving ResourceTap""".split()     # UESP's names for ESO's numbers
DAMAGE='none generic physical flame shock oblivion frost earth magic drowning disease poison bleed'.split()
STATS={1:'attack power',2:'weapon and spell damage',3:'armor',4:'max magicka',5:'magicka recovery',6:'magicka recovery idle',7:'max health',8:'health recovery',9:'health recovery idle',
    10:'healing taken',12:'healing done',13:'spell resistance',14:'block',16:'critical strike',20:'mitigation',22:'physical resistance',23:'spell critical',24:'critical resistance',25:'spell damage',
    26:'spell mitigation',27:'penetration',28:'critical chance',29:'max stamina',30:'stamina recovery',31:'stamina recovery idle',33:'physical penetration',34:'spell penetration',35:'weapon damage'}  # ESO's STAT_ constants
# the other bonus numbers have no published names; these were read off the descriptions of the abilities that use them
BONUS={(0,2):'damage done %',(0,3):'damage taken %',(0,4):'healing done %',(0,5):'healing taken %',(0,9):'movement speed %',(0,13):'cast time %',(0,14):'detection radius cm',(0,16):'ability cost %',
    (0,17):'effect duration',(0,22):'area radius cm',(0,23):'range cm',(0,25):'damage blocked %',(0,29):'cooldown %',(0,30):'critical damage and healing %',(0,31):'fall damage %',(0,39):'status effect chance %',
    (0,48):'experience %',(0,51):'damage to monsters %',(0,52):'all recoveries',(0,65):'critical damage %',(8,1):'magicka recovery',(8,4):'stamina recovery',(8,32):'health recovery'}|{(3,k):v for k,v in STATS.items()}
AT_CP160=86     # a set bonus's factor times this is its value on a legendary champion 160 piece (129 recovery, 1096 magicka, 1206 health)
def links(b):
    """abilities this one sets off: [(how, ability)], and where the list ends. 2 with it, 4 each tick, 6 on a hit are the common ones."""
    n=i4(b,281);o=289+n
    return [(b[285+j],i4(b,o+4*j)) for j in range(n)],o+4*n
def bonuses(b):
    """what a Bonus ability changes: [(category, number)] 20 bytes before the end"""
    for n in range(0,20):
        p=len(b)-24-8*n
        if p>300 and i4(b,p)==n and all(i4(b,p+4+8*j)<60 for j in range(n)):return [(i4(b,p+4+8*j),i4(b,p+8+8*j)) for j in range(n)]
    return []
def effects(T,L,w):
    ab={i:v.split('^')[0] for (i,k),v in L[198758357].items() if k==0};buff=re.compile(r'^(Major|Minor) \w+$|^Empower$');best={}
    c=w('ability_effects.csv');c.writerow('id name type damage value bonus sets_off'.split())
    for i,b in T[0].items():
        l,o=links(b);v=i4(b,53);q=bonuses(b) if b[65] in(0,5) else [];n=ab.get(i,'')
        c.writerow([i,n,TYPES[b[65]] if b[65]<len(TYPES) else b[65],DAMAGE[b[o+12]] if b[65]==1 and b[o+12]<len(DAMAGE) else '',v,'; '.join(BONUS.get(x,'%d:%d'%x) for x in q if x!=(0,0)),' '.join('%d:%d'%x for x in l)])
        # every named buff has one record with its real value; the others of that name only point at it
        if buff.match(n) and v and b[65]==0 and n not in best:best[n]=(i,v)
    c=w('buffs.csv');c.writerow(['buff','ability','stored','shown'])
    for n,(i,v) in sorted(best.items()):c.writerow([n,i,v,round(v*.66) if abs(v)>1000 else v])
    names={i:v.split('^')[0] for (i,k),v in L[38727365].items() if k==0};c=w('sets.csv');c.writerow('set name pieces stat factor at_cp160_legendary ability ability_name'.split());m=0
    for i,b in T[22].items():
        o=29
        for _ in range(i4(b,25)):
            r,st,x,f=b[o],i4(b,o+1),i4(b,o+5),f4(b,o+9);o+=13;c.writerow([i,names.get(i,''),r,str(STATS.get(st,st))+(' %' if x else ''),round(f,3),x or int(f*AT_CP160),'','']);m+=1
        k=i4(b,o);o+=4
        for _ in range(k):a,r=i4(b,o+1),b[o+9];o+=10;c.writerow([i,names.get(i,''),r,'','','',a,ab.get(a,'')]);m+=1
    print(len(best),'buffs with their value,',len(T[22]),'item sets,',m,'set bonuses')
def main(defs,tables,lang,out,anft=None):
    T=pickle.load(open(tables,'rb'));L=pickle.load(open(lang,'rb'));N=names(defs);os.makedirs(out,exist_ok=True)
    text=lambda t:{i:v.split('^')[0] for (i,k),v in L[t].items() if k==0}
    ab,ds,npc=text(198758357),text(132143172),text(8290981)
    w=lambda n:csv.writer(open(f'{out}/{n}','w',newline='',encoding='utf8'))
    c=w('tables.csv');c.writerow(['table','name','records'])
    for t in sorted(T):c.writerow([t,N.get(t,''),len(T[t])])
    c=w('abilities.csv');c.writerow(['id','name',*FIELDS,'angle_deg','per_power','per_resource','description'])
    for i,b in T[0].items():
        a=f4(b,94);c.writerow([i,ab.get(i,''),*(i4(b,o) for o in FIELDS.values()),round(a,1) if 0<a<=360 else 0,*formula(b),ds.get(i,'')])
    actor={i:(i4(b,25),b[29],[i4(b,34+4*k) for k in range(i4(b,30))]) for i,b in T[328].items()}
    cast={}
    for a,(s,k,p) in actor.items():
        if k==1 and p and p[0] in npc:cast.setdefault(s,[]).append(f'{p[0]} {npc[p[0]]}')
    c=w('scenes.csv');c.writerow(['scene','x_m','y_m','z_m','facing_deg','cast'])
    for s,b in T[298].items():c.writerow([s,i4(b,25)/100,i4(b,29)/100,i4(b,33)/100,round(f4(b,37),1),'; '.join(cast.get(s,[]))])
    more(T,L,out);effects(T,L,w)
    if anft:behaviour(T,L,out,anft)
    print(len(N),'names;',len(T[0]),'abilities;',len(T[298]),'scenes,',len(cast),'with named people')
if __name__=='__main__':main(*sys.argv[1:])
