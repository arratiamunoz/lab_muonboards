"""PTRIG pedestal-width scan, using the established lab_muonboards styling."""
import argparse
import csv
import json
from pathlib import Path
import sys
import zipfile

import numpy as np
from scipy.stats import norm
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'gain_git' / 'analysis'))
import plot as hep
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import MultipleLocator, MaxNLocator, FormatStrFormatter

def fit_channel(x):
    center = np.median(x)
    scale = max(1.4826 * np.median(np.abs(x - center)), 1.)
    core = x[np.abs(x - center) <= 4 * scale]
    if len(core) < 100: return np.nan, np.nan, len(core)
    mu, sigma = norm.fit(core)
    if not np.isfinite(sigma) or sigma <= 0: return np.nan, np.nan, len(core)
    return mu, sigma, len(core)

def load_rows(files, test_only=False):
    rows, seen = [], set()
    for path in files:
        with zipfile.ZipFile(path) as z:
            for m in json.loads(z.read('manifest.json'))['metadata']:
                if m['trigger_source'] not in ('PTRG','PTRIG'):
                    continue
                if (m['hg_gain'], m['lg_gain']) != (24,60):
                    if test_only: continue
                    raise ValueError('Run does not use fixed gains HG24/LG60')
                v = float(m.get('bias_setpoint_v', 28.0 if test_only else np.nan))
                if not np.isfinite(v) or v in seen or v < 24 or v > 30 or v * 2 != round(v * 2):
                    raise ValueError(f'Invalid or duplicate voltage: {v}')
                values = np.frombuffer(z.read(f"run{m['run']}.adc.i16le"),dtype='<i2').reshape(-1,64,2)
                if len(values) != m['saved_complete_triggers'] or not len(values) or np.any((values<0)|(values>8191)):
                    raise ValueError(f"Invalid ADC data for run {m['run']}")
                seen.add(v)
                for g, gain in enumerate(('HG','LG')):
                    for ch in range(32):
                        mu, sigma, n = fit_channel(values[:,ch,g])
                        rows.append([v,m['run'],gain,ch,mu,sigma,n,len(values)])
    if not rows:
        raise ValueError('No eligible PTRIG runs')
    return rows

def render(rows, out, test_only, trigger_note=None):
    out.mkdir(parents=True, exist_ok=True)
    with (out/'pedestal_width_vs_bias.csv').open('w',newline='') as fh:
        w=csv.writer(fh); w.writerow(['bias_setpoint_v','ptrig_run','gain','channel','pedestal_mean_adc','pedestal_sigma_adc','fit_core_count','total_triggers'])
        w.writerows(sorted(rows))
    voltages = sorted({r[0] for r in rows})
    fig, axs = plt.subplots(1,2,figsize=(11.4,5.1), sharex=True, sharey=True)
    fig.subplots_adjust(left=.09,right=.975,bottom=.19,top=.71 if trigger_note else .75,wspace=.19)
    for ax,gain in zip(axs,('LG','HG')):
        color = hep.cols[gain]
        stats = []
        coverage=[]
        for v in voltages:
            pts = [(r[3],r[5]) for r in rows if r[0]==v and r[2]==gain and np.isfinite(r[5])]
            x=[v+(ch-15.5)*.004 for ch,sigma in pts]; y=[sigma for ch,sigma in pts]
            ax.scatter(x,y,marker=hep.marks[gain],s=13,c=color,alpha=.45,linewidths=0,zorder=3)
            stats.append(np.percentile(y,[25,50,75]) if y else [np.nan]*3)
            coverage.append(len(y))
        lo,mid,hi=np.array(stats).T
        if len(voltages)>1: ax.fill_between(voltages,lo,hi,color=color,alpha=.13)
        ax.vlines(voltages,lo,hi,color=color,lw=2.7,alpha=.52,zorder=4)
        ax.plot(voltages,mid,hep.marks[gain]+'-',color=color,lw=1.15,ms=4.5,zorder=5)
        ax.set(xlim=(min(voltages)-.2,max(voltages)+.2),ylim=(0,None),xlabel='SiPM bias setpoint (V)')
        ax.set_title('Low gain' if gain=='LG' else 'High gain',loc='left',color=color,weight='bold',fontsize=13,pad=9)
        ax.xaxis.set_major_locator(MultipleLocator(1))
        ax.xaxis.set_minor_locator(MultipleLocator(.5))
        ax.xaxis.set_major_formatter(FormatStrFormatter('%.0f'))
        ax.yaxis.set_major_locator(MaxNLocator(6))
        ax.tick_params(which='both',top=True,right=True)
        label = f'{coverage[0]}/32 channels per point' if min(coverage)==max(coverage) else f'{min(coverage)}–{max(coverage)}/32 channels per point'
        ax.text(.015,-.24,label,transform=ax.transAxes,color='#465963',fontsize=8.8)
    axs[0].set_ylabel('Pedestal width, Gaussian σ (ADC counts)')
    fig.text(.09,.956,'Pedestal width vs. SiPM bias',fontsize=21,weight='bold',va='top')
    note='Archive QA only • 28 V fixed-voltage gain scan' if test_only else ('Complete voltage scan' if len(voltages)==13 else f'Preliminary • {len(voltages)} of 13 bias points with PTRIG data')
    fig.text(.09,.883,f'A5202   /   32 channels   /   HG 24, LG 60   /   PTRIG   /   {note}',fontsize=10,color='#465963',va='top')
    if trigger_note: fig.text(.09,.833,trigger_note,fontsize=9.7,color='#465963',va='top')
    fig.legend(handles=[Line2D([],[],color='#465963',marker='o',alpha=.5,linestyle='none',label='Individual channels'),
                        Line2D([],[],color='#465963',marker='o',label='Median'),
                        Patch(facecolor='#465963',alpha=.2,label='Middle 50%')],
               loc='upper right',bbox_to_anchor=(.976,.807 if trigger_note else .854),frameon=False,ncol=3,fontsize=8.8)
    hep.save(fig,out/'pedestal_width_vs_bias')
    plt.close(fig)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('bundles',type=Path,nargs='+')
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--archive-qa',action='store_true')
    p.add_argument('--trigger-note')
    a=p.parse_args();render(load_rows(a.bundles,a.archive_qa),a.out,a.archive_qa,a.trigger_note)
