"""Turn ZeniMax's published addon documentation into lua/api.lua: which functions, methods, events and constants exist and what kind of
thing each returns. usage: eso_api.py ESOUIDocumentation.txt [constants.json from tools/AmaranthProbe] > lua/api.lua

The documentation names the constants but not their numbers. Without the probe's file each group is simply counted from 0, which is
right wherever only the names are used."""
import sys,re,json,os
doc=open(sys.argv[1],encoding='utf8').read().replace('\r','');real=json.load(open(sys.argv[2])) if len(sys.argv)>2 else {}
KIND={'bool':'b','string':'s','textureName':'s','object':'o','function':'f','table':'t','types':'x','id64':'n'}
def kinds(s):
    out=''
    for t in re.findall(r'\*(\[?[^*]+?)\* _',s):out+='x' if ':nilable' in t else KIND.get(t,'n')
    return out
part={};cur=None
for l in doc.split('\n'):
    if l.startswith('h2. '):cur=l[4:].strip();part[cur]=[]
    elif cur:part[cur].append(l)
def functions(lines):
    r={};last=None
    for l in lines:
        m=re.match(r'\* ([A-Za-z_]\w*)(?: \*[\w-]+\*)*\s*\(',l)
        if m:last=m[1];r.setdefault(last,'')
        elif last and '_Returns:_' in l:r[last]=kinds(l)
    return r
F=functions(part['VM Functions']);F.update(functions(part['Game API']))
O={};name=None;b=[]
for l in part['Object API']+['h3. end']:
    if l.startswith('h3. '):
        if name:O[name]=functions(b)
        name,b=l[4:].strip(),[]
    else:b.append(l)
for o in('WindowManager','ScriptEventManager','AnimationManager','AddOnManager'):F.update({k:v for k,v in O.get(o,{}).items() if k not in F})
E=[m for l in part['Events'] for m in re.findall(r'^\* (EVENT_\w+)',l)]
C={'MOUSE_BUTTON_INDEX_LEFT':1,'MOUSE_BUTTON_INDEX_RIGHT':2,'MOUSE_BUTTON_INDEX_MIDDLE':3,'TOPLEFT':3,'TOP':1,'TOPRIGHT':9,'LEFT':2,'CENTER':128,'RIGHT':8,'BOTTOMLEFT':6,'BOTTOM':4,'BOTTOMRIGHT':12,'NONE':0,
  # numbers addon authors rely on, long known; the rest waits for the probe
  'ALLIANCE_NONE':0,'ALLIANCE_ALDMERI_DOMINION':1,'ALLIANCE_EBONHEART_PACT':2,'ALLIANCE_DAGGERFALL_COVENANT':3,'NUM_ALLIANCES':3,
  'UNIT_REACTION_DEFAULT':0,'UNIT_REACTION_HOSTILE':1,'UNIT_REACTION_NEUTRAL':2,'UNIT_REACTION_FRIENDLY':3,'UNIT_REACTION_PLAYER_ALLY':4,'UNIT_REACTION_NPC_ALLY':5,'UNIT_REACTION_DEAD':6,'UNIT_REACTION_COMPANION':7,
  'COMBAT_MECHANIC_FLAGS_INVALID':0,'COMBAT_MECHANIC_FLAGS_MAGICKA':1,'COMBAT_MECHANIC_FLAGS_WEREWOLF':2,'COMBAT_MECHANIC_FLAGS_STAMINA':4,'COMBAT_MECHANIC_FLAGS_ULTIMATE':8,'COMBAT_MECHANIC_FLAGS_MOUNT_STAMINA':16,'COMBAT_MECHANIC_FLAGS_HEALTH':32,'COMBAT_MECHANIC_FLAGS_DAEDRIC':64,
  'BAG_WORN':0,'BAG_BACKPACK':1,'BAG_BANK':2,'BAG_GUILDBANK':3,'BAG_BUYBACK':4,'BAG_VIRTUAL':5,'BAG_SUBSCRIBER_BANK':6,
  'CURT_NONE':0,'CURT_MONEY':1,'CURT_ALLIANCE_POINTS':2,'CURT_TELVAR_STONES':3,'CURT_WRIT_VOUCHERS':4,
  'ACTION_BAR_FIRST_NORMAL_SLOT_INDEX':2,'ACTION_BAR_SLOTS_PER_PAGE':6,'ACTION_BAR_ULTIMATE_SLOT_INDEX':7,'ACTION_BAR_NUM_SLOTS':8,'MAX_ACTION_BAR_ABILITY_SLOTS':5,'ACTION_BAR_UTILITY_BAR_SIZE':8,
  'NUM_LOCKPICK_CHAMBERS':5,'QUEST_MAIN_STEP_INDEX':1,
  'HOTBAR_CATEGORY_PRIMARY':0,'HOTBAR_CATEGORY_BACKUP':1,'HOTBAR_CATEGORY_OVERLOAD':2,'HOTBAR_CATEGORY_WEREWOLF':3,'HOTBAR_CATEGORY_TEMPORARY':4,'HOTBAR_CATEGORY_DAEDRIC_ARTIFACT':5,'HOTBAR_CATEGORY_COMPANION':6,'HOTBAR_CATEGORY_CHAMPION':7,
  'HOTBAR_CATEGORY_QUICKSLOT_WHEEL':10,'HOTBAR_CATEGORY_ALLY_WHEEL':11,'HOTBAR_CATEGORY_MEMENTO_WHEEL':12,'HOTBAR_CATEGORY_TOOL_WHEEL':13,'HOTBAR_CATEGORY_EMOTE_WHEEL':14,'COMBAT_MECHANIC_FLAGS_MAX_INDEX':7,
  **{'HOUSING_FURNITURE_LOCATION_FILTER_'+x:1<<i for i,x in enumerate(('ALL','BACKPACK','BANK','STORAGE','COLLECTIBLES','FURNITURE_VAULT'))},'MAX_JOURNAL_QUESTS':25,'NUM_LOCKPICK_CHAMBER_STATES':5,'TRADE_NUM_SLOTS':5,'MAX_CHATTER_OPTIONS':10,'NUM_COMBAT_RELATED_EQUIP_SLOTS':16};G=[];g=None
for l in part['Global Variables']:
    if l.startswith('h5. '):g=(l[4:].strip(),[]);G.append(g)
    else:
        m=re.match(r'\* (\w+)',l)
        if m and g:g[1].append(m[1])
for t,names in G:
    # the "nothing" value of a group comes first, whatever its place in the alphabet
    first=[n for n in names if re.search(r'(_NONE|_INVALID\w*|_INVALID_TYPE|_UNSET)$',n)];n=0;bits='Flag' in t
    for c in first+[x for x in names if x not in first]:
        if c not in C:C[c]=n
        n=(n*2 if n else 1) if bits else n+1
    if names and t!='Globals':
        p=names[0]
        for x in names:
            while not x.startswith(p):p=p[:-1]
        p=p[:p.rfind('_')+1] if '_' in p else ''
        v=[C[x] for x in names]
        if bits:v=[x for x in v if x] or v
        if p:
            for a,b in(('ITERATION_BEGIN',min(v)),('MIN_VALUE',min(v)),('ITERATION_END',max(v)),('MAX_VALUE',max(v))):C.setdefault(p+a,b)
if os.environ.get('ESO_CODE'):  # ZeniMax's own checks ("X_MAX_VALUE == 10") say how high a group really goes
    code=''.join(open(os.path.join(r,f),errors='ignore').read() for r,_,fs in os.walk(os.environ['ESO_CODE']) for f in fs if f.endswith('.lua'))
    for a,b in re.findall(r'assert\((?:(?:\d+) == )?([A-Z_0-9]+_(?:MAX_VALUE|ITERATION_END)) == (\d+)',code):C[a]=int(b)
    C['BAG_MAX_VALUE']=20
    # functions ZeniMax's own code calls but nobody documented
    clean=re.sub(r'--[^\n]*','',code);made=set(re.findall(r'function ([A-Za-z_]\w*)\s*\(',clean))|set(re.findall(r'\b([A-Za-z_]\w*)\s*=',clean))
    for f in set(re.findall(r'(?<![\w.:\"])((?:Get|Is|Has|Can|Does|Do|Are|Should|Set|Request|Clear)[A-Z]\w+)\s*\(',clean)):
        if f not in F and f not in made:F[f]='n' if f.startswith('Get') else 'b' if re.match('Is|Has|Can|Does|Do[A-Z]|Are|Should',f) else '';print('undocumented',f,file=sys.stderr)
for i,e in enumerate(E):C.setdefault(e,65536+i)
C.update({k:v for k,v in real.items() if isinstance(v,(int,float))})
def lua(d,q):return '{'+','.join(f'{k}={q(v)}' for k,v in sorted(d.items()))+'}'
H={};n=None
for l in part['UI XML Layout']:
    m=re.match(r'h5\. (On\w+)',l);n=m[1] if m else None if l.startswith('h') else n
    m=re.match(r'\* ScriptArguments: local (.*) = \.\.\.',l)
    if m and n:H.setdefault(n,m[1])
H.update(AnimationUpdate='self, progress',AnimationOnPlay='self, animatingControl',AnimationOnStop='self, animatingControl, completedPlaying',TimelineOnPlay='self',TimelineOnStop='self, completedPlaying')
print('-- Made by tools/eso_api.py from the addon documentation ZeniMax publishes. b yes/no, n number, s words, o control, x may be nothing.')
s=lambda v:f'"{v}"'
print('return {functions='+lua(F,s)+',\nobjects={'+',\n'.join(f'{k}={lua(v,s)}' for k,v in O.items())+'},\nhandlers='+lua(H,s)+',\nconstants='+lua(C,lambda v:repr(v))+'}')
print(len(F),'functions',sum(map(len,O.values())),'methods',len(E),'events',len(C),'constants',file=sys.stderr)
