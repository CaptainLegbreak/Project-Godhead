"""The place behind character selection and creation: a few tiles cut out of ESO's own "Pregame" world, with what stands on them.
usage: export_world.py 138 CACHE/138 ; export_fires.py CACHE 138 ; export_stage.py CACHE/138 CACHE/stage [X Z WIDE DEEP]      tiles, in hundreds of metres

World 138 holds the field in Cyrodiil with Ayleid ruins that ESO shows since June 2025 (players' pictures of update 46; tiles 0 0 to 4 4: what we take) and
the rooms its stories begin in: the prison cell in Coldharbour (tile 5 4), Summerset (5 1), a crypt in Skyrim and a parlour in Elsweyr (6 2), a shop (6 4),
a ship's hold (7 4). GEN_TST_YellowBox001 are its makers' markers; they are left out. What comes out is a small world of its own, for
scripts/world.gd; its corner is at 0, 0."""
import sys,os,json,shutil,numpy as np
def main(src,out,tx=0,tz=0,wx=4,wz=5):
    os.makedirs(out+'/tex',exist_ok=True);w=json.load(open(src+'/world.json'));nx,nz=int(w['nx']),int(w['nz']);I=lambda f,t,s:np.fromfile(f'{src}/{f}',t).reshape(s)
    for f,t,k,n in(('heights.f32','<f4',(),64),('slope.f32','<f4',(3,),64)):I(f,t,(nz*64+1,nx*64+1)+k)[tz*n:(tz+wz)*n+1,tx*n:(tx+wx)*n+1].tofile(f'{out}/{f}')
    for f,k in(('splat_id.rgba8',4),('splat_w.rgba8',4),('tint.rgb8',3)):
        if os.path.getsize(f'{src}/{f}'):
            s=128;I(f,'u1',(nz*s,nx*s,k))[tz*s:(tz+wz)*s,tx*s:(tx+wx)*s].tofile(f'{out}/{f}')
    at=np.array([tx*100,0,tz*100],'f4');o=np.fromfile(src+'/objects.f32','<f4').reshape(-1,7);p=o[:,1:4]-at;test=np.array([any('GEN_TST' in s['mesh'] for s in w['models'][int(m)]['surfaces']) for m in o[:,0]])
    o=o[(p[:,0]>-40)&(p[:,0]<wx*100+40)&(p[:,2]>-40)&(p[:,2]<wz*100+40)&~test].copy();o[:,1:4]-=at;used=sorted({int(m) for m in o[:,0]});new={m:i for i,m in enumerate(used)}
    old,fine=open(src+'/models.bin','rb').read(),open(src+'/fine.bin','rb').read();A,B=bytearray(),bytearray();M=[];tex=set()
    def files(v):
        if isinstance(v,dict):[files(q) for k,q in v.items() if k not in('mesh','off','nv','ni','fine')]
        elif isinstance(v,list):[files(q) for q in v]
        elif isinstance(v,int):tex.add(v)
    for m in used:
        d=json.loads(json.dumps(w['models'][m]))
        for s in d['surfaces']:
            files(s);n,c=s['nv'],s['ni'];A+=b'';a=s['off'];s['off']=len(A);A+=old[a:a+n*32+c*4]
            if 'fine' in s:a=s['fine'];s['fine']=len(B);B+=fine[a:a+n*(12+16+8+4)]
        M.append(d)
    o[:,0]=[new[int(m)] for m in o[:,0]];o.astype('<f4').tofile(out+'/objects.f32');open(out+'/models.bin','wb').write(A);open(out+'/fine.bin','wb').write(B)
    L=json.load(open(src+'/lights.json'));L['lights']=[dict(l,pos=[round(float(v),2) for v in np.array(l['pos'])-at]) for l in L['lights'] if all(-40<l['pos'][i]-at[i]<m*100+40 for i,m in((0,wx),(2,wz)))];files(L['lights']);json.dump(L,open(out+'/lights.json','w'))
    H=[h for h in json.load(open(src+'/holes.json')) if tx<=h[0]//64<tx+wx and tz<=h[1]//64<tz+wz];json.dump([[h[0]-tx*64,h[1]-tz*64]+h[2:] for h in H],open(out+'/holes.json','w'))
    for k in('ground','under','sky'):files(w.get(k))
    w.update(sea_level=80.0,stand=[155.33,493.61,11.66],hour=13.2203,sun_part=0.5,lay={'3006755':[0.4352,0.3742]},clouds_from=0.321)   # water where its waterfalls foam; the figure, the ground's pattern, where the clouds begin and the share of the sun's strength measured in a picture of the real screen; its clock stands at 13:13:13 in ESO's own settings (table 174)
    w.update(nx=wx,nz=wz,width=wx*100,height=wz*100,models=M,places=[],objects=len(o));json.dump(w,open(out+'/world.json','w'));shutil.copy(src+'/around.rgbah',out);n=0
    if os.path.exists(src+'/effects.json'):shutil.copy(src+'/effects.json',out)
    for t in tex:
        f=f'{src}/tex/{t}.dds'
        if os.path.exists(f):shutil.copyfile(f,f'{out}/tex/{t}.dds');n+=1
    print(len(o),'objects',len(M),'models',len(L['lights']),'lights',n,'pictures')
if __name__=='__main__':main(*sys.argv[1:3],*map(int,sys.argv[3:7]))
