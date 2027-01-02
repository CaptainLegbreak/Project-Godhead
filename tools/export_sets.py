"""The places ESO showed behind character selection in earlier years. They are gone from an installation, so these are rebuilt by hand: OUR arrangement,
measured on players' pictures of the game, of ESO's own models, ground pictures, grass and skies, which are all still there.
  aldmeri daggerfall ebonheart   until 2020, by the character's alliance
  greymoor blackwood highisle necrom goldroad   2020 to 2024, one for each chapter;   coldharbour   spring of 2025
usage: index_models.py NAMES.pkl ; export_sets.py CACHE NAMES.pkl [name ...]      writes CACHE/stage_NAME, small worlds for scripts/world.gd (scripts/front.gd shows them)

How things are placed: the figure stands at 0 0, the camera before it as in front.gd. Each thing has the column of the picture it was measured on (`pic`: how
that one becomes 1920 by 1080), its distance from the camera in metres and its turn in degrees. Its height: on the ground, `up` from it, `top` so high above
the figure's feet, `row` and `foot`: the row of the picture its top or its foot is in. TOP:FOOT instead of a distance: then the model's own size says how far
away it must be. The land runs through `ground_at` (column, row or height, distance); what would float is set down on it, unless it is `free`."""
import sys,os,json,math,collections
import numpy as np
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));from cutouts import holes
F=1358.0;HIGH=1.29;PITCH=math.tan(math.radians(3));BACK=2.95;SIDE=.355   # ESO's camera, measured on today's place: see scripts/front.gd
SEA=100.0;N=4;PX,PZ=200.0,350.0                                             # four by four tiles; the figure stands near the southern edge
X=lambda px,D:(px-960)*D/F+SIDE
def Y(row,D):s=(540-row)/F;return HIGH+D*(s-PITCH)/(1+s*PITCH)           # how high something is over the figure's feet that shows in this row of the 1080, D metres away
def noise(x,b,s,seed=0):
    """Smooth chance between 0 and 1, in patches some s metres wide."""
    x,b=np.asarray(x,float)/s+500,np.asarray(b,float)/s+500;i,j=np.floor(x).astype(int),np.floor(b).astype(int);u,v=x-i,b-j;u,v=u*u*(3-2*u),v*v*(3-2*v)
    h=lambda i,j:(np.sin(i*127.1+j*311.7+seed*74.7)*43758.5453)%1
    return (h(i,j)*(1-u)+h(i+1,j)*u)*(1-v)+(h(i,j+1)*(1-u)+h(i+1,j+1)*u)*v
ease=lambda a,b,v:(lambda t:t*t*(3-2*t))(np.clip((v-a)/(b-a),0,1))
def some(names,n,px,D,seed,turn=(0,360),**k):
    r=np.random.RandomState(seed);return [(names[r.randint(len(names))],int(r.uniform(*px)),round(float(r.uniform(D[0]**.5,D[1]**.5))**2,2),int(r.uniform(*turn)),k) for _ in range(n)]
def q(s):
    """NAME column distance turn [up= top= tilt= free=1], or NAME column top-row:bottom-row turn: then the model's own size says how far away it is."""
    return [(f[0],float(f[1]),tuple(map(float,f[2].split(':'))) if ':' in f[2] else float(f[2]),float(f[3]),{k:float(v) for k,v in (g.split('=') for g in f[4:])}) for f in (l.split() for l in s.strip().split('\n')) if f]
# Each place: sky (table 135), how high the figure stands above the water, land(x,b) in metres over its feet, ground (table 41) with the share of each,
# the things, and grass: plant on the sheet, size 0-255, columns, distances, share of the cells that get one.
SETS={}
W=1.3241   # the width of most of the pictures measured, against 1920
wander=lambda w,s=1.6,f=(5,8):lambda x,b:(1-ease(w[0],w[1],np.abs(x-.2)+1.6*noise(x,b,s)))*(1-ease(f[0],f[1],b))
def four(p,s):return np.stack([p*(1-s),(1-p)*(1-s),(1-p)*s,p*s],-1)
SETS['aldmeri']=dict(pic=(1.3142,0,0),sky=150,high=.75,fog=(25,380),hides=.9,air=((.46,.53,.66),(.2,.27,.42),(.17,.22,.3)),near=(9,16),
    land=lambda x,b:-1.5*ease(1.9,3.6,x+.35*noise(x,b,2)+.03*b)*ease(2.6,4.6,b)+.1*noise(x,b,3,2),
    ground_at=[(200,(-.1,),16),(450,(-.15,),16),(300,(-.2,),26),(520,(-.2,),26),(200,(-.2,),42),(300,(-.2,),42),(60,(-.1,),40),(520,(-.1,),38),(640,(-.3,),40),(760,(-1.6,),18),(950,(-1.7,),16),(1100,(-1.7,),22),(900,(-1.5,),34),(1000,(-.9,),47),(1250,(.3,),16),(1400,(.8,),18),(700,360,60),(300,330,110),(900,300,130),(1200,250,90)],
    ground=[532,529,527,533],paint=lambda x,b:(lambda p:np.stack([p,(1-p)*(1-ease(.4,.6,noise(x,b,5,1))),(1-p)*ease(.4,.6,noise(x,b,5,1)),0*x],-1))((1-ease(.9,2.0,x+.9*noise(x,b,1.6)))*(1-ease(.6,.85,noise(x,b,1.1,4))*.55)*(1-ease(34,42,b))),
    things=q('''GEN_LSB_BannerAldmeriStandard001 88 4.2 0
AYL_RUN_Arch004 300 36 82 row=8 free=1
TRE_DEC_CherryBlossom_002 400 44 40 row=5
TRE_DEC_CherryBlossom_002 320 62 200 foot=340
TRE_CHL_MapleFall003 770 84 70 foot=352
PFX_GEN_Fog001 560 430 0 row=-10 free=1
PFX_GEN_Fog003 900 420 0 row=30 free=1
PFX_GEN_FogHalfSize002 700 130 0 row=300 free=1
TRE_DEC_CherryBlossom_002 1330 21 20 row=-185 free=1
TRE_DEC_CherryBlossom_004 1260 27 130 row=-130 free=1
TRE_DEC_Auridon_CherryBlossom003 1180 30 40 row=-100 free=1
TRE_DEC_AuridonMediumTree001 400 -9 0
TRE_DEC_AuridonMediumTree001 2600 -10 90
TRE_DEC_AuridonMediumTree001 540 46 0 foot=335
TRE_DEC_AuridonMediumTree002 90 48 90 foot=430
TRE_DEC_AuridonSapling001 245 36 0 foot=420
TRE_DEC_AuridonSapling002 590 42 60 foot=365
TRE_DEC_AuridonMediumTree003 690 120 30 foot=330
TRE_DEC_AuridonMediumTree002 620 130 90 foot=325
TRE_DEC_AuridonMediumTree001 960 55 90 row=90
ROK_CHL_Waterfall002 1080 47 0 row=165
ROK_CHL_WaterfallWater002 1080 47 0 row=185 free=1
ROK_GRY_Auridon001 1230 46 120 row=120
ROK_GRY_Auridon002 950 60 10 row=250
ROK_GRY_Auridon_Cliff003 380 170 0 row=190
ROK_GRY_Auridon_Mountain001 640 420 0 row=200
ROK_GRY_Auridon_Cliff001 1000 120 0 row=130
ROK_GRY_Auridon005 1060 15 70 top=-.35
ROK_GRY_AuridonSmall001 1035 8.0 30 top=-.25
ROK_GRY_Auridon004 1290 18 0 top=.8
TRE_SKR_WhitePineLog003 1070 12.5 62 row=395
VEG_BSH_Greenshade_Ferns001 765 5.8 10 up=-.1
VEG_BSH_AuridonFern003 700 6.6 120 up=-.1
VEG_CHL_SwordFern003 1010 4.7 90 up=-.1
VEG_CHL_SwordFern001 920 5.6 30
VEG_CHL_SwordFern002 700 7 0
VEG_CHL_SwordFern001 860 4.9 0
VEG_CHL_SwordFern002 1150 5.0 40
VEG_BSH_Greenshade_Ferns002 900 4.9 50 row=560
VEG_BSH_AuridonFern003 1130 9.5 0 row=365
VEG_BSH_Greenshade_Ferns003 1250 7.5 0 row=420
VEG_BSH_BigFern001 1360 6 100 row=450
VEG_BSH_AuridonGreenHosta_003 60 3.7 0 up=-.3
VEG_BSH_AuridonGreenHosta_001 130 4.0 70 up=-.35
VEG_BSH_AuridonGreenHosta_002 1340 3.5 20 row=745
VEG_BSH_AuridonGreenHosta_001 215 20 0
VEG_BSH_Greenshade_Ferns001 250 24 0
VEG_AQA_MRKLily003 1000 16 0 top=-.72
VEG_AQA_MRKLily001 900 24 0 top=-.7'''),grass=[(11,0,(600,900),(6.5,10),.6),(28,10,(430,700),(14,40),.35),(28,0,(1130,1450),(5,12),.6),(0,0,(1050,1450),(3.6,6),.5),(28,0,(190,420),(22,40),.4)])
SETS['ebonheart']=dict(pic=(1.3142,0,0),sky=354,high=1.25,fog=(40,420),hides=.9,air=((.62,.68,.78),(.34,.4,.52),(.22,.26,.34)),near=(7,13),
    land=lambda x,b:-1.9*ease(5.0,8.2,b-.32*np.clip(x,-9,40)+1.0*noise(x,b,3))+.12*noise(x,b,3,3)+.5*ease(3.2,7,x)*(1-ease(8,14,b)),
    ground_at=[(250,(-2.6,),22),(450,(-2.8,),26),(700,(-2.8,),30),(900,(-2.6,),30),(450,(-2.8,),55),(700,(-2.7,),60),(1000,(-2.2,),42),(250,360,62),(330,345,75),(520,350,90),(660,338,85),(850,345,80),(760,270,110),(1080,345,55),(1250,330,40),(1400,420,14),(1300,360,24),(100,370,55),(80,(-1.5,),16)],
    ground=[493,477,476,494],paint=lambda x,b:(lambda p,s:np.stack([p,(1-p)*(1-s),(1-p)*s*(1-ease(.55,.7,noise(x,b,3,7))),(1-p)*s*ease(.55,.7,noise(x,b,3,7))],-1))((1-ease(1.5,3.2,np.abs(x-.1)+1.2*noise(x,b,2)))*(1-ease(3.4,6,b+1.3*noise(x,b,2))),ease(.45,.65,noise(x,b,4,6))),
    things=q('''GEN_LSB_BannerEbonheartStandard001 98 4.15 0
NOR_CSB_MerchantBoat001 1085 29 72 top=3.9 free=1
NOR_STR_SnowWayshrine001 1085 50 -24 row=100
PFX_GEN_Fog001 700 430 0 row=40 free=1
PFX_GEN_FogHalfSize002 800 130 0 row=290 free=1
TRE_EVE_emwhitepinesnow001 340 62 0 foot=345
TRE_EVE_emwhitepinesnow005 230 48 50 foot=360
TRE_EVE_emwhitepinesnow004 520 82 90 foot=345
TRE_EVE_emwhitepinesnow002 470 70 0 foot=345
TRE_EVE_emwhitepinesnow001 690 84 130 foot=330
TRE_EVE_emwhitepinesnow003 800 90 20 foot=320
TRE_EVE_emwhitepinesnow005 870 76 0 foot=335
TRE_EVE_emwhitepinesnow004 960 100 60 foot=300
TRE_EVE_emwhitepinesnow001 1390 46 0 foot=340
TRE_EVE_emwhitepinesnow002 1240 48 80 foot=330
TRE_EVE_emwhitepinesnow002 1330 20 80 foot=385
TRE_EVE_emwhitepinesnow005 30 34 10 foot=400
TRE_EVE_emwhitepinesnow001 130 75 200 foot=345
TRE_EVE_emwhitepinesnow004 1150 90 60 foot=300
ROK_GRY_EastMarch_CliffS001 640 110 0 row=120
ROK_GRY_EastMarch_CliffS002 1010 140 10 row=70
ROK_GRY_EastMarch_CliffS003 600 420 0 row=-30
ROK_GRY_EastMarchS001 300 90 30 row=190
ROK_GRY_EastMarchS003 620 74 0 row=290
ROK_GRY_EastMarchS004 740 72 90 row=300
TRE_DED_LogPile002 250 55 10 row=330
ROK_GRY_EastMarchSmallSC001 470 15 40 top=-.9
VEG_BSH_WrothgarEvergreenSnow005 285 7.6 0 up=-.1
VEG_BSH_WrothgarEvergreenSnow004 180 9.5 60 up=-.1
VEG_BSH_WrothgarEvergreenSnow005 1290 5.9 120 up=-.3
VEG_BSH_WrothgarEvergreenSnow004 1200 6.6 30 up=-.3
VEG_BSH_WrothgarEvergreenSnow001 1400 7.5 0 up=-.2
VEG_BSH_WrothgarEvergreenSnow005 1420 4.6 0 up=-.5
VEG_BSH_SnowStickDead001 1075 7.2 0
VEG_BSH_SnowStickDead002 1120 8.5 40'''),grass=[(19,0,(1050,1450),(6,12),.5),(30,0,(150,420),(7,11),.5)])
SETS['daggerfall']=dict(pic=(1.3142,0,0),sky=194,high=6.0,fog=(40,520),hides=.9,air=((.52,.6,.74),(.24,.34,.56),(.24,.26,.3)),near=(9,18),
    land=lambda x,b:.1*noise(x,b,6,2)*ease(3,9,b),
    ground_at=[(300,452,40),(100,450,40),(200,452,44),(400,440,44),(450,430,45),(600,395,55),(700,370,60),(500,300,130),(600,285,200),(430,330,90),(820,430,24),(1050,475,22),(1300,470,20),(900,360,60),(1250,330,60)],
    ground=[330,328,430,327],paint=lambda x,b:(lambda p,s:np.stack([p,(1-p)*(1-s),(1-p)*s,0*x],-1))((1-ease(2.2,4.0,np.abs(x-.1)+1.4*noise(x,b,2)))*(1-ease(2.2,4.4,b+1.4*noise(x,b,2.2,3))),ease(.5,.7,noise(x,b,6,5))),
    things=q('''RED_CEM_Necropolis_WallsShort001 1180 15 0 row=345
GEN_LSB_BannerDaggerfallStandard001 78 5.5 0
RED_RUN_Arch002 272 41 0 row=6 free=1
RED_CEM_Necropolis_Wall_Short_Stairs001 300 43 90 row=260 free=1
TRE_DES_Palm003 690 62 0 foot=345
RED_RUN_Column001 190 47 0 row=262 free=1
RED_RUN_Column001 412 48 0 row=285 free=1
RED_RUN_Arch002 690 52 68 row=46 free=1
RED_WAF_WallsLargeTower001 600 275 0 row=50 free=1
TRE_DES_Palm001 838 31 0 row=-95
TRE_DES_Palm002 388 82 40 foot=325
TRE_DES_Palm002 470 130 0 foot=330
TRE_DES_Palm001 60 60 0 foot=430
RED_CEM_Necropolis_LionStatue 1035 12.8 -26 row=5 free=1
RED_CEM_Necropolis_WallsShort001 1290 21 0 row=330
RED_CEM_Necropolis_WallsShort001 1230 12.5 70 row=432
ROK_TAN_AlikrCliff005 1900 85 0 row=-90
ROK_TAN_AlikrCliff002 1640 60 30 row=-20
PFX_GEN_Fog003 650 500 0 row=40 free=1
PFX_GEN_Fog001 300 520 0 row=0 free=1
ROK_TAN_AlikrRock001 400 150 0 row=112
ROK_TAN_AlikrMountain002 150 330 0 row=90
ROK_TAN_AlikrRock004 40 48 0 row=230
ROK_TAN_AlikirSmall004 960 13 0 up=-.2
ROK_TAN_AlikirSmall004 1000 12 90 up=-.3
ROK_TAN_AlikirSmall001 1400 11 20 up=-.9
VEG_BSH_AlikirCluster004 1380 12.5 0
VEG_BSH_AlikirCluster002 1230 15 0'''),grass=[(9,60,(890,1140),(14,20),1),(9,20,(900,1120),(12,15),.7),(6,30,(1250,1450),(10,16),.6)])
SETS['greymoor']=dict(pic=(W,0,0),sky=990,dim=.95,high=1.9,fog=(70,1300),hides=.9,air=((.6,.66,.78),(.3,.36,.5),(.24,.28,.35)),near=(9,16),
    land=lambda x,b:.12*noise(x,b,3,4)*ease(1,4,np.abs(x-.2)),
    ground_at=[(300,478,14),(600,476,14),(900,476,14),(1200,468,14),(300,402,26),(700,404,26),(1000,400,28),(1300,400,26),(200,393,42),(500,394,42),(800,394,44),(1100,392,42),(450,392,66),(620,392,66),(750,392,66),(900,392,66),(200,390,70),(1250,388,66),(1400,400,24),(45,372,23),(150,385,26),(700,390,130),(950,388,120),(250,388,110),(450,388,130),(1250,385,120)],
    ground=[1092,1090,1099,1072],paint=lambda x,b:four(wander((1.6,4.2),2.2,(7,11))(x,b),ease(.45,.7,noise(x,b,2.6,5))),
    things=q('''ROK_SKR_Mountain001 530 1400 0 row=-5 free=1
ROK_SKR_Mountain001 1150 1500 60 row=40 free=1
SKR_STR_VampireFortressRear001 775 460 0 row=-25 free=1
PFX_GEN_Fog001 560 520 0 row=10 free=1
PFX_GEN_Fog003 820 500 0 row=40 free=1
PFX_GEN_Fog002 330 480 10 row=60 free=1
PFX_GEN_Fog003 1000 420 0 row=70 free=1
PFX_GEN_FogHalfSize002 700 150 0 row=300 free=1
PFX_GEN_FogHalfSize001 1230 85 0 row=250 free=1
PFX_GEN_FogHalfSize002 300 140 0 row=270 free=1
ROK_SKR_Waterfall003 790 185 0 row=190
ROK_SKR_MountainLG003 610 230 0 row=215
ROK_SKR_MountainLG002 940 190 90 row=150
ROK_SKR_LG001a 300 120 0 row=215
ROK_SKR_LG001b 420 110 40 row=245
ROK_SKR_LG001a 180 95 200 row=215
ROK_SKR_LG001b 60 90 0 row=200
ROK_SKR_LG001a 560 130 90 row=268
ROK_SKR_LG001b 680 140 10 row=262
ROK_SKR_CliffLG001 1180 78 0 row=82
ROK_SKR_CliffLG002 1420 62 30 row=75
ROK_SKR_LG001a 1030 95 60 row=165
ROK_SKR_LG001b 1120 58 20 row=235
ROK_SKR_Sm001a 1060 40 0 row=330
ROK_SKR_LG001a 820 120 50 row=285
ROK_SKR_Sm001a 250 36 90 row=330
ROK_SKR_Sm001b 130 34 0 row=300
ROK_SKR_Sm002a 560 34 0 row=378
ROK_SKR_Sm002a 760 30 90 row=385
ROK_SKR_Sm002a 980 30 30 row=375
ROK_SKR_Sm002a 1120 26 0 row=380
ROK_SKR_LG001b 970 80 30 row=270
ROK_SKR_LG001a 1290 48 0 row=150
TRE_SKR_WhitePine004 250 90:375 0
TRE_SKR_WhitePine007 400 150:376 90
TRE_SKR_WhitePine004 1280 40:390 90
TRE_SKR_WhitePine008 800 300:384 0
ROK_SKR_Sm001b 960 46 60 row=335
ROK_SKR_Sm001a 1230 32 120 row=325
ROK_SKR_Sm001b 850 52 0 row=338
ROK_SKR_Sm002a 690 48 0 row=345
ROK_SKR_Sm001a 480 50 30 row=318
ROK_SKR_Sm001b 380 44 200 row=322
TRE_SKR_WhitePine006 1332 7.6 200 foot=527
TRE_SKR_WhitePine006 1480 13 30
TRE_SKR_WhitePine007 42 24 0
TRE_SKR_WhitePine008 -40 17 100
TRE_SKR_WhitePine006 325 26 50 foot=378
TRE_SKR_WhitePine008 318 26.5 90 foot=378
TRE_SKR_WhitePine007 205 46 50
TRE_SKR_WhitePine004 455 80:378 0
TRE_SKR_WhitePine004 540 160:322 90
TRE_SKR_WhitePine008 675 120:346 10
TRE_SKR_WhitePine007 912 145:394 0
TRE_SKR_WhitePine007 1055 5:396 200
TRE_SKR_WhitePine007 985 130:330 90
TRE_SKR_WhitePine004 1200 60:330 0
TRE_SKR_WhitePine004 610 165:280 0
TRE_SKR_WhitePine004 850 150:290 0
TRE_SKR_WhitePine004 300 -9 0
TRE_SKR_WhitePine004 1700 -13 90
TRE_SKR_WhitePine002 2600 -8 0
TRE_SKR_Mahogany006 748 236:366 60
TRE_SKR_Mahogany006 600 325:390 0
TRE_SKR_WhitePineLog001 70 10 70 row=360
ROK_SKR_Sm002a 120 17 0 row=350
VEG_BSH_WrothgarFerns002 285 13.5 0 up=-.35
VEG_BSH_WrothgarFerns002 350 12.6 100 up=-.35
VEG_BSH_WrothgarFerns002 420 14 0 up=-.35
VEG_BSH_WrothgarFerns002 500 14.5 60 up=-.35
VEG_BSH_WrothgarFerns002 590 12.2 0 up=-.3
VEG_BSH_WrothgarFerns002 640 14.5 90 up=-.35
VEG_BSH_WrothgarFerns002 700 16 0 up=-.35
VEG_BSH_WrothgarFerns002 765 16.5 40 up=-.35
VEG_BSH_WrothgarFerns002 810 15 120 up=-.35
VEG_BSH_RMFernsDry002 730 14.5 0 up=-.1
VEG_BSH_RMFernsDry002 560 17 0 up=-.1
VEG_BSH_RMFernsDry001 460 16.5 30 up=-.1
VEG_CHL_SwordFern002 135 7.7 0
VEG_CHL_SwordFern001 30 7.2 30
VEG_CHL_SwordFern002 1002 5.6 0 up=-.1
VEG_CHL_SwordFern001 885 10 10
VEG_CHL_SwordFern001 800 13 120
VEG_CHL_SwordFern001 345 18 0
VEG_BAD_Green003 250 19 0
VEG_CHL_BayberryShrub001 90 20 0
VEG_BAD_Green001 1190 15 0
VEG_CHL_BayberryShrub001 1420 12 0
VEG_BAD_Green002 1120 19 0
''')+some(['VEG_BSH_WrothgarFerns001'],24,(890,1420),(5.9,9),3,up=-.25)+some(['VEG_BSH_WrothgarFerns002','VEG_BSH_RMFernsDry001'],30,(230,860),(11.5,18),7,up=-.35)+some(['VEG_CHL_SwordFern001','VEG_CHL_SwordFern002'],6,(0,200),(7,11),5),
    grass=[(23,0,(0,300),(6.5,10),.5),(9,0,(430,560),(13,16),.8),(6,0,(200,420),(11,14),.5),(23,0,(1180,1450),(6,9),.6),(28,0,(1100,1450),(9,14),.5),(24,0,(1330,1450),(7,9),.6)])
SETS['blackwood']=dict(pic=(W,0,0),sky=932,high=5.9,fog=(30,430),hides=.95,dim=.62,air=((.34,.4,.68),(.2,.24,.46),(.15,.19,.37)),near=(6.2,11),
    land=lambda x,b:.12*noise(x,b,3,5)*ease(1.5,4,np.abs(x-.3))-.5*ease(3.6,6.5,b)*np.exp(-((x-1)/2.2)**2),
    ground_at=[(640,(-5.3,),22),(760,(-6.6,),38),(800,(-6.5,),48),(700,(-6.2,),30),(880,(-6.3,),60),(760,(-5.4,),92),(690,(-5.2,),95),(850,(-5.2,),95),(620,(-5,),85),(790,(-5.8,),70),(750,(-6.6,),52),(300,410,95),(430,425,110),(250,455,50),(560,440,60),(950,440,60),(1050,430,70),(1250,425,60),(1350,430,36),(650,410,150),(760,400,150),(800,330,230),(1000,400,140),(1250,390,130),(150,500,16),(80,470,16),(1100,500,13),(1300,480,12),(820,(-5.6,),18)],
    ground=[1130,1133,1135,1202],paint=lambda x,b:(lambda p,s:np.stack([p*(1-s*.5),(1-p)*(1-s)+p*s*.5,(1-p)*s,0*x],-1))(wander((1.6,3.8),1.8,(3,5))(x,b),ease(.35,.65,noise(x,b,3.5,5))),
    things=q('''ROK_GRY_Auridon_Mountain001 590 640 0 row=82 free=1
ROK_GRY_Auridon_Mountain002 830 760 30 row=108 free=1
ROK_GRY_Auridon_Mountain002 690 900 0 row=95 free=1
PFX_GEN_Fog003 650 420 0 row=120 free=1
PFX_GEN_Fog001 560 380 0 row=100 free=1
PFX_GEN_FogHalfSize002 900 200 0 row=330 free=1
PFX_GEN_FogHalfSize001 700 110 0 row=375 free=1
BAD_WAF_LEYCastleTowerWide001 -62 92 0 row=-60 free=1
BAD_WAF_LEYCastleGate003 120 150 20 row=130 free=1
BAD_WAF_LEYCastleTower001 288 130 0 row=140 free=1
BAD_WAF_LEYCastleWallStraight001 318 155 -10 row=195 free=1
BAD_WAF_LEYCastleWallStraight001 400 152 -10 row=195 free=1
BAD_WAF_LEYCastleTowerSquare001 495 150 0 row=188 free=1
BAD_WAF_LEYCastleTurret001 510 138 0 row=106 free=1
BAD_WAF_LEYCastleTower002 410 230 0 row=130 free=1
BAD_WAF_LEYCastleTowerTop001 410 230 0 row=36 free=1
BAD_WAF_LEYCastleTower001 325 200 0 row=90 free=1
BAD_WAF_LEYCastleWallStraight002 540 200 0 row=222 free=1
BRE_STR_BridgeSmall001 750 52 80 row=424 free=1
TRE_BAD_Willow003 430 265:412 0
TRE_BAD_Willow002 540 262:395 50
TRE_BAD_Willow004 700 288:400 0
TRE_BAD_Willow002 830 275:400 80
TRE_BAD_SouthernOak001 805 165:312 0
TRE_BAD_SouthernOak002 1030 118:420 60
TRE_BAD_SouthernOak002 1260 105:425 200
TRE_BAD_SouthernOak001 655 230:330 90
TRE_BAD_SouthernOak001 900 120:395 200
TRE_BAD_SouthernOak002 760 215:380 30
TRE_BAD_SouthernOak001 610 260:385 0
TRE_BAD_Willow001 890 290:420 0
VEG_BAD_Green001 480 40 0
VEG_BAD_Green003 900 42 0
VEG_BAD_Green002 350 45 0
TRE_BAD_SouthernOak002 940 200:370 0
TRE_BAD_SouthernOak001 1400 160:400 0
TRE_BAD_SouthernOak004 1680 13 170 foot=460
TRE_BAD_SouthernOak004 -360 13 0 foot=450
TRE_BAD_SouthernOak003 2700 -12 40
BAD_WAF_LEYCastleWallStraight002 120 175 0 row=200 free=1
TRE_BAD_SwampBirch001 760 330:432 0
AYL_RUN_Arch002 742 150:225 70 free=1
ROK_GRY_Auridon002 580 375:440 0
ROK_GRY_Auridon001 130 60 0 row=350
ROK_GRY_Auridon002 520 388:440 80
VEG_BAD_Butterweed003 195 5.6 0 up=-.55
VEG_BAD_Butterweed003 240 6.0 60 up=-.5
VEG_BAD_Butterweed002 262 9 0 up=-.3
VEG_BAD_Butterweed003 748 7.2 20 up=-.5
VEG_BAD_Butterweed003 815 5.1 0 up=-.55
VEG_BAD_Butterweed003 955 5.4 0 up=-.5
VEG_BAD_Butterweed004 1372 5.6 0 row=330
VEG_BAD_Green001 60 8.2 0 up=-.3
VEG_BAD_Green002 130 10 40 up=-.3
VEG_BAD_Green003 1290 11 40 up=.3
VEG_BAD_Green001 1250 14 0
VEG_BAD_Green002 1430 8 0
VEG_BSH_VRDFern001 60 6.0 0 up=-.2
VEG_BSH_VRDFern003 0 5.2 0 up=-.2
VEG_BSH_VRDFern002 1290 5.6 0 up=-.3
VEG_BSH_VRDFern003 1400 4.9 90 up=-.3
VEG_BSH_VRDFern001 1420 6.2 30 up=-.1
VEG_BSH_VRDFern002 1330 4.6 200 up=-.5
VEG_BSH_ABARushes002 930 11.5 0
VEG_BSH_ABARushes001 1000 10.5 60''')+some(['VEG_BAD_SwampIris002','VEG_BAD_SwampIris003','VEG_BAD_SwampIris004'],14,(690,980),(5.1,6.4),4,up=-.72)+some(['VEG_BAD_SwampIris003'],3,(290,320),(5.5,5.8),2,up=-.72),
    grass=[(28,0,(400,760),(6.5,10),.9),(22,0,(440,710),(6,9),.6),(28,0,(150,330),(8,13),.9),(28,0,(250,700),(20,50),.7),(11,0,(1040,1220),(7,12),.8),(28,0,(1060,1450),(8,13),.8),(0,10,(250,1400),(24,55),.5),(28,0,(900,1100),(5.2,8),.3)])
SETS['highisle']=dict(pic=(W,0,0),sky=150,tile={0:2.0},dim=.62,high=8.2,fog=(50,430),hides=1.0,air=((.4,.5,.85),(.22,.32,.66),(.135,.21,.55)),near=(5.5,8.5),
    land=lambda x,b:.1*noise(x,b,3,3)*ease(1,4,np.abs(x-.5))+1.0*ease(2.2,5,x)*ease(3,7,b),
    ground_at=[(330,540,9),(600,530,9.2),(850,500,9.8),(1000,485,10.5),(1200,500,9),(1380,405,10.5),(1300,395,16),(60,470,10),(200,470,13),(500,(-9.5,),16),(700,(-9.5,),16),(900,(-9,),18),(300,(-9.5,),20),(500,(-11,),40),(300,(-12,),90),(450,(-12,),200),(600,(-11,),110),(750,(-9.5,),90),(850,(-8.8,),110),(900,(-8.5,),140),(800,(-8.9,),160),(1050,(-8.3,),150),(1100,440,60),(1250,380,60),(1200,420,32),(1350,360,40),(1000,(-9,),60),(200,(-12,),300),(650,(-9,),200)],
    ground=[1228,1224,1203,1207],paint=lambda x,b:(lambda p,s:np.stack([p,0*x,(1-p)*(1-s),(1-p)*s],-1))(ease(-2.6,-.6,x-.1*b+1.2*noise(x,b,2))*(1-ease(4.5,6.5,b+1.5*noise(x,b,2,4)))*(1-.45*ease(.55,.75,noise(x,b,1.3,6))),ease(.35,.6,noise(x,b,2.5,5))),
    things=q('''SYS_WAF_CastleWallStraightRetaining002 765 176 0 row=268 free=1
SYS_WAF_CastleWallStraightRetaining002 880 171 -2 row=265 free=1
SYS_WAF_CastleWallStraightRetaining002 998 165 -4 row=260 free=1
SYS_WAF_CastleWallStraightRetaining002 1118 158 -6 row=248 free=1
SYS_WAF_CastleWallStraightRetaining002 1245 150 -8 row=236 free=1
SYS_WAF_CastleTowerRound001 785 180 0 row=248 free=1
SYS_WAF_CastleTowerRoundRoof001 785 180 0 row=160 free=1
SYS_WAF_CastleTowerRound001 1150 140 0 row=194 free=1
SYS_WAF_CastleTowerRound002 930 252 0 row=170 free=1
SYS_WAF_CastleTowerRoundRoof002 930 252 0 row=88 free=1
SYS_WAF_CastleKeep001 1020 250 10 row=150 free=1
SYS_WAF_CastleTowerRound001 1050 235 0 row=45 free=1
SYS_WAF_CastleTowerRoundRoof001 1050 235 0 row=-25 free=1
SYS_WAF_CastleTowerRound001 940 285 0 row=40 free=1
SYS_WAF_CastleTowerRoundRoof001 940 285 0 row=-15 free=1
SYS_WAF_CastleTowerRound001 1143 205 0 row=135 free=1
SYS_WAF_CastleTowerRoundRoof001 1143 205 0 row=78 free=1
SYS_STR_BridgeLarge001 430 300 4 row=262 free=1
SYS_WAF_CastleTower001 258 245 0 row=258 free=1
SYS_WAF_CastleTower001 582 265 0 row=262 free=1
GEN_MIN_HarborCrane001 262 148:264 90 free=1
GEN_MIN_HarborCrane001 565 165:268 270 free=1
SYS_WAF_CastleTowerRound001 158 285 0 row=222 free=1
SYS_WAF_CastleTowerRoundRoof001 158 285 0 row=168 free=1
SYS_WAF_CastleTowerRound001 650 330 0 row=250 free=1
SYS_WAF_CastleTowerRoundRoof001 650 330 0 row=205 free=1
BRE_CSB_Ship001 440 560 60 row=118 free=1
ROK_SYS_Limestonecliff001 130 430 0 row=40 free=1 stack=2
ROK_SYS_Limestonewaterfall001 740 420 0 row=110 free=1 stack=2
ROK_SYS_Limestonecliff003 860 440 0 row=70 free=1 stack=2
ROK_SYS_Limestonecliff002 1180 340 0 row=40 free=1 stack=2
ROK_SYS_Limestonecliff003 1330 320 0 row=-10 free=1 stack=2
ROK_SYS_Limestonecliff003 1000 420 30 row=10 free=1 stack=2
ROK_SYS_BeachRockLarge004 605 290:408 0
ROK_SYS_BeachRockLarge002 705 312:410 20
ROK_SYS_BeachRockLarge001 900 400:500 0
ROK_SYS_BeachRockLarge003 1010 405:505 60
ROK_SYS_BeachRockLarge001 830 398:470 30
ROK_SYS_BeachRockLarge001 1090 62 30 row=345
GEN_DCK_DockBridgeUp001 632 97 60 row=350 free=1
TRE_SYS_Carob003 872 312:410 0
TRE_SYS_Carob001 950 335:412 0
TRE_SYS_Carob003 778 328:415 90
TRE_CHL_MapleFallYellow002 1005 302:405 0
TRE_EVE_U34ItalianCypress002 1068 168:275 0 free=1
TRE_EVE_U34ItalianCypress001 1250 205:300 0 free=1
TRE_SYS_Carob003 30 26 0 row=125
TRE_SYS_CorkOak002 1370 10.2 0 foot=420
TRE_SYS_OliveTree002 1440 19 0 foot=390
VEG_SYS_Agave003 1195 8.7 0
VEG_SYS_Agave002 1240 11.5 40
VEG_SYS_GoldenGorse003 130 14 0 row=285
VEG_SYS_GoldenGorse002 60 13 90 row=300
TRE_SYS_CorkOak003 400 -9 0
TRE_SYS_CorkOak001 2900 -9 60
PFX_GEN_Fog001 900 430 0 row=20 free=1
VEG_BSH_WrothgarThorny001 60 10 60
VEG_SYS_GoldenGorse002 190 15 60
ROK_SYS_BeachRockLarge001 190 15 70 row=372
ROK_SYS_BeachRockLarge003 150 13.5 200 row=368
SYS_WAF_CastleWallStraightRetaining002 1365 148 -8 row=232 free=1
VEG_SYS_GoldenGorse003 1420 7.5 30 row=400
VEG_SYS_GoldenGorse002 1300 24 0
VEG_SYS_GoldenGorse001 1180 30 0
VEG_SYS_OrangeDaylily002 1425 3.6 0 row=640
VEG_SYS_OrangeDaylily002 1130 34 0
ROK_SYS_LimestoneMed002 30 7.4 0 row=458
VEG_BSH_WrothgarThorny001 1260 13 0
VEG_BSH_WrothgarThorny002 1420 9 0
TRE_CHL_MapleBushesFall001 1120 44 0
TRE_CHL_MapleBushesFall002 1230 46 0'''),grass=[(13,4,(290,660),(7.6,9.4),1),(13,0,(0,290),(6.5,10),.9),(22,0,(680,930),(5.8,7.4),1),(13,0,(700,960),(7.4,9.5),.9),(3,0,(520,640),(7.5,8.5),.5),(23,0,(1060,1380),(7.5,11),.8),(6,10,(1180,1330),(9.5,14),.8)])
SETS['necrom']=dict(pic=(W,0,0),sky=932,dim=.68,high=.55,fog=(35,400),hides=.95,air=((.42,.5,.82),(.28,.36,.7),(.2,.27,.55)),near=(7,13),
    land=lambda x,b:.12*noise(x,b,2.5,5)*ease(1,3,np.abs(x-.4))-.3*ease(2.5,4.5,-x)*ease(4,8,b)+.5*ease(2,5,x)*ease(2,7,b),
    ground_at=[(60,(-1.1,),16),(100,(-1.2,),22),(40,(-1.1,),28),(250,410,24),(200,345,38),(330,330,48),(450,345,40),(600,350,36),(700,345,34),(620,370,20),(850,365,18),(900,300,40),(820,300,60),(1000,290,34),(1100,330,20),(1200,310,24),(1300,360,14),(1400,310,22),(1100,240,70),(900,250,110),(1250,200,90),(600,330,100),(500,320,90)],
    ground=[1237,1133,898,1258],paint=lambda x,b:four(wander((.9,2.6),1.8,(3,6))(x,b),ease(.35,.65,noise(x,b,3,5))),
    things=q('''ROK_VOL_VRDLRG001 60 46 200 row=-60
ROK_VOL_VRDLRG005 190 60 0 row=40
ROK_VOL_VRDLRG001 300 62 60 row=20
ROK_VOL_VRDLRG003 445 80 24 row=100
PFX_GEN_FogHalfSize002 600 120 0 row=290 free=1
PFX_GEN_Fog003 680 330 0 row=300 free=1
ROK_VOL_VRDMED002 0 22 24 row=262
VEG_FUG_VRDFunnelMushroom004 410 62 0 row=165 free=1
VEG_FUG_PinkKnight005 170 222:305 0
VEG_FUG_PinkKnight003 312 228:314 0
VEG_FUG_PinkKnight001 285 240:310 60
VEG_FUG_VRDStinkhorn002 74 283:372 0
VEG_FUG_VRDmushroom003 575 22:215 0
VEG_FUG_VRDmushroom005 508 132:272 0
VEG_FUG_VRDmushroom001 585 165:270 0
VEG_FUG_VRDmushroom001 558 203:272 0
VEG_FUG_VRDmushroom001 930 115:235 0
ROK_VOL_Necrom004 665 440 0 row=-20 free=1
ROK_VOL_Necrom003 705 450 20 row=10 free=1
ROK_VOL_Necrom001 900 480 0 row=-20 free=1
TLV_STR_NECDome003 812 285 0 row=18 free=1
TLV_STR_NECBuilding002 770 290 0 row=56 free=1
TLV_STR_NECBuilding002 855 290 0 row=56 free=1
TLV_STR_NECBuilding002 742 280 0 row=92 free=1
TLV_STR_NECBuilding002 812 278 0 row=92 free=1
TLV_STR_NECBuilding002 885 280 0 row=92 free=1
TLV_STR_NECBuilding001 707 250 0 row=180 free=1
TLV_STR_NECBuilding002 775 279 0 row=120 free=1
TLV_STR_NECBuilding002 850 279 0 row=120 free=1
TLV_STR_NECBuilding002 812 277 0 row=145 free=1
TLV_STR_NECTowerSpike001 754 300 0 row=-25 free=1
TLV_STR_NECTowerSpike001 952 310 0 row=-5 free=1
ROK_VOL_VRDLRG001 805 290 0 row=112
ROK_VOL_VRDLRG005 1180 115 -10 row=60
ROK_VOL_VRDLRG002 850 100 0 row=120
ROK_VOL_VRDLRG003 1330 75 90 row=90
VEG_FUG_VRDFunnelMushroom001 1030 8:190 0
VEG_FUG_VRDFunnelMushroom003 1088 95:225 0
VEG_FUG_VRDFunnelMushroom003 1195 -15:160 0
VEG_FUG_GiantChanterelle004 940 150:235 0
VEG_FUG_VRDmushroom002 1440 -50:330 0
VEG_FUG_VRDXylaria004 1185 62:302 0
VEG_FUG_VRDInkCap006 970 184:252 0
VEG_FUG_VRDInkCap006 1000 210:256 90
ROK_VOL_VRDLavaFlowA001 1215 42 40 row=186
ROK_VOL_VRDMED003 1420 20 30 row=215
VEG_FUG_VRDStinkhorn004 888 238:270 0
VEG_FUG_GiantChanterelle003 668 248:322 0
VEG_FUG_VRDSmMushroom001 690 290:335 0
VEG_FUG_PinkKnight004 790 245:278 0
VEG_FUG_VRDmushroom003 420 118 0 row=-10
VEG_FUG_VRDmushroom002 690 200 0 row=30
VEG_FUG_PinkKnight004 1420 11 0 row=-20
TRE_DEC_AuridonSapling003 608 268:338 0
TRE_DEC_AuridonSapling003 528 195:300 0
ROK_VOL_VRDMED001 375 11 20 row=368
ROK_SKR_Sm002a 1180 6.4 40 row=552
VEG_FUG_VRDBloodTooth002 1350 2.75 0 row=590
VEG_BSH_VRDFern001 780 5.9 0 row=445
VEG_BSH_VRDFern002 960 6.1 60 row=450
VEG_BSH_VRDFern001 870 6.6 90 row=450
VEG_BSH_VRDFern003 60 3.6 0 row=570
VEG_BSH_VRDFern004 290 3.9 40 row=575
VEG_BSH_VRDFern004 420 8.0 40 row=405
VEG_FLR_VRDPitcherFlowers003 200 12.5 0 row=372
VEG_FLR_GoldenrodCluster003 1070 11.5 0 row=272
VEG_FLR_GoldenrodCluster004 1170 12 50 row=285
VEG_FLR_GoldenrodCluster001 1370 5.0 0 row=398
VEG_FLR_GoldenrodCluster002 1440 4.8 0 row=400
VEG_FLR_GoldenrodCluster004 1130 30 50
VEG_BAD_Green003 1350 9.5 0 row=300
VEG_BAD_Green002 860 22 0
VEG_BAD_Green001 300 24 0'''),grass=[(6,10,(0,170),(6,10),.9),(28,0,(440,760),(8,12),.9),(23,0,(330,600),(8,13),.8),(23,10,(150,1000),(18,45),.5),(11,0,(930,1180),(7,11),.9),(28,0,(1180,1340),(6.5,9),.7),(21,0,(1130,1330),(10.5,14),.7),(0,0,(600,1000),(13,26),.5)])
SETS['coldharbour']=dict(pic=(1.765,127,0),sky=191,high=7.0,fog=(8,230),hides=1.0,dim=.62,tone=(.55,.72,1.5),air=((.075,.08,.22),(.035,.04,.13),(.06,.065,.19)),near=(8,16),
    land=lambda x,b:.25*noise(x,b,4,2)*ease(2,5,b)+.35*ease(2,5,x)*ease(2,6,b)-.5*ease(2.5,6.5,b),
    ground_at=[(100,378,50),(200,376,58),(100,375,80),(0,390,40),(250,385,45),(450,370,60),(450,300,160),(600,350,45),(720,330,35),(780,340,24),(350,400,24),(650,370,20),(100,400,24)],
    ground=[618,539,617,544],paint=lambda x,b:(lambda p,s:np.stack([p*(1-s),(1-p)*(1-s),p*s,(1-p)*s],-1))(wander((.9,2.8),1.8,(4,8))(x,b),ease(.35,.65,noise(x,b,2.5,5))),
    things=q('''CLD_DUC_DoorWayCharacterSelect001 102 57 0 row=204 free=1
CLD_DUC_NirnPortal001 450 175 0 row=-20 free=1
PFX_WTR_GenPortal001 444 105 90 row=172 free=1 shine=3
ROK_VOL_ColdHarbor004 95 95 0 row=-15
ROK_VOL_ColdHarbor002 20 80 40 row=30
ROK_VOL_ColdHarbor003 290 180 0 row=40
ROK_VOL_ColdHarborCliff003 180 180 0 row=40
ROK_VOL_ColdHarborCliff001 820 230 0 row=-10
CLD_INC_SewerSpikePortal003 640 60 40 row=70
CLD_INC_SewerSpikePortal001 735 40 0 row=60
PFX_GEN_GroundFog002 300 60 0 row=345 free=1
PFX_GEN_FogHalfSize001 420 90 0 row=270 free=1
ROK_VOL_ColdHarbor002 760 70 120 row=60
ROK_VOL_CHSmallPointed001 175 42 0
ROK_VOL_CHSmallPointed001 615 30 60
ROK_VOL_CHSmallPointed001 735 24 180
ROK_VOL_CHSmallPointed002 585 30 0
ROK_VOL_CHSmallPointed003 462 36 0
ROK_VOL_CHSmallPointed002 690 26 0
CLD_DUC_Chain001 200 80 30 row=-60 free=1
CLD_DUC_Chain001 640 70 110 row=-60 free=1
TRE_DED_ColdHarbor002 220 72 0 foot=330
TRE_DED_ColdHarbor001 700 46 180 foot=300
TRE_DED_ColdHarbor005 790 40 0 foot=320
TRE_DED_ColdHarbor004 510 100 0 foot=290
TRE_DED_ColdH_FrostSapling001 430 24 60
ROK_VOL_ColdHarbor_Grp001 700 15 0
VEG_BSH_ColdH_FrostBush002 680 5.0 0 up=-.35
VEG_BSH_ColdH_FrostBush001 740 5.6 40 up=-.3
VEG_BSH_ColdH_FrostBush002 560 6.4 90 up=-.4
VEG_BSH_ColdHarborBush005 600 4.6 0 up=-.35
VEG_BSH_ColdHarborBush004 510 5.2 60 up=-.45
VEG_BSH_ColdHBush002 40 4.6 0 up=-.9
VEG_BSH_ColdHarborClutter001 180 6.5 0 up=-.6''')+some(['VEG_FUG_CHLightstalk005','VEG_FUG_CHLightstalk004'],14,(660,790),(10,18),6)+some(['VEG_FUG_CHLightstalk005'],6,(230,520),(18,26),7),
    lights=[(102,47,5,(.5,.55,1),14,26),(444,60,6.5,(.5,.65,1),14,55),(730,13,2.0,(.5,.7,1),1.5,7)],grass=[(30,0,(0,400),(6,9),.35),(30,0,(380,790),(5.5,10),.7)])
SETS['goldroad']=dict(pic=(1.2574,0,50),sky=740,tone=(1.15,1,.72),dim=.9,high=9.0,fog=(18,330),hides=.75,air=((1.0,.82,.45),(.55,.5,.4),(.46,.34,.13),(.72,.5,.18)),near=(5.5,10),sun=[200,50],
    land=lambda x,b:.1*noise(x,b,3,5)*ease(2,5,np.abs(x-.4))+.9*ease(3.2,8,x)*ease(-1,5,b),
    ground_at=[(1480,285,13),(1300,262,17),(1150,330,16),(1000,400,15),(820,425,18),(500,455,12),(250,440,14),(60,420,15),(700,372,60),(950,360,55),(480,368,70),(300,385,38),(1100,250,80),(780,262,120),(1000,230,130),(560,240,160),(200,300,150)],
    ground=[1311,1286,1283,1283],paint=lambda x,b:(lambda p,s:np.stack([.45*(1-s)+.1,.35+.2*s,0*x,(.55*ease(.5,.8,noise(x,b,.9,9))+.12)*(1-.4*p)],-1))((1-ease(1.5,3.4,np.abs(x-.3)+1.3*noise(x,b,1.6)))*(1-ease(5,8,b)),ease(.35,.65,noise(x,b,3,5))),
    things=q('''PFX_GEN_Fog001 560 420 0 row=-30 free=1
PFX_GEN_Fog002 950 440 0 row=-20 free=1
PFX_GEN_Fog003 300 260 0 row=170 free=1
PFX_GEN_FogHalfSize002 700 170 0 row=255 free=1
CHL_WAF_SKGCastleTowerRound001 428 330 0 row=2 free=1
CHL_WAF_SKGCastleTowerRound001 505 345 40 row=38 free=1
CHL_WAF_SKGCastleTowerRound002 600 350 0 row=22 free=1
CHL_WAF_SKGCastleTowerRound001 672 360 0 row=64 free=1
CHL_WAF_SKGCastleWall004 420 300 20 row=142 free=1
CHL_WAF_SKGCastleWall004 590 305 20 row=132 free=1
CHL_WAF_SKGCastleWall002 510 300 20 row=128 free=1
CHL_STR_VinyardTower001 180 130 12 row=25 free=1
CHL_STR_VinyardBuilding002 90 160 -20 row=172
CHL_STR_VinyardBuilding001 250 185 30 row=170
CHL_STR_VinyardEntrance003 230 205:352 8
CHL_STR_VinyardEntrance001 80 228:334 0
CHL_WAF_GrapeVines002 160 44 12
CHL_WAF_GrapeVines002 250 36 -14
CHL_WAF_GrapeVines001 385 30 8
CHL_WAF_GrapeVines002 330 52 10
CHL_WAF_GrapeVines002 440 85 0 row=290
CHL_WAF_GrapeVines002 540 88 0 row=290
AYL_RUN_Arch001 1027 190 20 row=88 free=1
AYL_RUN_Arch002 1105 235 0 row=140 free=1
IAD_RUN_Arch001 1155 240 0 row=145 free=1
ROK_CHL_Lg002 1290 46 30 row=36
ROK_CHL_Lg001 1430 44 80 row=60
TRE_CHL_Aspen002 1300 19 0
TRE_CHL_MapleFall003 1462 14 70 up=-.3
TRE_CHL_MapleFall002 1160 62 30
TRE_CHL_BeechRed001 815 100:255 40
TRE_CHL_BeechRed003 910 70:250 0
TRE_CHL_BeechYellow003 950 72:245 30
TRE_CHL_MapleFallYellow003 870 30:230 90
TRE_CHL_BeechRed002 755 110:262 120
TRE_CHL_MapleFall004 1005 -10:190 0
TRE_CHL_MapleFall004 1090 70:225 0
TRE_CHL_MapleFallYellow004 1060 80:230 60
TRE_CHL_BeechRed004 1000 165:255 0
TRE_CHL_MapleFallYellow003 290 90:215 0
TRE_CHL_MapleFallYellow003 385 50:200 90
TRE_CHL_MapleFall004 310 -20:150 0
TRE_CHL_MapleFall003 240 0:140 40
TRE_CHL_MapleFall003 60 -15:120 0
TRE_CHL_BeechRed001 400 5:140 0
TRE_CHL_MapleFallYellow001 780 248:342 0
TRE_CHL_MapleFall001 822 262:342 0
TRE_CHL_MapleFallYellow002 1012 185:330 0
TRE_CHL_MapleFallYellow002 322 218:318 0
TRE_CHL_MapleFall001 350 270:322 50
TRE_CHL_MapleBushesFall002 455 36 0
TRE_CHL_MapleBushesFall001 590 42 40
TRE_CHL_MapleBushesFall001 800 20 0
TRE_CHL_MapleBushesFall003 1260 12.5 0
TRE_CHL_MapleBushesFall001 1180 14 60
TRE_CHL_OakBushFall001 1335 14 30 up=-1.8
TRE_CHL_OakBushFall003 1470 9 100 up=-.4
TRE_CHL_MapleBushesFall001 1560 8.5 30 up=-.9
TRE_CHL_OakBushFall002 1500 4.4 200 up=-1.35
TRE_CHL_MapleBushesFall001 1420 5.6 100 up=-1.2
TRE_CHL_OakBushFall003 20 6.4 0 up=-.5
TRE_CHL_MapleBushesFall001 90 8 0 up=-.6
TRE_CHL_MapleBushesFall001 -190 7 0 up=-1.3
ROK_GRY_Auridon005 300 14 20 up=-.4
ROK_GRY_Auridon004 380 60 0
VEG_CHL_LeafPile001 250 6 0 up=-.9
VEG_CHL_LeafPile002 1180 6 0 up=-1.5''')+some(['TRE_CHL_MapleFall004','TRE_CHL_MapleFallYellow004','TRE_CHL_MapleFall003','TRE_CHL_BeechRed001','TRE_CHL_MapleFallYellow003'],15,(760,1560),(130,270),8)+some(['TRE_CHL_MapleFall003','TRE_CHL_BeechRed001'],6,(-60,420),(190,290),4)+some(['TRE_CHL_MapleBushesFall002','TRE_CHL_MapleBushesFall001'],14,(300,1180),(34,90),9)+some(['TRE_CHL_MapleFall001','TRE_CHL_MapleFallYellow001','TRE_CHL_MapleFall002','TRE_CHL_OakFall001'],12,(330,1000),(95,170),12)+some(['TRE_CHL_MapleFallYellow003','TRE_CHL_BeechRed001','TRE_CHL_BeechYellow001'],9,(420,900),(150,230),3),
    grass=[(22,8,(180,400),(8,13),.9),(22,4,(760,1260),(4.6,8.5),.75),(18,8,(560,1180),(9,14),.8),(22,0,(130,300),(3.4,5),.8),(12,10,(80,560),(12,26),.4),(6,20,(300,1000),(18,40),.4)])
def build(out,S,src):
    """Put one place together. src knows models, ground, sky and pictures: from the depot here."""
    os.makedirs(out+'/tex',exist_ok=True);base=SEA+S['high'];fore,paint=S['land'],S['paint']
    a,sx,sy=S.get('pic',(1,0,0));R_=lambda D:tuple((v+sy)*a for v in D) if isinstance(D,tuple) else D
    things=[(n,(px+sx)*a,R_(D),turn,dict(k,**{r:(k[r]+sy)*a for r in('row','foot') if r in k})) for n,px,D,turn,k in S['things']]
    names=sorted({v[0] for v in things});models,blob,fine,box,tex=src.models(names);T=[];A=[]
    for n,_,_,_,k in things:
        if 'shine' in k:[s_.update(shine=k['shine']) for s_ in models[names.index(n)]['surfaces']]
    for n,px,D,turn,k in things:
        i=names.index(n);lo,hi=float(box[i][0][1]),float(box[i][1][1]);y=None
        if isinstance(D,tuple):
            up,foot=D;D=20.0
            for _ in range(30):D*=(hi-lo)/max(Y(up,D)-Y(foot,D),1e-6)
            y=Y(foot,D)-lo
        x,b=X(px,D),D-BACK
        if 'top' in k:y=k['top']-hi
        if 'row' in k:y=Y(k['row'],D)-hi
        if 'foot' in k:y=Y(k['foot'],D)-max(lo,-.4)
        T.append([i,x,b,y,k,turn,lo])
        for s in range(1,int(k.get('stack',0))+1):T.append([i,x+(s%2)*.15*hi,b,y-s*.72*(hi-lo),k,turn+s*70,lo])      # a higher wall of rock: the same once more below
    A=[(X((px+sx)*a,D),D,row[0] if isinstance(row,tuple) else Y((row+sy)*a,D)) for px,row,D in S.get('ground_at',[])]
    A=np.array(A) if A else np.zeros((0,3))
    def land(x,b):
        """Near the figure what the place says; farther off a soft cloth over the feet of all that stands there."""
        x,b=np.asarray(x,float),np.asarray(b,float);f=fore(x,b)
        if not len(A):return f
        D=np.maximum(np.hypot(b+BACK,0),1.0);u,v=(x-SIDE)/np.maximum(D,4)*4,np.log(D)*2.2;au,av=(A[:,0]-SIDE)/np.maximum(A[:,1],4)*4,np.log(A[:,1])*2.2
        s=np.zeros(x.shape);h=np.zeros(x.shape)
        for p,q_,z in zip(au,av,A[:,2]):w=1/((u-p)**2+(v-q_)**2+.06)**2;s+=w;h+=w*z
        n=S.get('near',(7,12));e=ease(n[0],n[1],b);return f*(1-e)+e*(h/s+S.get('rough',.02)*D**.8*(noise(x,b,8,11)-.5))
    gx=np.arange(N*64+1)*100/64;x,b=np.meshgrid(gx-PX,PZ-gx);H=(land(x,b)+base).astype('<f4');H.tofile(out+'/heights.f32')
    dz,dx=np.gradient(H,100/64);V=np.stack([-dx,np.ones_like(H),-dz],-1);(V/np.linalg.norm(V,axis=-1,keepdims=True)).astype('<f4').tofile(out+'/slope.f32')
    c=(np.arange(N*128)+.5)*100/128;x,b=np.meshgrid(c-PX,PZ-c);P=np.clip(paint(x,b),0,1);P=P/np.maximum(P.sum(-1,keepdims=True),1e-6);t=np.argsort(-P,-1,kind='stable')[...,:4]
    t.astype('u1').tofile(out+'/splat_id.rgba8');(np.take_along_axis(P,t,-1)*255).round().astype('u1').tofile(out+'/splat_w.rgba8');np.full((N*128,N*128,3),255,'u1').tofile(out+'/tint.rgb8');open(out+'/holes.json','w').write('[]')
    O=[];here=lambda x,b:float(H[int(np.clip((PZ-b)*.64+.5,0,N*64)),int(np.clip((x+PX)*.64+.5,0,N*64))])-base
    for i,x,b,y,k,turn,lo in T:
        if y is None:y=here(x,b)+k.get('up',0)
        elif not k.get('free') and y+max(lo,-.4)>here(x,b)-.1:y=here(x,b)-max(lo,-.4)-.1
        O.append([i,PX+x,base+y,PZ-b,math.radians(k.get('tilt',0)),math.radians(turn),0])
    np.array(O,'<f4').tofile(out+'/objects.f32');open(out+'/models.bin','wb').write(blob);open(out+'/fine.bin','wb').write(fine)
    R=np.random.RandomState(1);G={}
    for plant,size,px,D,share in S.get('grass',[]):
        for j in range(N*64):
            for i in range(N*64):
                x,b=(i+.5)*100/64-PX,PZ-(j+.5)*100/64;d=b+BACK
                if D[0]<=d<=D[1] and X((px[0]+sx)*a,d)<=x<=X((px[1]+sx)*a,d) and here(x,b)>-S['high']-.1:
                    for k in range(3):
                        if R.rand()<share:G[i,j,plant,k]=(i,j,plant,int(np.clip(size*R.uniform(.5,1.4)+k,0,255)))
    np.array([v for v in G.values()],np.dtype([('x','<u2'),('z','<u2'),('n','u1'),('s','u1')])).tofile(out+'/grass.bin')
    L=[dict(pos=[round(PX+X(px,D),2),round(base+y,2),round(PZ-D+BACK,2)],turn=[0,0,0],colour=list(col),power=p,reach=r,fade=1.0,stretch=[1,1,1],hours=[1,1,1],flicker=0,angle=0,spot=False) for px,D,y,col,p,r in S.get('lights',[])]
    json.dump(dict(lights=L,flicker={}),open(out+'/lights.json','w'));gr,un=src.ground(S['ground']);[un[i].__setitem__(3,un[i][3]*v) for i,v in S.get('tile',{}).items()];s=json.loads(json.dumps(src.sky(S['sky'])))
    if 'fog' in S:
        for w in('day','dusk','night'):s[w]['fog_near'],s[w]['fog_far']=S['fog']
    if 'air' in S:   # the colours of the air, for want of the sky these places really had: horizon, zenith, haze (linear light), after the pictures
        d=s['day'];h,z,f=([float(v) for v in c] for c in S['air'][:3]);d.update(horizon=h,zenith=z,sunside=[min(1,v*1.15) for v in h],fog=f,fog_sun=[float(v) for v in S['air'][3]] if len(S['air'])>3 else [min(1,v*1.2) for v in f])
    if 'hides' in S:
        for w in('day','dusk','night'):s[w]['fog_power']=S['hides']
    if 'tone' in S:   # the colour of the light itself, for the same want
        for w in('sun','sky','ground'):s['day'][w]=[float(a*b) for a,b in zip(s['day'][w],S['tone'])]
    if 'dim' in S:d=s['day'];d['sun_power']*=S['dim'];d['ambient']*=S['dim'];d['body_power']*=S['dim']
    open(out+'/around.rgbah','wb').write(src.cube(s['cube']));tex|=set(gr)|{u[0] for u in un}|{s['stars']}|{c['tex'] for c in s['clouds']};fmt={t:f for t in sorted(tex) if t and (f:=src.picture(t,f'{out}/tex/{t}.dds'))}
    json.dump(dict(under=un,sky=s,world=0,name=os.path.basename(out),zone=0,places=[],width=N*100,height=N*100,nx=N,nz=N,materials=S['ground'],ground=gr,models=models,textures=fmt,objects=len(O),all_wet=True,stand=[PX,PZ,0],sun=S.get('sun',[207,57]),hour=S.get('hour',12)),open(out+'/world.json','w'))
    print(os.path.basename(out),len(O),'things',len(names),'models',len(G),'plants',len(fmt),'pictures')
class Depot:
    """Everything straight from the installation."""
    def __init__(s,index):
        import pickle;a=sys.argv;sys.argv=['x','0','x'];sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));import export_world as W;sys.argv=a;s.W=W;s.T=W.table(41);s.S=W.table(135)
        s.index={};want={v[0] for S in SETS.values() for v in S['things']}  # a name can stand for several files: the largest is the whole thing
        for i,v in pickle.load(open(index,'rb')).items():
            for a in v or ():
                for m in a[1] if isinstance(a[1],(list,tuple)) else ():
                    if isinstance(m,(list,tuple)) and m[0] in want and W.row(i) is not None and len(W.row(i))>s.index.get(m[0],(0,0))[0]:s.index[m[0]]=(len(W.row(i)),i)
    def models(s,names):
        tex=set();M,B,F,miss,_=s.W.convert([s.index[n][1] for n in names],tex);assert not miss,miss
        box=[(lambda v:(v.min(0),v.max(0)))(np.concatenate([np.frombuffer(B,'<f4',q['nv']*3,q['off']).reshape(-1,3) for q in m['surfaces']])) for m in M];return M,B,F,box,tex
    def ground(s,ms):
        i=lambda y,o:int.from_bytes(y[o:o+4],'big');import struct
        return [i(s.T[m],33) for m in ms],[[i(s.T[m],37)]+[round(float(v),4) for v in struct.unpack_from('<fff',s.T[m][41:49]+s.T[m][25:29])] for m in ms]
    def sky(s,e):s.W.INSIDE[-1]=e;return s.W.lighting(-1)
    def cube(s,c):return s.W.decode(s.W.row(c))[128:]
    def picture(s,t,f):
        import struct;x=s.W.row(t);d=s.W.decode(x) if x is not None else b'';j=d.find(b'DDS ',0,64)
        if j<0:return None
        open(f,'wb').write(holes(d[j:]));h,w=struct.unpack_from('<II',d,j+12);return [w,h,struct.unpack_from('<I',d,j+28)[0],d[j+84:j+88].decode('latin1')]
if __name__=='__main__':
    D=Depot(sys.argv[2])
    for n in sys.argv[3:] or SETS:build(f'{sys.argv[1]}/stage_{n}',SETS[n],D)
