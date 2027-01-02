"""How our own people stand and what they hold, taken from ESO's records.  usage: export_poses.py people.json STATS_DIR PEOPLE_DIR [WEAPONS_DIR [content/N.json ...]]
Reads each person's NPC number, looks up the posture in npc_postures.csv (tools/eso_tables.py), writes PEOPLE_DIR/poses.json and
adds the clips it needs to the shared extra.json/.bin through export_clips.py. A woman plays the women's version of a move when ESO
has one (moves.csv). Mugs, hammers and ladles go through export_weapons.py. Face-only and running clips are left out.
Someone without a posture simply has the standard stand, the body's own Idle, and never fidgets: that is most of ESO's people.
content/N.json: somebody placed there with an "npc" number of its own (hurt, say, or waiting at a tomb) stands the way that record does,
written as "body@number"."""
import sys,json,csv,re,subprocess,os
people,stats,out=sys.argv[1:4];P={k:v.get('pose',v['npc']) for k,v in json.load(open(people)).items() if v.get('npc')};here=os.path.dirname(os.path.abspath(__file__))
for f in sys.argv[5:]:P|={f"{n['body']}@{n['npc']}":n['npc'] for n in json.load(open(f)).get('npcs',[]) if 'npc' in n and 'body' in n}
R={int(r['npc']):r for r in csv.DictReader(open(stats+'/npc_postures.csv',encoding='utf8')) if int(r['npc']) in P.values()};S={};C={}
W={r['move']:r['women'].split('=') for r in csv.DictReader(open(stats+'/moves.csv',encoding='utf8')) if r['stance']=='1' and r['women']!=r['men']}
def use(q,sex,loop=False):
    """'name=file' -> the clip this body plays for it, noted for export; '' if there is none"""
    n,_,f=q.lower().partition('=')
    if sex=='F' and n in W:n,f=W[n]
    if not f.isdigit():return ''
    if loop or n not in C:C[n]=f+(':loop' if loop else '')
    return n
for body,n in P.items():
    r=R.get(n);f=f"{out}/{body.split('@')[0]}.json"
    if not r or not os.path.exists(f):continue
    sex=json.load(open(f)).get('sex','M');loop=use(r['loop'],sex,True);more=[]
    for q in r['others'].split():
        m=q.partition('=')[0].lower()
        if loop and re.match(r'(e_|l_idle)',m) and not re.search(r'_vo|start|end$',m):
            m=use(q,sex)
            if m and m!=loop and m not in more:more.append(m)
        if len(more)==6:break
    S[body]=dict(loop=loop,fidgets=more,turns=r['turns_to_player']!='0')
    if r['walk'] and not r['walk'].lower().startswith('l_walk='):S[body]['walk']=use(r['walk'],sex,True)
    if r['left'] or r['right']:S[body]['holds']=[[int(x) for x in r[h].split()] for h in('left','right')]
have={c['name']:c['loop'] for c in json.load(open(out+'/extra.json'))['clips']};need=[f'{k}={v}' for k,v in C.items() if have.get(k)!=v.endswith(':loop')]
props=sorted({g for q in S.values() for h in q.get('holds',[]) for g in h})
print(len(S),'of',len(P),'people have a posture of their own;',len(need),'clips to fetch;',len(props),'things held',props)
if need:subprocess.run([sys.executable,here+'/export_clips.py',out,'+add',*need],check=True)
if props and len(sys.argv)>4:subprocess.run([sys.executable,here+'/export_weapons.py',sys.argv[4],*map(str,props)],check=True)
json.dump(S,open(out+'/poses.json','w'),indent=0)
