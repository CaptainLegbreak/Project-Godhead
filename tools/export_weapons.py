"""Weapons, shields and quivers as people wear them.  usage: export_weapons.py OUTDIR garment_number ...
Table 88 keeps them as garments: slot 41 shield, 47 bow, 48 off hand, 49 main hand, 50 two hands, 51 quiver.
The grip is the origin, so a piece fits the hand and the sheath bones (mshBn_weapon_*, mshHlpr_weaponDock*) as it is."""
import sys;_a=sys.argv[1:];sys.argv=['x','0','x'];import os
exec(open(os.path.dirname(os.path.abspath(__file__))+'/export_world.py').read().split("if __name__")[0])
from export_person import *
from export_wardrobe import dyes
SLOT={41:'shield',47:'bow',49:'main',50:'two',51:'quiver'}  # 48 repeats the main hand mirrored
def entries(x):
    c,=struct.unpack_from('>I',x,25);return [struct.unpack_from('>13I',x,29+55*j) for j in range(c) if 29+55*(j+1)<=len(x)]
def grip(x):
    """How a piece sits in the hand: turned (degrees about x, then y, then z), moved, scaled. Weapons need none of it, a mug or a rake does."""
    o=29+55*struct.unpack_from('>I',x,25)[0]+31;t=np.array(struct.unpack_from('<3f',x,o));a=np.radians(struct.unpack_from('<3f',x,o+16));k=struct.unpack_from('<f',x,o+28)[0];M=np.eye(3)
    for i in range(3):
        c,s_=np.cos(a[i]),np.sin(a[i]);R=np.eye(3);p,q=(i+1)%3,(i+2)%3;R[p,p]=R[q,q]=c;R[p,q]=-s_;R[q,p]=s_;M=R@M
    return (lambda V:((V@M.T+t)*k).astype('<f4')),(lambda N:(N@M.T).astype('<f4'))
def main(out,ids):
    os.makedirs(out+'/tex',exist_ok=True);T88,T80=table(88),table(80);f=out+'/weapons.json';L=json.load(open(f)) if os.path.exists(f) else {};T={88:T88,**{t:table(t) for t in(81,105,221)}}
    for g in ids:
        P=[];hold,turn=grip(T88[g])
        for e in entries(T88[g]):
            if e[0] not in SLOT or not e[4]:continue
            blob=bytearray();S=[];R=GR2(decode(row(e[4]))).root
            for me in R['Meshes']:
                v=me['PrimaryVertexData']['Vertices'];tp=me['PrimaryTopology'];I=(tp['Indices16']['Int16'].reshape(-1).astype('u2') if len(tp['Indices16']) else tp['Indices']['Int32'].reshape(-1)).astype('<u4')
                V=hold(v['Position'].astype('<f4').reshape(-1,3));un=next(q for q in v.dtype.names if q.startswith('TextureCoord'));uv=v[un].astype('<f4').reshape(len(v),-1)[:,:2] if v.dtype[un].base.itemsize==4 else v[un].copy().view('<i2').reshape(len(v),-1)[:,:2].astype('<f4')/1024
                o=len(blob);blob+=V.tobytes()+turn(own_normals(v,v['Position'].astype('<f4').reshape(-1,3),I)).tobytes()+uv.astype('<f4').tobytes()+I.tobytes();S.append([o,len(V),len(I)])
            nb=ns=0;tex=next((int(m['Map']['Texture']['ExtendedData']['FileIndex']) for M in R['Materials'] for m in M.get('Maps') or [] if m['Usage']=='diffuse' and (m['Map'].get('Texture') or {}).get('ExtendedData')),0)  # mugs and tools keep their own
            if e[6] in T80:
                tex,nb,ns=struct.unpack_from('>3I',T80[e[6]],25)
            if tex:d=decode(row(tex));open(f'{out}/tex/{tex}.dds','wb').write(holes(d[d.find(b'DDS ',0,64):]))
            for n_ in(nb,ns):
                if n_:d=decode(row(n_));open(f'{out}/tex/{n_}.dds','wb').write(d[d.find(b'DDS ',0,64):])
            cols=dyes(T,g) if e[6] in T80 and g in T88 else None;mk=struct.unpack_from('>I',T80[e[6]],37)[0] if cols else 0
            if mk and any(cols):  # metal and wood in the colours ESO gives this weapon, and the shine that goes with them; under numbers of our own
                own=900000000+g*100+e[0];im=layer(tex,cols,mk);save_dds(im,f'{out}/tex/{own}.dds');size=im.size;tex=own
                if nb:save_dds(Image.fromarray(dull(np.array(data(nb,size,0)),0,mk,cols).round().astype('u1')),f'{out}/tex/{own+10000000}.dds');nb=own+10000000
                if ns:save_dds(Image.fromarray(dull(np.array(data(ns,size,1)),1,mk,cols).round().astype('u1')),f'{out}/tex/{own+20000000}.dds');ns=own+20000000
            k=f'{g}_{SLOT[e[0]]}';open(f'{out}/{k}.bin','wb').write(blob);P.append(dict(file=k,slot=SLOT[e[0]],tex=tex,bumps=nb,shine=ns,surfaces=S))
        L[str(g)]=P;print(g,[(p['slot'],p['tex'],sum(s[2]//3 for s in p['surfaces'])) for p in P])
    json.dump(L,open(f,'w'))
if __name__=='__main__':main(_a[0],[int(x) for x in _a[1:]])
