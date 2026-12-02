"""Reproduce fixed-voltage gain scans from archived dual-gain ADC pairs."""
from pathlib import Path
import argparse, csv, json, zipfile, os
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from scan_metrics import core, score, tail_count, weighted_score
from pypdf import PdfWriter
import adc_mip,plot
from refine import estimate_peak
from matplotlib.backends.backend_pdf import PdfPages
import matplotlib.pyplot as plt
def fit_job(t):
    k,h=t
    return k,estimate_peak(k[0],h)
def data(archives):
    pairs={}
    for f in sorted(archives):
        with zipfile.ZipFile(f) as z:
            for m in json.loads(z.read('manifest.json'))['metadata']:
                k=m['pair_index']; mode=m['trigger_source']
                if mode in pairs.setdefault(k,{}): raise ValueError('Duplicate pair')
                a=np.frombuffer(z.read(f"run{m['run']}.adc.i16le"),dtype='<i2').reshape(-1,64,2)
                assert a.shape[0]==m['saved_complete_triggers'] and np.all((a>=0)&(a<8192))
                pairs[k][mode]=(m,a)
    if not pairs or any(set(v)!={'PTRG','TLOGIC'} for v in pairs.values()):
        raise ValueError('Supply complete PTRIG/TLOGIC archive pairs')
    return dict(sorted(pairs.items()))
def charts(k,p,worker,args,rail,active_rail):
    m,a=p['TLOGIC']; q,b=p['PTRG']; a=a[:,:32]; b=b[:,:32]
    out=args.out/f"pair-{k:02d}";out.mkdir(parents=True,exist_ok=True)
    if any(q[a] != m[a] for a in ('hg_gain','lg_gain')):
        raise ValueError('Gains differ within the pair')
    rate=adc_mip.run_metadata_label(m['native_elapsed_s'],m['saved_complete_triggers'])
    setup=f'{args.bias_v:g} V | TLOGIC threshold {args.td_threshold} DAC, {args.logic} ≥{args.multiplicity}'
    rate+='  /  '+setup
    heading=f"Run {m['run']} · HG {m['hg_gain']} / LG {m['lg_gain']}"
    fits={}
    h=np.array([[np.bincount(a[:,j,g]//64,minlength=128) for j in range(32)] for g in range(2)])
    for key,f in worker.map(fit_job,[((gain,j),h[g,j]) for g,gain in enumerate(('HG','LG')) for j in range(32)],chunksize=1):
        fits[key]=f
    ped=np.full((32,2),np.nan); noise=ped.copy()
    for j in range(32):
        for g in range(2):
            mu, sigma, count=core(b[:,j,g])
            if count>=100: ped[j,g],noise[j,g]=mu,sigma
    snr_by={g:[] for g in ('HG','LG')}
    ratio_by={g:[] for g in ('HG','LG')}
    for block in range(2):
        start=16*block
        directory=out/f"ch{start:02d}-{start+15:02d}";directory.mkdir(exist_ok=True)
        fs={f'{gain}{j:02d}':fits[gain,j+start] for gain in ('HG','LG') for j in range(16)}
        # Keep GitHub's 16-panel layout; translate channel labels to physical channel IDs.
        src=Path(plot.__file__).read_text(encoding='utf-8')
        if start:
            src=src.replace('ch=np.arange(16)','ch=np.arange(16)+16')
            src=src.replace('{gain}{j:02d}','{gain}{j-16:02d}').replace('(-.72,15.72)','(15.28,31.72)')
            src=src.replace("f'Ch {j:02d}'","f'Ch {j+16:02d}'")
        scope={};exec(compile(src,'GitHub plot.py (channel labels only)','exec'),scope)
        scope['plot_mpv'](fs,directory,heading,rate)
        scope['plot_spectra'](h[:,start:start+16],directory,heading,rate,f'CAEN channels {start}–{start+15}',65,fs)
        adc_mip.write_fit_table(directory/'mip_fit_results.csv',fs)
        if start:
            path=directory/'mip_fit_results.csv'
            with path.open() as io: rows=list(csv.reader(io))
            for row in rows[1:]: row[1]=str(int(row[1])+16)
            with path.open('w',newline='') as io: csv.writer(io).writerows(rows)
    with (out/'channel_signal_noise.csv').open('w',newline='') as fh:
        w=csv.writer(fh);w.writerow(['Gain','Channel','MPV_ADC','MPV_stat_minus_ADC','MPV_stat_plus_ADC','MPV_window_min_ADC','MPV_window_max_ADC','PTRIG_ped_ADC','PTRIG_noise_sigma_ADC','Signal_to_noise','Fit_diagnostics'])
        fig,axs=plt.subplots(2,2,figsize=(12,7.4),sharex=True)
        fig.subplots_adjust(left=.085,right=.975,bottom=.10,top=.79,hspace=.34,wspace=.25)
        for g,gain in enumerate(('LG','HG')):
            col=plot.cols[gain]; gi=1-g
            for j in range(32):
                f=fits[gain,j]; mu=ped[j,gi]; sigma=noise[j,gi]
                if np.isfinite(sigma) and sigma>0:
                    axs[1,g].plot(j,sigma,plot.marks[gain],color=col,ms=4)
                snr=(f['mpv']-mu)/sigma if f is not None and sigma>0 else float('nan')
                if np.isfinite(snr):
                    e=np.array([f['stat_low'],f['stat_high']])/sigma
                    ax=axs[0,g];ax.vlines(j,(f['variation_lo']-mu)/sigma,(f['variation_hi']-mu)/sigma,color='#84929A',lw=1.1)
                    ax.plot(j,snr,plot.marks[gain],color=col,ms=4)
                    if np.all(np.isfinite(e)&(e>0)):ax.errorbar(j,snr,yerr=e[:,None],fmt='none',color=col,capsize=2,lw=.9)
                if np.isfinite(snr) and snr>0 and mu>0 and not set(f['flags'])&{'edge','loc_bound','invalid'}:
                    snr_by[gain].append(snr); ratio_by[gain].append(f['mpv']/mu)
                w.writerow([gain,j,*([f[x] for x in ('mpv','stat_low','stat_high','variation_lo','variation_hi')] if f else ['']*5),mu,sigma,snr,'; '.join(f['flags']) if f else 'No finite fit'])
            axs[0,g].set_title('Low gain' if not g else 'High gain',loc='left',color=col,fontweight='bold')
            for ax,lab in zip(axs[:,g],['Signal / noise','Pedestal noise σ (ADC codes)']):
                ax.set_ylabel(lab);ax.set_xlim(-.75,31.75);ax.set_ylim(bottom=0)
                ax.xaxis.set_major_locator(plot.MultipleLocator(4));ax.xaxis.set_minor_locator(plot.MultipleLocator(1))
                ax.tick_params(which='both',top=True,right=True)
            axs[1,g].set_xlabel('CAEN channel')
        fig.text(.085,.959,heading+' | Signal and noise by channel',fontsize=21,weight='bold',va='top')
        fig.text(.085,.894,rate,fontsize=10.25,va='top')
        fig.text(.085,.850,f"Signal / noise = (TLOGIC MPV − PTRIG pedestal) / PTRIG Gaussian σ · PTRIG run {q['run']}",fontsize=10,va='top')
        plot.save(fig,out/'signal_noise_by_channel');plt.close(fig)
    tail=tail_count(b[:,:,0],ped[:,0])
    frac=100*tail/len(b)
    raw=score(snr_by['HG'],snr_by['LG'])
    median=lambda x:float(np.median(x)) if len(x) else float('nan')
    clipping=100*((a==rail)&active_rail).any(axis=1).sum(axis=0)/len(a) if len(a) else [np.nan,np.nan]
    return dict(pair=k,ptrig=q['run'],tlogic=m['run'],hg=m['hg_gain'],lg=m['lg_gain'],
        triggers=len(a),seconds=m['native_elapsed_s'],rate_hz=len(a)/m['native_elapsed_s'],
        hg_clip_pct=clipping[0],lg_clip_pct=clipping[1],hg_fits=len(snr_by['HG']),lg_fits=len(snr_by['LG']),
        hg_snr=median(snr_by['HG']),lg_snr=median(snr_by['LG']),
        hg_mip_ped=median(ratio_by['HG']),lg_mip_ped=median(ratio_by['LG']),
        ptrig_tail_events=tail,ptrig_samples=len(b),ptrig_tail_pct=frac,
        raw_score=raw,weighted_score=weighted_score(raw,frac))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives',nargs='+',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--bias-v',type=float,required=True)
    parser.add_argument('--td-threshold',type=int,required=True)
    parser.add_argument('--logic',default='MAJ64')
    parser.add_argument('--multiplicity',type=int,default=2)
    parser.add_argument('--jobs',type=int,default=min(os.cpu_count() or 2,6))
    args=parser.parse_args()
    pairs=data(args.archives)
    expected={v[mode][0]['bias_setpoint_v'] for v in pairs.values() for mode in v if 'bias_setpoint_v' in v[mode][0]}
    if expected and expected!={args.bias_v}: raise ValueError('Archived bias disagrees with fixed bias')
    signals=[v['TLOGIC'][1][:,:32] for v in pairs.values() if len(v['TLOGIC'][1])]
    rail=np.maximum.reduce([a.max(axis=0) for a in signals]) if signals else np.zeros((32,2))
    active_rail=(sum((a==rail).sum(axis=0) for a in signals)>=10)&(rail>=7700)
    rows=[]
    with ProcessPoolExecutor(max_workers=args.jobs) as worker:
        for k,p in pairs.items():
            rows.append(charts(k,p,worker,args,rail,active_rail))
    args.out.mkdir(parents=True,exist_ok=True)
    with (args.out/'gain_summary.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    with PdfPages(args.out/'gain_summary.pdf') as pdf:
        for j in range(0,len(rows),20):
            fig,ax=plt.subplots(figsize=(13,7))
            ax.axis('off')
            ax.set_title(f'Fixed-voltage gain scan | {args.bias_v:g} V | TLOGIC threshold {args.td_threshold} DAC, {args.logic} ≥{args.multiplicity}',loc='left',fontsize=16,weight='bold')
            keys=('pair','tlogic','hg','lg','triggers','rate_hz','hg_snr','lg_snr','hg_mip_ped','lg_mip_ped','hg_fits','lg_fits','hg_clip_pct','lg_clip_pct','ptrig_tail_pct','raw_score','weighted_score')
            labels=('Pair','TLOGIC','HG','LG','Triggers','Hz','HG SNR','LG SNR','HG MIP/ped','LG MIP/ped','HG fits','LG fits','HG clip %','LG clip %','PTRIG tail %','Raw score','Weighted')
            cells=[[f'{r[k]:.2f}' if isinstance(r[k],float) else r[k] for k in keys] for r in rows[j:j+20]]
            t=ax.table(cellText=cells,colLabels=labels,loc='upper center',cellLoc='right')
            t.auto_set_font_size(False);t.set_fontsize(8);t.scale(1,1.4)
            fig.text(.125,.08,'SNR = (MIP MPV − pedestal mean) / σ  |  Tail: ≥2 HG channels above pedestal +100 ADC  |  Weighted = raw / (1 + tail % / 10)',fontsize=9)
            pdf.savefig(fig);plt.close(fig)
    w=PdfWriter(); w.append(args.out/'gain_summary.pdf',outline_item='Summary')
    for k in pairs:
        d=args.out/f'pair-{k:02}'
        b=w.add_outline_item(f'Pair {k}',len(w.pages))
        for f in [d/'signal_noise_by_channel.pdf',*sorted(d.glob('ch*/*.pdf'))]:
            w.add_outline_item(f.stem,len(w.pages),parent=b);w.append(f)
    w.write(args.out/'A5202_gain_scan.pdf')

if __name__=='__main__': main()
