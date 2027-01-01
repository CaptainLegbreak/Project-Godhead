"""Convert one world from your own ESO depot into files the Amaranth client loads.  usage: export_world.py WORLD OUTDIR"""
import sys,os,json,collections,zlib
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from depot import *;from gr2 import GR2
k,r=index();fam,g,l,a,b=grid(k)
F0=np.where(fam==0)[0];K0=k[F0].astype(np.int64);_o=np.argsort(K0);F0=F0[_o];K0=K0[_o]
def row(i):
    j=np.searchsorted(K0,i);return r[F0[j]] if j<len(K0) and K0[j]==i else None
def table(t):
    x=np.where(k==np.uint64((0x60<<56)|t))[0][0];fa=decode(r[x]);n,=struct.unpack_from('>I',fa,8);o=16;R={}
    for _ in range(n):
        cs,=struct.unpack_from('>I',fa,o+8);o+=12
        if cs:
            y=zlib.decompress(fa[o:o+cs]);o+=cs;R[int.from_bytes(y[:4],'big')]=y
    return R
def plane(d,o):
    _,w,h,st=struct.unpack_from('<IIII',d,o);return np.frombuffer(d,np.uint8,h*(st+2),o+16).reshape(h,st+2)[:,2:].reshape(h,w,st//w)
def smooth_normals(P,I):
    n=np.zeros_like(P);T=P[I.reshape(-1,3)];c=np.cross(T[:,1]-T[:,0],T[:,2]-T[:,0])
    _,u=np.unique(P.round(4),axis=0,return_inverse=True);u=u.reshape(-1);m=np.zeros((u.max()+1,3))
    for j in range(3):np.add.at(m,u[I.reshape(-1,3)[:,j]],c)
    n=m[u];return (n/np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-9)).astype('<f4')
def english(kind):
    d=decode(row(0x1000014));c,=struct.unpack_from('>I',d,4);e=np.frombuffer(d,'>u4',4*c,8).reshape(c,4);z=8+16*c;m=e[(e[:,0]==kind)&(e[:,1]==0)]
    return {int(x[2]):d[z+int(x[3]):d.index(b'\0',z+int(x[3]))].decode('utf8','replace').split('^')[0] for x in m}
def places(q):
    u=lambda x,o:int.from_bytes(x[o:o+4],'big');zone=next((i for i,x in table(50).items() if u(x,45)==q),0);P=[]
    for t,wo,po,k_ in((3,25,41,28666901),(172,74,37,164009093)):
        N=english(k_)
        for i,x in table(t).items():
            if len(x)>=max(wo,po)+12 and u(x,wo)==q and N.get(i):
                p=[v/100 for v in struct.unpack_from('>3i',x,po)]
                if any(p):P.append(dict(name=N[i],pos=p,kind='wayshrine' if t==3 else 'place'))
    return english(162658389).get(zone,'World %d'%q),zone,P
def unpack(v):
    """Two 16-bit numbers hold a direction: x, y and, in the top bit of x, which way z points."""
    p=(v.astype('f8')+32768)/32768;sg=np.floor(p[:,0])*2-1;n=(2*(p-np.floor(p))-1)*32769/32767
    z=np.sqrt(np.clip(1-(n*n).sum(1),0,1))*sg;n=np.column_stack([n,z]);return n/np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-9)
def shade(v,u,fall):
    """Per corner: true normal, tangent (w = which way the other one points), colour, second texture position."""
    k=len(u);N=fall;T=np.tile(np.array([1,0,0,1],'<f4'),(k,1));C=np.full((k,4),255,'u1');U2=np.zeros((k,2),'<f4');q=v.dtype.names
    if 'Normal' in q and v['Normal'].dtype.itemsize*int(np.prod(v['Normal'].shape[1:]))==4:
        g=lambda f:unpack(np.ascontiguousarray(v[f][u]).view('<i2').reshape(k,2))
        N=g('Normal')
        if 'Tangent' in q and 'Binormal' in q:
            t,b=-g('Tangent'),-g('Binormal');T=np.column_stack([t,np.where((np.cross(N,t)*b).sum(1)<0,-1,1)])
    if 'DiffuseColor0' in q:C=np.ascontiguousarray(v['DiffuseColor0'][u]).view('u1').reshape(k,4)
    if 'TextureCoord1' in q:U2=np.nan_to_num(np.ascontiguousarray(v['TextureCoord1'][u]).view('<i2').reshape(k,-1)[:,:2].astype('<f4')/1024)
    return N.astype('<f4').tobytes()+T.astype('<f4').tobytes()+U2.tobytes()+C.tobytes()
# Which of the game's skies each world gets. The skies are the game's own; which world uses which is OUR choice, because that link has not been found.
SKY={139:354,300:150,426:207,142:502}
def lighting(q):
    """Sun, sky and fog for day, dusk and night, and the picture of the surroundings."""
    S,D=table(135),table(146);e=SKY.get(q,150)
    if e not in S and e not in D:return None
    if e not in S: # underground: no sun, no sky, only fog and surrounding light
        z=D[e];f=lambda o,n=3:[round(float(x),5) for x in struct.unpack_from('<%df'%n,z,o)];R=dict(id=e,cube=int.from_bytes(z[321:325],'big'),stars=0,clouds=[],inside=True)
        for n,a,c in(('day',33,145),('dusk',69,205),('night',105,265)):
            if not any(f(a)+f(a+12,2)):a,c=33,145
            q=f(a+12,5);R[n]=dict(horizon=f(a),zenith=f(a),sunside=f(a),disc=[0,0,0],disc_gloss=0,fog=f(a),fog_sun=f(a),fog_near=q[0],fog_far=q[1],fog_top=q[2],fog_low=q[3],fog_power=q[4],
                sun=[1,1,1],sun_power=0,sky=f(c),ground=f(c+16),ambient=f(c+28,1)[0],body=f(c+36),body_power=f(c+48,1)[0],body_glow=f(c+52,1)[0])
        return R
    z=S[e];f=lambda o,n=3:[round(float(x),5) for x in struct.unpack_from('<%df'%n,z,o)];i=lambda o:int.from_bytes(z[o:o+4],'big');R=dict(id=e,cube=i(885),stars=i(893))
    for n,a,b,c in(('day',33,433,637),('dusk',165,485,721),('night',297,537,805)):
        R[n]=dict(horizon=f(a),zenith=f(a+20),sunside=f(a+40),disc=f(a+60),disc_gloss=f(a+72,1)[0],
            fog=f(b),fog_sun=f(b+16),fog_near=f(b+28,1)[0],fog_far=f(b+32,1)[0],fog_top=f(b+36,1)[0],fog_low=f(b+40,1)[0],fog_power=f(b+44,1)[0],
            sun=f(c),sun_power=f(c+12,1)[0],sky=f(c+20),ground=f(c+36),ambient=f(c+48,1)[0],body=f(c+56),body_power=f(c+68,1)[0],body_glow=f(c+72,1)[0])
    L=[]
    for o in(973,1053,1133):
        if o+68<=len(z) and i(o):L.append(dict(tex=i(o),day=f(o+8,4),dusk=f(o+28,4),night=f(o+48,4),move=f(o+64,2) if o+72<=len(z) else [0,0]))
    R['clouds']=L;return R
def main(q,out):
    os.makedirs(out+'/tex',exist_ok=True);s=np.where((fam==0x40)&(g==q))[0]
    W=table(60)[q];wm,hm=struct.unpack_from('>II',W,25);nx,nz=-(-wm//100),-(-hm//100)
    H=np.zeros((nz*64+1,nx*64+1),'<f4');ID=np.zeros((nz*128,nx*128,4),'u1');WT=np.zeros_like(ID);TI=np.full((nz*128,nx*128,3),255,'u1');NO=np.zeros((nz*64+1,nx*64+1,3),'<f4');NO[...,1]=1;mats=[];gaps=[]
    for i in s[l[s]==1]:
        d=decode(r[i]);x,z=a[i],b[i];C={d[10+9*j]:struct.unpack_from('<II',d,11+9*j) for j in range(d[9])}
        H[z*64:z*64+65,x*64:x*64+65]=plane(d,C[0][0]).copy().view('<f4')[...,0]
        if C[1][0]:TI[z*128:z*128+128,x*128:x*128+128]=plane(d,C[1][0])[...,:3]
        if 7 in C and C[7][1]:  # where the ground is cut open for a cave mouth: 16 bits per square, all of them off in every hole seen so far
            m=plane(d,C[7][0]).copy().view('<u2')[...,0];gaps+=[[int(x)*64+int(i_),int(z)*64+int(j_)] for j_,i_ in np.argwhere(m==0)]
        if C[6][0]:NO[z*64:z*64+65,x*64:x*64+65]=plane(d,C[6][0]).copy().view('<f4')
        pal=struct.unpack_from('<16I',d,102);w=np.concatenate([plane(d,C[c][0]) for c in(2,3,4,5)],-1)
        gi=[]
        for p in pal:
            if p and p not in mats:mats.append(p)
            gi.append(mats.index(p) if p else 0)
        t=np.argsort(-w.astype(int),-1,kind='stable')[...,:4];ID[z*128:z*128+128,x*128:x*128+128]=np.array(gi)[t];WT[z*128:z*128+128,x*128:x*128+128]=np.take_along_axis(w,t,-1)
    json.dump(gaps,open(out+'/holes.json','w'));H.tofile(out+'/heights.f32');ID.tofile(out+'/splat_id.rgba8');WT.tofile(out+'/splat_w.rgba8');TI.tofile(out+'/tint.rgb8');NO.tofile(out+'/slope.f32')
    T41=table(41);tex=set();ground=[];under=[]
    for m in mats:
        t=int.from_bytes(T41[m][33:37],'big') if m in T41 else 0;ground.append(t);tex.add(t)
        n=int.from_bytes(T41[m][37:41],'big') if m in T41 else 0;tex.add(n);under.append([n]+([round(float(x),4) for x in struct.unpack_from('<fff',T41[m][41:49]+T41[m][25:29])] if m in T41 else [0,0,4]))
    O=[]
    for i in s[l[s]==21]:
        d=decode(r[i]);n,=struct.unpack_from('<I',d,4);w=np.frombuffer(d,'<u4',24*n,8).reshape(n,24);f=w.view('<f4')
        if n:O.append(np.column_stack([w[:,17],a[i]*250+f[:,7],f[:,8],b[i]*250+f[:,9],f[:,4],f[:,5],f[:,6]]))
    O=np.concatenate(O) if O else np.zeros((0,7));ids=np.unique(O[:,0]).astype(int);models=[];blob=bytearray();fine=bytearray();miss=[];names=collections.Counter()
    for mi in ids:
        x=row(mi)
        if x is None:miss.append(int(mi));models.append(dict(id=int(mi),surfaces=[]));continue
        R=GR2(decode(x)).root;S=[]
        for me in R.get('Meshes') or []:
            vd=me['PrimaryVertexData'];v=vd['Vertices'] if vd else [];tp=me['PrimaryTopology']
            if not len(v) or not tp:continue
            I=tp['Indices16'];I=(I['Int16'].reshape(-1).astype('u2').astype('<u4') if len(I) else tp['Indices']['Int32'].reshape(-1).astype('<u4') if len(tp['Indices']) else None)
            if I is None:continue
            P=v['Position'].astype('<f4').reshape(-1,3);names[str(me['Name'])[-5:]]+=1
            UV=v['TextureCoord0'].copy().view('<i2').reshape(-1,2).astype('<f4')/1024 if 'TextureCoord0' in v.dtype.names else np.zeros((len(P),2),'<f4')
            for G in tp['Groups']:
                f0,c=int(G['TriFirst'][0])*3,int(G['TriCount'][0])*3;J=I[f0:f0+c]
                if c<3:continue
                u,inv=np.unique(J,return_inverse=True);p=P[u];n=smooth_normals(p,inv.reshape(-1));mb=me['MaterialBindings'];mm=int(G['MaterialIndex'][0]);M=(mb[mm] or {}).get('Material') if mm<len(mb) else None
                t=0;alpha=0;two=0;X={};E={}
                if M:
                    E=M.get('ExtendedData') or {};alpha=int(E.get('alpha') or 0);two=int(E.get('twoSided') or 0)
                    for mp in M.get('Maps') or []:
                        z=int((((mp or {}).get('Map') or {}).get('Texture') or {}).get('ExtendedData',{}).get('FileIndex',0)) if mp else 0
                        if z:X[mp['Usage']]=z
                    t=X.pop('diffuse',0);tex.update(X.values())
                o=len(blob);blob+=p.tobytes()+n.tobytes()+np.nan_to_num(UV[u]).tobytes()+inv.reshape(-1).astype('<u4').tobytes()
                ex={k_:round(float(E.get(n_) or 0),4) for k_,n_ in(('gloss2','ZosGlossiness2'),('edge2','ZosFresnel2'),('glow2','ZosGlow2')) if E.get(n_)}
                S.append(dict(mesh=me['Name'],off=o,nv=len(u),ni=c,tex=int(t),alpha=alpha,two=two,fine=len(fine),**{k_:X[k_] for k_ in('normal','specular','detail','diffuse2') if k_ in X},**ex));fine+=shade(v,u,n);tex.add(int(t))
        models.append(dict(id=int(mi),surfaces=S))
    open(out+'/models.bin','wb').write(blob);open(out+'/fine.bin','wb').write(fine);Q=O.astype('<f4');Q[:,0]=np.searchsorted(ids,O[:,0].astype(int));Q.tofile(out+'/objects.f32')
    sky=lighting(q);fmt={}
    if sky:
        tex|={sky['stars']}|{c['tex'] for c in sky['clouds']};x=row(sky['cube'])
        if x is not None:open(out+'/around.rgbah','wb').write(decode(x)[128:])
    for t in sorted(tex):
        x=row(t) if t else None
        if x is None:continue
        d=decode(x);j=d.find(b'DDS ',0,64)
        if j<0:continue
        open(f'{out}/tex/{t}.dds','wb').write(d[j:]);h,w=struct.unpack_from('<II',d,j+12);fmt[t]=[w,h,struct.unpack_from('<I',d,j+28)[0],d[j+84:j+88].decode('latin1')]
    nm,zone,P=places(q);print('zone',zone,nm,'named places',len(P))
    old=json.load(open(out+'/world.json')) if os.path.exists(out+'/world.json') else {}
    json.dump(dict({k_:v_ for k_,v_ in old.items() if k_=='sea_level'},under=under,sky=sky,world=q,name=nm,zone=zone,places=P,width=wm,height=hm,nx=nx,nz=nz,materials=mats,ground=ground,models=models,textures=fmt,objects=len(Q)),open(out+'/world.json','w'))
    st=next((p['pos'] for k_ in('wayshrine','place') for p in P if p['kind']==k_ and 0<p['pos'][0]<wm and 0<p['pos'][2]<hm),None)
    if not os.path.exists(out+'/spawn.txt'):open(out+'/spawn.txt','w').write(','.join(str(round(v*10)) for v in st) if st else '0,0,0')
    print('world',q,wm,hm,'tiles',nx*nz,'materials',len(mats),'objects',len(Q),'models',len(ids),'missing',miss,'blob MB',len(blob)//2**20,'textures',len(fmt))
    print('ground',[(t,fmt.get(t)) for t in ground]);print(collections.Counter(tuple(v[3:]) for v in fmt.values()));print('mesh name tails',names.most_common(12));print('no tex surfaces',sum(x['tex'] not in fmt for m in models for x in m['surfaces']),'of',sum(len(m['surfaces']) for m in models))
if __name__=='__main__':main(int(sys.argv[1]),sys.argv[2])
