"""Creature conversion: body mesh + skeleton + baked animation clips, from uncompressed Granny files."""
import sys,os,json,math,pickle
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from gr2 import GR2
R2=math.sqrt(2)
ST=[R2,R2/2,R2/4,R2/4,R2/4,R2/8,R2/8,R2/8];ST=ST+[-v for v in ST]
OT=[-R2/2,-R2/4,-3*R2/8,-R2/8,R2/8,-R2/8,-R2/16,0.];OT=OT+[-v for v in OT]
def trunc(v): return float(np.array([int(v)<<16],'<u4').view('<f4')[0]) or 1.
def curve(c,dim,dur):
    """-> (knots, controls[n,dim]) or None for identity"""
    d=(c or {}).get('CurveData')
    if not d:return None
    hk=next(q for q in d if str(q).startswith('CurveDataHeader'));f=hk.split('_')[1];A=lambda n:np.asarray(d[n]['Real32'] if isinstance(d.get(n),np.ndarray) and d[n].dtype.names and 'Real32' in d[n].dtype.names else d.get(n))
    def arr(n):
        v=d.get(n)
        if isinstance(v,np.ndarray) and v.dtype.names:v=v[v.dtype.names[0]]
        return np.asarray(v).reshape(-1)
    if f=='DaIdentity':return None
    if 'Constant' in f:return np.zeros(1),arr('Controls').astype(float).reshape(1,-1)[:,:dim]
    if f=='DaKeyframes32f':
        C=arr('Controls').astype(float).reshape(-1,dim);return np.linspace(0,dur,len(C)),C
    if f=='DaK32fC32f':
        K=arr('Knots').astype(float);return K,arr('Controls').astype(float).reshape(len(K),dim)
    q=arr('KnotsControls');ut='u2' if 'K16' in f else 'u1';q=q.astype('i8')&(0xffff if ut=='u2' else 0xff);q=q.astype(float)
    if f.startswith('D4nK'):
        n=len(q)//4;K=q[:n]/d['OneOverKnotScale'];Q=q[n:].reshape(-1,3).astype(int);s=d['ScaleOffsetTableEntries']&0xffff
        hi,m,sh=(0x8000,0x7fff,14) if ut=='u2' else (0x80,0x7f,6);sc=np.array([ST[(s>>(4*i))&15]/m for i in range(4)]);of=np.array([OT[(s>>(4*i))&15] for i in range(4)])
        w1=((Q[:,1]&hi)>>sh)|(Q[:,2]>>(sh+1));out=np.zeros((n,4));r=np.arange(n);tot=0
        for j in range(3):
            w=(w1+1+j)&3;v=(Q[:,j]&m)*sc[w]+of[w];out[r,w]=v;tot=tot+v*v
        out[r,w1]=np.sqrt(np.maximum(0,1-tot))*np.where(Q[:,0]&hi,-1,1);return K,out
    osc=trunc(d['OneOverKnotScaleTrunc']&0xffff) if 'OneOverKnotScaleTrunc' in d else d['OneOverKnotScale']
    if f.startswith('DaK'):
        so=arr('ControlScaleOffsets').astype(float);n=len(q)//(dim+1);return q[:n]/osc,q[n:].reshape(n,dim)*so[:dim]+so[dim:]
    S=np.array(d['ControlScales'],float);O=np.array(d['ControlOffsets'],float)
    if f.startswith('D3K'):n=len(q)//4;return q[:n]/osc,q[n:].reshape(n,3)*S+O
    if f.startswith('D3I1'):n=len(q)//2;return q[:n]/osc,q[n:].reshape(n,1)*S+O
    raise ValueError(f)
def sample(kc,t,quat=False):
    K,C=kc
    if quat and len(C)>1:
        C=C.copy()
        for i in range(1,len(C)):
            if (C[i]*C[i-1]).sum()<0:C[i]=-C[i]
    v=np.stack([np.interp(t,K,C[:,j]) for j in range(C.shape[1])],1)
    return v/np.maximum(np.linalg.norm(v,axis=1,keepdims=True),1e-9) if quat else v
def clip(d,bones,fps=15):
    R=GR2(d).root;a=R['Animations'][0];dur=max(a['Duration'],1/30);T={t['Name']:t for t in R['TrackGroups'][0]['TransformTracks']};n=max(2,int(round(dur*fps))+1);t=np.linspace(0,dur,n);P=np.zeros((n,len(bones),3));Q=np.zeros((n,len(bones),4));err=[]
    for i,b in enumerate(bones):
        P[:,i]=b['pos'];Q[:,i]=b['rot'];tr=T.get(b['name'])
        if not tr:continue
        p=curve(tr['PositionCurve'],3,dur);q=curve(tr['OrientationCurve'],4,dur);P[:,i]=sample(p,t) if p else 0;Q[:,i]=sample(q,t,True) if q else [0,0,0,1]
        L=np.linalg.norm(b['pos'])
        if i>2 and L>.03 and b['name'].startswith('mshBn'):err.append(abs(np.linalg.norm(P[0,i])-L)/L)
    return dict(name=a['Name'],dur=dur,n=n,P=P,Q=Q,err=float(np.median(err)) if err else 9.,tracks=len(T))
def skeleton(d):
    B=GR2(d).root['Skeletons'][0]['Bones'];return [dict(name=b['Name'],parent=b['ParentIndex'],pos=list(b['Transform'][1:4]),rot=list(b['Transform'][4:8]),inv=np.array(b['InverseWorldTransform'],float).reshape(4,4)) for b in B]
def in_place(c,bones,loop):
    """cancels a clip's own ground movement: the body stays over its rest position (the game moves it). returns the distance removed"""
    names=[b['name'].lower() for b in bones];w=next((i for i,n in enumerate(names) if n.endswith('pelvis')),next((i for i,n in enumerate(names) if 'spine' in n),0));ch=[]
    while w>=0:ch.insert(0,w);w=bones[w]['parent']
    def path(P,Q):
        p=np.zeros((len(P),3));R=np.tile(np.eye(3),(len(P),1,1))
        for i in ch:
            x,y,z,q=Q[:,i].T;M=np.stack([1-2*(y*y+z*z),2*(x*y+z*q),2*(x*z-y*q),2*(x*y-z*q),1-2*(x*x+z*z),2*(y*z+x*q),2*(x*z+y*q),2*(y*z-x*q),1-2*(x*x+y*y)],1).reshape(-1,3,3)
            p=np.einsum('ni,nij->nj',P[:,i],R)+p;R=M@R
        return p
    rest=path(np.array([[b['pos'] for b in bones]],float),np.array([[b['rot'] for b in bones]],float))[0];p=path(c['P'],c['Q']);n=len(p);go=(p[-1]-p[0]) if loop else np.zeros(3)
    c['P'][:,ch[0]]-=(p[0]+np.linspace(0,1,n)[:,None]*go-rest)*[1,0,1];return float(np.hypot(go[0],go[2]))
