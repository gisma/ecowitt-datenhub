(async()=>{
const out=document.createElement('output');out.id='browser-test-result';document.body.append(out);let count=0;
const check=(v,label)=>{if(!v)throw Error(label);count++;};
const wait=async(fn)=>{for(let i=0;i<1000;i++){if(fn())return;await new Promise(r=>setTimeout(r,50));}throw Error('Zeitüberschreitung beim Laden');};
try{
await wait(()=>document.querySelectorAll('#overview button').length>0&&document.querySelector('#chart svg'));
check(document.querySelectorAll('#overview button').length===15,'Alle synthetischen Messreihen als Kacheln');
check(document.documentElement.scrollWidth<=innerWidth,'Kein horizontaler Seitenüberlauf');
check(document.getElementById('collection').textContent==='Ohne gemeldete Abruffehler','Abrufstatus');
document.getElementById('lang-en').click();
check(document.documentElement.lang==='en'&&document.getElementById('collection').textContent==='No reported collection errors','EN language switch');
const tzSel=document.getElementById('timezone');tzSel.value='local';tzSel.dispatchEvent(new Event('change'));
check(document.getElementById('time-col-header').textContent==='Timestamp (Local)','Local timezone switch');
tzSel.value='utc';tzSel.dispatchEvent(new Event('change'));
document.getElementById('lang-de').click();
check(document.documentElement.lang==='de'&&document.getElementById('time-col-header').textContent==='Zeitpunkt (UTC)','DE + UTC restore');
const select=document.getElementById('series');select.selectedIndex=3;select.dispatchEvent(new Event('change'));
await wait(()=>document.querySelector('#chart svg')&&document.getElementById('count').textContent==='144');
check(document.getElementById('rows').children.length===50,'Messwerttabelle begrenzt');
check(document.getElementById('unit-label').textContent==='%','Einheit aus Originalantwort');
const from=document.getElementById('from');from.value='2026-12-04';document.getElementById('until').value='2026-12-04';from.dispatchEvent(new Event('change'));
await wait(()=>document.getElementById('count').textContent==='0');check(document.getElementById('count').textContent==='0','Datum filtert Messwerte');
check(document.getElementById('csv').disabled,'Leere Auswahl ohne CSV');
document.getElementById('reset').click();await wait(()=>document.getElementById('count').textContent==='144');check(document.getElementById('count').textContent==='144','Zeitraum zurücksetzen');
document.getElementById('week').click();await wait(()=>!document.getElementById('csv').disabled);check(document.getElementById('from').value==='2026-11-27','Wochenwahl');document.getElementById('month').click();await wait(()=>document.getElementById('from').value==='2026-11-04');await wait(()=>!document.getElementById('csv').disabled);check(document.getElementById('until').value==='2026-12-03','Monatswahl');
let blob=null;const original=URL.createObjectURL;URL.createObjectURL=value=>{blob=value;return original(value);};
const oldClick=HTMLAnchorElement.prototype.click;HTMLAnchorElement.prototype.click=function(){};
document.getElementById('csv').click();await wait(()=>blob!==null);check((await blob.text()).includes('public_version'),'CSV mit Datenversion');
let sqliteLink='';HTMLAnchorElement.prototype.click=function(){sqliteLink=this.href;};document.getElementById('sqlite').click();check(new URL(sqliteLink).pathname.endsWith('.sqlite3'),'Direkter SQLite-Download ohne Laden in den Arbeitsspeicher');
HTMLAnchorElement.prototype.click=oldClick;URL.createObjectURL=original;
check(!document.getElementById('workspace').innerText.includes('PRIVATE-BATTERY'),'Keine privaten Prüfdaten im Dashboard');
out.textContent='OK: '+count+' Browserprüfungen; synthetische Daten.';
}catch(e){out.textContent='FEHLER: '+e.message;}
})();
