"""Assemble people from body parts, garments, hair and skin.  usage: export_person.py OUTDIR SPEC.json
SPEC: {"key":{"sex":"M","race":"Altmer","face":"Average|Rugged|Angular|Soft|Handsome","build":"Average|Muscular|Athletic|Thin|Fat|Stocky","skin_file":DDS file,"skin_tint":[r,g,b],"hair":T88,"wear":[T88,...]}, ...}   needs index_models.py + index_animations.py output"""
import sys,os
_a=sys.argv;sys.argv=['x','0','x'];_h=os.path.dirname(os.path.abspath(__file__));exec(open(_h+'/export_world.py').read().split("if __name__")[0]);sys.argv=_a
import io,re,collections
from PIL import Image
from creature import *
from depot import CACHE
RIG={'M':127351,'F':127347}
SHAPE={'M':127349,'F':127345}  # shaping rigs: one labelled pose per race, e.g. 'Altmer::face::Handsome', 'Altmer::body::Thin'
PART={0:'ArmsLower',1:'ArmsUpper',5:'Feet',7:'Hands',10:'LegsLower',11:'LegsUpper',12:'LoinClothB',13:'LoinClothF',16:'Torso',31:'Head',14:'Hood'}
RECT={26:(448,0),0:(0,432),1:(0,256),2:(640,256),4:(256,256),5:(128,384),6:(448,0),7:(128,256),8:(448,0),9:(256,320),10:(320,256),11:(320,0),12:(960,384),13:(960,384),14:(448,0),15:(448,256),16:(0,0),20:(832,320),28:(0,0),29:(704,256),31:(448,0),53:(448,256),57:(832,128),58:(448,0),59:(640,320),60:(448,0)}
PLAIN=[[.42,.36,.29],[.349,.282,.243],[.298,.243,.212]]  # undyed clothes are raw grey in the files; homespun browns, our pick
HEM=196  # rows of the body part of the sheet that only hang below the waist
BODY={0:0,1:0,5:0,7:0,10:0,11:0,16:0,31:0}
def dds(i):
    d=decode(row(i));j=d.find(b'DDS ',0,64);return Image.open(io.BytesIO(d[j:])).convert('RGBA')
def tint(im,c):
    if not c:return im
    a=np.array(im).astype('f4');a[...,:3]=np.clip(a[...,:3]*np.array(c),0,255);return Image.fromarray(a.astype('u1'))
def shapes(sex,_c={}):
    """-> (bone names, reference world matrices, local matrices[pose,bone], parents, {label: pose})"""
    if sex in _c:return _c[sex]
    R=GR2(decode(row(SHAPE[sex]))).root;B=R['Skeletons'][0]['Bones'];G=R['TrackGroups'][0];TT={t['Name']:t for t in G['TransformTracks']};n=int(R['Animations'][0]['Duration'])+1
    lab={e['Text']:int(e['TimeStamp']) for g in G['TextTracks'] for e in g['Entries']};L=np.zeros((n,len(B),4,4));L[...,3,3]=1
    for i,b in enumerate(B):
        def g(c,d,idn):
            v=curve(TT[b['Name']][c],d,n-1)
            if v is None:return np.tile(np.asarray(idn,float),(n,1))
            return np.repeat(v[1][:1],n,0) if len(v[1])==1 else np.stack([np.interp(np.arange(n),v[0],v[1][:,j]) for j in range(d)],1)
        q=g('OrientationCurve',4,[0,0,0,1]);x,y,z,w=(q/np.linalg.norm(q,axis=1,keepdims=True)).T
        M=np.stack([1-2*(y*y+z*z),2*(x*y+z*w),2*(x*z-y*w),2*(x*y-z*w),1-2*(x*x+z*z),2*(y*z+x*w),2*(x*z+y*w),2*(y*z-x*w),1-2*(x*x+y*y)],1).reshape(-1,3,3)
        L[:,i,:3,:3]=g('ScaleShearCurve',9,np.eye(3).reshape(-1)).reshape(-1,3,3)@M;L[:,i,3,:3]=g('PositionCurve',3,[0,0,0])
    _c[sex]=([b['Name'] for b in B],[b['ParentIndex'] for b in B],L,lab);return _c[sex]
# A preset is (triangle, a, b): a spot inside one of four small triangles between named poses. Which pose sits at which corner is our reading.
BODY_TRI=[('Thin','Athletic','Average'),('Muscular','Athletic','Stocky'),('Athletic','Stocky','Average'),('Average','Stocky','Fat')]
FACE_TRI=[('Rugged','Angular','Average'),('Angular','Handsome','Average'),('Handsome','Soft','Average'),('Soft','Rugged','Average')]
def blend(L,lab,race,kind,p,tri):
    if isinstance(p,str) or p is None:return L[lab.get(f'{race}::{kind}::{p or "Average"}',lab.get(f'{race}::{kind}',0))]
    c=tri[p[0]%4];return sum(w*L[lab[f'{race}::{kind}::{n}']] for w,n in zip((p[1],p[2],1-p[1]-p[2]),c))
def shape(sex,race,face,build):
    """-> {shaping bone: matrix taking the reference shape to this race's shape}"""
    N,pa,L,lab=shapes(sex);l=blend(L,lab,race,'body',build,BODY_TRI).copy();f=blend(L,lab,race,'face',face,FACE_TRI);W=np.zeros_like(l);W0=W.copy()
    for i,n in enumerate(N):
        if n.startswith(('H_','K_H_','A_H_')) or 'tusk' in n or 'teeth' in n or 'Lip_' in n or 'earring' in n:l[i]=f[i]
        W[i]=l[i]@W[pa[i]] if pa[i]>=0 else l[i];W0[i]=L[0,i]@W0[pa[i]] if pa[i]>=0 else L[0,i]
    return {n:np.linalg.inv(W0[i])@W[i] for i,n in enumerate(N)}
def reshape_rig(B,D):
    """moves the animated skeleton's joints to the new shape; keeps every bone's direction"""
    W=np.array([np.linalg.inv(b['inv']) for b in B]);p=W[:,3,:3].copy();q=p.copy()
    for i,b in enumerate(B):
        M=D.get(b['name'].replace('mshBn','defBn'))
        if M is not None:q[i]=p[i]@M[:3,:3]+M[3,:3]
        elif b['parent']>=0:q[i]=q[b['parent']]+p[i]-p[b['parent']]
    out=[]
    for i,b in enumerate(B):
        w=W[i].copy();w[3,:3]=q[i];pr=b['parent'];l=(q[i]-q[pr])@np.linalg.inv(W[pr][:3,:3]) if pr>=0 else q[i];out.append(dict(b,pos=l.tolist(),inv=np.linalg.inv(w)))
    return out
def soft(v):
    """rolls bright values off instead of cutting them at white, so light cloth and steel keep their detail"""
    k=112.;w=74.;return np.where(v<k,v,k+w*(1-np.exp(-(np.maximum(v,k)-k)/w)))
def light(c):
    """ESO's colours are linear light: as gamma values they multiply skin and hair (hair a quarter brighter, our pick). Cloth and leather
    came out paler than they are that way, so there twice the colour multiplies the grey"""
    c=np.array(c,float);return np.where(c<=.0031308,12.92*c,1.055*np.maximum(c,1e-9)**(1/2.4)-.055)
def dye(im,mask,c,all_over=False):
    """a grey texture coloured by up to three dyes, placed by the red, green and blue of its mask; all_over: hair"""
    a=np.array(im).astype('f4');m=np.array(mask.convert('RGB').resize(im.size)).astype('f4')/255
    if all_over:g=np.ptp(a[...,:3],2)<30;m[...,0]=np.where(g,np.maximum(m[...,0],1-m[...,1:].sum(2)).clip(0,1),m[...,0])  # grey tips of strands lie just outside the mask; coloured beads stay
    o=a[...,:3].copy()
    for i in range(3):
        if c[i]:o=o*(1-m[...,i:i+1])+(np.minimum(a[...,:3]*light(c[i])*1.25,255) if all_over else soft(a[...,:3]*np.array(c[i])*2))*m[...,i:i+1]
    a[...,:3]=o;return Image.fromarray(a.astype('u1'))
EYES={'Khajiit':(654.5,684.7,238.2,11),'Argonian':(656.3,687.6,238.4,13)}  # where the sheets have the eyes, and how far their colour reaches
def skin_tone(im,c,race,eye=None):
    """the skin's colour multiplies the race's own sheet, but not teeth and eyes; the eyes' colour the iris"""
    a=np.array(im).astype('f4');t=np.ones(a.shape[:2],bool);t[:18,448:704]=False;t[223:256,639:704]=False
    if c:a[t,:3]*=light(c)
    if eye:
        x,x_,y,r=EYES.get(race,(657,686.5,239.3,6));Y,X=np.mgrid[:a.shape[0],:a.shape[1]]+.5
        q=(np.minimum(np.hypot(X-x,Y-y),np.hypot(X-x_,Y-y))<r);a[q,:3]*=light(eye)*1.6
    return Image.fromarray(np.clip(a,0,255).astype('u1'))
SKINS=('Muscular','Athletic','Thin','Average','Fat','Stocky')  # a race has a skin for each named build
def sheet(K,race,sex,build,_c={}):
    """-> file of the skin, usual height; table 7, after the lists, presets and heights"""
    from npc_look import ROW,u
    if not _c:_c.update(table(79))
    y=K.T[7][next(t for t,v in ROW.items() if v==(race,sex))];o=25
    for w in(1,3,1,1,1,1,1,1,1,2,1,1,1):o+=4+u(y,o)*(4*w+1)
    high=struct.unpack_from('<f',y,o+20)[0];o+=4+16*u(y,o)
    for _ in range(2):
        n=u(y,o);o+=4
        for _ in range(n):
            o+=12
            for _ in range(2):o+=4+4*u(y,o)
    while not(u(y,o)==6 and u(y,o+28)==6):o+=1
    c=BODY_TRI[build[0]%4] if isinstance(build,(tuple,list)) else ('Average',)*3;w=(build[1],build[2],1-build[1]-build[2]) if isinstance(build,(tuple,list)) else (1,0,0);b=c[int(np.argmax(w))]
    return u(_c[u(y,o+4+4*SKINS.index(b))],25),round(high,3)
def from_npc(s,K):
    """fills a spec that only names an NPC"""
    d=K.look(s['npc'],s.get('seed'))
    if d is None:raise ValueError('no humanoid look for NPC %d'%s['npc'])
    if d['race']!='Skeleton':d['skin_file'],d['scale']=sheet(K,d['race'],d['sex'],d['build'])
    if d['race'] in('Khajiit','Argonian'):d['parts']={'Head':3 if d['race']=='Khajiit' else 2,'Tail':3 if d['race']=='Khajiit' else 2}
    if d['race']=='Skeleton':d['skin_file'],d['bare'],d['build']=143845,500,'Muscular'  # bones: part 500 of everything, with a skin sheet of its own
    if d['race']=='Orc':d['parts']={'Tusks':0}
    if s.get('dress_as'):d['wear']=K.look(s['dress_as'])['wear']  # for people whose record names no outfit
    d.update(s);return d
def parts():
    N=pickle.load(open(CACHE+'/names3d.pkl','rb'));P={'M':collections.defaultdict(dict),'F':collections.defaultdict(dict)}
    for i,v in sorted(N.items()):
        if isinstance(v,list) and v[0][0]==1 and v[1][1] and v[1][1][0][0]=='CustomizationSkeleton':
            m=re.match(r'^([A-Za-z]+)_(\d+)$',v[0][1][0][0] or '')
            if m:
                q=int(m.group(2));P['F' if q in P['M'][m.group(1)] else 'M'][m.group(1)].setdefault(q,i)
    return P
def entries(x):
    c,=struct.unpack_from('>I',x,25);return [struct.unpack_from('>13I',x,29+55*j) for j in range(c) if 29+55*(j+1)<=len(x)]
def segs(B):
    W=np.array([np.linalg.inv(b['inv'].T)[:3,3] for b in B]);n=[b['name'] for b in B];C={}
    for a,z in (('upperArm','forearm'),('upperArmTwst','forearm'),('forearm','hand'),('forearmTwst','hand'),('thigh','shin'),('thighTwst','shin'),('shin','foot'),('foot','toe')):
        for s in 'LR':C[f'mshBn_{a}_{s}']=f'mshBn_{z}_{s}'
    C.update(mshBn_pelvis='mshBn_spine01',mshBn_spine01='mshBn_spine02',mshBn_spine02='mshBn_neck',mshBn_neck='mshBn_head');return W,{q:i for i,q in enumerate(n)},C
def allowed(c,names):
    s=c[-1] if c[-2:] in('_L','_R') else ''
    if c.startswith('arm_') or c.startswith('armor') or 'upperArm' in c or 'forearm' in c or 'Arm_' in c:k_=('clavicle','upperArm','forearm','hand')
    elif c.startswith('fng'):k_=('hand','finger','thumb','index','mid','ring','pinky')
    elif c.lower().startswith('leg') or 'thigh' in c or 'shin' in c or 'tasset' in c:k_=('pelvis','thigh','shin') if 'tasset' in c else ('thigh','shin','foot','toe')
    elif c.startswith(('T_','N','Pec','P','A_Torso','Belt')) or 'spine' in c or 'cape' in c or 'pelvis' in c:k_=('pelvis','spine','neck')
    else:k_=('head',)
    r=[n for n in names if n.startswith('mshBn_') and any(n[6:].lower().startswith(q.lower()) for q in k_) and (not s or n[-2:] not in('_L','_R') or n.endswith(s)) and 'rmor' not in n];return r or ['mshBn_head']
def remap(names,Bf,W,I,C):
    """customisation bone -> animated bone: nearest bone segment among anatomically sensible candidates"""
    pos={b['name']:np.linalg.inv(b['inv'].T)[:3,3] for b in Bf};out=[]
    for c in names:
        if c in I:out.append(I[c]);continue
        if c.startswith(('fng','arm_6')):out.append(I['mshBn_hand'+c[-2:]]);continue  # whole hand moves as one piece for now
        q=c.replace('defBn','mshBn')
        if q in I and 'tasset' not in q:out.append(I[q]);continue
        p=pos.get(c,np.zeros(3));best=None
        for n in allowed(c,I):
            a=W[I[n]];z=W[I[C[n]]] if n in C and C[n] in I else a;d=z-a;t=np.clip(((p-a)@d)/max(d@d,1e-9),0,1);e=np.linalg.norm(p-a-t*d)+(1e-3 if 'Twst' in n else 0)
            if best is None or e<best[0]:best=(e,I[n])
        out.append(best[1])
    return np.array(out)
# the clips a man's and a woman's body use for the standard moves (moves.csv of tools/eso_tables.py): l_idle, l_walk, l_jog, c_death,
# c_hit, e_talk01
MOVES={'M':dict(Idle=1913,Walk=1945,Run=1921,Death=561637,Hit=529295,Talk=1892)}
MOVES['F']=dict(MOVES['M'],Idle=544577,Walk=544275,Run=818187)
def main(out,spec):
    os.makedirs(out+'/tex',exist_ok=True);S=json.load(open(spec));P=parts();T88,T80=table(88),table(80);BM=skeleton(decode(row(RIG['M'])))
    CLIPS=S.pop('clips',None) or MOVES;sets={x:{n:clip(decode(row(i)),BM) for n,i in CLIPS[x].items()} for x in 'MF'}
    from npc_look import Looks
    K=Looks(table) if any('npc' in s for s in S.values()) else None
    for key,s in S.items():
        if 'npc' in s:s=from_npc(s,K);print(key,{q:s[q] for q in('race','sex','outfit','known','hair','beard','brow','build','face')},'regions',{q:sorted({e[0] for e in entries(T88[s[q]])}) for q in('beard','brow') if s[q] in T88})
        B0=B=skeleton(decode(row(RIG[s['sex']])));D=shape(s['sex'],s.get('race','Breton'),s.get('face','Average'),s.get('build','Average'));W,I,C=segs(B);B=reshape_rig(B,D);use={k_:s.get('bare',0) for k_ in BODY};own={n:g for n,g in s.get('parts',{}).items()};mesh=[];layers=[]
        fi=0 if s['sex']=='M' else 1
        wear=[(w if isinstance(w,list) else [w,PLAIN]) for w in s.get('wear',[])]
        hat=any(e[0] in(8,42) and (e[4+fi] or e[4])>40000 for g in wear if g[0] in T88 for e in entries(T88[g[0]]))
        hd=s.get('hair_dye');top=[[s[q],hd or s.get('hair_tint')] for q in ('brow','beard','hair') if s.get(q) and not(q=='beard' and s['sex']=='F') and not(hat and q!='brow')]
        for it,tc in wear+top:
            if it not in T88:continue
            for w in entries(T88[it]):
                g=w[2]
                if w[0] in PART and g<5000 and g in P[s['sex']][PART[w[0]]] and w[0]!=14:use[w[0]]=g
                if w[0]==60 and not hat and 6 in {q[0] for q in entries(T88[it])}:continue  # the hair that goes under a hat
                m=w[4+fi] or w[4]
                if m>40000:mesh.append((w[0],m))
                t=w[6+fi] or w[6]
                if t in T80 and w[0] in RECT:layers.append((w[0],struct.unpack_from('>I',T80[t],25)[0],it,tc,struct.unpack_from('>I',T80[t],37)[0],*struct.unpack_from('>2I',T80[t],29)))
        base=dds(s['skin_file']).resize((1024,512));holes=np.array(base)[...,:3].max(2)<14;holes[:,448:]&=not s.get('scale');base=skin_tone(base,s.get('skin_dye'),s['race'],s.get('eye_dye')) if s.get('scale') else tint(base,s.get('skin_tint'));a=np.array(base);under=next((np.array(dye(dds(q[1]),dds(q[4]),q[3]) if q[4] and q[3] and isinstance(q[3][0],list) else dds(q[1]))[...,:3].reshape(-1,3).mean(0) for q in layers if q[0]==11),None)
        if under is not None:a[holes]=[*under.astype(int),255]  # the skin sheet has unpainted holes that clothes do not always cover
        a[...,3]=0;a[:,:448,3]=255;a[:256,448:704,3]=255;a[380:,830:960,3]=255*(s['race'] in('Khajiit','Argonian'));base=Image.fromarray(a)
        own_={g for g,_ in top};bare_=paint(base,[q for q in layers if q[2] in own_],hd,{}) if s.get('undressed') else None;base=paint(base,layers,hd,use)
        z=np.array(base);used=np.zeros((512,1024),bool);used[:,:448]=used[:256,:704]=True
        for rg,t,*_ in layers:x,y=RECT[rg];w_,h_=dds(t).size;used[y:y+h_,x:x+w_]=True
        fr=np.argwhere(~used.reshape(64,8,128,8).any((1,3))) if s['race']=='Orc' else [];ivory=None  # tusks have no skin texture of their own: give them a free 8x8 patch
        if len(fr):e_,h_=fr[-1]*8;z[e_:e_+8,h_:h_+8]=(214,200,168,255);ivory=((h_+4)/1024,(e_+4)/512);base=Image.fromarray(z)
        base.save(f'{out}/tex/{key}.png');more={}
        for im,k in zip(deep(s['skin_file'],layers,[s.get('skin_dye'),s.get('eye_dye')],hd),('bumps','shine')):save_dds(im,f'{out}/tex/{key}.{k}.dds')
        if bare_ is not None:  # for dressing them while the game runs: the skin without clothes, and what their shape does to every bone
            bare_.save(f'{out}/tex/{key}.skin.png');bare(f'{out}/tex/{key}.skin',s['skin_file'],*beneath(s['skin_file']),[s.get('skin_dye'),s.get('eye_dye')]);more['shape']={n:[round(float(v),5) for v in M[:,:3].reshape(-1)] for n,M in D.items() if np.abs(M-np.eye(4)).max()>1e-4};more['wear']=[g for g,_ in wear]
        skull=None
        src=[(PART[r_],P[s['sex']][PART[r_]].get(g,P[s['sex']][PART[r_]].get(s.get('bare',0)))) for r_,g in use.items() if PART[r_] not in own]+[(n,P[s['sex']][n].get(g)) for n,g in own.items()]+[('extra%d'%r_,m) for r_,m in mesh];blob=bytearray();SF=[]
        for nm,fid in src:
            for mn,V0,uv,ix,bn,j_,w_,bi,bw,nn in mesh_data(fid,nm,W,I,C):
                if nm=='Tusks' and ivory:uv=np.tile(np.array([ivory],'<f4'),(len(V0),1))
                V=V0;lost=[x_ for x_ in bn if x_ not in D]
                if lost:print('  unshaped bones',nm,lost)
                if len(bn):M=np.stack([D.get(x_,np.eye(4)) for x_ in bn]);V=np.einsum('vi,vkij,vk->vj',np.c_[V0,np.ones(len(V0))],M[j_],w_)[:,:3].astype('<f4');nn=np.einsum('vi,vkij,vk->vj',nn,M[j_][...,:3,:3],w_);nn=(nn/np.maximum(np.linalg.norm(nn,axis=1,keepdims=True),1e-9)).astype('<f4')
                if nm in('extra6','extra60'):  # hair follows the skull: our clips do not drive the bones of the face
                    face=np.array([re.search('brow|cheek|jaw|lip|lid|nose|eye|squint',b['name'],re.I) is not None for b in B]);bi=np.where(face[bi],I['mshBn_head'],bi)
                if nm=='Head':skull=outside(V,ix)
                if nm in('extra6','extra58','extra60') and skull:ix=outward(V,ix,*skull)
                o=len(blob);blob+=V.tobytes()+nn.tobytes()+uv.astype('<f4').tobytes()+bi.astype('<i4').tobytes()+bw.astype('<f4').tobytes()+ix.tobytes();SF.append(dict(mesh=nm+':'+mn,off=o,nv=len(V),ni=len(ix),lo=V.min(0).tolist(),hi=V.max(0).tolist()))
        y_=lambda K:np.linalg.inv(K[I['mshBn_pelvis']]['inv'])[3,1];hip=y_(B)/y_(B0);CL=[];nb={b['name']:q for q,b in enumerate(B)};mb=[b['name'] for b in BM]
        for n,c in sets[s['sex']].items():
            Q=np.zeros((c['n'],len(B),4));Q[:]=[b['rot'] for b in B];PP=np.zeros((c['n'],len(B),3));PP[:]=[b['pos'] for b in B]
            for q,nm in enumerate(mb):
                if nm in nb:
                    Q[:,nb[nm]]=c['Q'][:,q]
                    j_=nb[nm]
                    if q<4:PP[:,j_]=c['P'][:,q]*hip
                    elif s['sex']=='M':PP[:,j_]=np.array(B[j_]['pos'])+c['P'][:,q]-np.array(B0[j_]['pos'])
            loop=n not in('Death','Hit','Attack','Talk');go=in_place(dict(P=PP,Q=Q),B,loop)
            o=len(blob);blob+=np.concatenate([PP,Q],2).astype('<f4').tobytes();CL.append(dict(name=n,travel=round(go,3),off=o,n=c['n'],dur=c['dur'],loop=loop or n=='Talk'))
        json.dump(dict(name=key,sex=s['sex'],hip=round(float(hip),2),scale=s.get('scale',1.),**more,texpng=key+'.png',tex=0,surfaces=SF,bones=[dict(name=b['name'],parent=b['parent'],pos=b['pos'],rot=b['rot'],inv=b['inv'].reshape(-1).tolist()) for b in B],clips=CL),open(f'{out}/{key}.json','w'),default=float);open(f'{out}/{key}.bin','wb').write(blob);print(key,'parts',len(SF),'verts',sum(q['nv'] for q in SF),'layers',[(q[0],q[2]) for q in layers][:14])
def layer(t,tc,mk,hd=None):
    """one picture of a garment or of hair, coloured"""
    im=dds(t)
    if tc and isinstance(tc[0],(list,type(None))):
        hairy=hd and tc is hd;m_=dds(mk) if mk else None
        if hairy and (m_ is None or np.array(m_)[...,:3].max()<40):return tint(im,(light(tc[0])*1.25).tolist())
        return dye(im,m_,tc,bool(hairy)) if m_ is not None else im
    return tint(im,tc)
def paint(base,layers,hd,use):
    base=base.copy()
    for rg,t,it,tc,mk,*_ in layers:
        if rg==28:continue  # wrinkles and dirt need a blend mode of their own
        im=layer(t,tc,mk,hd);x,y=RECT[rg];base.alpha_composite(im,(x,y))
        if rg==16 and use.get(16):  # a tunic's ragged hem is cut out of its cloth: below it there is nothing, not skin
            q=np.array(base);h=np.array(im)[...,3];low=np.arange(h.shape[0])[:,None]>=HEM
            part=q[y:y+h.shape[0],x:x+h.shape[1],3];part[(h<128)&low]=0;base=Image.fromarray(q)
    return base
_under={}
def beneath(f):
    """the bumps and the shine that belong to a picture of bare skin (table 79: colour, bumps, shine, where dye goes)"""
    if not _under:
        for x in table(79).values():_under.setdefault(struct.unpack_from('>I',x,25)[0],struct.unpack_from('>3I',x,29))
    return _under.get(f,(0,0,0))
def flat(size,k):return Image.new('RGBA',size,(0,128,0,128) if k==0 else (0,0,0,0))  # no bumps, no shine
def data(f,size,k):
    try:im=dds(f) if f else None
    except Exception:im=None
    return flat(size,k) if im is None else im if im.size==size else im.resize(size)
HOMESPUN=[.58,.58,.58,0,.1,0]  # what most leather and cloth has; for clothes without a dye of their own
def dull(a,k,mask,dyes,hair=False):
    """ESO's dyes change the shine, too: where the mask says, each keeps only its part of the shine, its sharpness, the glow and the rim. k: 0 bumps, 1 shine"""
    if not dyes or not any(dyes):return a
    h,w=a.shape[:2];im=None
    try:im=dds(mask) if mask else None
    except Exception:pass
    m=np.zeros((h,w,3),'f4') if im is None else np.array(im.convert('RGB').resize((w,h))).astype('f4')/255
    if hair:m[...,0]=np.maximum(m[...,0],1-m.sum(2)).clip(0,1)
    a=a.astype('f4')
    for i,c in enumerate(dyes[:3]):
        if c is None:continue
        q=getattr(c,'more',None) or HOMESPUN;a*=1-m[...,i:i+1]*(1-np.array([q[3],1,q[5],1] if k==0 else [*q[:3],q[4]],'f4'))
    return a
def deep(skin,layers,own=None,hd=None):
    """The bumps and the shine of somebody dressed: laid over one another like the colours and as solid as those are. All four channels mean
    something here (glow, up, rim, sideways; shine and how sharp), so how solid a layer is comes from its colour picture."""
    R=[]
    for k in(0,1):
        b=beneath(skin);a=dull(np.array(data(b[k],(1024,512),k)),k,b[2],own).astype('f4')
        for rg,t,it,tc,mk,*q in layers:
            if rg==28 or not q[k]:continue
            s=np.array(dds(t))[...,3:].astype('f4')/255;h,w=s.shape[:2];x,y=RECT[rg] if (w,h)!=(1024,512) else (0,0);h=min(h,512-y);w=min(w,1024-x);p=a[y:y+h,x:x+w];c=tc if tc and isinstance(tc[0],(list,type(None))) else None;g=np.array(data(q[k],(s.shape[1],s.shape[0]),k));p+=(dull(g,k,mk,c,bool(hd) and tc is hd).astype('f4')[:h,:w]-p)*s[:h,:w]
        R.append(Image.fromarray(a.round().astype('u1')))
    return R
def save_dds(im,f):
    """a DXT5 picture with all its smaller sizes"""
    w,h=im.size;B=[];a=im
    while 1:
        o=io.BytesIO();p=Image.new('RGBA',((a.width+3)//4*4,(a.height+3)//4*4));p.paste(a,(0,0));p.save(o,'DDS',pixel_format='DXT5');B.append(o.getvalue()[128:])
        if a.size==(1,1):break
        a=Image.merge('RGBA',[c.resize((max(1,a.width//2),max(1,a.height//2)),Image.BOX) for c in a.split()])
    H=bytearray(o.getvalue()[:128]);struct.pack_into('<5I',H,8,0xA1007,h,w,w*h,0);struct.pack_into('<I',H,28,len(B));struct.pack_into('<I',H,108,0x401008);open(f,'wb').write(bytes(H)+b''.join(B))
def split(f,t,bump,shine,mask=0,dyes=None):
    """One layer's bumps and shine for putting together while the game runs: three plain pictures whose transparency is that of the colours:
    .n sideways, up, rim; .s shine; .e how sharp the shine is, glow"""
    a=np.array(dds(t))[...,3];size=a.shape[1::-1];n=dull(np.array(data(bump,size,0)),0,mask,dyes).round().astype('u1');s=dull(np.array(data(shine,size,1)),1,mask,dyes).round().astype('u1');z=np.zeros_like(a)
    for e,q in(('n',(n[...,3],n[...,1],n[...,2])),('s',(s[...,0],s[...,1],s[...,2])),('e',(s[...,3],n[...,0],z))):
        if (shine if e=='s' else bump or shine):Image.fromarray(np.dstack(q+(a,))).save(f'{f}.{e}.png',compress_level=1)
def bare(f,t,bump,shine,mask=0,dyes=None):
    """the same three for bare skin, which is solid everywhere"""
    n=dull(np.array(data(bump,(1024,512),0)),0,mask,dyes).round().astype('u1');s=dull(np.array(data(shine,(1024,512),1)),1,mask,dyes).round().astype('u1')
    for e,q in(('n',(n[...,3],n[...,1],n[...,2])),('s',(s[...,0],s[...,1],s[...,2])),('e',(s[...,3],n[...,0],n[...,0]*0))):Image.fromarray(np.dstack(q)).save(f'{f}.{e}.png',compress_level=1)
def mesh_data(fid,nm,W,I,C):
    """the meshes of one part as they are in the files, before anybody's shape: name, places, texture places, triangles, shaping bones with
    each point's four and their weights, and the same for the bones that move"""
    x=row(fid) if fid else None
    if x is None:return
    R=GR2(decode(x)).root;Bf=skeleton_of(R)
    for me in R['Meshes']:
        v=me['PrimaryVertexData']['Vertices'];tp=me['PrimaryTopology'];ix=tp['Indices16']['Int16'].reshape(-1).astype('u2').astype('<u4') if len(tp['Indices16']) else tp['Indices']['Int32'].reshape(-1).astype('<u4')
        V=v['Position'].astype('<f4').reshape(-1,3);un=next(q for q in v.dtype.names if q.startswith('TextureCoord'));uv=v[un].astype('<f4').reshape(len(v),-1)[:,:2] if v.dtype[un].base.itemsize==4 else v[un].copy().view('<i2').reshape(len(v),-1)[:,:2].astype('<f4')/1024
        bn=[b['BoneName'] for b in me['BoneBindings']];A=(me['ExtendedData'] or {}).get('AnimatedWeights');loc=remap(bn,Bf,W,I,C);ab=(me['ExtendedData'] or {}).get('Bones') or []
        j_=np.zeros((len(V),4),int);w_=np.tile([1.,0,0,0],(len(V),1));own='BoneIndices' in v.dtype.names
        if own and len(bn):j_=np.minimum(v['BoneIndices'].astype(int),len(bn)-1);w_=v['BoneWeights'].astype(float);w_/=np.maximum(w_.sum(1,keepdims=True),1e-6)
        if A is not None and len(A)==len(V) and ab and A['BoneIndices'].max()<len(ab):
            al=np.array([I.get(q_['BoneName'],I['mshBn_head']) for q_ in ab]);bi=al[A['BoneIndices'].astype(int)];bw=A['BoneWeights'].astype('<f4')
        elif A is not None and len(A)==len(V) and nm in('Torso','LegsUpper','LegsLower','Feet') and A['BoneIndices'].max()<len(W) and np.linalg.norm(V-W[A['BoneIndices'].astype(int)[:,0]],axis=1).mean()<.3:
            bi=A['BoneIndices'].astype(int);bw=A['BoneWeights'].astype('<f4')
        elif own:bi=loc[np.minimum(v['BoneIndices'].astype(int),len(loc)-1)];bw=v['BoneWeights'].astype('<f4')
        else:bi=np.zeros((len(V),4),int)+loc[0];bw=np.tile(np.array([1,0,0,0],'<f4'),(len(V),1))
        yield me['Name'],V,uv,ix,bn,j_,w_,bi,bw/np.maximum(bw.sum(1,keepdims=True),1e-6),own_normals(v,V,ix)
def outward(V,ix,c,w):
    """hair is made of cards that face either way; turned outward from the head they all catch the light"""
    t=ix.reshape(-1,3).copy();g=(np.cross(V[t[:,1]]-V[t[:,0]],V[t[:,2]]-V[t[:,0]])*(V[t].mean(1)-c)).sum(1)*w<0;t[g]=t[g][:,[0,2,1]];return t.reshape(-1).astype('<u4')
def outside(V,ix):
    """-> centre of the head and which way round its triangles run"""
    t=ix.reshape(-1,3);c=(V.min(0)+V.max(0))/2;return c,np.sign(np.median(np.sign((np.cross(V[t[:,1]]-V[t[:,0]],V[t[:,2]]-V[t[:,0]])*(V[t].mean(1)-c)).sum(1))))
def skeleton_of(R):
    return [dict(name=b['Name'],inv=np.array(b['InverseWorldTransform'],float).reshape(4,4)) for b in (R['Skeletons'][0]['Bones'] if R['Skeletons'] else RIGC())]
_rc=[]
def RIGC():
    if not _rc:_rc.extend(GR2(decode(row(1453407))).root['Skeletons'][0]['Bones'])
    return _rc
if __name__=='__main__':main(sys.argv[1],sys.argv[2])
