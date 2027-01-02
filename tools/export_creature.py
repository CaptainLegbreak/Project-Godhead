"""Export creature bodies with skeleton, texture and baked clips.  usage: export_creature.py OUTDIR name=T8_npc_id[,Clip=file...] ...   needs $AMARANTH_CACHE/anims.pkl (index_animations.py)"""
import sys;_a=sys.argv;sys.argv=['x','0','x'];exec(open(__import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)),'export_world.py')).read().split("if __name__")[0]);sys.argv=_a
from creature import *
from depot import CACHE
WANT=('Idle','Walk','Run','AttackAuto01','AttackAuto02','AttackAuto03','Hit','HitForward','Death','TurnLeft','TurnRight')
def compose(p,q):
    x,y,z,w=q;return np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w),p[0]],[2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w),p[1]],[2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y),p[2]],[0,0,0,1]])
def main(out,items):
    os.makedirs(out+'/tex',exist_ok=True);u=lambda x,o:int.from_bytes(x[o:o+4],'big');T8,T6,T7,T5=table(8),table(6),table(7),table(5);N=english(8290981);_,anims=pickle.load(open(CACHE+'/anims.pkl','rb'))
    for it in items:
        key,npc=it.split('=',1);npc,*own=npc.split(',');own=dict(q.split('=') for q in own);npc=int(npc);t6=u(T8[npc],119);t7=u(T6[t6],25);x=T7[t7];mid,skin,sid=u(x,89),u(x,93),u(x,296);B=skeleton(decode(row(sid)));nb={b['name']:i for i,b in enumerate(B)};W=[]
        for b in B:
            m=compose(b['pos'],b['rot']);W.append(W[b['parent']]@m if b['parent']>=0 else m)
        bad=max(np.abs(W[i]@B[i]['inv'].T-np.eye(4)).max() for i in range(len(B)))
        blob=bytearray();S=[];R=GR2(decode(row(mid))).root
        for me in R['Meshes']:
            v=me['PrimaryVertexData']['Vertices'];tp=me['PrimaryTopology'];I=tp['Indices16']['Int16'].reshape(-1).astype('u2').astype('<u4') if len(tp['Indices16']) else tp['Indices']['Int32'].reshape(-1).astype('<u4')
            P=v['Position'].astype('<f4').reshape(-1,3);un=next(q for q in v.dtype.names if q.startswith('TextureCoord'));UV=v[un].astype('<f4').reshape(len(v),-1)[:,:2] if v.dtype[un].base.itemsize==4 else v[un].copy().view('<i2').reshape(len(v),-1)[:,:2].astype('<f4')/1024
            mp=np.array([nb.get(b['BoneName'],0) for b in me['BoneBindings']]);miss=[b['BoneName'] for b in me['BoneBindings'] if b['BoneName'] not in nb]
            if 'BoneIndices' in v.dtype.names:bi=mp[np.minimum(v['BoneIndices'].reshape(-1,4),len(mp)-1)];bw=v['BoneWeights'].reshape(-1,4).astype('<f4');bw/=np.maximum(bw.sum(1,keepdims=True),1)
            else:bi=np.zeros((len(P),4),int)+mp[0];bw=np.tile(np.array([1,0,0,0],'<f4'),(len(P),1))
            o=len(blob);nn=own_normals(v,P,I);blob+=P.tobytes()+nn.tobytes()+UV.astype('<f4').tobytes()+bi.astype('<i4').tobytes()+bw.astype('<f4').tobytes()+I.tobytes();S.append(dict(mesh=me['Name'],off=o,nv=len(P),ni=len(I),lo=P.min(0).tolist(),hi=P.max(0).tolist(),missing=miss))
        tex=0;more={}
        if skin in T5:
            tex=u(T5[skin],25);d=decode(row(tex));j=d.find(b'DDS ',0,64);open(f'{out}/tex/{tex}.dds','wb').write(holes(d[j:]))
            for o_,k in((29,'bumps'),(33,'shine')):  # every skin has three pictures: colour, bumps, shine
                f=u(T5[skin],o_) if len(T5[skin])>=o_+4 else 0
                if f and row(f) is not None:d=decode(row(f));open(f'{out}/tex/{f}.dds','wb').write(d[d.find(b'DDS ',0,64):]);more[k]=f
        bb={b['BoneName'] for me in R['Meshes'] for b in me['BoneBindings']};best={}
        for i,nm,du,tr in anims:
            if nm not in WANT:continue
            s=set(tr)
            if len(bb-s)>max(1,len(bb)//12) or sum(q in nb for q in s)<.8*len(s):continue
            try:c=clip(decode(row(i)),B)
            except Exception as e:continue
            if c['err']<.03 and (nm not in best or c['err']<best[nm][0]-1e-3):best[nm]=(c['err'],i,c)
        for nm,i in own.items():best[nm]=(0,int(i),clip(decode(row(int(i))),B))  # named by hand, from animations.csv
        C=[]
        for nm,(e,i,c) in best.items():
            loop=nm in('Idle','Walk','Run');dr=in_place(c,B,loop)
            o=len(blob);blob+=np.concatenate([c['P'],c['Q']],2).astype('<f4').tobytes();C.append(dict(name=nm,off=o,n=c['n'],dur=c['dur'],file=i,travel=round(dr,3),loop=loop))
        json.dump(dict(name=N.get(npc,key),npc=npc,appearance=t6,creature=t7,model=mid,tex=tex,**more,surfaces=S,bones=[dict(name=b['name'],parent=b['parent'],pos=b['pos'],rot=b['rot'],inv=b['inv'].reshape(-1).tolist()) for b in B],clips=C),open(f'{out}/{key}.json','w'),default=float);open(f'{out}/{key}.bin','wb').write(blob)
        print(key,N.get(npc),'body',S[0]['mesh'],'size',(np.array(S[0]['hi'])-S[0]['lo']).round(2),'rest-pose error %.4f'%bad,'missing bones',S[0]['missing'],'tex',tex,'clips',[(q['name'],round(q['dur'],2),float(q['travel'])) for q in C])
main(sys.argv[1],sys.argv[2:])
