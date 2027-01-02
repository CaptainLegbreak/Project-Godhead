"""Export things that move by themselves (chests, doors): one model file that holds its own skeleton and clips.
usage: export_prop.py OUTDIR name=MODEL_ID ...   writes the same format as export_creature.py
Treasure chest: chest=168531"""
import sys;_a=sys.argv;sys.argv=['x','0','x'];exec(open(__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)),'export_world.py')).read().split("if __name__")[0]);sys.argv=_a
from creature import *
def clips(R,bones,fps=15):
    for a in R['Animations']:
        g=a['TrackGroups'][0];dur=max(a['Duration'],1/30);T={t['Name']:t for t in g['TransformTracks']};n=max(2,int(round(dur*fps))+1);t=np.linspace(0,dur,n);P=np.zeros((n,len(bones),3));Q=np.zeros((n,len(bones),4))
        for i,b in enumerate(bones):
            P[:,i]=b['pos'];Q[:,i]=b['rot'];tr=T.get(b['name'])
            if not tr:continue
            p=curve(tr['PositionCurve'],3,dur);q=curve(tr['OrientationCurve'],4,dur);P[:,i]=sample(p,t) if p else 0;Q[:,i]=sample(q,t,True) if q else [0,0,0,1]
        yield dict(name=a['Name'],dur=dur,n=n,P=P,Q=Q)
def add(me,P,N,UV,bi,bw,I,t,blob,S):
    o=len(blob);blob+=P.tobytes()+N.tobytes()+UV.tobytes()+bi.astype('<i4').tobytes()+bw.astype('<f4').tobytes()+I.tobytes();S.append(dict(mesh=me['Name'],off=o,nv=len(P),ni=len(I),tex=t,lo=P.min(0).tolist(),hi=P.max(0).tolist()))
def main(out,items):
    os.makedirs(out+'/tex',exist_ok=True)
    for it in items:
        key,mid=it.split('=');d=decode(row(int(mid)));R=GR2(d).root;B=skeleton(d);nb={b['name']:i for i,b in enumerate(B)};blob=bytearray();S=[]
        of=lambda M:next((int(m['Map']['Texture']['ExtendedData']['FileIndex']) for m in (M or {}).get('Maps') or [] if m['Usage']=='diffuse' and m['Map'].get('Texture')),0)
        tex=next(of(M) for M in R['Materials'] if of(M));used={tex}
        for me in R['Meshes']:
            if me['Name'].lower()=='no_rune' and len(R['Meshes'])>1:continue        # the stone once its rune is taken
            v=me['PrimaryVertexData']['Vertices'];tp=me['PrimaryTopology'];I=tp['Indices16']['Int16'].reshape(-1).astype('u2').astype('<u4') if len(tp['Indices16']) else tp['Indices']['Int32'].reshape(-1).astype('<u4')
            P=v['Position'].astype('<f4').reshape(-1,3);UV=v['TextureCoord0'].copy().view('<i2').reshape(len(v),-1)[:,:2].astype('<f4')/1024
            mp=np.array([nb[b['BoneName']] for b in me['BoneBindings']])
            if 'BoneIndices' in v.dtype.names:bi=mp[np.minimum(v['BoneIndices'].reshape(-1,4),len(mp)-1)];bw=v['BoneWeights'].reshape(-1,4).astype('<f4');bw/=np.maximum(bw.sum(1,keepdims=True),1)
            else:bi=np.zeros((len(P),4),int)+mp[0];bw=np.tile(np.array([1,0,0,0],'<f4'),(len(P),1))
            for G in tp['Groups']:
                mb=me.get('MaterialBindings') or [];g=int(G['MaterialIndex'][0]);t=of(mb[g].get('Material')) if g<len(mb) else 0;t=t or tex;used.add(t);a=int(G['TriFirst'][0])*3;parts=I[a:a+int(G['TriCount'][0])*3]
                if len(parts):add(me,P,smooth_normals(P,I),UV,bi,bw,parts,t,blob,S)
        for t in used:x=decode(row(t));open(f'{out}/tex/{t}.dds','wb').write(holes(x[x.find(b'DDS ',0,64):]))
        C=[]
        for c in clips(R,B):
            o=len(blob);blob+=np.concatenate([c['P'],c['Q']],2).astype('<f4').tobytes();C.append(dict(name=c['name'],off=o,n=c['n'],dur=c['dur'],travel=0,loop=False))
        if not C:       # it never moves: the bones, which may carry a scale, are of no use
            B=[dict(name='root',parent=-1,pos=[0,0,0],rot=[0,0,0,1],inv=np.eye(4,dtype='<f4'))]
            for q in S:o=q['off']+q['nv']*32;blob[o:o+q['nv']*16]=bytes(q['nv']*16)
        json.dump(dict(name=key,model=int(mid),tex=tex,surfaces=S,bones=[dict(name=b['name'],parent=b['parent'],pos=b['pos'],rot=b['rot'],inv=b['inv'].reshape(-1).tolist()) for b in B],clips=C),open(f'{out}/{key}.json','w'),default=float);open(f'{out}/{key}.bin','wb').write(blob)
        print(key,S[0]['mesh'],'size',(np.array(S[0]['hi'])-S[0]['lo']).round(2),'tex',tex,'clips',[(c['name'],round(c['dur'],2)) for c in C])
main(sys.argv[1],sys.argv[2:])
