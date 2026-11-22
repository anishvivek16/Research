"""Export the original report's two graphs as a single-page static PDF.

Default: surface-z, distance 5, five rounds, noise 0.001. Change --configuration
to export a different saved physical configuration. No decoding is rerun.
"""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

from decoder_adapters import ALL_DECODERS
from report_view import COLORS

ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--folder', type=Path, default=ROOT/'results/decoder_comparison')
    parser.add_argument('--configuration', default='surface-z_d5_r5_p0.001')
    args = parser.parse_args()
    records = json.loads((args.folder/'samples.json').read_text())['records']
    pools = {d: np.array([r['decode_us'] for r in records
             if r['decoder']==d and r['geometry_key']==args.configuration]) for d in ALL_DECODERS}
    if any(not len(t) or not np.all(np.isfinite(t) & (t>0)) for t in pools.values()):
        raise ValueError('Need positive saved timings for all three decoders at this configuration')
    # Use identical log-spaced intervals so counts can be compared directly.
    low = min(t.min() for t in pools.values())
    high = max(t.max() for t in pools.values())
    edges = np.geomspace(low*.999, high*1.001, 41)
    plt.rcParams.update({'font.family':'serif','font.size':11})
    fig = plt.figure(figsize=(7.4,8.1),layout='constrained')
    grid = fig.add_gridspec(2,3,height_ratios=[1.25,1])
    cdf = fig.add_subplot(grid[0,:])
    histograms = [fig.add_subplot(grid[1,i]) for i in range(3)]
    largest_count = 0
    names = {'mwpm':'MWPM','bp-osd':'BP+OSD','union-find':'Union-find'}
    for histogram, (decoder, times) in zip(histograms,pools.items()):
        values, counts = np.unique(times, return_counts=True)
        cdf.step(values, np.cumsum(counts)/len(times),where='post',
                     color=COLORS[decoder],label=f'{names[decoder]} (n={len(times):,})',lw=1.8)
        hist, _ = np.histogram(times,bins=edges)
        assert hist.sum()==len(times)
        largest_count = max(largest_count,int(hist.max()))
        histogram.stairs(hist,edges,color=COLORS[decoder],fill=True,alpha=.65,lw=1.4)
        histogram.set_title(names[decoder],fontsize=11)
    cdf.set(title='Completion probability',ylabel=r'$P(T\leq t)$',ylim=(0,1.03))
    cdf.set_xlabel(r'Decoder latency ($\mu$s; logarithmic scale)')
    cdf.legend(fontsize=9)
    for i, ax in enumerate(histograms):
        ax.set(xlim=(edges[0],edges[-1]),ylim=(0,largest_count*1.08),
               xlabel=r'Latency ($\mu$s; log scale)')
        ax.tick_params(labelsize=9)
        if i == 0:
            ax.set_ylabel('Sample count per interval')
        else:
            ax.tick_params(labelleft=False)
    for ax in [cdf,*histograms]:
        ax.set_xscale('log')
        ax.grid(alpha=.2)
    fig.suptitle(args.configuration.replace('_',' | '),fontsize=13)
    asset = args.folder/'graphs_only_figure.pdf'
    fig.savefig(asset)
    plt.close(fig)
    tex = r'''\documentclass[11pt]{article}
\usepackage[margin=0.55in]{geometry}
\usepackage{graphicx}
\pagestyle{empty}
\begin{document}
\begin{center}
{\Large Decoder latency study}\\[6pt]
\includegraphics[width=\linewidth,height=8.9in,keepaspectratio]{graphs_only_figure.pdf}
\end{center}
\end{document}
'''
    (args.folder/'graphs_only.tex').write_text(tex,encoding='utf-8')
    print(args.folder/'graphs_only.tex')


if __name__ == '__main__':
    main()
