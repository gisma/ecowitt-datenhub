// Nur öffentliche, aus demselben SQLite-Auszug erzeugte Dateien werden geladen.
const intervals = {'5min':300000,'30min':1800000,'4hour':14400000,'1day':86400000};
const cycleLabels = {'5min':'5 Minuten','30min':'30 Minuten','4hour':'4 Stunden','1day':'1 Tag'};
const de = new Intl.NumberFormat('de-DE',{maximumFractionDigits:3});
export function numeric(row) {
  const value = row.value.trim();
  return row.qc==='received' && /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(value) && Number.isFinite(Number(value)) ? Number(value) : null;
}
export function unitKey(row){return row.unit_id+'|'+(row.unit||'');}
export function selectRows(rows,cycle,unit,from,until) {
  return rows.filter(r=>r.cycle===cycle && unitKey(r)===unit && (!from || r.timestamp_utc.slice(0,10)>=from) && (!until || r.timestamp_utc.slice(0,10)<=until)).sort((a,b)=>a.timestamp_utc.localeCompare(b.timestamp_utc));
}
export function csvCell(value) {
  let s=String(value??'');
  if(/^[\s]*[=+@\-]/.test(s) && !/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(s)) s="'"+s;
  if(/^[\t\r]/.test(s)) s="'"+s;
  return '"'+s.replaceAll('"','""')+'"';
}
export function makeCsv(rows,station,series,version) {
  const fields=['station','series','timestamp_utc','value','unit_id','unit','cycle','qc','public_version'];
  return '\uFEFF'+[fields,...rows.map(r=>[station,series,r.timestamp_utc,r.value,r.unit_id,r.unit||'',r.cycle,r.qc,version])].map(r=>r.map(csvCell).join(',')).join('\r\n')+'\r\n';
}
export function chartSegments(rows,cycle) {
  let previous=null,segments=[],segment=[];
  for(const row of rows){
    const v=numeric(row),t=Date.parse(row.timestamp_utc);
    if(v===null || (previous!==null && t-previous>intervals[cycle]*1.5)){
      if(segment.length) segments.push(segment);
      segment=[];
    }
    if(v!==null) segment.push([t,v]);
    previous=t;
  }
  if(segment.length) segments.push(segment);
  return segments;
}
// Für große Reihen pro Zeitfenster Minimum und Maximum behalten.
export function simplify(points,limit=1200) {
  if(points.length<=limit) return points;
  const result=[points[0]],step=Math.ceil(points.length/(limit/2));
  for(let i=1;i<points.length-1;i+=step){
    const chunk=points.slice(i,Math.min(i+step,points.length-1));
    const min=chunk.reduce((a,b)=>a[1]<=b[1]?a:b),max=chunk.reduce((a,b)=>a[1]>=b[1]?a:b);
    for(const p of [min,max].sort((a,b)=>a[0]-b[0])) if(result[result.length-1]!==p) result.push(p);
  }
  result.push(points[points.length-1]);return result;
}
function displayTime(value){return value?new Date(value).toLocaleString('de-DE',{timeZone:'UTC',dateStyle:'medium',timeStyle:'short'})+' UTC':'—';}
function download(raw,type,name){const url=URL.createObjectURL(new Blob([raw],{type})),a=document.createElement('a');a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);}
async function getData(file,version){
  const url=version?file+'?v='+encodeURIComponent(version):file;
  const response=await fetch(url,{cache:version?'force-cache':'no-cache'});
  if(!response.ok)throw Error('Die Daten konnten nicht geladen werden. Bitte später erneut versuchen.');
  return response.json();
}
async function init(){
  const $=id=>document.getElementById(id);
  let index,rows=[],filtered=[],periods=[],generation=0,loaded=false,databasePromise;
  const cycleKeys={'5min':1,'30min':2,'4hour':3,'1day':4};
  // Eine Datei; ihre bekannte Größe vermeidet zusätzliche HEAD-Anfragen.
  const database=()=>databasePromise ||= import('./vendor/sqlite-httpvfs.js').then(({createDbWorker})=>createDbWorker([{from:'inline',config:{serverMode:'chunked',requestChunkSize:4096,serverChunkSize:index.bytes,databaseLengthBytes:index.bytes,suffixLength:1,urlPrefix:new URL(index.database_file,location.href).href+'?part='}}],new URL('vendor/sqlite.worker.js',location.href).href,new URL('vendor/sql-wasm.wasm',location.href).href));
  const message=(text,error=false)=>{$('message').textContent=text;$('message').classList.toggle('error',error);};
  const station=()=>index.stations.find(s=>s.id===$('station').value);
  const series=()=>station()?.series.find(s=>s.id===$('series').value);
  const options=(id,values)=>{$(id).replaceChildren(...values.map(([value,label])=>new Option(label,value)));};
  const renderChart=()=>{
    const host=$('chart');host.replaceChildren();
    const segments=chartSegments(filtered,$('cycle').value),points=segments.flat();
    $('chart-detail').textContent=filtered.length>1200?'Für die Anzeige verdichtet · CSV vollständig':'UTC · '+cycleLabels[$('cycle').value];
    if(!points.length){host.textContent='Keine numerischen Messwerte in dieser Auswahl.';return;}
    let min=Infinity,max=-Infinity;
    for(const [,v]of points){min=Math.min(min,v);max=Math.max(max,v);}
    const padding=(max-min)*.1||1;min-=padding;max+=padding;
    const left=64,right=24,top=18,bottom=40,width=900,height=300;
    const start=Date.parse(filtered[0].timestamp_utc),end=Date.parse(filtered[filtered.length-1].timestamp_utc);
    const x=t=>left+(t-start)/(end-start||1)*(width-left-right),y=v=>height-bottom-(v-min)/(max-min)*(height-top-bottom);
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox',`0 0 ${width} ${height}`);svg.setAttribute('aria-hidden','true');
    const el=(name,attrs,text)=>{const n=document.createElementNS(svg.namespaceURI,name);for(const[k,v]of Object.entries(attrs))n.setAttribute(k,v);if(text)n.textContent=text;svg.append(n);return n;};
    for(let i=0;i<5;i++){const v=min+(max-min)*i/4,pos=y(v);el('line',{x1:left,y1:pos,x2:width-right,y2:pos,stroke:'#e4ebee'});el('text',{x:left-12,y:pos+4,'text-anchor':'end'},de.format(v));}
    for(let i=0;i<3;i++){const t=start+(end-start)*i/2;el('text',{x:x(t),y:height-10,'text-anchor':i===0?'start':i===2?'end':'middle'},new Date(t).toLocaleDateString('de-DE',{timeZone:'UTC',day:'2-digit',month:'2-digit',year:'2-digit'}));}
    for(const segment of segments){
      const sampled=simplify(segment);
      if(sampled.length===1){el('circle',{cx:x(sampled[0][0]),cy:y(sampled[0][1]),r:3,fill:'#14776b'});continue;}
      el('path',{d:sampled.map(([t,v],i)=>(i?'L':'M')+x(t).toFixed(2)+','+y(v).toFixed(2)).join(' '),fill:'none',stroke:'#14776b','stroke-width':2,'vector-effect':'non-scaling-stroke','stroke-linejoin':'round'});
    }
    host.append(svg);host.setAttribute('aria-label',`${series().label}, ${filtered.length} Messpunkte, Minimum ${de.format(min+padding)}, Maximum ${de.format(max-padding)}.`);
  };
  const render=()=>{
    if(!loaded)return;
    const from=$('from').value,until=$('until').value;
    if(from&&until&&from>until){message('Der Beginn muss vor dem Ende liegen.',true);return;}
    message('Gespeicherter Datenstand · '+displayTime(index.last_collection_utc));
    filtered=selectRows(rows,$('cycle').value,$('unit').value,from,until);
    const values=filtered.map(numeric).filter(v=>v!==null);
    let min=Infinity,max=-Infinity;for(const value of values){min=Math.min(min,value);max=Math.max(max,value);}
    const latest=[...filtered].reverse().find(r=>numeric(r)!==null);
    $('latest').textContent=latest?de.format(numeric(latest)):'—';$('unit-label').textContent=latest?.unit||series().unit_label||'Einheit siehe Kennung';$('latest-time').textContent=latest?displayTime(latest.timestamp_utc):'Kein empfangener numerischer Wert';
    $('extent').textContent=values.length?de.format(min)+' / '+de.format(max):'—';$('count').textContent=de.format(filtered.length);
    $('range').textContent=filtered.length?filtered[0].timestamp_utc.slice(0,10)+' bis '+filtered[filtered.length-1].timestamp_utc.slice(0,10):'Keine Messpunkte im Zeitraum';
    $('rows').replaceChildren(...filtered.slice(-50).reverse().map(r=>{const tr=document.createElement('tr');for(const v of [displayTime(r.timestamp_utc),r.value,(r.unit||'—')+' · '+(r.unit_id||'—'),r.qc]){const td=document.createElement('td');td.textContent=v;tr.append(td);}return tr;}));
    $('csv').disabled=!filtered.length;renderChart();
  };
  const loadRange=async()=>{
    const request=++generation,s=series();loaded=false;$('csv').disabled=true;
    if(!s)return;
    const from=$('from').value,until=$('until').value;
    if(!from||!until||from>until){message('Bitte einen gültigen Zeitraum wählen.',true);return;}
    message('Messwerte für den gewählten Zeitraum werden abgefragt …');
    try{
      const worker=await database();
      const start=Date.parse(from+'T00:00:00Z')/1000,end=Date.parse(until+'T00:00:00Z')/1000+86400;
      const result=await worker.db.exec(`SELECT strftime('%Y-%m-%dT%H:%M:%SZ',m.time_utc,'unixepoch') AS timestamp_utc,
        m.value,u.unit_id,u.unit,c.cycle,q.qc FROM measurements m JOIN units u USING(unit_key)
        JOIN cycles c USING(cycle_key) JOIN quality q USING(qc_key)
        WHERE m.series_key=? AND m.cycle_key=? AND m.time_utc>=? AND m.time_utc<? ORDER BY m.time_utc`,
        [s.series_key,cycleKeys[$('cycle').value],start,end]);
      if(request!==generation)return;
      rows=result.length?result[0].values.map(row=>Object.fromEntries(result[0].columns.map((key,i)=>[key,row[i]]))):[];
      const previous=$('unit').value,units=[...new Set(rows.map(unitKey))].sort();
      options('unit',units.map(u=>[u,(u.split('|')[1]||'Einheit unbekannt')+' · Kennung '+(u.split('|')[0]||'fehlt')]));
      if(units.includes(previous))$('unit').value=previous;
      $('unit-control').hidden=units.length<=1;loaded=true;render();
    }catch(error){if(request===generation){$('chart').textContent='Messreihe nicht verfügbar.';message('SQLite-Abfrage fehlgeschlagen: '+error.message,true);}}
  };
  const setPeriod=days=>{
    const bounds=series()?.ranges[$('cycle').value];if(!bounds)return;
    const end=new Date(bounds.until.slice(0,10)+'T00:00:00Z'),start=new Date(end);
    start.setUTCDate(start.getUTCDate()-days+1);$('from').value=start.toISOString().slice(0,10);$('until').value=end.toISOString().slice(0,10);loadRange();
  };
  const loadSeries=()=>{
    const s=series();generation++;loaded=false;rows=[];filtered=[];
    $('rows').replaceChildren();$('chart').textContent='Zeitraum wird geladen …';$('csv').disabled=true;
    if(!s)return;
    $('station-label').textContent=station().name;$('series-label').textContent=s.label;
    $('unit-label').textContent=s.unit_label||'Einheit siehe Messwert';options('cycle',s.cycles.map(c=>[c,cycleLabels[c]]));
    periods=s.periods||[];$('periods').hidden=!periods.length;$('period-list').replaceChildren();
    const labels={start_utc:'Gültig ab',end_utc:'Gültig bis (exklusiv)',model:'Sensormodell',height_m:'Messhöhe (m)',depth_m:'Messtiefe (m)',longitude:'Längengrad',latitude:'Breitengrad'};
    for(const period of periods){const box=document.createElement('div'),dl=document.createElement('dl');box.className='period';for(const[k,v]of Object.entries(period)){const dt=document.createElement('dt'),dd=document.createElement('dd');dt.textContent=labels[k]||k;dd.textContent=v??'Offen';dl.append(dt,dd);}box.append(dl);$('period-list').append(box);}
    setPeriod(1);
  };
  const loadStation=()=>{
    generation++;const s=station();options('series',s.series.map(r=>[r.id,r.label]));
    $('overview').replaceChildren(...s.series.map(item=>{
      const button=document.createElement('button'),label=document.createElement('span'),value=document.createElement('strong'),time=document.createElement('small');
      button.className='sensor-tile';label.textContent=item.label;
      const latest=item.latest,v=latest?numeric(latest):null;
      value.textContent=v===null?'—':de.format(v)+(latest.unit?' '+latest.unit:'');
      time.textContent=latest?displayTime(latest.timestamp_utc):'Noch kein Messwert';
      button.append(label,value,time);button.addEventListener('click',()=>{$('series').value=item.id;loadSeries();$('series-label').scrollIntoView({behavior:'smooth',block:'center'});});return button;
    }));loadSeries();
  };
  const sqlite=()=>{
    const a=document.createElement('a');a.href=index.database_file;
    a.download='ecowitt-'+index.version+'.sqlite3';document.body.append(a);a.click();a.remove();
    message('SQLite-Download gestartet.');
  };
  $('sqlite').addEventListener('click',sqlite);$('empty-sqlite').addEventListener('click',sqlite);
  $('csv').addEventListener('click',()=>{if(filtered.length)download(makeCsv(filtered,station().id,series().api_field||series().id,index.version),'text/csv;charset=utf-8',station().id+'-'+series().id+'.csv');});
  $('station').addEventListener('change',loadStation);$('series').addEventListener('change',loadSeries);
  for(const id of ['from','until','cycle'])$(id).addEventListener('change',loadRange);
  $('unit').addEventListener('change',render);
  $('day').addEventListener('click',()=>setPeriod(1));$('week').addEventListener('click',()=>setPeriod(7));$('month').addEventListener('click',()=>setPeriod(30));
  $('reset').addEventListener('click',()=>setPeriod(1));
  for(const [id,direction]of [['previous',-1],['next',1]])$(id).addEventListener('click',()=>{const left=new Date($('from').value+'T00:00:00Z'),right=new Date($('until').value+'T00:00:00Z'),days=Math.round((right-left)/86400000)+1;left.setUTCDate(left.getUTCDate()+direction*days);right.setUTCDate(right.getUTCDate()+direction*days);$('from').value=left.toISOString().slice(0,10);$('until').value=right.toISOString().slice(0,10);loadRange();});
  try{
    index=await getData('public-index.json');
    if(index.format!=='ecowitt-public-sqlite-v1'||!Array.isArray(index.stations)||typeof index.version!=='string')throw Error('Unbekannter Datenstand.');
    $('fetched').textContent=displayTime(index.last_collection_utc);$('collection').textContent=index.collection_status==='complete'?'Ohne gemeldete Abruffehler':'Teilstand';$('version').textContent=displayTime(index.created_utc);$('version').title=index.version;
    if(!index.stations.some(s=>s.series.length)){$('empty').hidden=false;message('Öffentlicher Datenstand · '+displayTime(index.created_utc));return;}
    index.stations=index.stations.filter(s=>s.series.length);options('station',index.stations.map(s=>[s.id,s.name]));$('workspace').hidden=false;await loadStation();
  }catch(error){message(error.message||'Datenstand nicht verfügbar.',true);}
}
if(typeof document!=='undefined')init();
