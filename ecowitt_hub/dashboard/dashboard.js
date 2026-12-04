// Only public files generated from the same SQLite extract are loaded.
const intervals = {'5min':300000,'30min':1800000,'4hour':14400000,'1day':86400000};

export const TRANSLATIONS = {
  de: {
    locale: 'de-DE',
    pageTitle: 'Ecowitt · Messdaten',
    brandSub: 'Datenhub',
    headerNote: 'Öffentliches Messarchiv',
    fieldFormLink: 'Feldaufnahme',
    eyebrow: 'BEOBACHTEN. VERSTEHEN. WEITERVERWENDEN.',
    headline: 'Wetter im Verlauf.',
    lead: 'Freigegebene Messreihen entdecken und als Datenbestand herunterladen.',
    archiveTop: 'Aus dem Archiv',
    archiveBottom: 'Für eigene Analysen',
    loading: 'Datenstand wird geladen …',
    selectionTitle: 'DATENAUSWAHL',
    station: 'Station',
    series: 'Messgröße',
    cycle: 'Auflösung',
    unit: 'Einheitenkennung',
    timezoneLabel: 'Zeitanzeige',
    tzUtc: 'UTC',
    tzLocal: 'Lokalzeit',
    day: 'Tag',
    week: 'Woche',
    month: 'Monat',
    fromUtc: 'Von (UTC)',
    untilUtc: 'Bis (UTC)',
    previous: 'Zurück',
    next: 'Weiter',
    reset: 'Letzter Messtag',
    asideNote: 'Angezeigt wird der gespeicherte Datenstand. Datumsfilter, CSV- und SQLite-Exporte verwenden stets UTC.',
    lastFetch: 'Letzter Abruf',
    collectionScope: 'Umfang des Abrufs',
    dataVersion: 'Datenversion',
    allSeries: 'Alle Messgrößen dieser Station',
    latestLabel: 'Letzter empfangener Wert',
    noValueInRange: 'Kein Wert im Zeitraum',
    minMaxLabel: 'Minimum / Maximum',
    numericInRange: 'Numerische Werte im Zeitraum',
    pointsLabel: 'Messpunkte',
    chartTitle: 'Zeitreihe',
    chartNote: 'Linien verbinden empfangene numerische Werte. Fehlende Werte und zeitliche Lücken unterbrechen die Linie; „empfangen“ bedeutet keine fachliche Validierung.',
    reuseTitle: 'Daten weiterverwenden',
    reuseLead: 'Die Auswahl als CSV oder den gesamten freigegebenen Bestand als SQLite herunterladen.',
    csvBtn: 'Auswahl als CSV',
    sqliteBtn: 'SQLite herunterladen',
    periodsTitle: 'Freigegebene Einsatzmetadaten',
    tableSummary: 'Messwerte ansehen',
    tableHint: '· die letzten 50 der Auswahl',
    colTimeUtc: 'Zeitpunkt (UTC)',
    colTimeLocal: 'Zeitpunkt (Lokal)',
    colValue: 'Wert',
    colUnit: 'Einheitenkennung',
    colStatus: 'Status',
    emptyTitle: 'Noch keine Messreihen freigegeben.',
    emptyText: 'Sobald ein Datenbestand zur Veröffentlichung freigegeben ist, erscheinen hier Stationen und Zeitreihen.',
    emptySqliteBtn: 'Leeren freigegebenen Bestand herunterladen',
    footerLeft: 'Ecowitt Datenhub · Öffentlicher Auszug',
    footerRight: 'Messdaten mit Zeit, Einheit und Datenstand.',
    cycles: {'5min':'5 Minuten','30min':'30 Minuten','4hour':'4 Stunden','1day':'1 Tag'},
    loadError: 'Die Daten konnten nicht geladen werden. Bitte später erneut versuchen.',
    unknownSnapshot: 'Unbekannter Datenstand.',
    unavailableSnapshot: 'Datenstand nicht verfügbar.',
    completeStatus: 'Ohne gemeldete Abruffehler',
    partialStatus: 'Teilstand',
    publicSnapshotPrefix: 'Öffentlicher Datenstand · ',
    savedSnapshotPrefix: 'Gespeicherter Datenstand · ',
    condensedDetail: 'Für die Anzeige verdichtet · CSV vollständig',
    noNumericValues: 'Keine numerischen Messwerte in dieser Auswahl.',
    invalidRangeOrder: 'Der Beginn muss vor dem Ende liegen.',
    invalidRange: 'Bitte einen gültigen Zeitraum wählen.',
    queryingRange: 'Messwerte für den gewählten Zeitraum werden abgefragt …',
    loadingPeriod: 'Zeitraum wird geladen …',
    seriesUnavailable: 'Messreihe nicht verfügbar.',
    sqliteErrorPrefix: 'SQLite-Abfrage fehlgeschlagen: ',
    unitSeeCode: 'Einheit siehe Kennung',
    unitSeeValue: 'Einheit siehe Messwert',
    unitUnknown: 'Einheit unbekannt',
    unitCodeWord: 'Kennung',
    missingWord: 'fehlt',
    noReceivedNumeric: 'Kein empfangener numerischer Wert',
    noPointsInRange: 'Keine Messpunkte im Zeitraum',
    rangeConnector: ' bis ',
    noMeasurementYet: 'Noch kein Messwert',
    sqliteStarted: 'SQLite-Download gestartet.',
    openEnd: 'Offen',
    chartAria: (label, count, minStr, maxStr) => `${label}, ${count} Messpunkte, Minimum ${minStr}, Maximum ${maxStr}.`,
    periodLabels: {start_utc:'Gültig ab',end_utc:'Gültig bis (exklusiv)',model:'Sensormodell',height_m:'Messhöhe (m)',depth_m:'Messtiefe (m)',longitude:'Längengrad',latitude:'Breitengrad'},
  },
  en: {
    locale: 'en-GB',
    pageTitle: 'Ecowitt · Weather Data',
    brandSub: 'Data Hub',
    headerNote: 'Public Measurement Archive',
    fieldFormLink: 'Field Survey',
    eyebrow: 'OBSERVE. UNDERSTAND. REUSE.',
    headline: 'Weather over time.',
    lead: 'Explore published measurement series and download the dataset.',
    archiveTop: 'From the archive',
    archiveBottom: 'Ready for analysis',
    loading: 'Loading dataset …',
    selectionTitle: 'DATA SELECTION',
    station: 'Station',
    series: 'Measurement',
    cycle: 'Resolution',
    unit: 'Unit identifier',
    timezoneLabel: 'Time display',
    tzUtc: 'UTC',
    tzLocal: 'Local time',
    day: 'Day',
    week: 'Week',
    month: 'Month',
    fromUtc: 'From (UTC)',
    untilUtc: 'Until (UTC)',
    previous: 'Previous',
    next: 'Next',
    reset: 'Latest day',
    asideNote: 'Showing the archived snapshot. Date filters, CSV exports, and SQLite downloads always use UTC.',
    lastFetch: 'Last collection',
    collectionScope: 'Collection status',
    dataVersion: 'Data version',
    allSeries: 'All measurements for this station',
    latestLabel: 'Latest received value',
    noValueInRange: 'No value in range',
    minMaxLabel: 'Minimum / Maximum',
    numericInRange: 'Numeric values in range',
    pointsLabel: 'Data points',
    chartTitle: 'Time series',
    chartNote: 'Lines connect received numeric observations. Missing values and time gaps break the line; "received" does not imply scientific validation.',
    reuseTitle: 'Reuse data',
    reuseLead: 'Download the selected series as CSV or the entire published extract as SQLite.',
    csvBtn: 'Selection as CSV',
    sqliteBtn: 'Download SQLite',
    periodsTitle: 'Published deployment metadata',
    tableSummary: 'Inspect observations',
    tableHint: '· latest 50 in selection',
    colTimeUtc: 'Timestamp (UTC)',
    colTimeLocal: 'Timestamp (Local)',
    colValue: 'Value',
    colUnit: 'Unit identifier',
    colStatus: 'Status',
    emptyTitle: 'No measurement series published yet.',
    emptyText: 'Stations and time series will appear here once a dataset has been published.',
    emptySqliteBtn: 'Download empty published extract',
    footerLeft: 'Ecowitt Data Hub · Public Extract',
    footerRight: 'Observations with timestamp, unit, and dataset version.',
    cycles: {'5min':'5 minutes','30min':'30 minutes','4hour':'4 hours','1day':'1 day'},
    loadError: 'Could not load dataset. Please try again later.',
    unknownSnapshot: 'Unknown dataset format.',
    unavailableSnapshot: 'Dataset unavailable.',
    completeStatus: 'No reported collection errors',
    partialStatus: 'Partial snapshot',
    publicSnapshotPrefix: 'Public snapshot · ',
    savedSnapshotPrefix: 'Archived snapshot · ',
    condensedDetail: 'Downsampled for display · CSV is complete',
    noNumericValues: 'No numeric observations in this selection.',
    invalidRangeOrder: 'Start date must be on or before end date.',
    invalidRange: 'Please choose a valid date range.',
    queryingRange: 'Querying observations for the selected range …',
    loadingPeriod: 'Loading period …',
    seriesUnavailable: 'Measurement series unavailable.',
    sqliteErrorPrefix: 'SQLite query failed: ',
    unitSeeCode: 'Unit per code',
    unitSeeValue: 'Unit per observation',
    unitUnknown: 'Unit unknown',
    unitCodeWord: 'Code',
    missingWord: 'missing',
    noReceivedNumeric: 'No received numeric value',
    noPointsInRange: 'No observations in range',
    rangeConnector: ' to ',
    noMeasurementYet: 'No observation yet',
    sqliteStarted: 'SQLite download started.',
    openEnd: 'Open',
    chartAria: (label, count, minStr, maxStr) => `${label}, ${count} observations, minimum ${minStr}, maximum ${maxStr}.`,
    periodLabels: {start_utc:'Valid from',end_utc:'Valid until (exclusive)',model:'Sensor model',height_m:'Height (m)',depth_m:'Depth (m)',longitude:'Longitude',latitude:'Latitude'},
  },
};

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
// Preserve min and max within each bucket for dense time series.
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
export function formatDisplayTime(value, lang='de', tz='utc') {
  if(!value) return '—';
  const loc = (TRANSLATIONS[lang] || TRANSLATIONS.de).locale;
  if(tz === 'local') {
    return new Date(value).toLocaleString(loc, {year:'numeric', month:'2-digit', day:'2-digit', hour:'2-digit', minute:'2-digit', timeZoneName:'short'});
  }
  return new Date(value).toLocaleString(loc, {timeZone:'UTC', dateStyle:'medium', timeStyle:'short'}) + ' UTC';
}
export function detectLanguage(search='', stored='') {
  const param = new URLSearchParams(search).get('lang');
  if(param === 'en' || param === 'de') return param;
  if(stored === 'en' || stored === 'de') return stored;
  return 'de';
}
function download(raw,type,name){const url=URL.createObjectURL(new Blob([raw],{type})),a=document.createElement('a');a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);}
async function getData(file,version,lang){
  const url=version?file+'?v='+encodeURIComponent(version):file;
  const response=await fetch(url,{cache:version?'force-cache':'no-cache'});
  if(!response.ok)throw Error(TRANSLATIONS[lang].loadError);
  return response.json();
}
async function init(){
  const $=id=>document.getElementById(id);
  let lang = detectLanguage(location.search, (()=>{try{return localStorage.getItem('ecowitt_lang')||'';}catch{return '';}})());
  let tz = (()=>{try{return localStorage.getItem('ecowitt_tz')==='local'?'local':'utc';}catch{return 'utc';}})();
  let index,rows=[],filtered=[],periods=[],generation=0,loaded=false,databasePromise;
  const cycleKeys={'5min':1,'30min':2,'4hour':3,'1day':4};
  const t=()=>TRANSLATIONS[lang];
  const fmt=()=>new Intl.NumberFormat(t().locale,{maximumFractionDigits:3});
  const localZoneName=()=>{try{return Intl.DateTimeFormat().resolvedOptions().timeZone||'Local';}catch{return 'Local';}};
  const displayTime=value=>formatDisplayTime(value,lang,tz);
  const seriesTitle=item=>(lang==='en'&&item?.label_en)?item.label_en:(item?.label||'');
  // Single database file; known length avoids extra HEAD requests.
  const database=()=>databasePromise ||= import('./vendor/sqlite-httpvfs.js').then(({createDbWorker})=>createDbWorker([{from:'inline',config:{serverMode:'chunked',requestChunkSize:4096,serverChunkSize:index.bytes,databaseLengthBytes:index.bytes,suffixLength:1,urlPrefix:new URL(index.database_file,location.href).href+'?part='}}],new URL('vendor/sqlite.worker.js',location.href).href,new URL('vendor/sql-wasm.wasm',location.href).href));
  const message=(text,error=false)=>{$('message').textContent=text;$('message').classList.toggle('error',error);};
  const station=()=>index.stations.find(s=>s.id===$('station').value);
  const series=()=>station()?.series.find(s=>s.id===$('series').value);
  const options=(id,values)=>{$(id).replaceChildren(...values.map(([value,label])=>new Option(label,value)));};

  const applyStaticI18n=()=>{
    const d=t();
    document.documentElement.lang=lang;
    document.title=d.pageTitle;
    for(const node of document.querySelectorAll('[data-i18n]')){
      const key=node.dataset.i18n;
      if(typeof d[key]==='string') node.textContent=d[key];
    }
    $('lang-de').setAttribute('aria-pressed',String(lang==='de'));
    $('lang-en').setAttribute('aria-pressed',String(lang==='en'));
    const tzSelect=$('timezone');
    tzSelect.options[0].textContent=d.tzUtc;
    tzSelect.options[1].textContent=`${d.tzLocal} (${localZoneName()})`;
    tzSelect.value=tz;
    $('time-col-header').textContent=tz==='local'?d.colTimeLocal:d.colTimeUtc;
  };

  const renderMeta=()=>{
    if(!index)return;
    const d=t();
    $('fetched').textContent=displayTime(index.last_collection_utc);
    $('collection').textContent=index.collection_status==='complete'?d.completeStatus:d.partialStatus;
    $('version').textContent=displayTime(index.created_utc);
    $('version').title=index.version;
  };

  const renderPeriods=()=>{
    const d=t();
    $('periods').hidden=!periods.length;$('period-list').replaceChildren();
    for(const period of periods){
      const box=document.createElement('div'),dl=document.createElement('dl');box.className='period';
      for(const[k,v]of Object.entries(period)){
        const dt=document.createElement('dt'),dd=document.createElement('dd');
        dt.textContent=d.periodLabels[k]||k;dd.textContent=v??d.openEnd;dl.append(dt,dd);
      }
      box.append(dl);$('period-list').append(box);
    }
  };

  const renderOverview=()=>{
    const s=station();if(!s)return;
    const d=t(),nf=fmt();
    $('overview').replaceChildren(...s.series.map(item=>{
      const button=document.createElement('button'),label=document.createElement('span'),value=document.createElement('strong'),time=document.createElement('small');
      button.className='sensor-tile';label.textContent=seriesTitle(item);
      const latest=item.latest,v=latest?numeric(latest):null;
      value.textContent=v===null?'—':nf.format(v)+(latest.unit?' '+latest.unit:'');
      time.textContent=latest?displayTime(latest.timestamp_utc):d.noMeasurementYet;
      button.append(label,value,time);button.addEventListener('click',()=>{$('series').value=item.id;loadSeries();$('series-label').scrollIntoView({behavior:'smooth',block:'center'});});return button;
    }));
  };

  const renderChart=()=>{
    const d=t(),nf=fmt();
    const host=$('chart');host.replaceChildren();
    const segments=chartSegments(filtered,$('cycle').value),points=segments.flat();
    const tzLabel=tz==='local'?localZoneName():'UTC';
    $('chart-detail').textContent=filtered.length>1200?d.condensedDetail:`${tzLabel} · ${d.cycles[$('cycle').value]}`;
    if(!points.length){host.textContent=d.noNumericValues;return;}
    let min=Infinity,max=-Infinity;
    for(const [,v]of points){min=Math.min(min,v);max=Math.max(max,v);}
    const padding=(max-min)*.1||1;min-=padding;max+=padding;
    const left=64,right=24,top=18,bottom=40,width=900,height=300;
    const start=Date.parse(filtered[0].timestamp_utc),end=Date.parse(filtered[filtered.length-1].timestamp_utc);
    const x=tm=>left+(tm-start)/(end-start||1)*(width-left-right),y=v=>height-bottom-(v-min)/(max-min)*(height-top-bottom);
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox',`0 0 ${width} ${height}`);svg.setAttribute('aria-hidden','true');
    const el=(name,attrs,text)=>{const n=document.createElementNS(svg.namespaceURI,name);for(const[k,v]of Object.entries(attrs))n.setAttribute(k,v);if(text)n.textContent=text;svg.append(n);return n;};
    for(let i=0;i<5;i++){const v=min+(max-min)*i/4,pos=y(v);el('line',{x1:left,y1:pos,x2:width-right,y2:pos,stroke:'#e4ebee'});el('text',{x:left-12,y:pos+4,'text-anchor':'end'},nf.format(v));}
    const dateOpts=tz==='local'?{day:'2-digit',month:'2-digit',year:'2-digit'}:{timeZone:'UTC',day:'2-digit',month:'2-digit',year:'2-digit'};
    for(let i=0;i<3;i++){const tm=start+(end-start)*i/2;el('text',{x:x(tm),y:height-10,'text-anchor':i===0?'start':i===2?'end':'middle'},new Date(tm).toLocaleDateString(d.locale,dateOpts));}
    for(const segment of segments){
      const sampled=simplify(segment);
      if(sampled.length===1){el('circle',{cx:x(sampled[0][0]),cy:y(sampled[0][1]),r:3,fill:'#14776b'});continue;}
      el('path',{d:sampled.map(([tm,v],i)=>(i?'L':'M')+x(tm).toFixed(2)+','+y(v).toFixed(2)).join(' '),fill:'none',stroke:'#14776b','stroke-width':2,'vector-effect':'non-scaling-stroke','stroke-linejoin':'round'});
    }
    host.append(svg);host.setAttribute('aria-label',d.chartAria(seriesTitle(series()),filtered.length,nf.format(min+padding),nf.format(max-padding)));
  };

  const render=()=>{
    if(!loaded)return;
    const d=t(),nf=fmt();
    const from=$('from').value,until=$('until').value;
    if(from&&until&&from>until){message(d.invalidRangeOrder,true);return;}
    message(d.savedSnapshotPrefix+displayTime(index.last_collection_utc));
    filtered=selectRows(rows,$('cycle').value,$('unit').value,from,until);
    const values=filtered.map(numeric).filter(v=>v!==null);
    let min=Infinity,max=-Infinity;for(const value of values){min=Math.min(min,value);max=Math.max(max,value);}
    const latest=[...filtered].reverse().find(r=>numeric(r)!==null);
    $('latest').textContent=latest?nf.format(numeric(latest)):'—';
    $('unit-label').textContent=latest?.unit||series().unit_label||d.unitSeeCode;
    $('latest-time').textContent=latest?displayTime(latest.timestamp_utc):d.noReceivedNumeric;
    $('extent').textContent=values.length?nf.format(min)+' / '+nf.format(max):'—';
    $('count').textContent=nf.format(filtered.length);
    $('range').textContent=filtered.length?filtered[0].timestamp_utc.slice(0,10)+d.rangeConnector+filtered[filtered.length-1].timestamp_utc.slice(0,10):d.noPointsInRange;
    $('rows').replaceChildren(...filtered.slice(-50).reverse().map(r=>{const tr=document.createElement('tr');for(const v of [displayTime(r.timestamp_utc),r.value,(r.unit||'—')+' · '+(r.unit_id||'—'),r.qc]){const td=document.createElement('td');td.textContent=v;tr.append(td);}return tr;}));
    $('csv').disabled=!filtered.length;renderChart();
  };

  const refreshUnitOptions=()=>{
    const d=t(),previous=$('unit').value,units=[...new Set(rows.map(unitKey))].sort();
    options('unit',units.map(u=>[u,(u.split('|')[1]||d.unitUnknown)+' · '+d.unitCodeWord+' '+(u.split('|')[0]||d.missingWord)]));
    if(units.includes(previous))$('unit').value=previous;
    $('unit-control').hidden=units.length<=1;
  };

  const loadRange=async()=>{
    const d=t(),request=++generation,s=series();loaded=false;$('csv').disabled=true;
    if(!s)return;
    const from=$('from').value,until=$('until').value;
    if(!from||!until||from>until){message(d.invalidRange,true);return;}
    message(d.queryingRange);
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
      refreshUnitOptions();
      loaded=true;render();
    }catch(error){if(request===generation){$('chart').textContent=t().seriesUnavailable;message(t().sqliteErrorPrefix+error.message,true);}}
  };

  const setPeriod=days=>{
    const bounds=series()?.ranges[$('cycle').value];if(!bounds)return;
    const end=new Date(bounds.until.slice(0,10)+'T00:00:00Z'),start=new Date(end);
    start.setUTCDate(start.getUTCDate()-days+1);$('from').value=start.toISOString().slice(0,10);$('until').value=end.toISOString().slice(0,10);loadRange();
  };

  const loadSeries=()=>{
    const d=t(),s=series();generation++;loaded=false;rows=[];filtered=[];
    $('rows').replaceChildren();$('chart').textContent=d.loadingPeriod;$('csv').disabled=true;
    if(!s)return;
    $('station-label').textContent=station().name;$('series-label').textContent=seriesTitle(s);
    $('unit-label').textContent=s.unit_label||d.unitSeeValue;options('cycle',s.cycles.map(c=>[c,d.cycles[c]]));
    periods=s.periods||[];renderPeriods();
    setPeriod(1);
  };

  const loadStation=()=>{
    generation++;const s=station();options('series',s.series.map(r=>[r.id,seriesTitle(r)]));
    renderOverview();loadSeries();
  };

  const refreshLanguageAndTz=()=>{
    applyStaticI18n();
    if(!index)return;
    renderMeta();
    if(!index.stations.length){message(t().publicSnapshotPrefix+displayTime(index.created_utc));return;}
    const selectedSeries=$('series').value,selectedCycle=$('cycle').value;
    options('series',station().series.map(r=>[r.id,seriesTitle(r)]));
    $('series').value=selectedSeries;
    const s=series();
    if(s){
      $('series-label').textContent=seriesTitle(s);
      options('cycle',s.cycles.map(c=>[c,t().cycles[c]]));
      if(s.cycles.includes(selectedCycle))$('cycle').value=selectedCycle;
    }
    renderOverview();
    renderPeriods();
    refreshUnitOptions();
    if(loaded)render();
  };

  for(const btn of [$('lang-de'),$('lang-en')]){
    btn.addEventListener('click',()=>{
      const next=btn.dataset.lang;
      if(next===lang)return;
      lang=next;
      try{localStorage.setItem('ecowitt_lang',lang);}catch{}
      refreshLanguageAndTz();
    });
  }
  $('timezone').addEventListener('change',()=>{
    tz=$('timezone').value==='local'?'local':'utc';
    try{localStorage.setItem('ecowitt_tz',tz);}catch{}
    refreshLanguageAndTz();
  });

  const sqlite=()=>{
    const a=document.createElement('a');a.href=index.database_file;
    a.download='ecowitt-'+index.version+'.sqlite3';document.body.append(a);a.click();a.remove();
    message(t().sqliteStarted);
  };
  $('sqlite').addEventListener('click',sqlite);$('empty-sqlite').addEventListener('click',sqlite);
  $('csv').addEventListener('click',()=>{if(filtered.length)download(makeCsv(filtered,station().id,series().api_field||series().id,index.version),'text/csv;charset=utf-8',station().id+'-'+series().id+'.csv');});
  $('station').addEventListener('change',loadStation);$('series').addEventListener('change',loadSeries);
  for(const id of ['from','until','cycle'])$(id).addEventListener('change',loadRange);
  $('unit').addEventListener('change',render);
  $('day').addEventListener('click',()=>setPeriod(1));$('week').addEventListener('click',()=>setPeriod(7));$('month').addEventListener('click',()=>setPeriod(30));
  $('reset').addEventListener('click',()=>setPeriod(1));
  for(const [id,direction]of [['previous',-1],['next',1]])$(id).addEventListener('click',()=>{const left=new Date($('from').value+'T00:00:00Z'),right=new Date($('until').value+'T00:00:00Z'),days=Math.round((right-left)/86400000)+1;left.setUTCDate(left.getUTCDate()+direction*days);right.setUTCDate(right.getUTCDate()+direction*days);$('from').value=left.toISOString().slice(0,10);$('until').value=right.toISOString().slice(0,10);loadRange();});
  applyStaticI18n();
  try{
    index=await getData('public-index.json',undefined,lang);
    if(index.format!=='ecowitt-public-sqlite-v1'||!Array.isArray(index.stations)||typeof index.version!=='string')throw Error(t().unknownSnapshot);
    renderMeta();
    if(!index.stations.some(s=>s.series.length)){$('empty').hidden=false;message(t().publicSnapshotPrefix+displayTime(index.created_utc));return;}
    index.stations=index.stations.filter(s=>s.series.length);options('station',index.stations.map(s=>[s.id,s.name]));$('workspace').hidden=false;await loadStation();
  }catch(error){message(error.message||t().unavailableSnapshot,true);}
}
if(typeof document!=='undefined')init();
