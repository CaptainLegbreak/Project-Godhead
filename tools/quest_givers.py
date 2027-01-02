"""Real quest-giver positions in world metres, from the LibQuestData addon (MIT, players' recordings).
usage: quest_givers.py LIBQUESTDATA_DIR maps.json zones.json OUT.csv      (make the two json files with map_scale.py)
The addon stores 0..1 positions on a map. Table 72 gives each map's rectangle in continent units and table 50 gives each
zone's scale and origin, so  metres = ((left - origin) + x * width) / scale / 100.
The run prints how well this agrees with the raw 3D positions some records also carry. Giver ids below 500000 are table 8 NPC numbers."""
import re,json,sys,csv
def load(d):
    rd=lambda p:open(d+'/'+p,encoding='utf8').read()
    t=re.sub(r'--.*','',re.sub(r'--\[\[.*?\]\]','',rd('data/LibQuestData_QuestLocations.lua'),flags=re.S));M={};rec=None;cur=None
    for ln in t.split('\n'):
        m=re.match(r'\s*\["([^"]+)"\]\s*=',ln)
        if m:cur=M.setdefault(m.group(1),[]);continue
        m=re.match(r'\s*\[(\d+)\]\s*=\s*(-?[\d.]+)',ln)
        if m and rec is not None:rec[int(m.group(1))]=float(m.group(2));continue
        if re.match(r'\s*\[\d+\]\s*=\s*$',ln):rec={}
        if re.match(r'\s*\},?\s*$',ln) and rec:cur.append(rec);rec=None
    names=lambda p:{int(a):b for a,b in re.findall(r'\[(\d+)\]\s*=\s*"([^"]*)"',rd(p))}
    return M,names('quest_givers/LibQuestData_Questgivers_en.lua'),names('quest_names/LibQuestData_QuestNames_en.lua')
def main(d,maps,zones,out):
    M,G,Q=load(d);R={k.lower():v for k,v in json.load(open(maps)).items()};I={v[0]:v for v in R.values()};Z={int(z):v[:4] for z,v in json.load(open(zones)).items()};O=[];skip=0;E=[]
    for m,v in sorted(M.items()):
        q=R.get(m.rsplit('_',1)[0].lower());z=0;p=q
        for _ in range(4):  # a town map names its parent map, which names the zone
            if p and p[2] in Z:z=p[2];break
            p=I.get(p[3]) if p else None
        for r in v:
            if not z or r.get(1,-1)<0:skip+=1;continue
            (l,t,w,h)=(q[1][2],q[1][3],q[1][0],q[1][1]);W,f,ox,oy=Z[z];x,y=(l+r[1]*w-ox)/f/100,(t+r[2]*h-oy)/f/100;raw=r.get(6,-10)!=-10
            if raw:E.append(((x-r[6]/100)**2+(y-r[8]/100)**2)**.5)
            if raw and E[-1]>5:x,y=r[6]/100,r[8]/100  # trust the recorded position
            O.append([m,Q.get(int(r[5]),''),int(r[5]),G.get(int(r.get(9,-1)),''),int(r.get(9,-1)),z,W,round(x,2),round(y,2),round(r[7]/100,2) if raw else ''])
    with open(out,'w',newline='',encoding='utf-8-sig') as f:
        c=csv.writer(f);c.writerow('map quest quest_id giver npc zone world x_m z_m height_m'.split());c.writerows(O)
    E.sort();print(len(O),'positions in',len({o[6] for o in O}),'worlds;',skip,'skipped; against',len(E),'recorded 3D positions: median error %.2f m, 90%% under %.2f m, %d over 5 m'%(E[len(E)//2],E[int(len(E)*.9)],sum(e>5 for e in E)));return O
if __name__=='__main__':main(*sys.argv[1:5])
