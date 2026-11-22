// Validate report controls with a simulated DOM. No browser rendering is tested.
// Run: node check_report_controls.cjs results/decoder_comparison/latency_report.html
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const html=fs.readFileSync(process.argv[2],'utf8');
const script=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)]
 .map(m=>m[1]).find(s=>s.includes('const study = '));
assert(script,'Report script must be present');
class Element{
 constructor(){this.children=[];this._value='';this.events={};this.style={};}
 appendChild(child){this.children.push(child);if(!this._value)this._value=child.value||'';}
 replaceChildren(){this.children=[];this._value='';}
 set value(v){this._value=String(v);}get value(){return this._value;}
 setAttribute(key,value){this[key]=value;}
 on(name,callback){this.events[name]=callback;}
}
async function main(){
 const elements={},calls={};
 const context={document:{getElementById:id=>(elements[id]??=new Element()),
  createElement:()=>new Element(),createTextNode:text=>({textContent:text})},
  Plotly:{react:async(id,data,layout)=>{calls[id]={data,layout};}}};
 vm.createContext(context);
 vm.runInContext(script,context,{timeout:30000});
 await context.reportReady;
 const evaluate=code=>vm.runInContext(code,context,{timeout:30000});
 assert(!calls.syndrome,'No syndrome heatmap in the compact report');
 assert(!calls['complexity-chart'],'No complexity plot in the compact report');
 assert.equal((html.match(/class="chart"/g)||[]).length,2,'Exactly two chart panels');
 for(const config of evaluate('study.configurations')){
  elements.configuration.value=config;
  await elements.configuration.onchange();
  const series=evaluate('seriesHere()');
  assert.equal(calls['cdf-chart'].data.length,series.length);
  assert.equal(elements['decoder-legend'].children.length,series.length);
  for(const option of elements.decoder.children){
   elements.decoder.value=option.value;await elements.decoder.onchange();
   const s=evaluate('selectedSeries()');
   assert.equal(s.configuration,config);
   assert.equal(calls['histogram-chart'].data.length,1);
   assert(!calls['complexity-chart']);
   const bin=s.histogram.bins.findIndex(b=>b.length);
   await elements['histogram-chart'].events.plotly_click({points:[{pointNumber:bin}]});
   const record=JSON.parse(elements.detail.textContent);
   assert.equal(record.decoder,option.value);assert.equal(record.geometry_key,config);
  }
 }
 const firstButton=elements['decoder-legend'].children[0];
 await firstButton.onclick();assert.equal(calls['cdf-chart'].data[0].visible,false);
 elements.scale.value='linear';await elements.scale.onchange();
 assert.equal(calls['cdf-chart'].layout.xaxis.type,'linear');
 assert.equal(calls['histogram-chart'].layout.xaxis.type,'linear');
 elements.scale.value='log';await elements.scale.onchange();
 assert.equal(calls['cdf-chart'].layout.xaxis.type,'log');
 const records=evaluate('study.records');
 for(const s of evaluate('study.series')){
  const ids=s.histogram.bins.flat();
  assert.equal(ids.length,s.ids.length);assert.equal(new Set(ids).size,s.ids.length);
  assert.equal(s.cdf.y[s.cdf.y.length-1],1);
  const max=Math.max(...s.ids.map(id=>records[id].decode_us));
  assert.equal(s.cdf.x[s.cdf.x.length-1],max,'Slowest sample must remain in the CDF');
 }
 console.log('Passed: exactly two charts, configuration/decoder controls, legend, scales, sample clicks, and complete outlier coverage. Rendering is not tested.');
}
main().catch(e=>{console.error(e);process.exitCode=1;});
