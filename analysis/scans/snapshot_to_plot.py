import base64,gzip,json,sys
from pathlib import Path
p=Path(sys.argv[1]); a=[m for z in (p/'reduced.b64').read_text().split() for m in json.loads(gzip.decompress(base64.b64decode(z)))]
assert len(a)==len({r['run'] for r in a})
thresholds={tuple(s.split()[1:2]) for r in a for s in r['config'] if s.split()[0]=='TD_CoarseThreshold'}
if len(thresholds)!=1: raise ValueError('expected a single TLOGIC threshold')
threshold=thresholds.pop()[0]
(p/'data.json').write_text(json.dumps({'threshold':threshold,'ptrig':[{'v':r['v'],'run':r['run'],'sig':[s['sigma'] if s['n']>=100 and s['sigma']>0 else None for s in r['ped']]} for r in sorted(a,key=lambda r:r['v']) if r['trigger_source']=='PTRG'],'tlogic':[{'bias_setpoint_v':r['v'],'run':r['run'],'native_elapsed_s':r['time'],'saved_complete_triggers':r['n'],'native_tlogic_hz':r['n']/r['time']} for r in a if r['trigger_source']=='TLOGIC']}))
