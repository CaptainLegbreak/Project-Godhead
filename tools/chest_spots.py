"""Where treasure chests can appear, from UESP's log of player finds.
usage: chest_spots.py LOCATIONS.csv MAP maps.json zones.json ZONE WALK.bin OUT.json [name]
Same inputs as crowd_spots.py. A find is logged where the player stood, so a spot is good to about 2 m.
Only places logged by at least three finds, that one can walk to, are kept. OUT: [[x, y, z, finds], ...]"""
import csv,json,sys
import numpy as np
from crowd_spots import gather,walk,ground
def main(src,mp,maps,zones,zone,nav,out,name='Chest'):
    w,h,l,t=json.load(open(maps))[mp][1];_,f,ox,oy=json.load(open(zones))[zone][:4];C=walk(nav)
    P=np.array([((l-ox+float(r['rawX'])*w)/f/100,(t-oy+float(r['rawY'])*h)/f/100) for r in csv.DictReader(open(src,encoding='utf8')) if r['type']=='treasure' and r['name']==name and r['rawX']])
    S=[];lost=0
    for x,z,m in gather(P,np.ones(len(P)),4,200,0):
        if m<3:continue
        g=ground(C,x,z,4)
        if g:S.append([round(g[0],1),round(g[1],1),round(g[2],1),int(m)])
        else:lost+=1;print('nobody can walk to',round(x),round(z),int(m))
    json.dump(S,open(out,'w'));print(len(P),'finds,',len(S),'spots kept,',lost,'dropped')
if __name__=='__main__':main(*sys.argv[1:9])
