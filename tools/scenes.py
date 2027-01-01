import sys,json;sys.argv=['x','0','/tmp/x'];exec(open('export_world.py').read().split("if __name__")[0])
import collections
O=np.load('/tmp/g/all_objects.npz')['O'];oid=O[:,1].astype(np.int64);od=np.argsort(oid);so=oid[od];print('object ids',so[0],so[-1],'distinct',len(np.unique(so)))
def find(i):
    j=np.searchsorted(so,i);R=[]
    while j<len(so) and so[j]==i:R.append(O[od[j]]);j+=1
    return R
P=table(328);C=table(298);u=lambda x,o:int.from_bytes(x[o:o+4],'big')
for t in range(1,12):
    v=np.unique([u(x,26) for x in P.values() if u(x,30)==t]);
    if len(v):print('type',t,len(v),'instance in placed objects',np.isin(v,so).mean().round(3),'control +1',np.isin(v+1,so).mean().round(3),'+1000',np.isin(v+1000,so).mean().round(3))
# collections -> worlds via members
agree=0;multi=0;W={};dist=[];rnd=[]
allr=list(C)
for c,x in C.items():
    n=u(x,51);L=[u(x,55+4*j) for j in range(n)];ws=[]
    o=[q/100 for q in struct.unpack_from('>3i',x,25)]
    for q in L:
        if q in P:
            for m in find(u(P[q],26)):ws.append((int(m[0]),float(np.hypot(m[3]-o[0],m[5]-o[2])),float(m[4]-o[1])))
    if ws:
        s=collections.Counter(w[0] for w in ws)
        if len(ws)>1:multi+=1;agree+=len(s)==1
        W[c]=s.most_common(1)[0][0];dist+=[w[1] for w in ws]
print('collections with a world',len(W),'of',len(C),'| multi-member',multi,'all agree',agree);print('distance member->origin percentiles',np.percentile(dist,[10,50,90]).round(1))
print('in Eyevea',[c for c,w in W.items() if w==300],'13116 ->',W.get(13116))
json.dump(W,open('/tmp/g/coll_world.json','w'))
