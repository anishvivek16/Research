"""Redraw saved measurements and export a static graph-layout comparison."""
import argparse
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from decoder_adapters import ALL_DECODERS
from latency_study import cumulative_probability, summarize, write_report


def preview(records,folder):
    configurations=sorted({r['geometry_key'] for r in records})
    configuration=next((c for c in configurations if '_d5_' in c),configurations[0])
    rows=[r for r in records if r['geometry_key']==configuration]
    colors=['#1769aa','#8e44ad','#ba3b46']
    fig,axes=plt.subplots(2,2,figsize=(13,9),layout='constrained')
    for name,color in zip(ALL_DECODERS,colors):
        times=[r['decode_us'] for r in rows if r['decoder']==name]
        if not times:
            continue
        x,y=cumulative_probability(times)
        for ax in axes[0]:
            ax.step(x,y,where='post',color=color,label=name,linewidth=1.8)
            ax.set(xlabel='Decoder latency (microseconds)',ylabel='Fraction finished by time t',ylim=(0,1.03))
            ax.grid(alpha=.2)
    axes[0,0].set_title('Previous linear scale: outliers compress the curves')
    axes[0,1].set_title('Updated log scale: full range, easier comparison')
    axes[0,1].set_xscale('log')
    axes[0,1].legend(fontsize=9,loc='lower right')
    name=next(n for n in ALL_DECODERS if any(r['decoder']==n for r in rows))
    selected=[r for r in rows if r['decoder']==name]
    times=[r['decode_us'] for r in selected]
    low,high=min(times),max(times)
    if low==high:
        low,high=low*.95,high*1.05
    edges=np.geomspace(low,np.nextafter(high,np.inf),31)
    axes[1,0].hist(times,bins=edges,color='#1769aa',edgecolor='white')
    axes[1,0].set(xscale='log',xlabel='Decoder latency (microseconds)',ylabel='Syndrome sample count',
                  title=f'{name}: selected-decoder latency histogram')
    axes[1,1].scatter([r['event_count'] for r in selected],times,s=10,alpha=.3,color='#1769aa')
    axes[1,1].set(yscale='log',xlabel='Active detection events',ylabel='Decoder latency (microseconds)',
                  title=f'{name}: input complexity and latency')
    for ax in axes[1]:
        ax.grid(alpha=.2)
    fig.suptitle(f'{configuration} | same saved samples; no outliers removed',fontsize=14)
    fig.savefig(folder/'layout_comparison.png',dpi=150)
    plt.close(fig)


def main():
    # Use this script after changing the graph layout. It reads the saved results
    # instead of spending time decoding the same experiment again.
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,nargs='?',default=Path(__file__).resolve().parent.parent/'results'/'decoder_comparison')
    args=parser.parse_args()
    data=json.loads((args.folder/'samples.json').read_text())
    # samples.json holds all individual answers. metadata.json tells me the
    # settings used to produce them, including the assumed QEC-round duration.
    metadata=json.loads((args.folder/'metadata.json').read_text())
    summaries=summarize(data['records'],metadata['parameters']['qec_round_us'])
    write_report(data['records'],data['geometry'],summaries,args.folder)
    preview(data['records'],args.folder)
    print(f'Redrawn from {len(data["records"])} saved observations; measurements unchanged.')
    print((args.folder/'latency_report.html').resolve())


if __name__=='__main__':
    main()
