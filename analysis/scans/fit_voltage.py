from pathlib import Path
import base64,gzip,json,sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from refine import estimate_peak
directory=Path(sys.argv[1])
raw=[m for z in (directory/'reduced.b64').read_text().split() for m in json.loads(gzip.decompress(base64.b64decode(z)))]
def job(z):
    v,g,c,h=z
    f=estimate_peak(g,np.array(h)) if sum(h[8:])>=20 else None
    if f:
        f={k:f[k] for k in ('mpv','stat_low','stat_high','variation_lo','variation_hi','nfit','model','flags','valid','accurate','pval','lo','hi','curve_x','curve_y')}
    return (v,g,c,f)
if __name__=='__main__':
    old={}
    p=directory/'fits.json'
    if p.exists():
        cached=json.loads(p.read_text())
        if cached.get('sha256_by_run')=={str(r['run']):r['sha256'] for r in raw}:
            old={(v,g,c):f for v,g,c,f in cached['fits']}
    t=[(m['v'],g,c,m['hist'][i*32+c]) for m in raw if m['trigger_source']=='TLOGIC' for i,g in enumerate(('HG','LG')) for c in range(32) if (m['v'],g,c) not in old]
    with ProcessPoolExecutor(max_workers=6) as w:
        for i,(v,g,c,f) in enumerate(w.map(job,t,chunksize=1)):
            old[v,g,c]=f
            if (i+1)%32==0: print(i+1,'/',len(t), flush=True)
    p.write_text(json.dumps({'sha256_by_run':{str(r['run']):r['sha256'] for r in raw},'fits':[[*k,f] for k,f in old.items()]}))
