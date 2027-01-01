"""Where people stand and which world a scripted scene is in, from the quest markers.  usage: eso_places.py TABLES.pkl LANG.pkl ZONES.json STATS_DIR
A quest objective names who to talk to (as an NPC number, or in its text) and which marker shows the way; markers carry position and world.
Scenes carry a position only. One counts as placed when every marker within 15 m of it lies in the same world.
Checked against players' recorded quest givers: people found in both lists are 8 m apart (median, 458 of them; about 730 m when shuffled),
and 77 of 84 scenes land in the right world. Run after eso_tables.py; it rewrites scenes.csv with two more columns."""
import sys,csv,re,json,pickle,collections
from eso_tables import objectives
def main(tables,lang,zones,out):
    T=pickle.load(open(tables,'rb'));L=pickle.load(open(lang,'rb'));text=lambda t:{i:v.split('^')[0] for (i,k),v in L[t].items() if k==0}
    npc,goal,zone=text(8290981),text(7949764),text(162658389);place={}
    for z,w in json.load(open(zones))['zone_to_world'].items():place.setdefault(str(w),zone.get(int(z),''))
    M={r['marker']:r for r in csv.DictReader(open(out+'/markers.csv'))};names=collections.defaultdict(list)
    for i,n in npc.items():
        if len(n)>3:names[n.lower()].append(i)
    rows={}
    for c,(kind,_,ak,av,targets,marks) in objectives(T).items():
        t=goal.get(c,'');who=i=None;said=re.match(r'(?:Talk|Speak|Return|Report) (?:to|with) (?:the )?([^<]+)$',t)
        if kind==2 and targets and targets[0] in npc:i=targets[0]
        elif kind==9 and ak and ak[0]==3 and av and av[0] in npc and '<<1' in t:i=av[0]     # kind 3: the text's blank is an NPC
        elif kind==9 and said and said[1].strip().lower() in names:
            who=said[1].strip();f=names[who.lower()];i=f[0] if len(f)==1 else ''
        else:continue
        for m in map(str,marks):
            m=M.get(m)
            if m and m['world'] in place:rows.setdefault((who or npc[i],m['world'],round(float(m['x_m'])),round(float(m['z_m']))),[who or npc[i],i,m['world'],place[m['world']],m['x_m'],m['y_m'],m['z_m'],m['room'],t])
    with open(out+'/npc_spots.csv','w',newline='',encoding='utf8') as f:
        w=csv.writer(f);w.writerow('name npc world place x y z room objective'.split());w.writerows(sorted(rows.values(),key=lambda r:(int(r[2]),r[0])))
    grid=collections.defaultdict(list)
    for m in M.values():p=tuple(float(m[k]) for k in('x_m','y_m','z_m'));grid[tuple(int(v//15) for v in p)].append((p,m['world']))
    S=list(csv.DictReader(open(out+'/scenes.csv',encoding='utf8')));n=0
    for r in S:
        p=tuple(float(r[k]) for k in('x_m','y_m','z_m'));c=[int(v//15) for v in p];near=set()
        for a in(-1,0,1):
            for b in(-1,0,1):
                for d in(-1,0,1):near|={w for q,w in grid.get((c[0]+a,c[1]+b,c[2]+d),()) if sum((x-y)**2 for x,y in zip(p,q))<225}
        r['world']=near.pop() if len(near)==1 else '';r['place']=place.get(r['world'],'');n+=r['world']!=''
    with open(out+'/scenes.csv','w',newline='',encoding='utf8') as f:w=csv.DictWriter(f,S[0].keys());w.writeheader();w.writerows(S)
    print(len(rows),'spots for',len({r[0] for r in rows.values()}),'people in',len({r[2] for r in rows.values()}),'worlds;',n,'of',len(S),'scenes placed')
if __name__=='__main__':main(*sys.argv[1:])
