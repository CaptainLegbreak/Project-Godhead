"""The places ESO showed behind character selection in earlier years. They are gone from an installation, so these are rebuilt by hand: OUR arrangement,
after players' pictures of the game, of ESO's own models, ground pictures, grass and skies, which are all still there.
  aldmeri daggerfall ebonheart   until 2020, by the character's alliance
  greymoor blackwood highisle necrom goldroad   2020 to 2024, one for each chapter (goldroad: after descriptions only, no picture could be opened)
  coldharbour   spring of 2025
usage: index_models.py NAMES.pkl ; export_sets.py CACHE NAMES.pkl [name ...]      writes CACHE/stage_NAME, small worlds for scripts/world.gd (scripts/front.gd shows them)

How things are placed: the figure stands at 0 0, the camera 4.6 m before it at hip height, pushed 0.65 m to the right (as in front.gd). Each thing has the
column of the 1920 wide picture it is to appear in, its distance from the camera in metres and its turn in degrees; `up` lifts it from the ground, `top`
puts its highest point that high above the figure's feet."""
import sys,os,json,math,collections
import numpy as np
FOV=540/math.tan(math.radians(16));MID=100.0;N=2;SEA=100.0
X=lambda px,D:(px-960)*D/FOV+.65
def noise(x,b,s,seed=0):
    """Smooth chance between 0 and 1, in patches some s metres wide."""
    x,b=np.asarray(x,float)/s+500,np.asarray(b,float)/s+500;i,j=np.floor(x).astype(int),np.floor(b).astype(int);u,v=x-i,b-j;u,v=u*u*(3-2*u),v*v*(3-2*v)
    h=lambda i,j:(np.sin(i*127.1+j*311.7+seed*74.7)*43758.5453)%1
    return (h(i,j)*(1-u)+h(i+1,j)*u)*(1-v)+(h(i,j+1)*(1-u)+h(i+1,j+1)*u)*v
ease=lambda a,b,v:(lambda t:t*t*(3-2*t))(np.clip((v-a)/(b-a),0,1))
def some(names,n,px,D,seed,turn=(0,360),**k):
    r=np.random.RandomState(seed);return [(names[r.randint(len(names))],int(r.uniform(*px)),round(float(r.uniform(D[0]**.5,D[1]**.5))**2,2),int(r.uniform(*turn)),k) for _ in range(n)]
def q(s):return [(f[0],float(f[1]),float(f[2]),float(f[3]),{k:float(v) for k,v in (g.split('=') for g in f[4:])}) for f in (l.split() for l in s.strip().split('\n')) if f]
# Each place: sky (table 135), how high the figure stands above the water, land(x,b) in metres over its feet, ground (table 41) with the share of each,
# the things, and grass: plant on the sheet, size 0-255, columns, distances, share of the cells that get one.
SETS={}
SETS['aldmeri']=dict(sky=150,high=1.0,fog=(30,520),air=((.42,.55,.78),(.27,.38,.6),(.42,.52,.66)),
    land=lambda x,b:-2.2*ease(1.6,4.5,x+.9*noise(x,b,3))*ease(3,7,b)*(1-ease(44,52,b))+2.5*ease(48,70,b)+.25*noise(x,b,6,2)*ease(6,12,b),
    ground=[532,529,527,533],paint=lambda x,b:(lambda p:np.stack([p,(1-p)*(1-ease(.4,.6,noise(x,b,5,1))),(1-p)*ease(.4,.6,noise(x,b,5,1)),0*x],-1))((1-ease(1.2,2.6,x+1.6*noise(x,b,1.6)))*(1-ease(.55,.8,noise(x,b,1.1,4))*.7)),
    things=q('''GEN_LSB_BannerAldmeriStandard001 118 7.2 0
AYL_RUN_Arch004 395 42 78 top=13.5
TRE_DEC_Auridon_CherryBlossom001 505 50 40 up=1
TRE_DEC_CherryBlossom_002 690 64 200 up=1
TRE_DEC_Auridon_CherryBlossom003 1400 40 130 up=3.5
TRE_DEC_CherryBlossom_002 1640 27 20 top=12.5
TRE_CHL_MapleFall002 1010 50 70
TRE_DEC_AuridonMediumTree001 -60 40 0
TRE_DEC_AuridonMediumTree002 130 84 90
TRE_DEC_AuridonMediumTree003 800 80 30 up=3
TRE_DEC_AuridonSapling001 620 40 0
TRE_DEC_AuridonSapling002 770 36 60
ROK_CHL_Waterfall002 1440 54 0 up=-1
ROK_CHL_WaterfallWater002 1440 54 0 up=-1
ROK_GRY_Auridon001 1220 78 40 up=-4
ROK_GRY_Auridon002 1760 62 10 up=-2
ROK_GRY_Auridon001 1700 66 120 up=-3
ROK_GRY_Auridon_Cliff003 300 190 0 up=-10
ROK_GRY_Auridon_Mountain001 1050 300 0 up=-30
ROK_GRY_Auridon_Mountain002 420 420 60 up=-20
ROK_GRY_Auridon_Cliff001 1500 120 0 up=-4
ROK_GRY_AuridonSmall001 1240 13 30 up=-.5
ROK_GRY_Auridon005 1410 8.5 70 up=-.9
ROK_GRY_Auridon004 1650 17 0 up=-.5
TRE_SKR_WhitePineLog003 1440 13 62 up=.7
VEG_BSH_Greenshade_Ferns001 1000 7 10
VEG_BSH_AuridonFern003 1130 6.6 120
VEG_BSH_Greenshade_Ferns002 1420 5.2 50
VEG_BSH_AuridonFern003 1600 5.6 0
VEG_BSH_Greenshade_Ferns003 1500 9.5 0 up=.2
VEG_BSH_BigFern001 1690 11 0
VEG_BSH_AuridonGreenHosta_003 60 4.4 0 up=-.2
VEG_BSH_AuridonGreenHosta_001 170 4.1 70 up=-.25
VEG_BSH_AuridonGreenHosta_002 1800 4.5 20 up=-.2
VEG_AQA_MRKLily003 1260 18 0 top=-.97
VEG_AQA_MRKLily001 1120 30 0 top=-.7'''),grass=[(11,60,(830,1120),(8.5,16),.55),(24,40,(560,900),(20,44),.35),(28,60,(1150,1900),(5,9),.4),(27,50,(200,700),(36,60),.5)])
SETS['ebonheart']=dict(sky=354,high=1.0,air=((.55,.66,.85),(.38,.46,.64),(.42,.5,.66)),
    land=lambda x,b:-2.6*ease(6.2,9.5,b-.34*np.clip(x,-9,40)+1.2*noise(x,b,4))*(1-ease(44,58,b))+5*ease(52,90,b)+.5*noise(x,b,7,3)*ease(4,9,np.abs(x)),
    ground=[493,477,476,494],paint=lambda x,b:(lambda p,s:np.stack([p,(1-p)*(1-s),(1-p)*s*(1-ease(.55,.7,noise(x,b,3,7))),(1-p)*s*ease(.55,.7,noise(x,b,3,7))],-1))((1-ease(2.2,4.2,np.abs(x-.3)+1.5*noise(x,b,2)))*(1-ease(5,7.5,b)),ease(.35,.6,noise(x,b,4,5))),
    things=q('''GEN_LSB_BannerEbonheartStandard001 118 7.2 0
NOR_CSB_MerchantBoat001 1420 38 70 top=5.4
NOR_STR_SnowHouseSmall002 1440 88 -24 up=-3
TRE_EVE_emwhitepinesnow001 430 52 0
TRE_EVE_emwhitepinesnow005 250 40 50
TRE_EVE_emwhitepinesnow004 560 66 90
TRE_EVE_emwhitepinesnow002 690 62 0
TRE_EVE_emwhitepinesnow001 880 78 130
TRE_EVE_emwhitepinesnow003 1010 70 20
TRE_EVE_emwhitepinesnow005 1130 66 0
TRE_EVE_emwhitepinesnow004 1240 96 60
TRE_EVE_emwhitepinesnow001 1820 50 0
TRE_EVE_emwhitepinesnow002 1760 27 80
TRE_EVE_emwhitepinesnow005 40 30 10
ROK_GRY_EastMarch_CliffS001 620 104 0 up=-4
ROK_GRY_EastMarch_CliffS002 1350 130 10 up=-4
ROK_GRY_EastMarch_CliffS003 850 330 0 up=-20
ROK_GRY_EastMarchS001 480 60 30 up=-3
ROK_GRY_EastMarchS003 760 56 0 up=-1
ROK_GRY_EastMarchS004 960 54 90 up=-.8
TRE_DED_LogPile002 330 46 10 up=.2
ROK_GRY_EastMarchSmallSC001 620 15 40 up=-.6
VEG_BSH_WrothgarEvergreenSnow005 395 9.6 0 up=-.1
VEG_BSH_WrothgarEvergreenSnow004 250 11.5 60 up=-.1
VEG_BSH_WrothgarEvergreenSnow005 1690 6.4 120 up=-.25
VEG_BSH_WrothgarEvergreenSnow004 1560 7.4 30 up=-.25
VEG_BSH_WrothgarEvergreenSnow001 1830 8.5 0 up=-.2
VEG_BSH_SnowStickDead001 1410 7.7 0
VEG_BSH_SnowStickDead002 1480 10 40'''),grass=[(19,20,(1380,1900),(7,14),.5),(30,20,(130,520),(8,13),.4)])
SETS['daggerfall']=dict(sky=194,high=3.0,air=((.45,.6,.85),(.3,.43,.72),(.5,.55,.62)),
    land=lambda x,b:3*ease(30,70,b)*(1-ease(10,30,x))+9*ease(70,98,b)+1.0*noise(x,b,14,2)*ease(9,22,b)-.9*ease(5,9,x)*0,
    ground=[330,328,430,327],paint=lambda x,b:(lambda p,s:np.stack([p,(1-p)*(1-s),(1-p)*s,0*x],-1))((1-ease(3,5.5,np.abs(x-.2)+2*noise(x,b,2)))*(1-ease(3,6.5,b+2*noise(x,b,2.5,3))),ease(.4,.6,noise(x,b,6,5))),
    things=q('''GEN_LSB_BannerDaggerfallStandard001 100 7.3 0
RED_RUN_ArchB002 385 58 0 top=17.5
RED_RUN_Stairs003 385 50 90 up=0
RED_RUN_Column002 175 47 0 top=7
RED_RUN_Arch002 920 54 68 top=15.5
RED_RUN_Column001 545 44 0 top=4.5
RED_WAF_WallsLargeTower001 786 240 0 top=62
TRE_DES_Palm005 1095 17.5 0 up=.2
TRE_DES_Palm004 505 38 40
TRE_DES_Palm002 640 70 0
TRE_DES_Palm006 1230 52 0
RED_CEM_Necropolis_LionStatue 1380 15.5 -26 top=5.9
RED_CEM_Necropolis_WallsShort001 1400 14.2 0 top=1.75
RED_CEM_Necropolis_WallsShort001 1830 13.4 0 top=1.75
ROK_TAN_AlikrRock002 1330 66 20 up=-5
ROK_TAN_AlikrCliff005 1700 62 0 up=-6
ROK_TAN_AlikrCliff002 1420 110 0 up=-4
ROK_TAN_AlikrRock005 610 170 0 up=-4
ROK_TAN_AlikrMountain002 250 300 0 up=-30
ROK_TAN_AlikrRock004 60 48 0 up=-3
ROK_TAN_AlikirSmall001 1560 12 20 up=-1.3
ROK_TAN_AlikirSmall004 1230 13 0 up=-.3
ROK_TAN_AlikirSmall004 1690 8.2 90 up=-.3
VEG_BSH_AlikirCluster004 1620 10 0'''),grass=[(9,150,(1130,1560),(12.4,15.5),1),(6,120,(1480,1900),(9.5,14),.7),(9,60,(620,1000),(24,40),.15)])
SETS['greymoor']=dict(sky=990,high=2.0,fog=(30,1500),air=((.5,.58,.72),(.34,.4,.56),(.38,.45,.58)),
    land=lambda x,b:-3.4*ease(17,24,b+.25*np.abs(x-3))*(1-ease(46,60,b))+8*ease(56,95,b)+.5*noise(x,b,5,4)*ease(2.5,7,np.abs(x-.4)),
    ground=[1092,1090,1099,1072],paint=lambda x,b:(lambda p,s:np.stack([p*(1-s),(1-p)*(1-s),(1-p)*s,p*s],-1))((1-ease(2.2,4.6,np.abs(x+.4)+1.6*noise(x,b,2)))*(1-ease(11,15,b)),ease(.4,.65,noise(x,b,2.6,5))),
    things=q('''TRE_SKR_WhitePine001 60 30 0
TRE_SKR_WhitePine004 425 36 50
TRE_SKR_WhitePine005 600 74 0
TRE_SKR_WhitePine004 715 130 90
TRE_SKR_WhitePine004 885 112 10
TRE_SKR_WhitePine001 1185 120 140
TRE_SKR_WhitePine004 1270 92 0
TRE_SKR_WhitePine004 1405 58 200
TRE_SKR_WhitePine002 1760 15 30
TRE_SKR_WhitePine003 2040 40 0
TRE_SKR_ScotsPine002 560 84 0
TRE_SKR_Mahogany002 800 62 0
TRE_SKR_Mahogany002 990 78 60
SKR_STR_VampireBridgeLargeTower001 1260 420 0 top=118
ROK_SKR_Mountain001 840 1900 0 top=500
ROK_SKR_Waterfall003 1060 190 0 top=22
ROK_SKR_MountainLG002 560 190 0 top=18
ROK_SKR_MountainLG003 860 240 90 top=26
ROK_SKR_LG001b 1330 130 0 top=17
ROK_SKR_LG001a 1580 92 60 top=18
ROK_SKR_LG001c 1800 62 0 top=9
ROK_SKR_CliffLG001 1700 120 0 top=24
ROK_SKR_LG001c 250 110 20 top=9
ROK_SKR_LG001b 120 150 0 top=15
TRE_CHL_OakLog002 330 24 104 up=.3
TRE_SKR_WhitePineLog003 230 15 70 up=.3
TRE_SKR_WhitePineLog001 1110 14 0
VEG_BSH_RMFernsDry001 780 13.6 0
VEG_BSH_RMFernsDry002 950 15 40
VEG_BSH_RMFernsDry003 870 18 0
VEG_BSH_VRDYellowFern002 1020 16 80
VEG_BSH_RMFernsDry001 480 14 100
VEG_CHL_SwordFern003 190 8 0
VEG_CHL_SwordFern001 50 8.5 30
VEG_CHL_SwordFern003 1400 5.9 0
VEG_CHL_SwordFern004 1560 7.6 60
VEG_BSH_VRDYellowFern003 1280 8.4 10
VEG_CHL_SwordFern001 1700 7 90
VEG_BSH_WrothgarThorny001 400 15 0
VEG_BSH_WrothgarThorny002 560 16 0''')+some(['VEG_CHL_SwordFern001','VEG_CHL_SwordFern002','VEG_BSH_VRDFern003'],9,(1180,1900),(8.5,14),3)+some(['VEG_CHL_BayberryShrub001','VEG_BSH_WrothgarThorny001'],8,(100,1900),(19,30),5),grass=[(13,10,(1400,1920),(5,9),.5),(6,20,(300,1100),(14,19),.5)])
SETS['blackwood']=dict(sky=932,high=4.0,fog=(20,300),dim=.8,air=((.42,.5,.78),(.33,.39,.66),(.26,.34,.62)),
    land=lambda x,b:-2.6*ease(8,20,b+.15*x)*(1-ease(70,100,b))-2.6*np.exp(-((x-2-.12*b)/9)**2)*ease(16,26,b)+1.0*noise(x,b,9,2)*ease(7,14,b)+.35*noise(x,b,3,5)*ease(2.5,5,np.abs(x-.4)),
    ground=[1130,1133,1135,1202],paint=lambda x,b:(lambda p,s:np.stack([p*(1-s*.5),(1-p)*(1-s)+p*s*.5,(1-p)*s,0*x],-1))((1-ease(1.8,4.2,np.abs(x-.3)+2*noise(x,b,1.8)))*(1-ease(5,8,b)),ease(.35,.65,noise(x,b,3.5,5))),
    things=q('''BRE_WAF_CityWalls_GateWithTowers001 60 108 28 top=33
BRE_WAF_CityWalls_NarrowWithTower001 330 142 20 top=31
BRE_WAF_CityWalls_CurveWithtower002 500 190 0 top=24
BRE_WAF_CityWalls_StandardWithTower001 700 215 -10 top=21
BRE_STR_TowerMedium001 535 260 0 top=58
BRE_STR_TowerSmall001 330 190 0 top=62
BAD_STR_LEYHouseSpire001 655 176 0 top=34
BRE_STR_BridgeSmall001 1010 64 62 top=.3
TRE_BAD_Willow003 640 92 0 top=14
TRE_BAD_Willow002 905 84 0
TRE_BAD_Willow003 1080 78 80 top=8
TRE_BAD_SouthernOak001 1290 88 0 up=-2
TRE_BAD_SouthernOak002 1620 74 60 up=-3
TRE_BAD_SouthernOak003 1060 170 0 up=-6
TRE_BAD_SouthernOak001 860 190 90 up=-6
TRE_BAD_SouthernOak002 760 150 0 up=-9
TRE_BAD_SouthernOak004 2120 17 120 up=-3
TRE_BAD_SouthernOak005 -120 13 30 up=-3
TRE_BAD_SwampBirch001 1000 60 0
TRE_BAD_SwampBirch002 1350 40 0
AYL_RUN_Arch002 975 260 70 top=38
ROK_GRY_Auridon_Mountain001 740 620 0 top=125
ROK_GRY_Auridon_Mountain002 1110 700 30 top=128
ROK_GRY_Auridon003 790 50 0
ROK_GRY_Auridon001 690 66 0 up=-6
VEG_BAD_Butterweed003 250 6.3 0 up=-.3
VEG_BAD_Butterweed003 320 7 60 up=-.4
VEG_BAD_Butterweed002 360 11 0 up=-.3
VEG_BAD_Butterweed003 990 7.6 20 up=-.45
VEG_BAD_Butterweed003 1085 6.2 0 up=-.55
VEG_BAD_Butterweed003 1290 6.6 0 up=-.5
VEG_BAD_Butterweed004 1850 6.2 0 up=.35
VEG_BAD_Green001 90 8 0
VEG_BAD_Green003 1690 10 40
VEG_BSH_VRDFern001 40 7 0 up=-.3
VEG_BSH_VRDFern002 1800 5.4 0 up=-.4
VEG_BSH_VRDFern003 1880 4.4 90 up=-.5
VEG_BSH_ABARushes002 1230 12 0
VEG_BSH_ABARushes001 1300 10 60''')+some(['VEG_BAD_SwampIris002','VEG_BAD_SwampIris003','VEG_BAD_SwampIris004'],14,(980,1290),(6.2,7.6),4,up=-.45)+some(['VEG_BAD_SwampIris003'],3,(360,430),(6.2,6.8),2,up=-.5),
    grass=[(24,40,(560,960),(8,12),.8),(11,70,(1180,1560),(9,15),.8),(24,60,(220,420),(9,13),.7),(0,50,(300,1500),(26,55),.5),(28,20,(1400,1560),(6.5,8),.5)])
SETS['highisle']=dict(sky=150,high=12.0,fog=(25,480),air=((.36,.5,.95),(.2,.33,.8),(.27,.4,.85)),
    land=lambda x,b:-17*ease(7.5,13,b-.25*np.clip(x-4,0,40)+1.2*noise(x,b,4))+.5*noise(x,b,4,3)*ease(4,8,np.abs(x-.5)),
    ground=[1228,1224,1203,1207],paint=lambda x,b:(lambda p,s:np.stack([p,0*x,(1-p)*(1-s),(1-p)*s],-1))(ease(-3.5,-1.2,x-.25*b+1.5*noise(x,b,2))*(1-ease(5,7,b+1.5*noise(x,b,2,4)))*(1-.45*ease(.55,.75,noise(x,b,1.3,6))),ease(.35,.65,noise(x,b,3,5))),
    things=q('''SYS_WAF_CastleTowerRound001 1040 205 0 top=18
SYS_WAF_CastleTowerRoundRoof001 1040 205 0 top=34
SYS_WAF_CastleFoundationStraight004 1180 196 -12 top=17
SYS_WAF_CastleFoundationStraight004 1440 188 -12 top=17
SYS_WAF_CastleFoundationStraight004 1710 180 -12 top=17
SYS_WAF_CastleFoundationStraight004 1180 197 -12 top=7
SYS_WAF_CastleFoundationStraight004 1440 189 -12 top=7
SYS_WAF_CastleFoundationStraight004 1710 181 -12 top=7
SYS_WAF_CastleTowerRound002 1525 178 0 top=27
SYS_WAF_CastleKeep001 1230 260 10 top=48
SYS_WAF_CastleTower001 1480 250 0 top=52
SYS_WAF_CastleTowerRoof001 1480 250 0 top=64
SYS_WAF_CastleSpire001 1380 270 0 top=66
SYS_STR_BridgeLarge001 640 330 6 top=56
SYS_CSB_TheFairWindsFarDraw001 690 900 60 top=150
SYS_WAF_CastleTower001 210 330 0 top=45
SYS_WAF_CastleTowerRoof001 210 330 0 top=61
ROK_SYS_Limestonecliff001 960 420 0 top=70
ROK_SYS_Limestonewaterfall001 980 430 0 top=78
ROK_SYS_Limestonecliff002 1700 420 0 top=95
ROK_SYS_Limestonecliff003 1200 480 0 top=95
ROK_SYS_Limestonecliff003 150 520 0 top=60
ROK_SYS_BeachRockLarge004 800 150 0 top=6
ROK_SYS_BeachRockLarge002 950 130 0 top=3
ROK_SYS_BeachRockLarge001 1130 90 0 top=-3
ROK_SYS_BeachRockLarge004 1290 70 60 top=-1
ROK_SYS_BeachRockLarge001 1520 34 0 top=1.2
ROK_SYS_BeachRockLarge003 1700 24 80 top=2
ROK_SYS_BeachRockLarge001 290 24 30 top=2.2
SYS_STR_HarborChainMechanism001 830 66 30 top=3.2
TRE_SYS_UmbrellaPine001 55 23 0 up=-6
TRE_SYS_OliveTree002 330 21 0 top=3.4
TRE_SYS_UmbrellaPine003 760 110 0 top=12
TRE_SYS_Carob003 1130 120 0 top=6
TRE_EVE_U34ItalianCypress002 1215 215 0 top=36
TRE_EVE_U34ItalianCypress001 1410 210 0 top=38
TRE_SYS_CorkOak002 1790 13.5 0 up=-1
VEG_SYS_Agave003 1570 10.3 0
VEG_SYS_Agave002 1480 11.4 40
VEG_SYS_GoldenGorse001 210 14 0
VEG_SYS_GoldenGorse003 340 17 0 top=2.1
VEG_SYS_GoldenGorse001 1830 7.2 30
VEG_SYS_OrangeDaylily002 1880 5.2 0
VEG_SYS_GoldenGorse002 1640 30 0 up=3
ROK_GRY_AuridonSmall001 30 10.5 0
VEG_BSH_WrothgarThorny001 1680 12 0'''),grass=[(11,40,(380,1260),(10,13),.85),(3,20,(560,900),(9.5,12),.5),(23,30,(900,1240),(8.4,10.5),.9),(23,40,(60,400),(9,13),.8),(28,20,(1500,1900),(8,13),.6)])
SETS['necrom']=dict(sky=932,high=2.5,fog=(40,620),air=((.48,.54,.78),(.4,.46,.7),(.3,.38,.68)),
    land=lambda x,b:-4.5*ease(-6,-10,x-.15*b)*ease(7,12,b)*(1-ease(40,50,b))+1.6*ease(10,24,b)*ease(0,16,x)-7*ease(40,75,b)*(1-ease(12,40,x))+.9*noise(x,b,7,2)*ease(5,10,b)+.3*noise(x,b,2.5,5)*ease(2,5,np.abs(x-.4)),
    ground=[1237,1133,898,1258],paint=lambda x,b:(lambda p,s:np.stack([p*(1-s),(1-p)*(1-s),(1-p)*s,p*s],-1))((1-ease(1.5,4,np.abs(x-.2)+2*noise(x,b,1.8)))*(1-ease(5,8,b)),ease(.35,.65,noise(x,b,3,5))),
    things=q('''ROK_GRY_Auridon001 70 44 200 top=14
ROK_GRY_Auridon_Cliff001 180 84 24 top=17
ROK_GRY_Auridon001 420 110 60 top=18
ROK_VOL_TLVOverhang002 340 92 20 top=27
VEG_FUG_GiantMushroom005 430 130 0 top=40
VEG_FUG_VRDmushroom001 250 125 0 top=27
VEG_FUG_VRDFunnelMushroom004 545 62 0 top=12
VEG_FUG_PinkKnight005 225 27 0
VEG_FUG_PinkKnight003 410 32 0
VEG_FUG_PinkKnight001 450 29 60
VEG_FUG_VRDmushroom003 740 260 0 top=42
VEG_FUG_VRDmushroom005 870 300 0 top=36
VEG_FUG_VRDmushroom001 660 280 0 top=30
VEG_FUG_VRDmushroom001 1230 210 0 top=27
ROK_VOL_Necrom004 870 430 0 top=150
ROK_VOL_Necrom003 930 440 20 top=142
ROK_VOL_Necrom001 1190 460 0 top=132
TLV_STR_NECDome001 1085 430 0 top=118
TLV_STR_NECBuilding002 1030 420 0 top=98
TLV_STR_NECBuilding002 1140 420 0 top=98
TLV_STR_NECBuilding002 1000 415 0 top=83
TLV_STR_NECBuilding002 1085 412 0 top=83
TLV_STR_NECBuilding002 1170 415 0 top=83
TLV_STR_NECTowerSpike001 990 400 0 top=118
TLV_STR_NECTowerSpike001 1260 410 0 top=114
TLV_STR_NECDome003 945 300 0 top=46
TLV_STR_NECBuilding001 945 300 0 top=36
ROK_GRY_Auridon002 1090 130 0 top=14
ROK_GRY_Auridon001 1260 120 0 top=10
VEG_FUG_VRDFunnelMushroom003 1230 84 0 top=14
VEG_FUG_GiantChanterelle004 1250 100 0 top=18
VEG_FUG_VRDBloodTooth001 1350 46 0
VEG_FUG_VRDmushroom008 1380 170 0 top=38
VEG_FUG_VRDFunnelMushroom001 1440 60 0 top=17
VEG_FUG_VRDMedMush002 1290 33 0
VEG_FUG_VRDInkCap006 1300 36 0
ROK_GRY_Auridon_Cliff002 1680 130 -10 top=24
VEG_FUG_VRDmushroom002 1570 74 0 top=24
ROK_VOL_VRDLavaFlowA001 1650 44 40 up=-3
ROK_GRY_Auridon003 1850 24 30 up=-1
VEG_FUG_VRDXylaria004 1560 18 0
VEG_FUG_VRDInkCap003 1700 78 0 up=-4
VEG_FUG_PinkKnight004 1900 16 0 up=1.5
VEG_FUG_VRDStinkhorn002 95 16 0
VEG_FUG_VRDStinkhorn004 1180 27 0
VEG_FUG_GiantChanterelle003 890 50 0 top=7
VEG_FUG_VRDSmMushroom001 915 32 0
ROK_GRY_Auridon005 500 12.5 20 up=-.35
ROK_GRY_Auridon004 1170 36 0 up=-.8
ROK_GRY_AuridonSmall001 1510 5.9 40 up=-.55
VEG_FUG_VRDBloodTooth002 1740 4.35 0
VEG_BSH_VRDFern001 1040 7.6 0 up=-.35
VEG_BSH_VRDFern002 1200 7.9 60 up=-.35
VEG_BSH_VRDFern003 110 5 0 up=-.3
VEG_BSH_VRDFern004 420 4.4 40 up=-.3
VEG_FLR_VRDPitcherFlowers003 250 14 0 up=-.9
VEG_FLR_GoldenrodCluster003 1440 15 0
VEG_FLR_GoldenrodCluster004 1560 14 50
VEG_FLR_GoldenrodCluster001 1810 7 0 up=.3
VEG_FLR_GoldenrodCluster002 1880 6 0 up=.3
TRE_DEC_AuridonSapling003 800 42 0'''),grass=[(6,40,(0,240),(8,13),.8),(24,30,(440,1000),(12,17),.8),(23,40,(300,1700),(18,34),.55),(11,50,(1280,1640),(9,14),.7),(21,30,(1500,1800),(13,18),.5)])
SETS['coldharbour']=dict(sky=191,high=3.0,fog=(4,170),dim=.34,air=((.045,.05,.15),(.02,.022,.07),(.05,.056,.17)),
    land=lambda x,b:1.5*ease(8,22,b)*ease(2,10,x)+.5*noise(x,b,5,2)*ease(3,7,b)+5*ease(60,95,b),
    ground=[618,539,617,544],paint=lambda x,b:(lambda p,s:np.stack([p*(1-s),(1-p)*(1-s),p*s,(1-p)*s],-1))(1-ease(1.5,4,np.abs(x-.2)+2*noise(x,b,1.8)),ease(.35,.65,noise(x,b,2.5,5))),
    things=q('''CLD_DUC_DoorWayCharacterSelect001 1130 62 180 up=3
CLD_DUC_NirnPortal001 1120 110 0 up=-2
CLD_DUC_WheelofTorment001 230 40 0 up=4 tilt=90
PFX_WTR_GenPortal001 1085 52 90 up=5
CLD_DUC_GlowCrystalGrnd003 1100 46 0 up=4.5 tilt=75
CLD_DUC_GlowCrystalGrnd001 1110 48 0 up=5 tilt=80
ROK_VOL_ColdHarbor004 120 60 0 up=-4
ROK_VOL_ColdHarbor002 420 84 40 up=-3
ROK_VOL_ColdHarbor003 660 110 0 up=-3
ROK_VOL_ColdHarborCliff003 260 130 0 up=-6
ROK_VOL_ColdHarborCliff001 1000 170 0 up=-10
ROK_VOL_ColdHarborCliff002 1650 120 0 up=-8
ROK_VOL_ColdHarbor002 1700 62 120 up=-5
ROK_VOL_CHSmallPointed001 1420 30 0
ROK_VOL_CHSmallPointed002 1560 27 60
ROK_VOL_CHSmallPointed001 1730 24 180
ROK_VOL_CHSmallPointed004 1330 34 0
ROK_VOL_CHSmallPointed003 1150 36 0
ROK_VOL_CHSmallPointed004 830 32 0
CLD_DUC_Chain001 640 50 30 up=14
CLD_DUC_Chain001 1330 56 110 up=15
TRE_DED_ColdHarbor002 560 62 0
TRE_DED_ColdHarbor001 1480 44 180
TRE_DED_ColdHarbor005 1830 36 0
TRE_DED_ColdHarbor004 900 92 0
TRE_DED_ColdH_FrostSapling001 1120 18 60
VEG_FUG_CHLightstalk002 1880 14 100
ROK_VOL_ColdHarbor_Grp001 1650 15 0
VEG_BSH_ColdH_FrostBush002 1500 6.4 0 up=-.5
VEG_BSH_ColdH_FrostBush001 1740 6.8 40 up=-.5
VEG_BSH_ColdHarborBush005 1260 5.6 0 up=-.3
VEG_BSH_ColdHarborBush004 1640 4.7 60 up=-.3
VEG_BSH_ColdHBush002 260 5.4 0 up=-.9
VEG_BSH_ColdHarborClutter001 430 6.5 0 up=-.6''')+some(['VEG_FUG_CHLightstalk005','VEG_FUG_CHLightstalk004'],14,(1500,1900),(11,19),6)+some(['VEG_FUG_CHLightstalk005'],6,(520,900),(18,26),7),
    lights=[(1100,42,6,(.45,.6,1),22,40),(1850,13,3,(.5,.7,1),3,8),(470,38,2,(.3,.9,1),4,12)],grass=[(8,60,(60,760),(10,18),.9),(8,70,(880,1750),(7.5,14),.9),(29,60,(500,1500),(16,34),.5)])
SETS['goldroad']=dict(sky=740,high=6.0,fog=(40,700),
    land=lambda x,b:-3.5*ease(9,24,b)*(1-ease(60,98,b))+4*ease(80,99,b)*ease(0,10,np.abs(x-8))+.8*noise(x,b,8,2)*ease(6,12,b)+.35*noise(x,b,3,5)*ease(2.5,5,np.abs(x-.4)),
    ground=[1311,1286,1283,1288],paint=lambda x,b:(lambda p,s:np.stack([(1-p)*(1-s)*.5,(1-p)*(1-s)*.5+(1-p)*s*.4,(1-p)*s*.6,p],-1))((1-ease(1.3,3,np.abs(x-.3-.25*np.sin(b*.35)*ease(4,9,b))+1.3*noise(x,b,1.6)))*(1-ease(40,60,b)),ease(.35,.65,noise(x,b,3,5))),
    things=q('''COL_STR_DBHCastle001 1180 360 24 top=62
COL_STR_Tower001 1010 330 0 top=58
COL_STR_CathedralEXT001 860 480 30 top=90
COL_STR_HouseMedium001 1390 250 20 top=22
COL_STR_HouseMedium002 940 230 -40 top=18
ROK_CHL_Hillside001 1180 400 0 top=16
ROK_CHL_Hillside002 620 300 0 top=22
ROK_CHL_Cliff003 1600 320 0 top=40
TRE_CHL_OakFall001 330 30 0
TRE_CHL_OakFall002 60 20 60 up=-1
TRE_CHL_MapleFallYellow003 560 62 0
TRE_CHL_BeechYellow004 740 80 40
TRE_CHL_MapleFall003 210 58 0
TRE_CHL_MapleFall001 860 105 0
TRE_CHL_OakFall001 1500 76 90
TRE_CHL_BeechYellow003 1640 42 0
TRE_CHL_MapleFallYellow001 1380 58 0
TRE_CHL_OakFall002 1900 19 200 up=-1
TRE_CHL_MapleFall002 1270 120 0
TRE_CHL_BeechYellow001 1740 90 0
TRE_EVE_U34ItalianCypress002 1060 180 0
TRE_EVE_U34ItalianCypress001 1110 200 0
TRE_EVE_U34ItalianCypress002 1330 190 0
ROK_CHL_Lg002 1830 90 0 up=-8
TRE_CHL_OakLog002 1720 22 60 up=.2
ROK_GRY_Auridon005 330 10 20 up=-.4
VEG_CHL_LeafPile001 480 14 0 up=-.9
VEG_CHL_LeafPile002 1700 16 0 up=-1.3
TRE_CHL_MapleBushesFall001 1750 11 0
TRE_CHL_OakBushFall002 180 9 0
TRE_CHL_OakBushFall003 1330 24 0
VEG_CHL_BayberryShrub001 1480 8.6 0
VEG_CHL_GrassTallBrown001 1620 7 0 up=-1
VEG_CHL_GrassTallBrown004 60 6 0 up=-1.2
VEG_SYS_SunflowerField003 560 26 0''')+[('VEG_CRP_GrapeVine001',1040+62*c+14*r,48+9*r,90,{}) for r in range(4) for c in range(7)],grass=[(12,40,(380,820),(9,16),.6),(9,50,(1180,1800),(8,15),.6),(26,30,(300,1500),(20,50),.45),(12,10,(60,500),(5.5,8),.4)])
def build(out,S,src):
    """Put one place together. src knows models, ground, sky and pictures: from the depot here."""
    os.makedirs(out+'/tex',exist_ok=True);base=SEA+S['high'];land,paint=S['land'],S['paint']
    g=np.arange(N*64+1)*100/64-MID;x,b=np.meshgrid(g,-g);H=(land(x,b)+base).astype('<f4');H.tofile(out+'/heights.f32')
    dz,dx=np.gradient(H,100/64);V=np.stack([-dx,np.ones_like(H),-dz],-1);(V/np.linalg.norm(V,axis=-1,keepdims=True)).astype('<f4').tofile(out+'/slope.f32')
    c=(np.arange(N*128)+.5)*100/128-MID;x,b=np.meshgrid(c,-c);P=np.clip(paint(x,b),0,1);P=P/np.maximum(P.sum(-1,keepdims=True),1e-6);t=np.argsort(-P,-1,kind='stable')[...,:4]
    t.astype('u1').tofile(out+'/splat_id.rgba8');(np.take_along_axis(P,t,-1)*255).round().astype('u1').tofile(out+'/splat_w.rgba8');np.full((N*128,N*128,3),255,'u1').tofile(out+'/tint.rgb8');open(out+'/holes.json','w').write('[]')
    names=sorted({v[0] for v in S['things']});models,blob,fine,box,tex=src.models(names);O=[];here=lambda x,b:float(land(np.array([float(x)]),np.array([float(b)]))[0])
    for n,px,D,turn,k in S['things']:
        x,b=X(px,D),D-4.6;i=names.index(n);y=k['top']-box[i][1][1] if 'top' in k else here(x,b)+k.get('up',0);O.append([i,MID+x,base+y,MID-b,math.radians(k.get('tilt',0)),math.radians(turn),0])
    np.array(O,'<f4').tofile(out+'/objects.f32');open(out+'/models.bin','wb').write(blob);open(out+'/fine.bin','wb').write(fine)
    R=np.random.RandomState(1);G={}
    for plant,size,px,D,share in S.get('grass',[]):
        for j in range(N*64):
            for i in range(N*64):
                x,b=(i+.5)*100/64-MID,MID-(j+.5)*100/64;d=b+4.6
                if D[0]<=d<=D[1] and X(px[0],d)<=x<=X(px[1],d) and R.rand()<share and here(x,b)>-S['high']-.3:G[i,j]=(i,j,plant,int(np.clip(size*R.uniform(.5,1.4),0,255)))
    np.array([v for v in G.values()],np.dtype([('x','<u2'),('z','<u2'),('n','u1'),('s','u1')])).tofile(out+'/grass.bin')
    L=[dict(pos=[round(MID+X(px,D),2),round(base+y,2),round(MID-D+4.6,2)],turn=[0,0,0],colour=list(col),power=p,reach=r,fade=1.0,stretch=[1,1,1],hours=[1,1,1],flicker=0,angle=0,spot=False) for px,D,y,col,p,r in S.get('lights',[])]
    json.dump(dict(lights=L,flicker={}),open(out+'/lights.json','w'));gr,un=src.ground(S['ground']);s=json.loads(json.dumps(src.sky(S['sky'])))
    if 'fog' in S:
        for w in('day','dusk','night'):s[w]['fog_near'],s[w]['fog_far']=S['fog']
    if 'air' in S:   # the colours of the air, for want of the sky these places really had: horizon, zenith, haze (linear light), after the pictures
        d=s['day'];h,z,f=([float(v) for v in c] for c in S['air']);d.update(horizon=h,zenith=z,sunside=[min(1,v*1.15) for v in h],fog=f,fog_sun=[min(1,v*1.2) for v in f])
    if 'dim' in S:d=s['day'];d['sun_power']*=S['dim'];d['ambient']*=S['dim'];d['body_power']*=S['dim']
    open(out+'/around.rgbah','wb').write(src.cube(s['cube']));tex|=set(gr)|{u[0] for u in un}|{s['stars']}|{c['tex'] for c in s['clouds']};fmt={t:f for t in sorted(tex) if t and (f:=src.picture(t,f'{out}/tex/{t}.dds'))}
    json.dump(dict(under=un,sky=s,world=0,name=os.path.basename(out),zone=0,places=[],width=N*100,height=N*100,nx=N,nz=N,materials=S['ground'],ground=gr,models=models,textures=fmt,objects=len(O),all_wet=True,stand=[MID,MID,0]),open(out+'/world.json','w'))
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
        open(f,'wb').write(d[j:]);h,w=struct.unpack_from('<II',d,j+12);return [w,h,struct.unpack_from('<I',d,j+28)[0],d[j+84:j+88].decode('latin1')]
if __name__=='__main__':
    D=Depot(sys.argv[2])
    for n in sys.argv[3:] or SETS:build(f'{sys.argv[1]}/stage_{n}',SETS[n],D)
