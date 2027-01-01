"""What ESO's own records say about how creatures fight, written for the local server and client from your own files.
usage: foes.py TABLES.pkl LANG.pkl OUT/foes.json NPC_NUMBER ...      TABLES, LANG: see eso_tables.py
MonsterDef (8) names an ability list (20) and strength classes (42). Each ability (0) gives the wind-up, the wait until it can be used
again, the reach, the angle and whether a bash stops it. The output belongs to ESO: keep it local (cache/foes.json).
Not in the files: health (each class below was measured by players, UESP), how hard a blow lands, and the reach of a few moves."""
import sys,json,os,struct
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import local_quests as l
u=lambda b,o:int.from_bytes(b[o:o+4],'big')
f4=lambda b,o:struct.unpack_from('<f',b,o)[0]
HEALTH={1405:13846,1413:13846,1414:31364,1406:31364,1410:34501,1424:44618,1407:84984,1415:89233}   # strength class -> health
ORDINARY=31364/140          # ours: an ordinary foe has 140
BLOW=lambda h:3 if h<100 else 4 if h<150 else 5 if h<300 else 7     # ours: a plain blow out of the player's 100; warned ones are twice that. Nobody has written these down
LIST=115                    # MonsterDef: where the ability list stands when no quests are listed before it
# Helpers, or things we cannot do yet: they need oil and fire, corpses, allies to strengthen, or running away.
SKIP={'Prioritize Hit','Backstabber','Is Fire Ranged','Flying Immunities','Run Away!','Surround','Cleave Stance','Brace','Step Back','Devour',
 'Throw Oil','Burning Arrow','Empower Undead','No Call Ally (is Ally)','Helljoint','Call of the Pack','Heat Wave','Poisonous Burst','Taking Aim','Roll Dodge','Thunder Thrall Check'}
# Moves whose shape or size is not in the fields read so far: shape and metres are ours, after how UESP describes them.
SHAPE={'Screech':('cone',10,60),'Daunting Roar':('cone',10,60),'Crushing Swipe':('cone',6,120),'Unforgiving Claws':('cone',6,60),
 'Tail Spike':('circle',5,0),'Whirlwind':('circle',5,0),'Rending Leap':('leap',2.5,0),'Summon the Dead':('summon',0,0),'Volley':('pool',4,0),'Rain of Fire':('pool',4,0)}
CLIP={'Quick Shot':'Shoot','Arrow Spray':'Shoot','Volley':'Shoot'}   # beasts: heavy moves in turn
def head(b):
    o=LIST+4*u(b,26);o+=4*u(b,30+4*u(b,26));n=u(b,o+8);p=o+12+8*n+5
    return u(b,o),[u(b,p+4+4*k) for k in range(u(b,p))]
def foe(B,n,A):
    b=B.T[8][n];L,classes=head(b);t=B.T[20][L];moves=[];out={};seen=set();beast=0
    for k in range(u(t,25)):
        kind,_,i=(u(t,29+12*k+4*j) for j in range(3))
        name=B.name(198758357,i)
        if kind or name in SKIP or name in seen or not name:continue
        seen.add(name);a=A[i];cast,wait,far,wide,deg=a['cast'],a['wait'],a['range'],a['radius'],a['angle'];stop=bool(B.T[0][i][162])
        if name in SHAPE:shape,size,deg=SHAPE[name]
        elif wide:shape,size=('cone' if 0<deg<360 else 'circle'),wide
        elif far<=8 and cast<0.6:           # the plain attack
            if 'hit_within' not in out:out|={'hit_within':far,'swing':wait or 1.4,'blow':i}
            continue
        elif far<=8:shape,size=('bite',far)
        else:shape,size=('shot',0)
        m={'name':name,'id':i,'shape':shape,'windup':max(cast,.3),'every':wait or 2}
        if shape in('cone','circle','bite','leap','pool'):m['size']=size
        if shape in('shot','pool'):m['max']=far or 20
        if shape=='leap':m|={'min':5,'max':min(far,20)}
        if shape=='summon':m['max']=30
        if shape=='cone':m['angle']=deg
        if shape=='pool':m|={'lasts':a['lasts'],'tick':a['tick'] or 1}
        plain=shape=='shot' and wait<=2
        m['power']=1 if plain else 2
        if stop:m['interrupt']=True
        elif shape=='bite' and cast>=1:m['block']=True          # a blocked heavy blow leaves the foe Off Balance
        if name in CLIP:m['clip']=CLIP[name]
        elif not plain:beast+=1;m['clip']=f'AttackAuto0{1+beast%3}'
        else:m['clip']='AttackAuto01'
        moves.append(m)
    out['moves']=moves
    if 'hit_within' not in out:out['plain']=False
    h=next((HEALTH[c] for c in classes if c in HEALTH),0)
    if h:out['health']=round(h/ORDINARY);out['damage']=BLOW(out['health'])
    return B.name(l.NPC,n),out
def main(tables,lang,out,*npcs):
    B=l.Book(tables,lang);F=l.e.FIELDS;i4=l.e.i4;A={}
    for i,b in B.T[0].items():
        g=lambda k:i4(b,F[k]);d=f4(b,94)
        A[i]=dict(cast=g('cast_ms')/1000,wait=g('channel_ms')/1000,range=g('range_cm')/100,radius=g('radius_cm')/100,lasts=g('duration_ms')/1000,tick=g('tick_ms')/1000,angle=round(d,1) if 0<d<=360 else 0)
    R=dict(foe(B,int(n),A) for n in npcs)
    json.dump(R,open(out,'w',encoding='utf8'),ensure_ascii=False,indent=1);print(len(R),'kinds of foe')
if __name__=='__main__':main(*sys.argv[1:])
