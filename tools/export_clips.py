"""Extra animations every person can use.  usage: export_clips.py OUTDIR name=animation_file[:loop] ...
name=A+B+C@0.6 joins several files, here only the first 0.6 s of the last one. A^ is only the final pose of A.
Writes extra.json/.bin beside the people: the plain male skeleton's bones and the clips. The client adds
them to the shared clip set of each skeleton. With +add before the first name, clips already there are kept.
Only the first four bones (root to hips) carry positions."""
import sys,json
_a=sys.argv[1:];sys.argv=['x','0','x'];import os
exec(open(os.path.dirname(os.path.abspath(__file__))+'/export_world.py').read().split("if __name__")[0])
from creature import *
out=_a[0];B=skeleton(decode(row(127351)));blob=bytearray();CL=[]
if _a[1:2]==['+add']:
    names={q.split('=')[0] for q in _a[2:]};old=open(out+'/extra.bin','rb').read();size=len(B)*28
    for c in json.load(open(out+'/extra.json'))['clips']:
        if c['name'] not in names:o=len(blob);blob+=old[c['off']:c['off']+c['n']*size];CL.append(dict(c,off=o))
    del _a[1]
def load(spec):
    """one or several files joined end to end"""
    parts=[]
    for q in spec.split('+'):
        i,_,cut=q.partition('@');c=clip(decode(row(int(i.rstrip('^')))),B)
        if i.endswith('^'):c['P'],c['Q']=c['P'][[-1,-1]],c['Q'][[-1,-1]];c['n'],c['dur']=2,1.0
        if cut:n=max(2,int(float(cut)/c['dur']*(c['n']-1))+1);c['P'],c['Q']=c['P'][:n],c['Q'][:n];c['dur']*=(n-1)/(c['n']-1);c['n']=n
        parts.append(c)
    c=parts[0]
    if len(parts)>1:c=dict(c,name='+'.join(q['name'] for q in parts),dur=sum(q['dur'] for q in parts),n=sum(q['n'] for q in parts),P=np.concatenate([q['P'] for q in parts]),Q=np.concatenate([q['Q'] for q in parts]))
    return c
for s in _a[1:]:
    n,i=s.split('=');loop=i.endswith(':loop');c=load(i.replace(':loop',''));go=in_place(c,B,loop)
    o=len(blob);blob+=np.concatenate([c['P'],c['Q']],2).astype('<f4').tobytes();CL.append(dict(name=n,travel=round(go,3),off=o,n=c['n'],dur=c['dur'],loop=loop));print(n,c['name'][:60],round(c['dur'],2),'err',round(c['err'],4),'travel',round(go,2))
json.dump(dict(bones=[dict(name=b['name'],pos=b['pos'],rot=b['rot']) for b in B],clips=CL),open(out+'/extra.json','w'),default=float);open(out+'/extra.bin','wb').write(blob)
