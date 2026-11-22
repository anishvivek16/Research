"""Build a readable report from saved observations; no decoders run in this file."""
import json
from pathlib import Path

import numpy as np
from plotly.offline import get_plotlyjs

from decoder_adapters import ALL_DECODERS

COLORS = {'mwpm':'#1769aa', 'bp-osd':'#8e44ad', 'union-find':'#ba3b46'}


def prepare_series(records):
    """Prepare CDF steps and exact histogram membership for each comparison."""
    series = []
    for group in sorted({r['group'] for r in records}):
        # Take one decoder on one physical configuration at a time. The saved
        # record numbers let a point on the graph link back to the original input.
        ids = [i for i,r in enumerate(records) if r['group']==group]
        times = np.array([records[i]['decode_us'] for i in ids])
        if not np.all(np.isfinite(times) & (times > 0)):
            raise ValueError('Latencies must be finite and positive')
        values,counts = np.unique(times,return_counts=True)
        # Same time can occur more than once. Count all occurrences in the CDF,
        # but use one representative sample when clicking a tied step.
        representative = {records[i]['decode_us']:i for i in ids}
        low,high = float(times.min()),float(times.max())
        if low==high:
            low,high = low*.95,high*1.05
        edges = np.geomspace(low,np.nextafter(high,np.inf),31)
        # These are 30 log-spaced time intervals. nextafter includes the slowest
        # sample even if floating-point rounding lands it at the final boundary.
        histogram,_ = np.histogram(times,bins=edges)
        bins = [[] for _ in histogram]
        for i in ids:
            b = min(int(np.searchsorted(edges,records[i]['decode_us'],side='right')-1),len(bins)-1)
            bins[b].append(i)
        if [len(b) for b in bins] != histogram.tolist():
            raise RuntimeError('Histogram membership does not match counts')
        first = records[ids[0]]
        series.append(dict(group=group,configuration=first['geometry_key'],
            decoder=first['decoder'],ids=ids,color=COLORS[first['decoder']],
            cdf=dict(x=values.tolist(),y=(np.cumsum(counts)/len(ids)).tolist(),
                     ids=[representative[t] for t in values]),
            histogram=dict(x=((edges[:-1]+edges[1:])/2).tolist(),
                widths=np.diff(edges).tolist(),counts=histogram.tolist(),
                intervals=[[float(a),float(b)] for a,b in zip(edges[:-1],edges[1:])],bins=bins)))
    return series


def write_readable_report(records, geometry, summaries, folder):
    # At this point measurements already exist. I am only arranging saved data
    # for display; editing this file does not change the decoder algorithms.
    # Historical result files may contain six options. The active view uses only
    # the three requested decoders; raw historical measurements are preserved.
    records = [r for r in records if r['decoder'] in ALL_DECODERS]
    groups = {r['group'] for r in records}
    summaries = [s for s in summaries if s['group'] in groups]
    if not records:
        raise ValueError('No active decoder observations in the supplied results')
    series = prepare_series(records)
    configurations = sorted({s['configuration'] for s in series})
    selected = next((c for c in configurations if '_d5_' in c),configurations[0])
    payload = json.dumps(dict(records=records,geometry=geometry,summaries=summaries,
        series=series,configurations=configurations,selected=selected))
    # Data and event handlers are deliberately separate from the Python experiment.
    script = SCRIPT.replace('PAYLOAD',payload)
    html = PAGE.replace('PLOTLY_LIBRARY',get_plotlyjs()).replace('REPORT_SCRIPT',script)
    (Path(folder)/'latency_report.html').write_text(html,encoding='utf-8')


# PAGE is the HTML/CSS shell: the headings, separate panels and readable spacing.
PAGE = '''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Decoder latency study</title>
<style>
*{box-sizing:border-box}body{font:16px/1.55 system-ui,sans-serif;margin:0;color:#20334a;background:#f5f7fa}
main{max-width:1200px;margin:auto;padding:28px 24px 60px}h1{font-size:30px;line-height:1.2;margin:0 0 12px}
h2{font-size:21px;line-height:1.3;margin:0 0 8px}p{margin:8px 0 16px;max-width:950px}.muted{color:#526476;font-size:14px}
.card{background:white;border:1px solid #dce3eb;border-radius:12px;padding:22px;margin-top:20px;min-width:0}
.controls{display:grid;grid-template-columns:1.5fr 1fr 1fr;gap:16px}label{display:block;font-size:14px;font-weight:600}
select,button{font:inherit}select{display:block;width:100%;max-width:100%;padding:9px;border:1px solid #a9b7c6;border-radius:6px;background:white;margin-top:6px}
.chart{width:100%;min-width:0}.legend{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}
.legend button{background:white;border:1px solid #b8c6d5;border-radius:20px;padding:6px 12px;cursor:pointer;font-size:14px}
.legend button.muted-chip{opacity:.4;text-decoration:line-through}.dot{display:inline-block;width:12px;height:12px;border-radius:50%;margin-right:7px}
.table-scroll{overflow:auto}table{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}
th,td{padding:10px 12px;border-bottom:1px solid #e2e8ef;text-align:right;white-space:nowrap}th:first-child,td:first-child{text-align:left}
th{background:#f0f4f8}.metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin:16px 0}
.metric{background:#f0f4f8;padding:12px;border-radius:8px;overflow-wrap:anywhere}.metric strong{display:block;font-size:19px}
pre{font:13px/1.5 Consolas,monospace;white-space:pre-wrap;overflow-wrap:anywhere;max-height:400px;overflow:auto;background:#f0f4f8;padding:16px}
summary{cursor:pointer;font-weight:600}a{color:#1769aa}.status{font-size:14px;font-weight:600;color:#1769aa}
@media(max-width:750px){main{padding:18px 10px 40px}.card{padding:15px 10px}.controls{grid-template-columns:1fr}.metrics{grid-template-columns:repeat(2,minmax(0,1fr))}h1{font-size:25px}h2{font-size:19px}}
</style><script>PLOTLY_LIBRARY</script></head><body><main>
<h1>Decoder latency study</h1>
<p>Compare how quickly decoders return an answer to the same sampled QEC inputs. The probability curves include successful and failed answers; open the correctness table alongside speed.</p>
<section class="card"><div class="controls">
<label>QEC configuration<select id="configuration"></select></label>
<label>Decoder to inspect<select id="decoder"></select></label>
<label>Latency scale<select id="scale"><option value="log">Logarithmic</option><option value="linear">Linear</option></select></label>
</div><p class="muted">Logarithmic spacing makes 10, 100, 1,000 and 10,000 microseconds equally far apart. The full measured range is retained.</p></section>
<section class="card"><h2>1. Probability of returning an answer by time t</h2>
<p class="muted">At 0.9, 90% of samples have returned an answer. Farther left means shorter measured latency. Click decoder names below to show or hide curves.</p>
<div id="decoder-legend" class="legend" aria-label="Decoder curves"></div><div id="cdf-chart" class="chart"></div></section>
<section class="card"><h2>2. Latency distribution for <span id="hist-decoder"></span></h2>
<p class="muted">Each bar counts sampled occurrences in a latency interval, including repeated syndrome patterns. Intervals have equal widths in log time, not in microseconds. Click a bar to inspect its samples.</p>
<div id="histogram-chart" class="chart"></div></section>
<section class="card"><details><summary>Speed and correctness table</summary><p class="muted">Results for the selected physical configuration. A failure is an unresolved syndrome or a wrong logical prediction. Component counts may overlap.</p>
<div class="table-scroll"><table id="summary"></table></div></details></section>
<section class="card"><details id="sample-details"><summary>Inspect a clicked sample</summary><p id="selection" class="muted"></p>
<label>Sample in the current selection<select id="sample"></select></label>
<pre id="detail"></pre></details></section>
<section class="card"><h2>What was measured</h2><p class="muted">One warmed-up Python decode call on a complete finite input, including adapter work. Acquisition, queueing, transport and feedforward are excluded. Curves are empirical; no smooth shape is imposed. Zero observed failures does not imply zero failure probability. The maximum observed time is not a proven worst-case bound.</p>
<p class="muted">Logical-step budgets in summary.csv are illustrative: one step = distance × assumed QEC-round duration. They are not measured gate deadlines. See STUDY_GUIDE.md for assumptions and reproduction limits.</p></section>
<p id="report-status" class="status" role="status">Drawing the saved measurements…</p>
<script>REPORT_SCRIPT</script></main></body></html>'''


# SCRIPT is JavaScript for browser interactions: choose a configuration, redraw
# graphs, and inspect a saved input. It never simulates or decodes new samples.
SCRIPT = '''
const study = PAYLOAD;
const configurationPicker=document.getElementById('configuration');
const decoderPicker=document.getElementById('decoder');
const scalePicker=document.getElementById('scale');
const picker=document.getElementById('sample');
const hiddenDecoders=new Set();
const options={responsive:true,displaylogo:false,scrollZoom:false};
function seriesHere(){return study.series.filter(s=>s.configuration===configurationPicker.value);}
function selectedSeries(){return seriesHere().find(s=>s.decoder===decoderPicker.value);}
function layout(x,y,height){return {height:height,autosize:true,template:'plotly_white',showlegend:false,
 margin:{l:75,r:22,t:15,b:65},font:{family:'Arial, sans-serif',size:13,color:'#20334a'},
 paper_bgcolor:'white',plot_bgcolor:'white',
 xaxis:{title:{text:x,standoff:14},automargin:true,gridcolor:'#e7edf3',zeroline:false},
 yaxis:{title:{text:y,standoff:14},automargin:true,gridcolor:'#e7edf3',zeroline:false}};}
function fillDecoders(){
 const previous=decoderPicker.value;decoderPicker.replaceChildren();
 for(const s of seriesHere()){
  const option=document.createElement('option');option.value=s.decoder;option.textContent=s.decoder;
  decoderPicker.appendChild(option);
 }
 const first=seriesHere().find(s=>s.decoder==='mwpm') || seriesHere()[0];
 decoderPicker.value=seriesHere().some(s=>s.decoder===previous)?previous:first.decoder;
}
function buildLegend(){
 const container=document.getElementById('decoder-legend');container.replaceChildren();
 for(const s of seriesHere()){
  const button=document.createElement('button');button.type='button';
  const dot=document.createElement('span');dot.className='dot';dot.style.background=s.color;
  button.appendChild(dot);button.appendChild(document.createTextNode(s.decoder));
  button.className=hiddenDecoders.has(s.decoder)?'muted-chip':'';
  button.setAttribute('aria-pressed',String(!hiddenDecoders.has(s.decoder)));
  button.onclick=async()=>{
   hiddenDecoders.has(s.decoder)?hiddenDecoders.delete(s.decoder):hiddenDecoders.add(s.decoder);
   buildLegend();await drawCdf();
  };
  container.appendChild(button);
 }
}
async function drawCdf(){
 const traces=seriesHere().map(s=>({type:'scatter',mode:'lines',line:{shape:'hv',width:2.5,
  color:s.color,dash:'solid'},
  x:s.cdf.x,y:s.cdf.y,customdata:s.cdf.ids,name:s.decoder,visible:!hiddenDecoders.has(s.decoder),
  hovertemplate:'%{fullData.name}<br>Latency ≤ %{x:.3f} us<br>Fraction returned: %{y:.4f}<extra></extra>'}));
 const l=layout('Decoder latency (microseconds)','Cumulative probability',450);
 l.xaxis.type=scalePicker.value;l.yaxis.range=[0,1.02];l.yaxis.tickformat='.0%';
 await Plotly.react('cdf-chart',traces,l,options);
}
async function drawDetails(){
 const s=selectedSeries(),h=s.histogram;
 document.getElementById('hist-decoder').textContent=s.decoder;
 const histLayout=layout('Decoder latency (microseconds)','Syndrome samples',360);
 histLayout.xaxis.type=scalePicker.value;histLayout.bargap=.04;
 await Plotly.react('histogram-chart',[{type:'bar',x:h.x,y:h.counts,width:h.widths,customdata:h.intervals,
  marker:{color:s.color},hovertemplate:'Interval: %{customdata[0]:.3f}–%{customdata[1]:.3f} us<br>Samples: %{y}<extra></extra>'}],histLayout,options);

}
function updateTable(){
 const table=document.getElementById('summary');table.replaceChildren();
 const header=document.createElement('tr');
 for(const label of ['Decoder','Samples','Median (us)','p95 (us)','p99 (us)','Failures','Unresolved']){
  const th=document.createElement('th');th.textContent=label;header.appendChild(th);
 }
 table.appendChild(header);
 for(const s of seriesHere()){
  const row=study.summaries.find(r=>r.group===s.group), tr=document.createElement('tr');
  for(const value of [s.decoder,row.shots,row.median_us.toFixed(2),row.p95_us.toFixed(2),row.p99_us.toFixed(2),row.failures,row.syndrome_failures]){
   const td=document.createElement('td');td.textContent=value;tr.appendChild(td);
  }
  table.appendChild(tr);
 }
}
async function inspectSample(id){
 document.getElementById('detail').textContent=JSON.stringify(study.records[id],null,2);
}
async function chooseSamples(ids){
 if(!ids.length)return;
 picker.replaceChildren();
 for(const id of ids){
  const r=study.records[id],option=document.createElement('option');option.value=id;
  option.textContent='Seed '+r.seed+' · sample '+r.shot+' · '+r.decoder+' · '+r.decode_us.toFixed(3)+' us';
  picker.appendChild(option);
 }
 document.getElementById('sample-details').open=true;
 document.getElementById('selection').textContent=ids.length+' sampled occurrence(s) in this selection. Repeated patterns are included.';
 await inspectSample(ids[0]);
}
async function updateView(){
 buildLegend();updateTable();await drawCdf();await drawDetails();
 await chooseSamples([selectedSeries().ids[0]]);
 document.getElementById('sample-details').open=false;
 document.getElementById('report-status').textContent='Report ready. Measurements are unchanged.';
}
configurationPicker.onchange=async()=>{fillDecoders();await updateView();};
decoderPicker.onchange=async()=>{await drawDetails();await chooseSamples([selectedSeries().ids[0]]);};
scalePicker.onchange=async()=>{await drawCdf();await drawDetails();};
picker.onchange=()=>inspectSample(Number(picker.value));
async function initialize(){
 for(const c of study.configurations){
  const option=document.createElement('option');option.value=c;option.textContent=c.replaceAll('_',' · ');configurationPicker.appendChild(option);
 }
 configurationPicker.value=study.selected;fillDecoders();await updateView();
 document.getElementById('cdf-chart').on('plotly_click',e=>chooseSamples([e.points[0].customdata]));
 document.getElementById('histogram-chart').on('plotly_click',e=>chooseSamples(selectedSeries().histogram.bins[e.points[0].pointNumber]));
}
globalThis.reportReady=initialize().catch(error=>{
 document.getElementById('report-status').textContent='Could not draw report: '+error.message;throw error;
});
'''
