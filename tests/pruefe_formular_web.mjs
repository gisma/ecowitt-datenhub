// Ausschließlich synthetische Installationen. Keine realen Geräte oder Netzabrufe.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import {fileURLToPath} from 'node:url';
const root=fileURLToPath(new URL('../',import.meta.url));
const definition=JSON.parse(fs.readFileSync(root+'ecowitt_hub/formular_schema.json','utf8'));
const template=fs.readFileSync(root+'ecowitt_hub/formular.html','utf8');
const script=template.match(/<script>\s*([\s\S]*?)<\/script>/)[1];
const context={document:{getElementById:()=>({textContent:JSON.stringify(definition)})}};
vm.createContext(context);
vm.runInContext(script.split('let data=emptyData()')[0]+'\nglobalThis.api={validate,emptyData,parseTime};',context);
const fixture=context.api.emptyData();
const blank=fields=>Object.fromEntries(fields.map(f=>[f.name,'']));
fixture.hubs.push({...blank(definition.hub_fields),hub_id:'SYNTHETISCH-HUB',name:'Synthetische Prüfinstallation',model:'SYNTHETISCH',firmware:'SYNTHETISCH',capacity_checked:'offen',longitude:'8',latitude:'50',location:'Synthetische Prüflage ohne realen Messort',installed_utc:'2026-01-01T00:00:00Z',notes:'Ausschließlich synthetische Prüfdaten.'});
for(const g of definition.groups)for(let channel=1;channel<=g.capacity;channel++)fixture.deployments[g.id].push({...blank(definition.deployment_fields),deployment_id:'SYNTHETISCH-'+g.id+'-'+channel,hub_id:'SYNTHETISCH-HUB',sensor_id:'SYNTHETISCH-GERAET-'+g.id+'-'+channel,model:'SYNTHETISCH',channel:String(channel),assignment_status:'offen',use_status:'aktiv',longitude:'8.001',latitude:'50.001',site_id:'SYNTHETISCH-MESSORT',site_status:'provisorisch',position_method:'Synthetischer Prüfpunkt',start_utc:'2026-01-01T00:00:00Z',observer:'SYNTHETISCH',notes:'Keine reale Sensorbelegung.'});
fixture.mappings.push({...blank(definition.mapping_fields),mapping_id:'SYNTHETISCH-MAPPING',deployment_id:'SYNTHETISCH-soil-16',variable:'synthetic_quantity',unit:'synthetic_unit',verification:'offen',time_support:'unbekannt'});
const {validate,parseTime}=context.api;
assert.equal(validate(fixture).deployments.soil.length,16);
const excessive=structuredClone(fixture);excessive.deployments.soil[15].channel='17';assert.throws(()=>validate(excessive));
const overlap=structuredClone(fixture);overlap.deployments.soil[15].channel='1';assert.throws(()=>validate(overlap));
const relocation=structuredClone(fixture),old=relocation.deployments.soil[0];old.end_utc='2026-03-01T12:00:00Z';relocation.deployments.soil.push({...old,deployment_id:'SYNTHETISCH-VERSETZT',start_utc:'2026-03-01T13:00:00+01:00',end_utc:'',longitude:'8.002'});assert.equal(validate(relocation).deployments.soil.length,17);
for(const date of ['2026-02-30T00:00:00Z','2026-01-01T00:00:00','2026-01-01T00:00:00+01:99'])assert.throws(()=>parseTime(date));
const invalid=structuredClone(fixture);invalid.mappings[0].verification='bestaetigt';assert.throws(()=>validate(invalid));
const html=fs.readFileSync(root+'web/index.html','utf8');
const embedded=html.match(/<script id="form-schema" type="application\/json">([^]*?)<\/script>/)[1];
assert.deepEqual(JSON.parse(embedded),definition);
assert.equal(html.replace(embedded,'__FORMULAR_SCHEMA__'),template);
const browserScript=`<script>
(async()=>{const result=document.createElement('output');result.id='browser-test-result';document.body.append(result);let checks=0;
const check=(condition,label)=>{if(!condition)throw Error(label);checks++;};
try{
const synthetic=${JSON.stringify(fixture).replaceAll('<','\\u003c')};
check(document.querySelectorAll('[role=tab]').length===20,'20 Tabs');
const fill=row=>{for(const [name,value]of Object.entries(row))form.elements[name].value=value;};
fill(synthetic.hubs[0]);form.requestSubmit();check(data.hubs.length===1,'Hub über Formular erfassen');
selectTab('soil');fill(synthetic.deployments.soil[15]);form.requestSubmit();check(data.deployments.soil.length===1,'Bodenkanal 16 erfassen');
check(data.deployments.soil[0].longitude!==data.hubs[0].longitude,'Eigener Sensorstandort');
selectTab('mappings');fill(synthetic.mappings[0]);form.requestSubmit();check(data.mappings.length===1,'Messgröße verknüpfen');
selectTab('soil');document.querySelector('#records button').click();form.elements.longitude.value='8.123';form.requestSubmit();check(data.deployments.soil[0].longitude==='8.123','Vorhandenen Einsatz bearbeiten');
fill({...synthetic.deployments.soil[15],deployment_id:'SYNTHETISCH-DOPPELT'});form.requestSubmit();check(data.deployments.soil.length===1&&document.getElementById('message').classList.contains('error'),'Mehrfachbelegung abweisen');
renderForm();form.elements.channel.value='17';check(form.elements.channel.validity.rangeOverflow,'Native Kanalgrenze');renderForm();
exportDirty=false;draftDirty=false;
const input=document.getElementById('import'),transfer=new DataTransfer();transfer.items.add(new File([JSON.stringify(synthetic)],'SYNTHETISCH.json',{type:'application/json'}));input.files=transfer.files;input.dispatchEvent(new Event('change'));await new Promise(r=>{const el=document.getElementById('message'),observer=new MutationObserver(()=>{observer.disconnect();r();});observer.observe(el,{childList:true});});check(data.deployments.soil.length===16,'Vollständigen Stand über Dateiimport laden');
const bad=new DataTransfer();bad.items.add(new File(['{}'],'SYNTHETISCH-UNGUELTIG.json',{type:'application/json'}));input.files=bad.files;input.dispatchEvent(new Event('change'));await new Promise(r=>{const el=document.getElementById('message'),observer=new MutationObserver(()=>{observer.disconnect();r();});observer.observe(el,{childList:true});});check(data.deployments.soil.length===16&&document.getElementById('message').classList.contains('error'),'Ungültiger Import erhält Stand');
for(const tab of tabInfo){selectTab(tab.id);check(document.querySelectorAll('#entry-form [name]').length===fieldList(tab.id).length,'Felder in '+tab.id);}
check(document.documentElement.scrollWidth<=window.innerWidth,'Kein horizontaler Überlauf');
result.textContent='OK: '+checks+' Browserprüfungen, ausschließlich synthetische Eingaben.';
}catch(error){result.textContent='FEHLER: '+error.message;}
})();
</script>`;
fs.writeFileSync('/tmp/ecowitt-web-browser-synthetisch.html',html.replace('</body>',browserScript+'</body>'));
console.log('JavaScript: Kapazitäten, Versetzung, Zeitangaben, Nachweispflicht und generierte HTML-Datei geprüft. Synthetischer Browserprüffall unter /tmp/ecowitt-web-browser-synthetisch.html.');
