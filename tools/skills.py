"""ESO's skills for the server and the client, from the operator's own files: what each costs, how far it reaches, what it does to whom, when and for
how long, how strongly, and which moves of the body belong to it.
usage: skills.py TABLES.pkl LANG.pkl STATS_DIR OUT.json CLIPS.txt      STATS_DIR: written by eso_tables.py; CLIPS.txt: what to give to export_clips.py
A skill's record names others it sets off: on the one hit (6), on the caster (2), each tick (4), on landing (17), each tick on whoever stands in an area (30),
for as long as one stands there (29), when it runs out (8), under a condition (5). Followed from the skill, they give a list of parts."""
import sys,os,csv,json,re,collections,struct
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import local_quests as l,foes
u4=lambda b,o:int.from_bytes(b[o:o+4],'big')
WEAPON={30:'two',29:'shield',31:'dual',32:'bow',33:'staff',34:'resto'}
CLASS={'Dragonknight':(35,36,37),'Sorcerer':(41,42,43),'Nightblade':(38,39,40),'Templar':(22,27,28),'Warden':(127,128,129),'Necromancer':(131,132,133),'Arcanist':(218,219,220)}
HARM={'Breach','Maim','Vulnerability','Cowardice','Defile','Magickasteal','Lifesteal','Brittle','Mangle','Uncertainty','Enervation','Timidity'}
# what the records say in conditions or not at all; after the game's own descriptions
FIX={15957:[{'do':'cap','by':3,'for':12,'at':'self'},{'do':'hit','type':'flame','power':.015,'at':'around','size':5,'over':12,'tick':1}],
 24158:[{'do':'buff','what':'Minor Protection','for':20,'at':'self'}],25375:[{'do':'hide','for':5,'at':'self'}],
 21776:[{'do':'snare','by':-30,'for':4,'delay':1,'at':'target'},{'do':'root','for':3,'delay':2,'at':'target'},{'do':'stun','for':3,'delay':3,'at':'target'}],
 85552:[{'do':'heal','power':.03,'over':10,'tick':1,'at':'self'}],
 39143:[{'do':'hit','type':'magic','power':.0775,'at':'ground','size':6}],
 32947:[{'do':'bonus','what':'damage done %','by':15,'for':15,'at':'self'},{'do':'bonus','what':'damage taken %','by':-15,'for':15,'at':'self'},{'do':'bonus','what':'weapon and spell damage','by':270,'for':15,'at':'self'}],
 17874:[{'do':'cap','by':3,'for':15,'at':'self'},{'do':'hit','type':'flame','power':.015,'at':'around','size':5,'over':15,'tick':1}],
 27706:[{'do':'stun','for':9,'at':'ground','size':8}],
 24574:[{'do':'struck','for':60,'once':True,'parts':[{'do':'stun','for':3,'at':'target','delay':1.2}],'at':'self'}],
 22006:[{'do':'struck','for':10,'every':.5,'parts':[{'do':'snare','by':-40,'for':3,'at':'target'},{'do':'heal','power':0,'own':.083,'at':'self'}],'at':'self'}],
 22004:[{'do':'hit','type':'magic','power':.0194,'delay':1,'at':'target'},{'do':'snare','by':-30,'for':3,'delay':1,'at':'target'},{'do':'hit','type':'magic','power':.0387,'delay':2.5,'at':'target'},{'do':'root','for':1.5,'delay':2.5,'at':'target'},{'do':'hit','type':'magic','power':.0775,'delay':4,'at':'target'},{'do':'stun','for':3,'delay':4,'at':'target'}],
 85850:[{'do':'struck','for':10,'every':1,'parts':[{'do':'heal','power':.031,'at':'self'}],'at':'self'}],
 85851:[{'do':'struck','for':10,'every':1,'parts':[{'do':'heal','power':.031,'at':'self'}],'at':'self'},{'do':'heal','power':.075,'delay':10,'at':'self'}],
 24165:[{'do':'hit','type':'magic','power':.0372,'over':1,'tick':.25,'at':'target'}],
 24163:[{'do':'block','for':3,'at':'self'}],
 115410:[{'do':'raise','own':.5,'at':'ground','size':12}],118379:[{'do':'raise','own':.5,'at':'ground','size':12}],
 183122:[{'do':'hit','type':'magic','power':.0391,'at':'around','size':22,'angle':20,'over':4.4,'tick':.338}],
 183542:[{'do':'blink','by':22,'at':'self'}],186220:[{'do':'blink','by':22,'at':'self'}],
 24785:[{'do':'storm','light':.1,'heavy':.09,'range':28,'at':'self'}],24806:[{'do':'storm','light':.1136,'heavy':.1023,'range':32,'at':'self'}],24804:[{'do':'storm','light':.1033,'heavy':.093,'range':28,'restore':9.25,'at':'self'}]}
# Bodies of those one calls, by the monster's number: what they look like here. A shade looks like whoever called it.
LOOK={32362:'familiar',32695:'familiar',32374:'petclannfear',33023:'twilight',33150:'twilight',33152:'twilight',75599:'petbear',77368:'petbear',76832:'petbear',75292:'netch',76313:'netch',
 87666:'skeleton',89650:'skeleton',90747:'skeleton_archer',87906:'skeleton',89292:'skeleton',89301:'skeleton',88571:'mender',89752:'mender',89691:'mender'}
# What a second cast does while the helper is there, from the abilities named in the comments.
AGAIN={23304:[{'do':'hit','type':'shock','power':.0182,'at':'pet','size':6,'over':20,'tick':2}],                                            # 108844
 23316:[{'do':'hit','type':'shock','power':.0188,'at':'pet','size':6,'over':20,'tick':2},{'do':'stun','for':3,'at':'pet','size':6,'delay':2}],        # 77186, 77243
 23319:[{'do':'heal','power':0,'own':.3099,'at':'self'}],24613:[{'do':'heal','power':.15,'at':'self'}],24639:[{'do':'heal','power':.1549,'at':'self','size':28}],      # 76078, 108846, 77371
 24636:[{'do':'rage','by':60,'for':20,'at':'self'}],                                                                                         # 77354
 85982:[{'do':'hit','type':'magic','power':.14,'at':'target'}],85986:[{'do':'hit','type':'magic','power':.1446,'at':'target'}],85990:[{'do':'hit','type':'bleed','power':.1591,'at':'target'}]}      # 91974, 105921, 92160
# what the netches give
NETCH=[{'do':'buff','what':'Major Brutality','for':22.0,'at':'self'},{'do':'buff','what':'Major Sorcery','for':22.0,'at':'self'},{'do':'restore','by':5.0,'over':22.0,'tick':2.0,'at':'self'}]
# Weapon attacks: strength of a light one, how many times that a full heavy one is, seconds to draw it back, reach in meters, what it is made of, what
# it gives back. From the abilities of the same names; the bow's heavy one is 6.7 in the files and is held at 4.6 here, for its long charge is not worth more against our creatures.
BLOWS={**{w:dict(light=.05,heavy=2.67,charge=.75,range=0,type='physical',back='st') for w in('sword','axe','hammer','dagger')},
 **{w:dict(light=.05,heavy=3.06,charge=1.1,range=0,type='physical',back='st') for w in('greatsword','battle axe','maul')},
 'bow':dict(light=.045,heavy=4.6,charge=1.35,range=28,type='physical',back='st'),
 **{w+' staff':dict(light=.045,heavy=3.78,charge=c,range=28,type=t,back='mg') for w,c,t in(('inferno',1.1,'flame'),('ice',1.1,'frost'),('lightning',1.5,'shock'),('restoration',1.5,'magic'))}}
TYPES={'physical','flame','frost','shock','magic','poison','disease','bleed'}
def main(tables,lang,stats,out,clips):
    B=l.Book(tables,lang);T=B.T;R=lambda f:list(csv.DictReader(open(f'{stats}/{f}',encoding='utf8')))
    A={int(r['id']):r for r in R('abilities.csv')};E=collections.defaultdict(list);P=collections.defaultdict(dict)
    for r in R('ability_effects.csv'):E[int(r['id'])].append(r)
    for r in R('skill_ranks.csv'):P[r['progression']][r['form']]=r
    f=lambda i,k:float(A[i][k] or 0)
    def scale(i):
        """(share of the usual power, share of the caster's own health)"""
        b=T[0][i];r={}
        for k in range(4):
            c,v=b[len(b)-28+5*k],struct.unpack_from('<f',b,len(b)-27+5*k)[0]
            if c in(4,7,25,29,35) and 1e-4<v<50:r[c]=v
        return round(r.get(29,r.get(4,0)),5),round(r.get(7,0),5)
    odd=collections.Counter();holy=set()
    for r in R('skill_lines.csv'):
        if int(r['line']) in CLASS['Templar'] and r['progression']:holy|={int(F['ability']) for F in P[r['progression']].values()}
    def tidy(i,L):
        """Who gets what, where the records leave it to the game; twice the same is once; what cannot be done yet is dropped."""
        if i in FIX:return FIX[i]
        out=[];rest=any(p['do']=='restore' for p in L);t0=T[0][i][118]
        name,text=A[i]['name'],A[i]['description'].lower()
        def helpers(k,seen):
            if k in seen or k not in A:return
            seen.add(k)
            for e in E[k]:
                if e['type']=='Summon':yield k
                for x in e['sets_off'].split():
                    if x.split(':')[0] in('2','12','16'):yield from helpers(int(x.split(':')[1]),seen)
        help_=[]
        for k in helpers(i,set()):
            b=T[0][k];who=next((v for v in (u4(b,o) for o in range(len(b)-12,len(b)-44,-1)) if v in LOOK or v in(43078,45478,56578)),0)      # the monster stands at the end of the record
            if not who or help_:continue
            lasts=f(k,'duration_ms')/1000;h={'do':'summon','who':who,'name':re.sub(r'\^.*','',B.name(l.NPC,who) or ''),'look':LOOK.get(who,'shade'),'for':lasts if lasts<=25 and lasts!=5 else 0,'at':'self','blows':[]}
            if h['look']!='netch' and 'lastbones' not in name and 'Sacrifi' not in name:
                L8=foes.head(T[8][who])[0]
                for j in dict.fromkeys(u4(T[20][L8],29+12*q+8) for q in range(u4(T[20][L8],25))):
                    kinds={e['type'] for e in E.get(j,[])}
                    if j not in A or not kinds&{'Damage','Heal'} or not scale(j)[0]:continue
                    w={'power':scale(j)[0],'range':f(j,'range_cm')/100,'wait':f(j,'channel_ms')/1000 or 2.0}
                    if f(j,'radius_cm'):w['size']=f(j,'radius_cm')/100
                    if 'Heal' in kinds:w['heal']=True
                    if j in(33219,108936,51556):w['also']='Minor Maim'
                    if any(e['damage'] for e in E[j]):w['type']=next(e['damage'] for e in E[j] if e['damage'])
                    h['blows'].append(w)
            if 'lastbones' in name:h|={'for':8,'blows':[{'power':.1395,'range':3,'wait':2,'size':6,'once':True,'type':'disease'}],'late':2.5}       # it digs itself out for 2.5 s, runs up and bursts
            if 'Sacrifi' in name:L=L+[{'do':'bonus','what':'damage done %','by':15,'for':17 if 'Lord' in name else 7,'delay':2.5,'at':'self'}];h['for']=2.5
            if i in AGAIN:h|={'again':AGAIN[i]}|({'price':75} if h['look']=='petbear' else {})
            help_.append(h)
        if 'Netch' in name or 'Betty' in name:return NETCH+help_
        for p in L:
            if p.get('own') in(.2,.08) and not p.get('power') and i in holy:continue            # of a passive that all of the Templar's skills name, not of this one
            p=dict(p);d=p['do'];bad=d in('hit','stun','fear','disorient','snare','knockback','taunt','off') or d=='buff' and p['what'].split()[-1] in HARM or d=='bonus' and (p['what'] in('damage taken %','max health') and p['by']>0 or 'resistance' in p['what'] or 'monsters' in p['what'])
            if bad and p['at']=='self':p['at']='target'
            if not bad and p['at']=='target' and d not in('silence',):p['at']='self'
            if d=='snare' and p.get('by',0)<=-100:p['do']='root';p.pop('by')
            if d=='fear':p.pop('by',None)
            if d=='stun':p.pop('by',None)
            if d=='disorient':p['do']='stun'
            if d=='snare' and p['at']=='self' or p.get('if')=='low' and d!='hit':continue
            if d=='restore':
                if p['by']<200:continue
                p['by']=round(p['by']/120,2);p['res']='magicka' if not t0 else 'stamina'
            if d=='summon':continue
            if d in('charge','settarget','lightheavyattackoverride','resurrect','silence','dodge','reflection','damageimmune','flight','stealth'):continue
            if d=='hit' and p['at']=='around' and 'angle' not in p and ('in front of you' in text or 'enemies in front' in text or 'in a cone' in text):p['angle']=60       # ours: the files say how far, not how wide
            if p not in out:out.append(p)
        out+=help_
        if 'Glyphic' in name:out.append({'do':'heal','type':'magic','power':.03,'at':'self','size':8,'over':15,'tick':2})       # strength ours
        for p in [p for p in out if p.get('if')=='low']:                # an execution, and not the same blow again without its condition
            q={k:v for k,v in p.items() if k!='if'};out=[o for o in out if o!=q]
        return out
    def parts(i,cx,out,seen,depth=0):
        if i in seen or i not in A or depth>5:return
        seen=seen|{i};name=A[i]['name'];dur,tick,rad,ang,far=(f(i,k)/d for k,d in(('duration_ms',1000),('tick_ms',1000),('radius_cm',100),('angle_deg',1),('range_cm',100)))
        power,own=scale(i);cx=dict(cx)
        m=re.match(r'^(Major|Minor|Empower|Off Balance|Burning|Taunt$)\s*(\w*)$',name)
        if m and name!='Off Balance' and (dur or cx.get('if')=='inside'):
            out.append({'do':'taunt' if name=='Taunt' else 'buff','what':name,'for':dur or 1.2,**{k:cx[k] for k in('at','size','angle','over','tick','delay','if') if k in cx}});return
        if m and name=='Off Balance':out.append({'do':'off','for':dur or 7,**{k:cx[k] for k in('at','size') if k in cx}});return
        child=dict(cx)
        for e in E[i]:
            t=e['type'];v=float(e['value'] or 0);p=None;at=cx.get('at','target')
            if t in('Damage','Heal','DamageShield') and (power or own):
                p={'do':{'Damage':'hit','Heal':'heal','DamageShield':'shield'}[t],'power':power}
                if own:p['own']=own
                if t=='Damage':p['type']=e['damage'] or 'magic'
                if t=='DamageShield':p['for']=dur or 6
                elif dur and tick and not cx.get('tick'):p|={'over':dur,'tick':tick}
                if rad and t!='DamageShield' and not(t=='Heal' and rad>20):at='around';p|={'size':rad}|({'angle':ang} if 0<ang<360 else {})
                if t!='Damage':at=at if at in('ground',) else 'self'
            elif t=='AreaEffect':
                child|={'at':'ground' if far>3 or cx.get('at')=='ground' else 'around','size':rad or cx.get('size',5)}
                if dur and any(x.split(':')[0] in('30','4') for x in e['sets_off'].split()):child|={'over':dur,'tick':tick or 1}
            elif t in('Stun','Fear','Disorient','Snare','Knockback') and (dur or t=='Knockback'):
                p={'do':t.lower(),'for':dur or 2}
                if v:p['by']=v/100 if t=='Knockback' else v
                if rad:p['size']=rad;at='around'
            elif t in('Leap','Blink'):p={'do':t.lower(),'by':abs(v)/100};at='self'
            elif t=='CombatResource' and v:p={'do':'restore','by':v};at='self'
            elif t=='Bonus' and cx.get('if')=='inside' and v and e['bonus'] and ':' not in e['bonus']:p={'do':'bonus','what':e['bonus'],'by':v,'for':1.2};at='self'
            elif t=='Bonus' and dur and v and e['bonus'] and ':' not in e['bonus']:p={'do':'bonus','what':e['bonus'],'by':v,'for':dur}
            elif t in('Summon','Resurrect','Flight','Dodge','DamageImmune','Reflection','Block','Stealth','Silence','LightHeavyAttackOverride','Charge','SetTarget'):p={'do':t.lower(),'for':dur}
            if p:out.append(p|{'at':at}|{k:cx[k] for k in('size','angle','over','tick','delay','if') if k in cx and k not in p})
            elif t not in('AreaEffect','None','ActionList','RemoveType','RegisterTrigger','Immunity','SetCooldown','ModifyCooldown','GrantAbility'):odd[t]+=1
            for x in e['sets_off'].split():
                k,j=map(int,x.split(':'));c=dict(child)
                if k==6 or k==17:pass
                elif k==2 or k==12 or k==16:c={**{q:w for q,w in child.items() if q in('delay','if') or child.get('at')=='ground'},'at':child['at'] if child.get('at')=='ground' else 'self'}
                elif k==4 and dur:c|={'over':dur,'tick':tick or 1}
                elif k==30:c|={'at':'ground' if child.get('at')=='ground' else 'around'}
                elif k==29:c|={'at':child.get('at','self'),'if':'inside'}|({'over':dur,'tick':1} if dur else {})
                elif k==34:c={'at':child.get('at','self'),'size':child.get('size',5),'delay':dur}      # when the area ends
                elif k==27:c={'at':'around','size':child.get('size',5),'delay':3}                     # when somebody steps in
                elif k==8 and dur:c['delay']=round(cx.get('delay',0)+dur,2)
                elif k==5 and t=='RegisterTrigger':c['if']='low'
                else:continue
                parts(j,c,out,seen,depth+1)
    def moves(i):
        """the clips of the body, joined: start, cast, end"""
        d=T[27].get(u4(T[0][i],100));o=38;r=[]
        for _ in range(min(u4(d,34),99) if d else 0):
            if o+33>len(d):break
            k,j=d[o],u4(d,o+1)
            if k in(1,12) and j in T[31 if k==1 else 110]:r.append([x.decode().lower() for x in re.findall(rb'[A-Za-z][A-Za-z0-9_]{4,60}',T[31 if k==1 else 110][j][25:])][:3])
            n=int.from_bytes(d[o+9:o+11],'big');o+=33+(n if n<60 else 0)
        return r
    mv=collections.defaultdict(dict)
    for r in R('moves.csv'):mv[r['move'].lower()][int(r['stance'])]=int((re.search(r'=(\d+)',r['men'] or '') or [0,0])[1])
    STANCE={'two':(10,11,1),'shield':(6,7,4,5,1),'dual':(8,9,1),'bow':(12,1),'staff':(13,16,17,18,1),'resto':(18,13,16,17,1),'':(1,4,5,6,7,8,9,10,11,12,13)}
    need={}
    def clip(i,w):
        for names in moves(i):
            C=[next((mv[n][s] for s in STANCE[w] if mv.get(n,{}).get(s)),0) for n in names]
            if C and C[0]:
                key='k'+str(C[0]);need[key]='+'.join(str(c) for c in C if c);return key
        return ''
    L={int(r['line']):r for r in R('skill_line_xp.csv')};rows=collections.defaultdict(list)
    for r in R('skill_lines.csv'):rows[int(r['line'])].append(r)
    def skill(i,w,passive):
        a=A[i];s={'id':i,'name':a['name'],'text':a['description']}
        if passive:
            s['parts']=[{'do':'bonus','what':e['bonus'],'by':float(e['value'])} for e in E[i] if e['type'] in('Bonus','None') and e['value'] not in('','0') and e['bonus'] and ':' not in e['bonus']];return s
        c=int(a['cost'] or 0)&0xffff;p=[];parts(i,{'at':'target'},p,frozenset())
        s|={'cost':c,'cast':f(i,'cast_ms')/1000,'range':f(i,'range_cm')/100,'parts':tidy(i,p),'stamina':bool(T[0][i][118]),'clip':clip(i,w)}
        if f(i,'channel_ms') and f(i,'channel_ms')<9000:s['channel']=f(i,'channel_ms')/1000
        return s
    res={}
    out_={'blows':BLOWS,'lines':[]}
    for line,(w,c) in {**{k:(v,'') for k,v in WEAPON.items()},**{q:('',c) for c,v in CLASS.items() for q in v}}.items():
        if line not in rows:print('no line',line);continue
        e={'id':line,'name':rows[line][0]['name'],'weapon':w,'class':c,'xp':[int(x) for x in L[line]['total_experience_at_each_rank'].split('/')] if '/' in L[line]['total_experience_at_each_rank'] else [int(v) for k,v in L[line].items() if k not in('line','name') and v and not isinstance(v,list)]+[int(x) for x in L[line].get(None,[])],'skills':[]};last={}
        for r in rows[line]:
            if r['progression']:
                F=P[r['progression']];s=skill(int(F['base']['ability']),w,False);s['rank']=int(r['needs_rank']);s['grows']=[int(F['base'][f'xp{k}'] or 0) for k in(1,2,3,4)]
                s['ultimate']=0<s['cost']<=500 or s['id']==85982;s['forms']=[skill(int(F[m]['ability']),w,False) for m in('morph 1','morph 2') if m in F]
                e['skills'].append(s)
            else:
                i=int(r['ability']);s=skill(i,w,True);s|={'rank':int(r['needs_rank']),'passive':True}
                if s['name'] in last:last[s['name']]['more'].append({k:s[k] for k in('id','text','parts','rank')})
                else:s['more']=[];last[s['name']]=s;e['skills'].append(s)
        out_['lines'].append(e)
    json.dump(out_,open(out,'w',encoding='utf8'),ensure_ascii=False,indent=1);open(clips,'w').write(' '.join(f'{k}={v}' for k,v in need.items()))
    print(len(out_['lines']),'lines',sum(not s.get('passive') for e in out_['lines'] for s in e['skills']),'skills',len(need),'moves; left out:',dict(odd))
if __name__=='__main__':main(*sys.argv[1:])
