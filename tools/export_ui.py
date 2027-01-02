"""Copy ESO's interface from your own install into the client's private cache: art, fonts, layouts and English strings.
usage: export_ui.py OUTDIR            needs the game folder ($ESO_GAME, default the Steam one) and $OOZ_LIB like the other tools
Nothing it writes belongs in the repository.

game.mnf is laid out like the depot's eso.mnf. Every file inside starts with a signature: 4 zero bytes, u32 length and key,
u32 length and signature, then the content. The file whose content starts with ZOSFT holds the names: after its last
compressed block (16-byte rows: u32 file number, u32 name offset, u64 hash) come the names themselves.

OUT/art/..., OUT/fonts/*.otf, OUT/layout/N.json (one tree per layout file), OUT/index.json:
  {"controls": {name: N}, "fonts": {name: "FACE|size|effect"}, "strings": {constant: value}, "text": {SI_NAME: words}}"""
import sys,os,re,json,struct,zlib,ctypes
import numpy as np
import xml.etree.ElementTree as ET
GAME=os.environ.get('ESO_GAME',os.path.expanduser('~/mnt/The Elder Scrolls Online/game/client'));OOZ=ctypes.CDLL(os.environ.get('OOZ_LIB','/tmp/libooz.so')).Ooz_Decompress
SKIP=('antiquities','antiquitydigging','vengeance','scrying','tamrieltomes','tribute','housing','tradinghouse','market','armory','adventurezone','crowncrates','rumors','promotionalevent')
def index(path):
    b=open(path,'rb').read();n,=struct.unpack_from('<I',b,6);p=10+2*n;_,ds=struct.unpack_from('<HI',b,p);p+=6;e=p+ds
    while p<e:
        t,=struct.unpack_from('>H',b,p)
        if t==0:
            p+=4
            for _ in range(2):p+=4+struct.unpack_from('>I',b,p)[0]
            continue
        c=struct.unpack_from('>III',b,p+6);p+=18
        if not any(c):continue
        s=[]
        for _ in range(3):u,z=struct.unpack_from('>II',b,p);s.append(zlib.decompress(b[p+8:p+8+z]));p+=8+z
        break
    s0=np.frombuffer(s[0],'<u4');a=np.sort(s0[(s0>>30)==2]&0x3fffffff)
    return np.frombuffer(s[1],'<u8')[a],np.frombuffer(s[2],np.dtype([('usz','<u4'),('csz','<u4'),('hash','<u4'),('off','<u4'),('arc','<u2'),('comp','<u2')]))[a]
def rgba(b):
    # blue-green-red pictures become red-green-blue ones, which Godot loads as they are
    if b[:4]!=b'DDS ' or struct.unpack_from('<I',b,84)[0] or struct.unpack_from('<I',b,88)[0]!=32 or struct.unpack_from('<I',b,92)[0]!=0xff0000:return b
    a=np.frombuffer(b,'u1',len(b)//4*4).copy();q=a[128:].reshape(-1,4);q[:,[0,2]]=q[:,[2,0]];a[92:104]=np.frombuffer(struct.pack('<3I',0xff,0xff00,0xff0000),'u1');return a.tobytes()
F={}
def content(r):
    a=int(r['arc']);F.setdefault(a,open(f'{GAME}/game{a:04d}.dat','rb'));F[a].seek(int(r['off']));b=F[a].read(int(r['csz']));u=int(r['usz'])
    if r['comp']==1:b=zlib.decompress(b)
    elif r['comp']:
        o=ctypes.create_string_buffer(u+512)
        if OOZ(b,ctypes.c_int(len(b)),o,ctypes.c_size_t(u),*[ctypes.c_size_t(0)]*10)!=u:raise ValueError('damaged file')
        b=ctypes.string_at(o,u)
    if b[:4]==b'\0\0\0\0':n,=struct.unpack_from('>I',b,4);m,=struct.unpack_from('>I',b,8+n);b=b[12+n+m:]
    return b
def names(k,r):
    i=next(i for i in range(len(k)-1,-1,-1) if int(k[i])>>32==0x80000001 );d=content(r[i]);assert d[:5]==b'ZOSFT';p=0;last=None
    while True:
        j=d.find(b'\x78\x9c',p)
        if j<0:break
        o=zlib.decompressobj()
        try:x=o.decompress(d[j:]);p=len(d)-len(o.unused_data);last=x
        except zlib.error:p=j+2
    t=np.frombuffer(last,np.dtype([('i','<u4'),('o','<u4'),('h','<u8')]));j=d.index(b'/esoui/',p);K={int(x)&0xffffffff:n for n,x in enumerate(k) if int(x)>>32==0x80000000};N={}
    for q in t:
        a=j+int(q['o'])
        if int(q['i']) in K:N[d[a:d.index(b'\0',a)].decode().lower()]=K[int(q['i'])]
    return N
def tree(e):
    d={'tag':e.tag}
    if e.attrib:d['a']=dict(e.attrib)
    if (e.text or '').strip() and not e.tag.startswith('On'):d['t']=e.text.strip()
    k=[tree(c) for c in e if isinstance(c.tag,str) and not c.tag.startswith('On')]
    if k:d['k']=k
    return d
def wording():
    """What the English game really says: the texts beside the interface's code are only the programmers' first words, two files of the main
    archive replace them ("Buttocks Size" -> "Posterior Dimensions"). The one for the menus before the game counts where the other is silent."""
    import runpy,sys as _s;a=_s.argv;_s.argv=['x','0','x'];M=runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)),'export_map.py'));_s.argv=a;F=M['files']();T={}
    for f in('/esoui/lang/en_pregame.lua','/esoui/lang/en_client.lua'):
        for k,v in re.findall(r'SAS\((SI_[A-Z0-9_]+), "((?:[^"\\]|\\.)*)", *\d+\)',M['decode'](M['row'](F[f])).decode('utf8','replace')):T[k]=v.replace('\\n','\n').replace('\\"','"')
    return T
def main(out):
    k,r=index(GAME+'/game.mnf');N=names(k,r);I=dict(controls={},fonts={},strings={},text={},numbers={});n=art=0;bad=[]
    for d in('art','fonts','layout'):os.makedirs(f'{out}/{d}',exist_ok=True)
    for f,i in sorted(N.items()):
        if f.startswith('/esoui/') and f.endswith(('.lua','.xml','.txt')) and not f.startswith('/esoui/pregame/'):  # the interface's own code, for addons.gd
            os.makedirs(os.path.dirname(out+'/code'+f),exist_ok=True);open(out+'/code'+f,'wb').write(content(r[i]))
        if f.startswith('/esoui/art/') and f.endswith('.dds'):
            rel=f[len('/esoui/art/'):]
            if rel.split('/')[0] in SKIP or '/gamepad/' in f or os.path.basename(f).startswith(('jp_','zh_')):continue
            os.makedirs(os.path.dirname(f'{out}/art/{rel}'),exist_ok=True);open(f'{out}/art/{rel}','wb').write(rgba(content(r[i])));art+=1
        elif f.startswith('/esoui/common/fonts/') and f.endswith(('.otf','.ttf')) and not re.search('myo|myi|fwnt|fwud|kafu|consola|cyrillic',f):open(f'{out}/fonts/{os.path.basename(f)}','wb').write(content(r[i]))
        elif f.endswith('.xml') and '/gamepad/' not in f and 'libraries/' not in f or f.startswith('/esoui/libraries/') and f.endswith('.xml') and 'gamepad' not in f:
            s=content(r[i]).decode('utf8','replace').lstrip('\ufeff')
            try:root=ET.fromstring(s)
            except ET.ParseError as e:bad.append((f,str(e)));continue
            t=tree(root);t['file']=f;json.dump(t,open(f'{out}/layout/{n}.json','w'),separators=(',',':'))
            for sec in root:
                for c in ([sec] if sec.tag in('Font','String') else sec):
                    a=c.attrib
                    if c.tag=='Font':I['fonts'][a['name']]=a['font']
                    elif c.tag=='String' and 'value' in a:I['strings'][a['name']]=a['value']
                    elif sec.tag=='Controls' and 'name' in a and isinstance(c.tag,str):I['controls'][a['name']]=n
            n+=1
        elif f.endswith('.lua') and 'gamepad' not in f:
            s=content(r[i]).decode('utf8','replace')
            for a,b in re.findall(r'(?:ZO_CreateStringId\(\s*"|\[?)(SI_[A-Z0-9_]+)(?:"\s*,|\]?\s*=)\s*"((?:[^"\\]|\\.)*)"',s):I['text'].setdefault(a,b.replace('\\n','\n').replace('\\"','"'))
            for b,a in re.findall(r'"((?:[^"\\\n]|\\.)*)",?\s*--\s*(SI_[A-Z0-9_]+)',s):I['text'].setdefault(a,b.replace('\\n','\n').replace('\\"','"'))
            for a,b in re.findall(r'^((?:ZO_)?[A-Z][A-Z0-9_]+) *= *(-?[0-9.]+) *$',s,re.M):I['numbers'].setdefault(a,float(b))
    I['text'].update(wording());json.dump(I,open(out+'/index.json','w'));print(art,'images,',n,'layouts,',len(I['controls']),'controls,',len(I['fonts']),'fonts,',len(I['strings']),'constants,',len(I['text']),'texts,',len(I['numbers']),'sizes');print('unreadable',bad)
if __name__=='__main__':main(sys.argv[1])
