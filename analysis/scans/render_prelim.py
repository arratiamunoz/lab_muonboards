import json,sys
from pathlib import Path
import numpy as np
from scipy.stats import chi2
from pedestal_vs_bias import render,hep,plt,MultipleLocator,MaxNLocator
p=Path(sys.argv[1]); s=json.loads(p.read_text()); out=p.parent
rows=[]
for r in s['ptrig']:
    assert len(r['sig'])==64
    for i,y in enumerate(r['sig']):
        rows.append([r['v'],r['run'],'HG' if i<32 else 'LG',i%32,np.nan,np.nan if y is None else y,'',1092])
render(rows,out,False,f"PTRIG: 55 ms, no threshold gate  •  Paired TLOGIC threshold: {s['threshold']} DAC")
a=sorted(s['tlogic'],key=lambda r:r['bias_setpoint_v'])
v=np.array([r['bias_setpoint_v'] for r in a])
n=np.array([r['saved_complete_triggers'] for r in a])
t=np.array([r['native_elapsed_s'] for r in a])
y=n/t
assert np.allclose(y,[r['native_tlogic_hz'] for r in a])
lo,hi=hep.garwood(n); lo,toph=lo/t,hi/t
fig,ax=plt.subplots(figsize=(9.4,5.3))
fig.subplots_adjust(left=.11,right=.96,bottom=.16,top=.72)
ax.errorbar(v,y,yerr=[y-lo,toph-y],fmt='o',lw=1.25,capsize=3,color=hep.cols['HG'],zorder=3,clip_on=False)
ax.plot(v,y,color=hep.cols['HG'],lw=.85,alpha=.5,zorder=2)
ax.set(xlabel='SiPM bias setpoint (V)', ylabel='TLOGIC trigger rate (Hz)',xlim=(min(v)-.2,max(v)+.2),ylim=(0,max(y)*1.17))
ax.tick_params(which='both',top=True,right=True)
ax.xaxis.set_major_locator(MultipleLocator(1));ax.xaxis.set_minor_locator(MultipleLocator(.5));ax.yaxis.set_major_locator(MaxNLocator(6))
fig.text(.11,.947,'TLOGIC trigger rate vs. SiPM bias',fontsize=21,weight='bold',va='top')
coverage = '13 of 13 points' if len(v) == 13 else f'Preliminary: {len(v)} of 13 points'
fig.text(.11,.877,f'A5202   /   32 channels   /   {coverage}',fontsize=10,color='#465963',va='top')
fig.text(.11,.829,f"Timing threshold: {s['threshold']} DAC",fontsize=9.7,color='#465963',va='top')
fig.text(.11,.781,'Complete triggers ÷ acquisition time  •  68% Poisson intervals',fontsize=10,color='#465963',va='top')
hep.save(fig,out/'tlogic_rate_vs_bias')
for r in s['ptrig']:
    print(r['v'],*[round(np.nanmedian(np.array(x,dtype=float)),3) for x in (r['sig'][:32],r['sig'][32:])])
print('last rate',v[-1],y[-1])

