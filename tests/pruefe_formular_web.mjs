// Ausschließlich synthetische Installationen. Keine realen Geräte oder Netzabrufe.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import vm from 'node:vm';
import {fileURLToPath} from 'node:url';
const root=fileURLToPath(new URL('../',import.meta.url));
const definition=JSON.parse(fs.readFileSync(root+'ecowitt_hub/formular_schema.json','utf8'));
const template=fs.readFileSync(root+'ecowitt_hub/formular.html','utf8');
const script=template.match(/<script>\s*([\s\S]*?)<\/script>/)[1];
const context={document:{getElementById:()=>({textContent:JSON.stringify(definition)})}};
vm.createContext(context);
vm.runInContext(script.split('let data=emptyData()')[0]+'\nglobalThis.api={validate,emptyData,parseTime,UI,loc};',context);
assert.deepEqual(Object.keys(context.api.UI.de).sort(), Object.keys(context.api.UI.en).sort());
for(const g of definition.groups){assert(g.label_en&&g.quantities_en,'missing EN group i18n: '+g.id);}
for(const f of [...definition.hub_fields,...definition.deployment_fields,...definition.mapping_fields]){
 assert(f.label_en&&f.section_en&&f.help_en,'missing EN field i18n: '+f.name);
 if(f.type==='select')assert.deepEqual(Object.keys(f.options_en).sort(),Object.keys(f.options).sort(),'missing EN options: '+f.name);
}
const fixture=context.api.emptyData();
const blank=fields=>Object.fromEntries(fields.map(f=>[f.name,'']));
fixture.hubs.push({...blank(definition.hub_fields),hub_id:'SYNTHETISCH-HUB',name:'Synthetische Prüfinstallation',model:'SYNTHETISCH',firmware:'SYNTHETISCH',capacity_checked:'offen',longitude:'8',latitude:'50',location:'Synthetische Prüflage ohne realen Messort',installed_utc:'2026-01-01T00:00:00Z',notes:'Ausschließlich synthetische Prüfdaten.'});
for(const g of definition.groups)for(let channel=1;channel<=g.capacity;channel++)fixture.deployments[g.id].push({...blank(definition.deployment_fields),deployment_id:'SYNTHETISCH-'+g.id+'-'+channel,hub_id:'SYNTHETISCH-HUB',sensor_id:'SYNTHETISCH-GERAET-'+g.id+'-'+channel,model:'SYNTHETISCH',channel:String(channel),assignment_status:'offen',use_status:'aktiv',longitude:'8.001',latitude:'50.001',site_id:'SYNTHETISCH-MESSORT',site_status:'provisorisch',position_method:'Synthetischer Prüfpunkt',start_utc:'2026-01-01T00:00:00Z',observer:'SYNTHETISCH',notes:'Keine reale Sensorbelegung.'});
fixture.mappings.push({...blank(definition.mapping_fields),mapping_id:'SYNTHETISCH-MAPPING',deployment_id:'SYNTHETISCH-soil-16',variable:'synthetic_quantity',unit:'synthetic_unit',verification:'offen',time_support:'unbekannt'});
const {validate,parseTime}=context.api;
for(const model of [...definition.hub_models,...definition.groups.flatMap(group=>group.model_choices)]){
  assert.match(definition.model_references[model].url,/^https:\/\//);
}

assert.equal(validate(fixture).deployments.soil.length,16);
assert.equal(parseTime('2026-01-01'),parseTime('2026-01-01T00:00:00+01:00'));
assert.equal(parseTime('2026-07-01'),parseTime('2026-07-01T00:00:00+02:00'));
assert.equal((parseTime('2026-03-30')-parseTime('2026-03-29'))/3600000,23);
assert.equal((parseTime('2026-10-26')-parseTime('2026-10-25'))/3600000,25);
assert.throws(()=>parseTime('2026-02-30'));

const excessive=structuredClone(fixture);excessive.deployments.soil[15].channel='17';assert.throws(()=>validate(excessive));
const overlap=structuredClone(fixture);overlap.deployments.soil[15].channel='1';assert.throws(()=>validate(overlap));
const relocation=structuredClone(fixture),old=relocation.deployments.soil[0];old.end_utc='2026-03-01T12:00:00Z';relocation.deployments.soil.push({...old,deployment_id:'SYNTHETISCH-VERSETZT',start_utc:'2026-03-01T13:00:00+01:00',end_utc:'',longitude:'8.002'});assert.equal(validate(relocation).deployments.soil.length,17);
for(const date of ['2026-02-30T00:00:00Z','2026-01-01T00:00:00','2026-01-01T00:00:00+01:99'])assert.throws(()=>parseTime(date));
const invalid=structuredClone(fixture);invalid.mappings[0].verification='bestaetigt';assert.throws(()=>validate(invalid));
const html=fs.readFileSync(root+'web/index.html','utf8');
const embedded=html.match(/<script id="form-schema" type="application\/json">([^]*?)<\/script>/)[1];
assert.deepEqual(JSON.parse(embedded),{...definition,stations:[]});
assert.equal(html.replace(embedded,'__FORMULAR_SCHEMA__')
  .replace(/<a class="dashboard-link"[^>]+>[^<]+<\/a>/,'__DASHBOARD_LINK__'),template);
definition.stations=[
  {id:'synthetisch-eins',name:'Synthetische Prüfstation 1'},
  {id:'synthetisch-zwei',name:'Synthetische Prüfstation 2'},
];
const browserScript=`<script>
(async()=>{const result=document.createElement('output');result.id='browser-test-result';document.body.append(result);let checks=0;
const check=(condition,label)=>{if(!condition)throw Error(label);checks++;};
try{
const synthetic=${JSON.stringify(fixture).replaceAll('<','\\u003c')};
check(document.querySelectorAll('[role=tab]').length===20,'20 Tabs');
check(document.getElementById('dashboard-link').getAttribute('href')==='./dashboard/','Direkter Link zum Dashboard derselben Installation');
document.getElementById('lang-en').click();
check(document.documentElement.lang==='en'&&document.getElementById('download').textContent==='Download JSON'&&document.getElementById('dashboard-link').textContent==='Weather Dashboard','EN language toggle');
document.getElementById('lang-de').click();
check(document.documentElement.lang==='de'&&document.getElementById('download').textContent==='JSON herunterladen','DE language toggle');
check(document.querySelectorAll('.intake-flow li').length===4,'Ablauf mit vier Schritten');
check(form.elements.model.value===''&&document.querySelector('#device-cards a[href*="GW3000Manual.pdf"]'),'Hub-Handbuch vor Modellauswahl');
check(schema.model_references.GW3000.image.includes('GW3000'),'Zugeordnetes Herstellerfoto');
document.querySelector('#device-cards button[aria-label="GW3000 als Modell übernehmen"]').click();
check(form.elements.model.value==='GW3000','Modell aus der Seitenleiste übernehmen');
draftDirty=false;renderForm();
selectTab('soil');
check(!document.getElementById('hub-first').hidden,'Hinweis bei Sensorerfassung vor dem Hub');
check(form.elements.model.value===''&&document.querySelector('#device-cards a[href*="WH52UserManual.pdf"]'),'Sensorhandbuch vor Modellauswahl');
const soilModels=[...document.querySelectorAll('#device-cards .device-info strong')].map(entry=>entry.textContent);
check(JSON.stringify(soilModels)===JSON.stringify(schema.groups.find(group=>group.id==='soil').model_choices),'Modellliste folgt dem Sensor-Tab');
document.getElementById('go-hub').click();check(active==='hubs','Vom Hinweis zur Hub-Erfassung');

const fill=row=>{for(const [name,value]of Object.entries(row))fieldControls.get(name).set(value);};
const firstStation=schema.stations[0],picker=document.getElementById('station-picker');
picker.value=firstStation.id;picker.dispatchEvent(new Event('change'));
check(form.elements.name.value===firstStation.name&&form.elements.hub_station_id.value===firstStation.id,'Konfigurierte Station vorausgefüllt');
check(form.elements.longitude.value===''&&form.elements.model.value==='','Keine Standorte oder Modelle vorausgefüllt');
check(form.elements.installed_utc.type==='date','Kalender statt technischer Zeitzeichenfolge');
fieldControls.get('installed_utc').set('2026-07-01T09:10:11+02:00');
check(form.elements.installed_utc.value==='2026-07-01'&&fieldControls.get('installed_utc').get()==='2026-07-01T09:10:11+02:00','Bestehende genaue Zeit bleibt unverändert erhalten');
form.elements.installed_utc.value='2026-07-02';form.elements.installed_utc.dispatchEvent(new Event('input',{bubbles:true}));
check(fieldControls.get('installed_utc').get()==='2026-07-02','Neuer Tag ohne erfundene Uhrzeit');

fill({...synthetic.hubs[0],name:'Synthetischer Stationsentwurf',hub_station_id:firstStation.id});
form.requestSubmit();
check(picker.selectedOptions[0].textContent==='Synthetischer Stationsentwurf','Anzeigename in Stationsauswahl aktualisiert');
picker.value=schema.stations[1].id;picker.dispatchEvent(new Event('change'));
check(!data.hubs.length&&form.elements.hub_station_id.value===schema.stations[1].id,'Stationsentwürfe getrennt');
picker.value=firstStation.id;picker.dispatchEvent(new Event('change'));
check(data.hubs[0].name==='Synthetischer Stationsentwurf','Stationsentwurf nach Wechsel wiederhergestellt');
picker.value='';picker.dispatchEvent(new Event('change'));
const help=document.querySelector('[aria-controls="model-help"]');
help.click();check(!document.getElementById('model-help').hidden&&help.getAttribute('aria-expanded')==='true','Feldhilfe öffnen');
help.click();check(document.getElementById('model-help').hidden&&!draftDirty,'Feldhilfe schließt ohne Eingabeänderung');
fieldControls.get('model').set('GW3000');
check(form.elements.model.tagName==='SELECT'&&document.querySelector('.model-reference').href.includes('GW3000Manual.pdf'),'Technischer Link zum gewählten Hub');
fill(synthetic.hubs[0]);form.requestSubmit();check(data.hubs.length===1,'Hub über Formular erfassen');
selectTab('soil');check(form.elements.start_utc.type==='date'&&form.elements.end_utc.type==='date','Einsatzbeginn und Ende als Kalender');fill(synthetic.deployments.soil[15]);
fieldControls.get('model').set('WH52');
check(form.elements.model.tagName==='SELECT'&&[...form.elements.model.options].some(option=>option.value==='WN51'),'Ecowitt- und Fine-Offset-Modelle in der Bodenauswahl');
check([...document.querySelectorAll('.model-reference')].some(link=>link.href.includes('WH52UserManual.pdf')&&!link.hidden),'Technischer Link zum ausgewählten Sensor');
form.requestSubmit();check(data.deployments.soil.length===1,'Bodenkanal 16 erfassen');
check(data.deployments.soil[0].longitude!==data.hubs[0].longitude,'Eigener Sensorstandort');
selectTab('mappings');fill(synthetic.mappings[0]);form.requestSubmit();check(data.mappings.length===1,'Messgröße verknüpfen');
selectTab('soil');document.querySelector('#records button').click();form.elements.longitude.value='8.123';form.requestSubmit();check(data.deployments.soil[0].longitude==='8.123','Vorhandenen Einsatz bearbeiten');
fill({...synthetic.deployments.soil[15],deployment_id:'SYNTHETISCH-DOPPELT'});form.requestSubmit();check(data.deployments.soil.length===1&&document.getElementById('message').classList.contains('error'),'Mehrfachbelegung abweisen');
renderForm();form.elements.channel.value='17';check(form.elements.channel.validity.rangeOverflow,'Native Kanalgrenze');renderForm();
document.querySelector('#records button').click();
document.getElementById('move').click();
check(fieldControls.get('sensor_id').get()===synthetic.deployments.soil[15].sensor_id&&fieldControls.get('longitude').get()==='','Versetzen behält Sensor, fordert aber neuen Messort an');
fill({...synthetic.deployments.soil[15],deployment_id:'SYNTHETISCH-VERSETZT',model:'WH52',
      longitude:'8.22',site_id:'SYNTHETISCH-NEUER-ORT',start_utc:'2026-03-01T10:00:00Z'});
form.requestSubmit();
check(data.deployments.soil[0].end_utc===data.deployments.soil[1].start_utc&&data.deployments.soil.length===2,'Versetzung erhält den alten Einsatz');
document.querySelectorAll('#records button')[1].click();document.getElementById('replace').click();
check(fieldControls.get('sensor_id').get()===''&&fieldControls.get('model').get()==='','Ersatzgerät startet ohne Kennungen des alten Sensors');
fill({...data.deployments.soil[1],deployment_id:'SYNTHETISCH-AUSTAUSCH',model:'WH51',sensor_id:'SYNTHETISCH-ERSATZ',
      start_utc:'2026-04-01T10:00:00Z',assignment_status:'offen'});
form.requestSubmit();
check(data.deployments.soil[1].end_utc===data.deployments.soil[2].start_utc&&data.deployments.soil[2].site_id==='SYNTHETISCH-NEUER-ORT','Austausch hält Station und Messort fest');
selectTab('hubs');document.querySelector('#records button').click();document.getElementById('rename').click();
check(document.activeElement===form.elements.name,'Umbenennen fokussiert den Namen');
fieldControls.get('name').set('Synthetisch umbenannt');form.requestSubmit();
check(data.hubs[0].name==='Synthetisch umbenannt'&&data.hubs[0].hub_id===synthetic.hubs[0].hub_id,'Umbenennen erhält die Installations-ID');
document.querySelector('#records button').click();document.getElementById('replace').click();
fieldControls.get('model').set('GW1000');fieldControls.get('firmware').set('SYNTHETISCH');
fieldControls.get('installed_utc').set('2026-05-01T10:00:00Z');form.requestSubmit();
check(data.hubs[0].model==='GW1000'&&data.deployments.soil[2].end_utc==='2026-05-01T10:00:00Z','Hub-Austausch beendet alte Einsatzbelegungen ohne nachträgliche Kanalgrenze');

exportDirty=false;draftDirty=false;
const input=document.getElementById('import'),transfer=new DataTransfer();transfer.items.add(new File([JSON.stringify(synthetic)],'SYNTHETISCH.json',{type:'application/json'}));input.files=transfer.files;input.dispatchEvent(new Event('change'));await new Promise(r=>{const el=document.getElementById('message'),observer=new MutationObserver(()=>{observer.disconnect();r();});observer.observe(el,{childList:true});});check(data.deployments.soil.length===16,'Vollständigen Stand über Dateiimport laden');
const bad=new DataTransfer();bad.items.add(new File(['{}'],'SYNTHETISCH-UNGUELTIG.json',{type:'application/json'}));input.files=bad.files;input.dispatchEvent(new Event('change'));await new Promise(r=>{const el=document.getElementById('message'),observer=new MutationObserver(()=>{observer.disconnect();r();});observer.observe(el,{childList:true});});check(data.deployments.soil.length===16&&document.getElementById('message').classList.contains('error'),'Ungültiger Import erhält Stand');
for(const tab of tabInfo){selectTab(tab.id);check(document.querySelectorAll('#entry-form [name]').length===fieldList(tab.id).length,'Felder in '+tab.id);for(const field of fieldList(tab.id)){const panel=document.getElementById(field.name+'-help');check(Boolean(panel?.textContent&&document.querySelector('[aria-controls="'+panel.id+'"]')),'Hilfe für '+tab.id+' / '+field.name);}}
check(document.documentElement.scrollWidth<=window.innerWidth,'Kein horizontaler Überlauf');
result.textContent='OK: '+checks+' Browserprüfungen, ausschließlich synthetische Eingaben.';
}catch(error){result.textContent='FEHLER: '+error.message;}
})();
</script>`;
const offlineHtml=html.replace(embedded,JSON.stringify(definition).replaceAll('<','\\u003c'))
  .replace('</head>',`<meta http-equiv="Content-Security-Policy" content="connect-src 'none'; img-src data:"></head>`);
const browserFixture=join(tmpdir(),'ecowitt-web-browser-synthetisch.html');
fs.writeFileSync(browserFixture,offlineHtml.replace('</body>',browserScript+'</body>'));
console.log('JavaScript: Kapazitäten, Versetzung, Zeitangaben, Nachweispflicht und generierte HTML-Datei geprüft. Synthetischer Browserprüffall unter '+browserFixture+'.');
