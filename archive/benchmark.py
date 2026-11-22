"""Measured surface-code decoding baseline; run python benchmark.py --help."""
import argparse
import csv
import json
import platform
import time
from pathlib import Path

import numpy as np
import plotly.graph_objects as go
import pymatching
import stim


def experiment(distance, rounds, noise, shots, seed, repeats):
    circuit = stim.Circuit.generated(
        'surface_code:rotated_memory_z', distance=distance, rounds=rounds,
        after_clifford_depolarization=noise, before_round_data_depolarization=noise,
        before_measure_flip_probability=noise, after_reset_flip_probability=noise)
    matching = pymatching.Matching.from_detector_error_model(
        circuit.detector_error_model(decompose_errors=True))
    coordinates = circuit.get_detector_coordinates()
    syndromes, observables = circuit.compile_detector_sampler(seed=seed).sample(
        shots, separate_observables=True)
    for syndrome in syndromes[:min(20, shots)]:
        matching.decode(syndrome)
    records = []
    for shot, (syndrome, actual) in enumerate(zip(syndromes, observables)):
        samples = []
        for _ in range(repeats):
            start = time.perf_counter_ns()
            predicted = matching.decode(syndrome)
            samples.append((time.perf_counter_ns() - start) / 1000)
        edges = matching.decode_to_edges_array(syndrome)
        # Check that the proposed graph correction explains the input syndrome.
        parity = np.zeros(circuit.num_detectors, dtype=np.uint8)
        for edge in edges:
            for node in edge:
                if node >= 0:
                    parity[node] ^= 1
        assert np.array_equal(parity, syndrome), 'Correction does not explain syndrome'
        records.append(dict(distance=distance, rounds=rounds, noise=noise, shot=shot, seed=seed,
            detectors=circuit.num_detectors, events=int(syndrome.sum()),
            decode_us=float(np.median(samples)), timing_samples_us=samples,
            active_detectors=np.flatnonzero(syndrome).tolist(),
            detector_coordinates=coordinates,
            correction_edges=edges.tolist(), predicted=predicted.tolist(),
            actual=actual.astype(int).tolist(),
            logical_failure=bool(np.any(predicted != actual)), syndrome_explained=True))
    assert np.array_equal(matching.decode_batch(syndromes),
                          np.array([r['predicted'] for r in records]))
    return records, str(circuit)


def export_payload(records):
    coordinates = {}
    samples = []
    for record in records:
        key = f'd{record["distance"]}_r{record["rounds"]}'
        coordinates[key] = record['detector_coordinates']
        samples.append({**{k:v for k,v in record.items() if k != 'detector_coordinates'},
                        'coordinate_key':key})
    return dict(coordinates=coordinates, records=samples)


def report(records, folder, qec_round_us=1.0):
    fig = go.Figure()
    complexity = go.Figure()
    groups = sorted({(r['distance'], r['rounds']) for r in records})
    initial = groups.index((5, 10)) if (5, 10) in groups else 0
    memberships = []
    budgets = []
    for group_index, (distance, rounds) in enumerate(groups):
        ids = [i for i, r in enumerate(records)
               if (r['distance'], r['rounds']) == (distance, rounds)]
        values = [records[i]['decode_us'] for i in ids]
        complexity.add_trace(go.Scattergl(
            x=[records[i]['events'] for i in ids], y=values, customdata=ids,
            mode='markers', visible=group_index == initial,
            name=f'd={distance}, rounds={rounds}', marker=dict(size=6, opacity=.5),
            hovertemplate='Active events: %{x}<br>Decode: %{y:.2f} us<br>Click to inspect<extra></extra>'))
        counts, boundaries = np.histogram(values, bins=20)
        bins = [[] for _ in counts]
        for index in ids:
            b = min(int(np.searchsorted(boundaries, records[index]['decode_us'], side='right') - 1), len(bins)-1)
            bins[b].append(index)
        assert sum(map(len, bins)) == len(ids)
        assert [len(b) for b in bins] == counts.tolist()
        memberships.append(bins)
        budget = 2 * distance * qec_round_us
        budgets.append(budget)
        fig.add_trace(go.Bar(x=((boundaries[:-1]+boundaries[1:])/2).tolist(),
            y=counts.tolist(), width=np.diff(boundaries).tolist(),
            customdata=[[float(a), float(b)] for a,b in zip(boundaries[:-1],boundaries[1:])],
            visible=group_index == initial, name=f'd={distance}, rounds={rounds}',
            hovertemplate='Time interval: %{customdata[0]:.2f} to %{customdata[1]:.2f} us<br>Syndrome samples: %{y}<br>Click to inspect samples<extra>%{fullData.name}</extra>'))
    def marker(budget):
        return dict(type='line', x0=budget, x1=budget, y0=0, y1=1,
                    yref='paper', line=dict(color='#b83232', dash='dash'))
    def annotation(budget):
        return dict(x=budget, y=1, yref='paper', showarrow=False,
                    text=f'2 logical steps = {budget:g} us (assumed)', xanchor='left')
    fig.update_layout(template='plotly_white', height=540,
        title='Distribution of syndrome decoding times', bargap=0,
        xaxis_title='Median single-shot decode call (microseconds)',
        yaxis_title='Number of syndrome samples in time interval',
        shapes=[marker(budgets[initial])], annotations=[annotation(budgets[initial])],
        updatemenus=[dict(y=1.17, active=initial, buttons=[
            dict(label=f'd={d}, rounds={r}', method='update', args=[
                {'visible':[j == i for j in range(len(groups))]},
                {'shapes':[marker(budgets[i])], 'annotations':[annotation(budgets[i])]}])
            for i,(d,r) in enumerate(groups)])])
    complexity.update_layout(template='plotly_white', height=480,
        title='Input complexity versus decoding time',
        xaxis_title='Active detection events in this sample',
        yaxis_title='Decode call time (microseconds)',
        updatemenus=[dict(y=1.17, active=initial, buttons=[
            dict(label=f'd={d}, rounds={r}', method='update', args=[
                {'visible':[j == i for j in range(len(groups))]}])
            for i,(d,r) in enumerate(groups)])])
    complexity_chart = complexity.to_html(full_html=False, include_plotlyjs=False,
        div_id='complexity', post_script='''
document.getElementById('complexity').on('plotly_click', e => {
 const id = e.points[0].customdata;
 document.getElementById('sample-selector').replaceChildren();
 document.getElementById('bin-info').textContent = 'Sample selected from complexity plot.';
 window.inspectSyndrome(id);
});''')
    script = '''
const payload = RECORDS;
const records = payload.records;
const memberships = MEMBERSHIPS;
const selector = document.getElementById('sample-selector');
selector.onchange = () => inspect(Number(selector.value));
function selectBin(group, bin) {
 const ids = memberships[group][bin];
 selector.replaceChildren();
 for (const id of ids) {
   const option = document.createElement('option');
   option.value = id;
   option.textContent = 'Seed ' + records[id].seed + ', shot ' + records[id].shot + ' | ' + records[id].decode_us.toFixed(2) +
     ' us | ' + records[id].events + ' events | ' + (records[id].logical_failure ? 'logical failure' : 'recovered');
   selector.appendChild(option);
 }
 document.getElementById('bin-info').textContent = ids.length + ' syndrome samples in selected bin (duplicates allowed).';
 if (ids.length) inspect(ids[0]);
}
const detail = document.getElementById('detail');
function inspect(index) {
 const r = records[index];
 const coords = payload.coordinates[r.coordinate_key];
 const active = new Set(r.active_detectors);
 const sites = [...new Set(Object.values(coords).map(c => c.slice(0,2).join(',')))].sort();
 const times = [...new Set(Object.values(coords).map(c => c[2]))].sort((a,b)=>a-b);
 const z = sites.map(()=>times.map(()=>null));
 const labels = sites.map(()=>times.map(()=>''));
 for (const [id, c] of Object.entries(coords)) {
   const row = sites.indexOf(c.slice(0,2).join(',')), col = times.indexOf(c[2]);
   z[row][col] = active.has(Number(id)) ? 1 : 0;
   labels[row][col] = 'D' + id;
 }
 Plotly.react('pattern', [{type:'heatmap', x:times, y:sites, z:z, text:labels,
   zmin:0, zmax:1, showscale:false, colorscale:[[0,'#e4ebf4'],[1,'#d95535']],
   hovertemplate:'%{text}<br>Check location: %{y}<br>Time coordinate: %{x}<br>Detection bit: %{z}<extra></extra>'}],
   {title:{text:'Selected syndrome: orange = detection event; blank = no detector'},
    xaxis:{title:{text:'Stim detector time coordinate'}},
    yaxis:{title:{text:'Check location (x,y)'}}, height:480, margin:{l:100}});
 const lines = {x:[],y:[],z:[]};
 const boundary = [];
 for (const [a,b] of r.correction_edges) {
   if (a < 0 || b < 0) { boundary.push(coords[Math.max(a,b)]); continue; }
   for (const [axis,k] of [['x',0],['y',1],['z',2]]) lines[axis].push(coords[a][k],coords[b][k],null);
 }
 const points = r.active_detectors.map(id=>coords[id]);
 const trace = (pts,name,color,symbol) => ({type:'scatter3d',mode:'markers',name:name,
   x:pts.map(c=>c[0]),y:pts.map(c=>c[1]),z:pts.map(c=>c[2]),
   marker:{size:5,color:color,symbol:symbol}});
 Plotly.react('correction', [
   {type:'scatter3d',mode:'lines',name:'Proposed correction edges',...lines,line:{color:'#2469a0',width:5}},
   trace(points,'Active detectors','#d95535','circle'),
   trace(boundary,'Edge to boundary (endpoint only)','#222','diamond')],
   {title:{text:'Proposed correction in detector space-time'},height:480,
    scene:{xaxis:{title:{text:'x'}},yaxis:{title:{text:'y'}},zaxis:{title:{text:'time coordinate'}}}});
 const {detector_coordinates, ...compact} = r;
 compact.assumed_logical_steps = r.decode_us / (r.distance * ROUND_US);
 detail.textContent = 'Shot ' + index + ' | ' + (r.logical_failure ? 'LOGICAL FAILURE' : 'Logical outcome recovered') +
 '\\nCorrection explains syndrome: ' + r.syndrome_explained +
 '\\nBoundary node = -1. Edges are detector-graph corrections, not physical qubit gate instructions.\\n\\n' + JSON.stringify(compact, null, 2);
}
window.inspectSyndrome = inspect;
document.getElementById('{plot_id}').on('plotly_click', e => selectBin(e.points[0].curveNumber, e.points[0].pointNumber));
document.getElementById('{plot_id}').on('plotly_buttonclicked', e => {
 const group = e.button.args[0].visible.findIndex(v => v);
 selectBin(group, memberships[group].findIndex(b => b.length));
});
selectBin(INITIAL, memberships[INITIAL].findIndex(b => b.length));
'''.replace('RECORDS', json.dumps(export_payload(records))).replace('MEMBERSHIPS', json.dumps(memberships)).replace('INITIAL', str(initial)).replace('ROUND_US', str(qec_round_us))
    chart = fig.to_html(full_html=False, include_plotlyjs=True, post_script=script,
                       div_id='latency')
    html = '''<!doctype html><html><head><meta charset="utf-8"><title>QEC decoder baseline</title>
<style>body{font:16px system-ui;max-width:1250px;margin:30px auto;padding:0 24px;color:#172b42}pre{background:#eff4fa;padding:20px;white-space:pre-wrap;max-height:500px;overflow:auto}p{line-height:1.5}</style></head><body>
<h1>Syndrome decoding-time distribution</h1><p>Stim rotated surface-code Z memory + PyMatching. Each bar counts syndrome samples within a measured decoding-time interval. Select a configuration, click a bar, then choose a sample to inspect its correction.</p>
<p>Timing excludes sampling, graph construction, correction-edge extraction and hardware communication. Repeated inputs favor warm caches. This is offline software timing, not streaming feedback latency or a magic-state simulation.</p>
<p>The vertical axis counts samples, including repeated patterns. The dashed line is an illustrative two-logical-step budget: one step = distance times the assumed QEC round duration. This is a comparison of offline service time with a budget, not a real-time deadline test. Counts need not follow the hand-drawn curve.</p>
<div id="chart-slot"></div><h2>Selected syndrome sample</h2><p id="bin-info"></p><select id="sample-selector" aria-label="Syndrome sample"></select><div id="pattern"></div><div id="correction"></div><pre id="detail"></pre>''' + chart + '''<script>
document.getElementById('chart-slot').appendChild(document.getElementById('latency').parentElement);
</script>''' + complexity_chart + '</body></html>'
    (folder / 'decoder_report.html').write_text(html, encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--distances', type=int, nargs='+', default=[3, 5, 7])
    parser.add_argument('--rounds', type=int, nargs='+', default=[3, 10, 30])
    parser.add_argument('--noise', type=float, default=.003)
    parser.add_argument('--shots', type=int, default=100)
    parser.add_argument('--repeats', type=int, default=5)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--seeds', type=int, nargs='+',
                        help='Run each configuration with these seeds instead of --seed')
    parser.add_argument('--qec-round-us', type=float, default=1.0,
                        help='Illustrative QEC round duration; logical step = distance * round duration')
    parser.add_argument('--out', type=Path, default=Path('results'))
    args = parser.parse_args()
    if any(d < 3 or d % 2 == 0 for d in args.distances):
        parser.error('Distances must be odd and >= 3')
    if min(args.rounds + [args.shots, args.repeats]) < 1 or not 0 <= args.noise <= 1:
        parser.error('Rounds, shots and repeats must be positive; noise must be in [0,1]')
    if not np.isfinite(args.qec_round_us) or args.qec_round_us <= 0:
        parser.error('QEC round duration must be positive and finite')
    args.out.mkdir(parents=True, exist_ok=True)
    seeds = args.seeds if args.seeds is not None else [args.seed]
    if len(set(seeds)) != len(seeds) or any(s < 0 or s >= 2**64 for s in seeds):
        parser.error('Seeds must be distinct integers in [0, 2**64)')
    records = []
    for d in args.distances:
        for rounds in args.rounds:
            for seed in seeds:
                rows, circuit = experiment(d, rounds, args.noise, args.shots,
                                           seed, args.repeats)
                records.extend(rows)
            (args.out / f'd{d}_r{rounds}.stim').write_text(circuit)
    with (args.out / 'shots.json').open('w') as f:
        json.dump(export_payload(records), f)
    summaries = []
    for d in args.distances:
        for rounds in args.rounds:
            rows = [r for r in records if r['distance'] == d and r['rounds'] == rounds]
            times = [r['decode_us'] for r in rows]
            summaries.append(dict(distance=d, rounds=rounds, detectors=rows[0]['detectors'],
                shots=len(rows), failures=sum(r['logical_failure'] for r in rows),
                median_us=float(np.median(times)), p95_us=float(np.percentile(times, 95)),
                p99_us=float(np.percentile(times, 99)),
                max_us=float(np.max(times)),
                assumed_step_us=d * args.qec_round_us,
                fraction_over_two_steps=float(np.mean(np.array(times) > 2*d*args.qec_round_us)),
                amortized_us_per_round=float(np.mean(times)/rounds)))
    with (args.out / 'summary.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(summaries[0]))
        writer.writeheader()
        writer.writerows(summaries)
    metadata = dict(platform=platform.platform(), processor=platform.processor(),
        python=platform.python_version(), stim=stim.__version__, pymatching=pymatching.__version__,
        parameters={k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()})
    (args.out / 'metadata.json').write_text(json.dumps(metadata, indent=2))
    report(records, args.out, args.qec_round_us)
    print(f'{len(records)} shots; {sum(r["logical_failure"] for r in records)} logical failures. '
          'All graph-syndrome and batch/single checks passed.')
    print((args.out / 'decoder_report.html').resolve())


if __name__ == '__main__':
    main()
