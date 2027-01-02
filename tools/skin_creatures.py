"""Gives creatures converted before the two other pictures of their skin (bumps, shine) and the models' own normals; bones and clips stay as they are.
usage: skin_creatures.py CREATURES_DIR NEW_DIR"""
import sys;_a=sys.argv;sys.argv=['x','0','x'];import os
exec(open(os.path.dirname(os.path.abspath(__file__))+'/export_world.py').read().split("if __name__")[0]);sys.argv=_a
def main(src,out):
    os.makedirs(out+'/tex',exist_ok=True);T5={struct.unpack_from('>I',x,25)[0]:x for x in table(5).values() if len(x)>=37};A5,A7=table(5),table(7);n=0
    def put(f):
        d=decode(row(f));open(f'{out}/tex/{f}.dds','wb').write(d[d.find(b'DDS ',0,64):])
    for f in sorted(os.listdir(src)):
        if not f.endswith('.json') or not os.path.exists(f'{src}/{f[:-5]}.bin'):continue
        d=json.load(open(f'{src}/{f}'));
        if 'model' not in d or 'surfaces' not in d:print('left as it is',f);continue
        b=bytearray(open(f'{src}/{f[:-5]}.bin','rb').read());M={me['Name']:me for me in GR2(decode(row(d['model']))).root['Meshes']};turned=[]
        for s in d['surfaces']:
            me=M.get(s['mesh']);v=me['PrimaryVertexData']['Vertices'] if me else None
            if v is None or len(v)!=s['nv']:print('  other model',f,s['mesh']);continue
            o,k=s['off'],s['nv'];P=np.frombuffer(bytes(b[o:o+k*12]),'<f4').reshape(-1,3);I=np.frombuffer(bytes(b[o+k*64:o+k*64+4*s['ni']]),'<u4')
            if np.abs(P-v['Position'].astype('f4').reshape(-1,3)).max()>1e-3:print('  moved points',f,s['mesh']);continue
            was=np.frombuffer(bytes(b[o+k*12:o+k*24]),'<f4').reshape(-1,3);new=own_normals(v,P,I);b[o+k*12:o+k*24]=new.tobytes();turned.append(round(float(np.degrees(np.arccos(np.clip((was*new).sum(1),-1,1))).mean()),1))
        x=A5.get(struct.unpack_from('>I',A7[d['creature']],93)[0]) if d.get('creature') in A7 else None  # its own skin; several share a colour picture
        if x is None or len(x)<37 or struct.unpack_from('>I',x,25)[0]!=d.get('tex'):x=T5.get(d.get('tex'))
        for q,at in(('bumps',29),('shine',33)):
            i=struct.unpack_from('>I',x,at)[0] if x is not None else 0
            if i and row(i) is not None:put(i);d[q]=i
        json.dump(d,open(f'{out}/{f}','w'));open(f'{out}/{f[:-5]}.bin','wb').write(b);n+=1;print(f,d.get('bumps'),d.get('shine'),'normals turned by',turned)
    print(n,'creatures')
main(*sys.argv[1:3])
