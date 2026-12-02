from pathlib import Path
import csv, json, sys, warnings
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.ticker import MultipleLocator, MaxNLocator
from pypdf import PdfReader,PdfWriter
import plot as hep
from fit_voltage import directory, raw
from scan_metrics import score, weighted_score

T={r['v']:r for r in raw if r['trigger_source']=='TLOGIC'}
P={r['v']:r for r in raw if r['trigger_source']=='PTRG'}
V=sorted(T)
F={(v,g,c):f for v,g,c,f in json.loads((directory/'fits.json').read_text())['fits']}
GAINS=('HG','LG')
def config_value(r,name):
    vals=[s.split()[1] for s in r['config'] if s.split()[0].casefold()==name.casefold()]
    if len(vals)!=1: raise ValueError(f'Expected one {name} in run {r["run"]}')
    return vals[0]
profiles={(r['hg'],r['lg'],config_value(r,'TD_CoarseThreshold'),config_value(r,'TriggerLogic'),config_value(r,'MajorityLevel')) for r in raw}
if len(profiles)!=1 or len(P)+len(T)!=len(raw) or not set(T)<=set(P): raise ValueError('Not a single matched fixed-gain scan')
hg,lg,td,logic,majority=profiles.pop()
SETUP=f'HG {hg}, LG {lg} fixed  /  TLOGIC threshold {td} DAC  /  {logic} ≥{majority}'

def usable(f,p):
    return bool(f and f['valid'] and f['nfit']>=40 and p['n']>=100 and p['mu']>0 and p['sigma']>0 and
                not set(f['flags'])&{'invalid','edge','loc_bound'} and f['mpv']>p['mu'] and
                f['variation_hi']-f['variation_lo']<=.15*f['mpv'])
R={}
for v in V:
    T[v]['clip_pc']=[100*c/max(T[v]['n'],1) for c in T[v]['clipEvents']]
    for i,g in enumerate(GAINS):
        for c in range(32):
            p=P[v]['ped'][32*i+c]; f=F.get((v,g,c)); keep=usable(f,p)
            R[v,g,c]=dict(f=f,p=p,keep=keep,mpv=f['mpv'] if keep else np.nan,
                       ratio=f['mpv']/p['mu'] if keep else np.nan,
                       sn=(f['mpv']-p['mu'])/p['sigma'] if keep else np.nan,sigma=p['sigma'])
def values(v,g,key):
    a=np.array([R[v,g,c][key] for c in range(32)]);return a[np.isfinite(a)]
def percentile(a,q):
    return float(np.percentile(a,q)) if len(a) else np.nan
def stats(v):
    return dict(fits=[len(values(v,g,'mpv')) for g in GAINS],
      ratio=[percentile(values(v,g,'ratio'),50) for g in GAINS],
      mpv=[percentile(values(v,g,'mpv'),50) for g in GAINS],
      sigma=[percentile(values(v,g,'sigma'),50) for g in GAINS],
      snr=[percentile(values(v,g,'sn'),50) for g in GAINS],
      score=score(*(values(v,g,'sn') for g in GAINS)))
S={v:stats(v) for v in V}
for v in V:
    p=P[v]
    tail=next(t for t in p['ptrigTail'] if t['threshold']=='100_ADC')['two'][0]
    S[v].update(tail_n=tail,tail_pct=100*tail/p['n'])
    for k in (5,10):
        S[v][f'w{k}']=weighted_score(S[v]['score'],S[v]['tail_pct'],k)
    print(v,T[v]['rate'],T[v]['clip_pc'],S[v])
best_raw=max((v for v in V if np.isfinite(S[v]['score'])),key=lambda v:S[v]['score'])
best={k:max((v for v in V if np.isfinite(S[v][f'w{k}'])),key=lambda v:S[v][f'w{k}']) for k in (5,10)}
print('Best raw',best_raw,'best weighted',best)

if '--stats-only' in sys.argv: sys.exit()
rec=best[10] if sys.argv[2]=='auto' else float(sys.argv[2])
def setup(title,detail=None,size=(11.5,7)):
    fig=plt.figure(figsize=size)
    fig.text(.07,.958,title,fontsize=22,weight='bold',va='top')
    fig.text(.07,.902,'A5202  /  32 channels  /  '+SETUP,fontsize=10.5,va='top',color='#455864')
    if detail: fig.text(.07,.867,detail,fontsize=10.1,va='top',color='#455864')
    return fig
def fmt(x,d=1):
    return f'{x:.{d}f}' if np.isfinite(x) else '—'
def by_gain(x,d=1):return ' / '.join(fmt(y,d) for y in x)
def panel(ax,v,g,key):
    col=hep.cols[g]
    a=np.array([R[v,g,c][key] for c in range(32)])
    ax.scatter(np.arange(32),a,s=20,color=col,marker=hep.marks[g])
    for c in range(32):
        z=R[v,g,c];f=z['f']
        if key=='mpv' and z['keep'] and np.isfinite(f['stat_low']) and np.isfinite(f['stat_high']):
            ax.errorbar(c,a[c],yerr=[[f['stat_low']],[f['stat_high']]],fmt='none',color=col,lw=.8,capsize=1.7)
    ax.set_xlim(-.7,31.7);ax.set_ylim(bottom=0)
    ax.xaxis.set_major_locator(MultipleLocator(4));ax.xaxis.set_minor_locator(MultipleLocator(1))
    ax.tick_params(which='both',top=True,right=True)
def cover(pdf):
    fig=setup('SiPM bias scan' if len(V)==13 else 'SiPM bias scan | Preliminary',f"{len(V)} of 13 complete PTRIG/TLOGIC pairs  •  {V[0]:.1f}–{V[-1]:.1f} V",size=(13.1,7))
    s=S[rec]
    fig.text(.07,.807,f'Best weighted score: {rec:.1f} V',fontsize=16,weight='bold',color='#9b4925')
    fig.text(.07,.766,f"{T[rec]['rate']:.2f} Hz TLOGIC  •  SNR {by_gain(s['snr'],0)} (HG / LG)  •  PTRIG tail {s['tail_pct']:.2f}%",fontsize=11.2)
    ax=fig.add_axes([.07,.295,.86,.377]);ax.axis('off')
    labels=['Bias (V)','Runs P / T','Triggers','Time (s)','Rate (Hz)','MPV (ADC)\nHG / LG','MIP/ped.\nHG / LG','SNR (median)\nHG / LG','Fits\nHG / LG','Ped. σ (ADC)\nHG / LG','Clip %\nHG / LG','PTRIG tail\n% (HG)','Raw score','Weighted\nscore']
    rows=[]
    for v in V:
        t=T[v];s=S[v]
        rows.append([f'{v:.1f}',f"{P[v]['run']} / {t['run']}",f"{t['n']:,}",f"{t['time']:.2f}",fmt(t['rate'],3),by_gain(s['mpv'],0),
                     by_gain(s['ratio']),by_gain(s['snr'],0),by_gain(s['fits'],0),by_gain(s['sigma']),by_gain(t['clip_pc'],1) if t['n'] else '—',fmt(s['tail_pct'],2),fmt(s['score']),fmt(s['w10'])])
    tab=ax.table(cellText=rows,colLabels=labels,cellLoc='center',bbox=[0,0,1,1],colWidths=[.055,.080,.065,.064,.063,.079,.080,.080,.060,.082,.076,.070,.065,.067])
    tab.auto_set_font_size(False);tab.set_fontsize(9.2)
    for (i,j),c in tab.get_celld().items():
        c.set_linewidth(.4);c.set_edgecolor('white');c.set_facecolor('#f1f4f5' if i%2 else 'white')
        if not i: c.set_height(c.get_height()*1.35);c.set_facecolor('#223641');c.set_text_props(color='white',weight='bold',fontsize=8.5)
        elif V[i-1]==rec: c.set_facecolor('#f7dfd0');c.set_text_props(weight='bold')
    fig.text(.07,.242,'SNR = (MIP peak − pedestal mean) / pedestal σ.   Score = geometric mean of HG and LG 25th-percentile SNR.',fontsize=9.4,color='#455864')
    fig.text(.07,.216,'Tail = % of PTRIG samples with ≥2 HG channels above pedestal +100 ADC.  Weighted score = raw score / (1 + tail % / 10).',fontsize=9.4,color='#455864')
    missing=', '.join(str(c) for c in range(32) if not any(R[rec,g,c]['keep'] for g in GAINS))
    if missing: fig.text(.07,.190,f'No reliable MIP peak at selected bias: Ch {missing}',fontsize=9.4,color='#455864')
    print('SNR at selected bias:',by_gain(S[rec]['snr'],1))
    pdf.savefig(fig);plt.close(fig)
def trends(pdf):
    fig=setup('MIP peaks and separation vs. bias','Points: usable channels. Lines: channel median. Shaded band: middle 50%.')
    axs=fig.subplots(2,2)
    fig.subplots_adjust(left=.085,right=.97,bottom=.10,top=.81,hspace=.35,wspace=.26)
    for ax,key,lab in zip(axs.flat,['mpv','ratio','sn','weighted'],['MIP peak (ADC counts)','MIP peak / pedestal mean','(MIP peak − pedestal mean) / σ','Score']):
        if key=='weighted':
            for key_i,name,col in [('score','Raw','#4d6069'),('w10','Weighted: 10%','#a34a24'),('w5','Weighted: 5%','#226781')]:
                ax.plot(V,[S[v][key_i] for v in V],'o-',color=col,label=name,ms=4)
        for i,g in enumerate(GAINS if key!='weighted' else []):
            col=hep.cols[g]
            if key=='clip':
                ax.plot(V,[T[v]['clip_pc'][i] if T[v]['n'] else np.nan for v in V],hep.marks[g]+'-',color=col,label=g,ms=4)
            else:
                qs=[]
                for v in V:
                    y=values(v,g,key)
                    ax.scatter(v+(i-.5)*.08+np.linspace(-.031,.031,len(y)),y,color=col,s=9,alpha=.31)
                    qs.append([percentile(y,q) for q in [25,50,75]])
                lo,mid,hi=np.asarray(qs).T
                ax.fill_between(V,lo,hi,color=col,alpha=.13)
                ax.plot(V,mid,hep.marks[g]+'-',color=col,label=g,ms=4)
        ax.axvline(rec,color='#a34a24',ls=':',alpha=.65)
        ax.set(xlim=(min(P)-.2,max(P)+.2),ylim=(0,None),ylabel=lab)
        ax.xaxis.set_major_locator(MultipleLocator(1)); ax.xaxis.set_minor_locator(MultipleLocator(.5))
        ax.tick_params(which='both',top=True,right=True); ax.legend(frameon=False,fontsize=9)
    for ax in axs[1]:ax.set_xlabel('SiPM bias setpoint (V)')
    pdf.savefig(fig);plt.close(fig)
def channels(pdf):
    t=T[rec]
    fig=setup(f'{rec:.1f} V | Per-channel MIP and pedestal',f"PTRIG {P[rec]['run']}  /  TLOGIC {t['run']}  /  {t['n']:,} triggers  /  {t['rate']:.2f} Hz  /  {t['time']:.2f} s")
    axs=fig.subplots(3,2,sharex=True)
    fig.subplots_adjust(left=.09,right=.965,bottom=.08,top=.79,hspace=.34,wspace=.25)
    for i,g in enumerate(GAINS):
        axs[0,i].set_title(('High gain' if i==0 else 'Low gain')+f"  ({S[rec]['fits'][i]}/32 usable fits)",color=hep.cols[g],weight='bold',loc='left')
        for a,k,l in zip(axs[:,i],['mpv','sn','sigma'],['MIP peak (ADC counts)','(MIP peak − pedestal) / σ','Pedestal σ (ADC counts)']):
            panel(a,rec,g,k);a.set_ylabel(l)
        axs[-1,i].set_xlabel('CAEN channel')
    pdf.savefig(fig);plt.close(fig)
def spectra(pdf,g,v):
    i=GAINS.index(g); t=T[v]; col=hep.cols[g]
    fig=setup(f'{v:.1f} V | TLOGIC {g} spectra',f"Run {t['run']}  /  {t['n']:,} triggers  /  {t['rate']:.3f} Hz  /  64 ADC counts per bin  /  Fits exclude detected clipping")
    ax=fig.subplots(4,8,sharex=True);fig.subplots_adjust(left=.072,right=.98,bottom=.09,top=.81,wspace=.36,hspace=.52)
    for c,a in enumerate(ax.flat):
        j=i*32+c; y=np.array(t['hist'][j]); z=R[v,g,c]; f=z['f']
        limit=t['plateau'][j] or 8191
        y[limit//64]+=t['clip'][j]
        assert y.sum()==t['n'], (v,g,c,y.sum(),t['n'])
        a.stairs(y,np.arange(129)*64,color=col,lw=.8)
        if z['keep']:
            a.plot(f['curve_x'],f['curve_y'],color='#b54b25',lw=1.)
            a.axvline(f['mpv'],color='#b54b25',lw=.8,ls=':')
        if t['n']:
            a.set(yscale='log',ylim=(.8,max(4,max(y)*2.5)),xlim=(0,8192))
        else:
            a.set(ylim=(0,1),xlim=(0,8192),yticks=[0,1])
        a.set_title(f'Ch {c:02d}',loc='left',fontsize=8,pad=2,color='#a34a24' if v in T and not any(R[v,gain,c]['keep'] for gain in GAINS) else '#223641')
        a.tick_params(labelsize=6,length=2,pad=1)
        a.set_xticks([0,4000,8000],labels=['0','4k','8k'])
    fig.supxlabel('Pulse height (ADC counts)',fontsize=10,y=.025)
    fig.supylabel('Entries per bin',fontsize=10,x=.017)
    pdf.savefig(fig);plt.close(fig)
def ped_spectra(pdf,g,v):
    i=GAINS.index(g); p=P[v]; col=hep.cols[g]
    fig=setup(f'{v:.1f} V | PTRIG {g} spectra',f"Run {p['run']}  /  {p['n']:,} samples  /  Periodic 55 ms, no threshold gate  /  Rightmost bin includes ADC ≥256")
    ax=fig.subplots(4,8,sharex=True);fig.subplots_adjust(left=.072,right=.98,bottom=.09,top=.81,wspace=.36,hspace=.52)
    from scipy.stats import norm
    from scipy.special import ndtr
    for c,a in enumerate(ax.flat):
        j=i*32+c;y=np.asarray(p['ptrigHist'][j]); z=p['ped'][j]
        assert y.sum()==p['n']
        a.stairs(y,np.arange(258)-.5,color=col,lw=.8)
        x=np.arange(128)
        if z['sigma']>0:
            mu,sd=z['mu'],z['sigma'];xx=x[np.abs(x-mu)<=4*sd];frac=ndtr(4)-ndtr(-4)
            a.plot(xx,z['n']*norm.pdf(xx,mu,sd)/frac,color='#b54b25',lw=.9)
        a.set(yscale='log',ylim=(.8,max(4,max(y)*2.5)),xlim=(0,258))
        a.set_title(f'Ch {c:02d}',loc='left',fontsize=8,pad=2,color='#a34a24' if v in T and not any(R[v,gain,c]['keep'] for gain in GAINS) else '#223641')
        a.tick_params(labelsize=6,length=2,pad=1); a.set_xticks([0,64,128,256])
    fig.supxlabel('Pulse height (ADC counts)',fontsize=10,y=.025)
    fig.supylabel('Entries per ADC count',fontsize=10,x=.017)
    pdf.savefig(fig);plt.close(fig)
def tails(pdf):
    fig=setup('PTRIG pulses above the pedestal','PTRIG: 55 ms, ungated  /  Sample occupancy')
    axs=fig.subplots(2,2)
    fig.subplots_adjust(left=.085,right=.97,bottom=.12,top=.79,hspace=.37,wspace=.24)
    vv=sorted(P)
    for ax,th,which in zip(axs.flat,['10_sigma','10_sigma','100_ADC','100_ADC'],['one','two','one','two']):
        for i,g in enumerate(GAINS):
            ys=[100*next(t for t in P[v]['ptrigTail'] if t['threshold']==th)[which][i]/P[v]['n'] for v in vv]
            ax.plot(vv,ys,hep.marks[g]+'-',color=hep.cols[g],label=g,ms=4)
        ax.set(xlim=(min(P)-.2,max(P)+.2),ylim=(0,None),ylabel='PTRIG samples (%)')
        ax.set_title(('≥1 channel' if which=='one' else '≥2 channels')+' above pedestal + '+('10σ' if th=='10_sigma' else '100 ADC'),loc='left',fontsize=11)
        ax.xaxis.set_major_locator(MultipleLocator(1));ax.xaxis.set_minor_locator(MultipleLocator(.5));ax.legend(frameon=False,fontsize=9)
        ax.axvline(rec,color='#a34a24',ls=':',alpha=.65)
    for ax in axs[1]:ax.set_xlabel('SiPM bias setpoint (V)')
    pdf.savefig(fig);plt.close(fig)
if "--cover-only" in sys.argv:
    with PdfPages(directory/"fixed_cover.pdf") as pdf: cover(pdf)
    sys.exit()
done=len(V)==13
out=directory/('A5202_32ch_Bias_Scan_Full_Spectra.pdf' if done else 'SiPM_Bias_Scan_Preliminary_Weighted.pdf')
from contextlib import nullcontext
reuse=directory/'reuse_spectra.pdf'
if reuse.is_file(): import fitz
cached={}
with (fitz.open(reuse) if reuse.is_file() else nullcontext()) as old:
    if old:
        for i in range(6,len(old)):
            lines=old[i].get_text().splitlines()
            title=next((l for l in lines if '| PTRIG ' in l or '| TLOGIC ' in l), '')
            run=next((l.split()[1] for l in lines if l.startswith('Run ')), '')
            cached[title.strip(),run]=i
    with PdfPages(directory/'analysis.pdf') as pdf:
        cover(pdf);trends(pdf);tails(pdf);channels(pdf)
    w=PdfWriter()
    a=PdfReader(directory/'analysis.pdf')
    w.add_page(a.pages[0])
    for k in ['pedestal_width_vs_bias','tlogic_rate_vs_bias']:w.append(directory/(k+'.pdf'),import_outline=False)
    for pg in a.pages[1:]:w.add_page(pg)
    for i,t in enumerate(['Summary','Pedestal width','TLOGIC rate','MIP separation and scores','PTRIG tails','Selected bias: per-channel metrics']):w.add_outline_item(t,i)
    parent=w.add_outline_item('Spectra by bias voltage',6)
    source=PdfReader(reuse) if old else None
    tmp=directory/'new_spectrum.pdf'
    for v in sorted(P):
        b=w.add_outline_item(f'{v:.1f} V',len(w.pages),parent=parent)
        for m in ['PTRIG']+(['TLOGIC'] if v in T else []):
            for g in GAINS:
                run=(P if m=='PTRIG' else T)[v]['run']
                name=f'{v:.1f} V | {m} {g} spectra'
                ix=cached.get((name,str(run)))
                start=len(w.pages)
                if ix is not None: w.add_page(source.pages[ix])
                else:
                    with PdfPages(tmp) as pdf:(ped_spectra if m=='PTRIG' else spectra)(pdf,g,v)
                    w.add_page(PdfReader(tmp).pages[0])
                w.add_outline_item(m+' '+g,start,parent=b)
        print('Rendered',v,flush=True)
w.add_metadata({'/Title':'A5202 32-channel SiPM bias scan: all spectra'})
with out.open('wb') as f:w.write(f)
print(out)
