"""What the feet walk on and what the hand swings, for the sounds: surfaces.py TABLES LANG WORLD_CACHE_DIR
ESO says for every ground (41) and every model (49) what it is made of, by a number that is the word itself, scrambled as the sound banks do
it. Writes feel.json into the world's folder (a word for each ground and each model of world.json, in their order) and weapons/swings.json
beside it (model of a weapon: what kind it is, from the items (201) that look like that)."""
import sys,os,json;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import local_quests as l;from loot import looks
WORDS='SNOW ROCKSOLID ROCKLOOSE ROCKWET ROCKMOLTEN WOODSOLID WOODHOLLOW WOODLOOSE DIRT GRASS MUD SAND CARPET METAL METALSOLID METALGARBAGE BONE ICECRYSTAL WATER'.split()
KINDS={1:'axe',2:'hammer',3:'sword',4:'greatsword',5:'battleaxe',6:'maul',8:'bow',9:'staff',11:'dagger',12:'staff',13:'staff',15:'staff'}
def number(s):
    h=2166136261
    for c in s.lower().encode():h=(h*16777619&0xffffffff)^c
    return h
def main(tables,lang,out):
    B=l.Book(tables,lang);T=B.T;w=json.load(open(out+'/world.json'));name={number(x):x.lower() for x in WORDS};word=lambda b,o:name.get(l.u(b,o)&0xffffffff,'') if b else ''
    f={'ground':[word(T[41].get(m),29) for m in w['materials']],'models':[word(T[49].get(m['id']),84) for m in w['models']]};json.dump(f,open(out+'/feel.json','w'))
    K={str(u):KINDS[t[30]] for t in T[201].values() if t[26]==1 and t[30] in KINDS for lv in range(50) for u in looks(B,t,lv)};json.dump(K,open(out+'/../weapons/swings.json','w'))
    print(f['ground'],sum(map(bool,f['models'])),'of',len(f['models']),'models,',len(K),'weapon looks');return K
if __name__=='__main__':main(*sys.argv[1:4])
