"""Where things to find are: books, skyshards, plants, ore, wood, cloth, runes, water, fishing holes, troves and safeboxes, from UESP's log of players.
usage: find_spots.py LOCATIONS.csv MAP maps.json zones.json ZONE WALK.bin WALK_BELOW.bin DOORS.json OUT.json
Same inputs as crowd_spots.py. A find is logged where the player stood, so a spot is good to about 2 m. Which kind of node an item came from is
told by its name (any material tier: they share the nodes). OUT: {kind: [[x, y, z, finds, height below ground, [title, finds] ...], ...]}"""
import csv,json,sys,re,collections
import numpy as np
from crowd_spots import gather,walk,ground
NODE=dict(ore=r'\b(ore|ore)$|galatite|quicksilver|voidstone',wood=r'^rough ',cloth=r'^raw (jute|flax|cotton|spidersilk|ebonthread|kreshweed|ironthread|silverweave|void ?cloth|ancestor silk)|^void bloom',
 plant=r"^(blessed thistle|blue entoloma|bugloss|columbine|corn flower|dragonthorn|emetic russula|imp stool|lady's smock|luminous russula|mountain flower|namira's rot|nirnroot|stinkhorn|violet coprinus|water hyacinth|white cap|wormwood)$",
 water=r'^(natural|clear|pristine|cleansed|filtered|purified|cloud mist|star dew|lorkhan.s tears) ?(water)?$')
RUNE=set('Jora Porade Jera Jejora Odra Pojora Edora Jaera Pora Denara Rera Derado Rekura Kura Rejera Repora Jode Notade Ode Tade Jayde Edode Pojode Rekude Hade Idode Pode Kedeko Rede Kude Jehade Itade Dekeipa Deni Denima Deteri Haoko Kaderi Kuoko Makderi Makko Makkoma Meip Oko Okoma Okori Oru Rakeipa Taderi Indeko Hakeijo Ta Jejota Denata Rekuta Kuta'.split())
def main(src,mp,maps,zones,zone,nav,low,doors,out):
    w,h,l,t=json.load(open(maps))[mp][1];_,f,ox,oy=json.load(open(zones))[zone][:4];C,D=walk(nav),walk(low);P=collections.defaultdict(list)
    for r in csv.DictReader(open(src,encoding='utf8')):
        if not r['rawX']:continue
        n=r['name'];k=None;x,z=(l-ox+float(r['rawX'])*w)/f/100,(t-oy+float(r['rawY'])*h)/f/100
        if r['type']=='item':k='rune' if n in RUNE else next((q for q,v in NODE.items() if re.search(v,n,re.I)),None)
        elif r['type']=='skyshard':k='skyshard'
        elif r['type']=='fish':k='fish'
        elif r['type']=='book':k='book'
        elif r['type']=='treasure':k={'Thieves Trove':'trove','Safebox':'safebox','Heavy Sack':'sack'}.get(n)
        if k:P[k].append((x,z,n))
    O={}
    for k,v in P.items():
        a=np.array([q[:2] for q in v]);O[k]=S=[]
        for x,z,m in gather(a[:,:2],np.ones(len(a)),3 if k=='book' else 4,400,0):
            if m<(1 if k in('book','safebox','sack') else 3):continue
            up,dn=ground(C,x,z,4),ground(D,x,z,4);near=np.hypot(a[:,0]-x,a[:,1]-z)<3;ids=collections.Counter(q[2] for q,yes in zip(v,near) if yes and k=='book')
            S.append([round(x,1),up and round(up[1],1),round(z,1),int(m),dn and round(dn[1],1),ids.most_common(12)])
    json.dump(O,open(out,'w'));print({k:(len(P[k]),len(v)) for k,v in O.items()})
if __name__=='__main__':main(*sys.argv[1:10])
