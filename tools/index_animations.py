import sys;import os;sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));from index_models import *;import collections
def tracks(i):
    try:
        G=L(decode(r[i]));R=G.root;p=R['TrackGroups'][0];tp=R['TrackGroups#'];o=p[1];N=[]
        for t,n,rr,w in G.typ(tp):
            if n=='TransformTracks':
                c,=struct.unpack_from('<i',G.sec[p[0]],o);x=G.ptr((p[0],o+4));z=G.size(rr)
                for j in range(c):N.append(G.st(G.ptr((x[0],x[1]+z*j))))
            o+=G.size(rr)*w if t==1 else SZ[t]*w
        a=R['Animations'][0];nm=G.first(a,R['Animations#'])[0];q=a[1]+8;dur=struct.unpack_from('<f',G.sec[a[0]],q)[0]
        return int(k[i]),nm,round(dur,3),tuple(sorted(N))
    except Exception as e:return int(k[i]),None,0,()
def bones(i):
    G=GR2(decode(r[i]));return int(k[i]),tuple(sorted(b['Name'] for b in G.root['Skeletons'][0]['Bones']))
if __name__=='__main__':
    D=pickle.load(open('/tmp/g/names3d.pkl','rb'));A=np.array([i for i,v in D.items() if isinstance(v,list) and v[3][0] and v[2][1]]);S=np.array([i for i,v in D.items() if isinstance(v,list) and v[0][0]==0 and v[3][0]==0 and v[1][0]])
    f=np.where(fam==0)[0];K=k[f].astype(np.int64);J=f[np.isin(K,A)];Q=f[np.isin(K,S)];t=time.time()
    with Pool(4) as p:
        sk=dict(p.map(bones,Q));out=[];
        for x in p.imap_unordered(tracks,J,chunksize=64):
            out.append(x)
            if time.time()-t>160:p.terminate();break
    pickle.dump((sk,out),open('/tmp/g/anims.pkl','wb'));print(len(sk),len(out),'of',len(J),round(time.time()-t),'failed',sum(x[1] is None and not x[3] for x in out))
