"""The models that ESO itself hangs on a model, beside its particles: the blue pool in the gate to Coldharbour, rocks that float before it.
A model's record (49) names a set (66), the set an effect (27) for the state "nobody does anything to it", and the steps of kind 2 in it are records of
table 28: the point on the model, how far from it, how big, which model, and how it is turned. Where the numbers stand in such a record was read off the
15,594 there are: whole degrees, most of all 90 and 180, can only be the turn. Settings for how it comes, goes and glows over time are not read yet."""
import sys,os,struct
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import export_world as W,effects as E
import numpy as np
u=E.u;M=S=T=K=None
def parts(model):
    """[(model, place, turn in degrees: heading, pitch, roll; size)]"""
    global M,S,T,K
    if M is None:M,S,T,K=(W.table(t) for t in(49,66,27,28))
    b=M.get(model);R=[]
    if not b:return R
    for o in(33,37,41,45):
        s=S.get(u(b,o)) if len(b)>=o+4 else None
        x=T.get({u(s,29+9*k):u(s,33+9*k) for k in range(min(u(s,25),12))}.get(1)) if s else None
        if not x:continue
        at=None
        for kind,j,_,_,_ in E.steps({0:{0:b'\0'*100+(1).to_bytes(4,'big')},27:{1:x}},0):
            r=K.get(j) if kind==2 else None
            if not r:continue
            n=int.from_bytes(r[80:82],'big');o2=82+n;f=lambda k:struct.unpack_from('<f',r,o2+k)[0]
            if n>60 or len(r)<o2+80:continue
            what=u(r,o2+19);name=r[82:o2].decode('latin1').strip('\0').lower()
            if what<20000 or W.row(what) is None:continue
            if at is None:
                at={}
                for mo in W.GR2(W.decode(W.row(model))).root.get('Models') or []:
                    at|={b['Name'].lower():np.linalg.inv(np.array(b['InverseWorldTransform'],float).reshape(4,4))[3,:3] for b in(mo.get('Skeleton') or {}).get('Bones') or []}
            p=at.get(name,at.get('fx_com',np.zeros(3)))
            R.append((what,[round(float(v),3) for v in p+np.array([f(-1),f(3),f(7)])],[round(f(k),2) for k in(67,71,75)],round(f(11),3)))
        if R:break
    return R
if __name__=='__main__':
    for a in map(int,sys.argv[2:]):print(a,parts(a))
