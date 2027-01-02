"""What the character screens need beyond export_ui.py: race, class and alliance pictures and texts, loading screens, and the bodies to choose from.
usage: export_front.py CACHE [LOOKS]        writes CACHE/ui/front.json and pictures, CACHE/looks.json (a spec for export_person.py), LOOKS per race and sex (4)
then:  export_person.py CACHE/people CACHE/looks.json [KEYS...]

Table 78 races: icons up/down/over at 90/94/98. Table 2 classes: the same after a list whose length varies. Table 86 alliances: icons at 25,
backdrop halves at 45. Table 50 zones: the first big picture is the loading screen. Texts: names, then what the creation screen says about each."""
import sys,os,struct,json,io
_a=sys.argv;sys.argv=['x','0','x'];_h=os.path.dirname(os.path.abspath(__file__));sys.path.insert(0,_h);exec(open(_h+'/export_world.py').read().split("if __name__")[0]);sys.argv=_a
from npc_look import Looks,ROW
from export_ui import rgba
CACHE_,N_=sys.argv[1],int(sys.argv[2]) if len(sys.argv)>2 else 4
u=lambda y,o:struct.unpack_from('>I',y,o)[0];L_={}
def said(kind):
    d=decode(row(0x1000014));c,=struct.unpack_from('>I',d,4);e=np.frombuffer(d,'>u4',4*c,8).reshape(c,4);z=8+16*c
    return {int(x[2]):d[z+int(x[3]):d.index(b'\0',z+int(x[3]))].decode('utf8','replace').split('^')[0] for x in e[(e[:,0]==kind)&(e[:,1]==0)]}
def pic(i,name):
    d=decode(row(i));d=d[d.find(b'DDS ',0,64):];p=f'{CACHE_}/ui/art/front/{name}.dds';os.makedirs(os.path.dirname(p),exist_ok=True);open(p,'wb').write(rgba(d));return f'EsoUI/Art/front/{name}.dds'
def isdds(i):
    x=row(i) if i>1000 else None
    try:return x is not None and 2000<int(x['usz'])<30000 and b'DDS ' in decode(x)[:64]
    except Exception:return False
def big(i):
    x=row(i) if i>65535 else None
    try:return x is not None and 400000<int(x['usz'])<4000000 and b'DDS ' in decode(x)[:64]
    except Exception:return False
KEY={1:'Breton',2:'Redguard',3:'Orc',4:'Dunmer',5:'Nord',6:'Argonian',7:'Altmer',8:'Bosmer',9:'Khajiit',10:'Imperial'}
HOME={'Altmer':1,'Bosmer':1,'Khajiit':1,'Dunmer':2,'Nord':2,'Argonian':2,'Breton':3,'Redguard':3,'Orc':3,'Imperial':0}
def main():
    F=dict(races=[],classes=[],alliances=[],zones={});R=table(78);A,B=said(143563989),said(220262196)
    for i,k_ in KEY.items():F['races'].append(dict(key=k_,name=A[i],text=B.get(i,''),home=HOME[k_],icons=[pic(u(R[i],o),f'race_{k_.lower()}_{n}') for o,n in((90,'up'),(94,'down'),(98,'over'))]))
    R=table(2);A,B=said(45378037),said(256705124)
    for i in(1,2,3,4,5,6,117):
        y=R[i];o=next(o for o in range(480,len(y)-20) if all(isdds(u(y,o+4*j)) for j in range(3)));F['classes'].append(dict(key=A[i],name=A[i],text=B.get(i,''),icons=[pic(u(y,o+4*j),f'class_{A[i].lower()}_{n}') for j,n in enumerate(('up','down','over'))]))
    R=table(86);A,B=said(116704773),said(235463860)
    for i in(1,2,3):F['alliances'].append(dict(key=A[i].replace('The ',''),name=A[i].replace('The ',''),text=B.get(i,''),icons=[pic(u(R[i],o),f'alliance_{i}_{n}') for o,n in((25,'up'),(29,'down'),(33,'over'))],back=[pic(u(R[i],o),f'alliance_{i}_{n}') for o,n in((45,'top'),(49,'bottom'))]))
    names,about=said(162658389),said(200374766)
    for w in sorted(q for q in os.listdir(CACHE_) if q.isdigit()):
        z=[(i,y) for i,y in table(50).items() if len(y)>105 and u(y,45)==int(w)]
        if not z:continue
        i,y=min(z,key=lambda q:(q[0] not in about,q[0]));s=next((u(y,o) for o in range(97,len(y)-3) if big(u(y,o))),0);F['zones'][w]=dict(name=names.get(i,''),text=about.get(i,''),screen=pic(s,'zone_'+w) if s else '');print('world',w,'zone',i,names.get(i),'screen',s)
    K=Looks(table);first={}
    for n,y in K.T[8].items():
        d=None
        if len(y)>=280 and u(y,119) in K.T[6] and u(K.T[6][u(y,119)],25) in ROW and u(K.T[6][u(y,119)],25)!=61:
            t=ROW[u(K.T[6][u(y,119)],25)]
            if t not in first:
                d=K.look(n)
                if d and not d['known']:first[t]=n
    S={};F['looks']={}
    for (race,sex),n in sorted(first.items()):
        if race not in KEY.values():continue
        G=[];H=[];j=0
        while len(G)<N_ and j<60:
            j+=1;d=K.look(n,1000+37*j)
            if d['hair'] in H and j<40:continue
            H.append(d['hair'])
            t7=next(q for q,v in ROW.items() if v==(race,sex));beards=K.body(t7)[0][3]
            if sex=='M' and beards and len(G)%2:d['beard']=beards[(7*j)%min(6,len(beards))][0]
            G.append(dict(npc=n,seed=1000+37*j,beard=d['beard'],wear=[3046,3047,3126,3048],undressed=1))
        for q,g in enumerate(G):S[f'pc_{race.lower()}_{sex.lower()}_{q}']=g
        F['looks'][f'{race.lower()}_{sex.lower()}']=len(G)
    json.dump(F,open(CACHE_+'/ui/front.json','w'));json.dump(S,open(CACHE_+'/looks.json','w'));print(len(S),'looks',F['looks'])
if __name__=='__main__':main()
