"""What creatures and chests really drop, from UESP's log of what players looted, brought down to a first island's level.
usage: loot.py TABLES.pkl LANG.pkl LOOT.csv WORLD_DIR      TABLES, LANG: see eso_tables.py
LOOT.csv is the file a person downloads from the UESP log viewer (record=npcLoot, filter=zone, format=csv). ESO keeps loot tables on its servers,
so this is the only source. Loot grows with the player's level: a rubedite axe from a bandit is the iron axe of a beginner, so all tiers of
one thing are counted together as its first. Gold is brought down with ESO's own worth of things per level (GlobalItemDataDef, 73).
Left out: what later updates put into every pocket (leads, furniture plans, poisons, treasure maps). Writes WORLD_DIR/loot.json."""
import sys,csv,json,re,struct,os,collections
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import local_quests as l
LEVEL,LOGGED=4,50
KIN={'Wolf':'wolf','Bear':'bear','Frostbite Spider':'spider','Mudcrab':'mudcrab','Deathclaw':'deathclaw','Skeletal Warrior':'skeleton','Skeletal Archer':'skeleton','Scamp':'scamp','Severin Charnis':'severin',
 'Njordunn Oath-Breaker':'oathbreaker',**{f'Frostedge {n}':'frostedge' for n in('Bulwark','Brigand','Deadeye','Sentry')},**{f'Covenant {n}':'covenant' for n in('Soldier','Bravo','Guardian','Marksman','Incendiary')}}
# things that are opened, caught or fished: what counts as theirs, and whether they give exactly one thing. The rest in the log is from later levels
OTHER={'butterfly':(r'^Butterfly(\^n)?$',r'^(Insect Parts|Butterfly Wing)',0),'torchbug':(r'^Torchbug(\^n)?$',r'^(Insect Parts|Torchbug Thorax)',0),'fish':(r'^(Saltwater )?Fishing Hole$',r'^(Dhufish|Longfin|Minnow|Inner Sea Scalyfin|Wet Gunny Sack)',1),
 'trove':(r'^Thieves Trove$',r'^(Lockpick|Large Stolen Shipment|Coarse Chalk|Counterfeit Pardon|Roguish)|of the Trainee$',0),'safebox':(r'^Safebox',r'^(?!Cloudy|Lorkhan|Gold)',1),'pocket':(r'^(Backpack|Sack|Nightstand|Dresser|Barrels?|Wardrobe)$',r'^(?!Gold)',1),'sack':(r'^Wet Gunny Sack$',r'^(?!Gold)',1),'shipment':(r'^Large Stolen Shipment$',r'^(?!Gold)',1),
 'plant':(r"^(Blessed Thistle|Blue Entoloma|Bugloss|Columbine|Corn Flower|Dragonthorn|Emetic Russula|Imp Stool|Lady's Smock|Luminous Russula|Mountain Flower|Namira's Rot|Stinkhorn|Violet Coprinus|White Cap|Wormwood)$",r'^(Worms|Crawlers)',0),
 'cloth':(r'^(Jute|Flax|Cotton|Ancestor Silk)$',r'^(Worms|Crawlers)',0)}
BAIT={'Insect Parts':'River','Crawlers':'Foul','Worms':'Saltwater','Guts':'Lake','Minnow':'Lake','Shad':'River','Chub':'Saltwater','Fish Roe':'Foul'}
FILET=33753,64222      # what a fish becomes, and what one in a hundred holds: Fish and Perfect Roe
CHEST={f'Chest ({n})':n for n in('Simple','Intermediate','Advanced','Master')}
TIER=[(r'^(Ancestor Silk|Shadowspun|Linen|Cotton|Spidersilk|Ebonthread|Kresh|Ironthread|Silverweave|Void Cloth) ','Homespun '),(r'^(Rubedite|Voidsteel|Voidstone|Steel|Orichalc|Orichalcum|Dwarven|Ebony|Calcinium|Galatite|Quicksilver) ','Iron '),
 (r'^(Rubedo|Topgrain|Fell|Thick|Iron|Superb|Shadow|Leather|Hide)( Hide| Leather)? Scraps$|^(Hide|Leather) Scraps$','Rawhide Scraps'),(r'^(Rubedo Leather|Full-Leather|Hide|Leather|Fell|Brigandine|Ironhide|Superb|Shadowhide) ','Rawhide '),
 (r'^(Ruby Ash|Oak|Beech|Hickory|Yew|Birch|Ash|Mahogany|Nightwood) ','Maple '),(r'^(Essence|Tincture|Serum|Dram|Effusion|Potion|Draught|Solution|Philter|Elixir|Panacea|Distillate) of ','Sip of '),
 (r'^(Diamond|Platinum|Garnet|Copper|Silver|Electrum|Emerald|Turquoise) (Ring|Necklace)$',r'Pewter \2'),(r'^.*Glyph of ','Trifling Glyph of '),(r'^Grand Soul Gem','Soul Gem')]
OUT=re.compile(r'Poison|Blueprint|Diagram|Design|Formula|Pattern|Praxis|Recipe|Treasure Map|Skull$|Brazier|Carvings|Malachite|Hidden Treasure|Companion|Lead|Motif|Survey|Outlaw|Decorative Wax|Clean Pelt|Heartwood|Bast|Resin|Regulus|Mundane Rune')
def kind(n,t):
    if n in('Lockpick',):return 'tool'
    if n.split(',')[0] in BAIT:return 'bait'
    if t=='Container' or n in('Dhufish','Longfin'):return 'box'
    if t in('Apparel','Weapon','Jewelry') or re.match(r'(Iron|Rawhide|Homespun|Maple|Pewter) (?!Scraps|Ore)',n) or 'of the Trainee' in n:return 'gear'
    return 'trophy' if t in('Trash','Treasure','Trophy','None') or 'Sip of' in n else 'material'
def looks(B,t,lv):
    v=B.T[104].get(l.u(t,53+4*lv)) if l.u(t,49)==50 and len(t)>=57+4*lv else None
    return () if not v else {l.u(v,25)}|{l.u(v,37+8*k) for k in range(l.u(v,29)) if 41+8*k<=len(v)}
def main(tables,lang,log,out):
    B=l.Book(tables,lang);g=next(iter(B.T[73].values()));worth=lambda lv:int.from_bytes(g[29+32*lv+24:29+32*lv+28],'big')
    W={}
    for (i,k),v in B.L[l.WORN].items():
        if k==0:W.setdefault(re.sub(r'\^.*','',v).lower(),i)
    seen=collections.defaultdict(collections.Counter);total=collections.Counter();gold=collections.defaultdict(lambda:[0,0]);many=collections.defaultdict(lambda:[0,0]);what={};value={};style=collections.defaultdict(collections.Counter)
    R=list(csv.DictReader(open(log,encoding='utf8',errors='replace')))
    for r in R:
        k=KIN.get(r['name']) or CHEST.get(r['name']) or next((q for q,v in OTHER.items() if re.search(v[0],r['name'])),None);n=r['itemName'];c=int(r['count'] or 0)
        m=re.search(r'item:(\d+):\d+:(\d+)',r['itemLink']);lv=int(m[2]) if m else 99
        if n in BAIT:n=f'{n}, {BAIT[n]} Bait'
        for a,b in TIER:
            if re.search(a,n):n=re.sub(a,b,n);break
        if int(r['value'] or -1)>0 and int(r['quality'] or 0)>0+('Hide' in n or n in('Carapace',))*-1 and lv<=9 and n==r['itemName']:value[n]=min(value.get(n,9**9),int(r['value']))
        j=re.search(r'item:([\d:]+)',r['itemLink']);j=j and j[1].split(':')
        if j and len(j)>15 and j[15]!='0':style[n][int(j[15])]+=1
        if not k or k=='pocket' and r['itemType']!='Treasure':continue      # what townspeople carry: nobody logged it here, so the valuables from their homes
        if r['itemName']=='__totalCount':total[k]+=c;continue
        if n=='Gold':gold[k][0]+=c;gold[k][1]+=int(r['qnt']);continue
        if not n or (not re.search(OTHER[k][1],n) if k in OTHER else OUT.search(n)):continue
        seen[k][n]+=c;q=many[k,n];q[0]+=c;q[1]+=int(r['qnt'] or c);what.setdefault(n,(int(m[1]) if m else 0,r['itemType']))
    items={};loot={};locks={};share=worth(LEVEL)/worth(LOGGED)
    for k in total:
        L=[]
        for n,c in seen[k].most_common(40):
            p=c/total[k]
            if (p<.004 or c<2) and not(k in OTHER and OTHER[k][2]):continue
            i,t=what[n];key={'Sip of Health':'heal','Sip of Magicka':'spark','Sip of Stamina':'vigor','Lockpick':'lockpick'}.get(n)
            if not key:
                known=W.get(n.lower().split(',')[0] if n.split(',')[0] in BAIT else n.lower(),i);key='loot_'+re.sub(r'\W+','_',n.lower());b=B.T[4].get(known);f=struct.unpack_from('<f',b,68)[0] if b else 0
                items[key]={'name':n,'kind':kind(n,t),'value':value.get(n,worth(LEVEL+1) if kind(n,t)=='gear' else max(0,round(min(f,2)*worth(1)))),'text':B.text(228378404,known),'picture':i or known}|(l.gear(B,i,LEVEL,style[n].most_common(1)[0][0] if style[n] else 0) if kind(n,t)=='gear' else {})
            most=max(1,round(many[k,n][1]/many[k,n][0]));L.append([key,round(min(1,p),4),1,most*2-1])
        if k in OTHER and OTHER[k][2]:L=[[q[0],seen[k][n],q[2],q[2] if k=='shipment' else q[3]] for q,n in zip(L,[n for n,_ in seen[k].most_common(40)])]
        c,q=gold[k];e={'one' if k in OTHER and OTHER[k][2] else 'items':L}
        if c/total[k]>.03:mid=q/c*share;e|={'gold':[max(1,round(mid*.5)),max(1,round(mid*1.5))],'gold_chance':round(min(1,c/total[k]),3)}
        (locks if k in CHEST.values() else loot)[k]=e
    loot['trove']|={'gold':locks['Simple']['gold']}                # UESP: "a leveled amount of gold", which the log leaves out: a simple chest's
    for i in(*FILET,42878):
        n=B.name(l.WORN,i);items['usedbait' if i==42878 else 'loot_'+re.sub(r'\W+','_',n.lower())]={'name':n[:1].upper()+n[1:],'kind':'trophy' if i==42878 else 'material','value':1 if i==FILET[0] else 50 if i==FILET[1] else 0,'text':B.text(228378404,i),'picture':i}
    for k,v in items.items():
        if v['name'] in('Dhufish','Longfin'):v['holds']={'items':[['loot_fish',1,1,1],['loot_perfect_roe',.01,1,1]]}
    items['loot_wet_gunny_sack']['holds']=loot.pop('sack');items['loot_large_stolen_shipment']['holds']=loot.pop('shipment')
    for v in items.values():
        if v['name']=='Counterfeit Pardon Edict':v|={'kind':'potion','pardon':500}       # as UESP's page on justice has it
    # a new character's sword, and what weapon damage and heavy armor are at every level up to the top
    items['start_sword']={'name':'Iron Sword','kind':'gear','value':worth(1),'text':'','picture':45230}|l.gear(B,45230,1)
    scale={k:[struct.unpack_from('>I',g,29+32*lv+4*j)[0] for lv in range(67)] for k,j in(('power',0),('armor',3))};scale['power']=[round(v*.85) for v in scale['power']]
    json.dump({'items':items,'loot':loot,'locks':locks,'scale':scale,'worn':['start_sword']},open(out+'/loot.json','w',encoding='utf8'),ensure_ascii=False,indent=1)
    # which looks are staves: they are held and swung in a way of their own, and the models do not say what they are
    staves={u for t in B.T[201].values() if t[26]==1 and t[30] in(9,12,13,15) for lv in range(50) for u in looks(B,t,lv)}
    where=os.path.join(out,'..','weapons');os.path.isdir(where) and json.dump(sorted(staves),open(where+'/staves.json','w'))
    for k,e in {**loot,**locks}.items():print(k,total[k],e.get('gold'),e.get('gold_chance'),[(q[0].replace('loot_',''),q[1]) for q in e.get('items') or e['one']][:12])
    print(len(items),'items',[(v['name'],v['kind'],v['value']) for v in items.values()][:60])
if __name__=='__main__':main(*sys.argv[1:])
