"""Map rectangles (table 72) and zone scales (table 50) from the depot.  usage: map_scale.py maps.json zones.json"""
import sys,os,json,struct
_a=sys.argv;sys.argv=['x','0','x'];_h=os.path.dirname(os.path.abspath(__file__));exec(open(_h+'/export_world.py').read().split("if __name__")[0]);sys.argv=_a
i4=lambda y,o:struct.unpack_from('>i',y,o)[0]
def maps():
    R={}
    for a,y in table(72).items():
        n=struct.unpack_from('>H',y,25)[0];o=28+n
        if len(y)>=o+36:R[y[27:27+n].decode('latin1')]=(a,[i4(y,o+4+4*j) for j in range(4)],i4(y,o+20),i4(y,o+29))  # id, rectangle, zone (0 on sub-maps), parent map
    return R
def zones():
    Z={}
    for a,y in table(50).items():
        for o in range(100,len(y)-20):
            f=struct.unpack_from('<f',y,o)[0]
            if y[o-1]==1 and y[o:o+4]==y[o+4:o+8] and .02<f<2.5 and 0<abs(i4(y,o+8))<9e6 and abs(i4(y,o+12))<9e6:Z[a]=(struct.unpack_from('>I',y,45)[0],round(f,6),i4(y,o+8),i4(y,o+12));break
    return Z
if __name__=='__main__':json.dump(maps(),open(sys.argv[1],'w'));json.dump(zones(),open(sys.argv[2],'w'))
