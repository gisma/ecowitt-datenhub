// Ausschließlich synthetische Messwerte. Keine echten Geräte oder Messreihen.
import assert from 'node:assert/strict';
import fs from 'node:fs';
const script=fs.readFileSync(new URL('../ecowitt_hub/dashboard/dashboard.js',import.meta.url),'utf8');
const api=await import('data:text/javascript;base64,'+Buffer.from(script).toString('base64'));
const row=(stamp,value,qc='received',cycle='5min',unit_id='SYNTHETISCH',unit='TEST')=>({timestamp_utc:stamp,value,qc,cycle,unit_id,unit});
const rows=[row('2026-12-03T00:00:00Z','0'),row('2026-12-03T00:05:00Z','-2'),row('2026-12-03T00:10:00Z','','missing'),row('2026-12-03T01:00:00Z','4'),row('2026-12-03T00:00:00Z','99','received','30min'),row('2026-12-03T00:00:00Z','41','received','5min','ANDERE-EINHEIT')];
assert.equal(api.numeric(rows[0]),0);assert.equal(api.numeric(rows[1]),-2);assert.equal(api.numeric(rows[2]),null);
for(const v of ['',' ','NaN','Infinity','--','0x10','=1+1'])assert.equal(api.numeric(row('2026-12-03T00:00:00Z',v)),null);
const selected=api.selectRows(rows,'5min','SYNTHETISCH|TEST','2026-12-03','2026-12-03');
assert.equal(selected.length,4);assert.equal(api.selectRows(rows,'5min','SYNTHETISCH|TEST','2026-12-04','').length,0);
const parts=api.chartSegments(selected,'5min');assert.deepEqual(parts.map(p=>p.length),[2,1]);
assert.deepEqual(api.chartSegments([rows[0],rows[3]],'5min').map(p=>p.length),[1,1]);
const dense=Array.from({length:20000},(_,i)=>[i,i===500?999999:i===900?-999999:0]);
const simplified=api.simplify(dense);assert(simplified.length<1300);assert(simplified.some(p=>p[1]===999999));assert(simplified.some(p=>p[1]===-999999));
assert(api.csvCell('=HYPERLINK("synthetisch")').startsWith('"\''));assert.equal(api.csvCell('-2'),'"-2"');
const csv=api.makeCsv(selected,'SYNTHETISCHE-STATION','SYNTHETISCHE-REIHE','SYNTHETISCHE-VERSION');
assert(csv.includes('public_version'));assert(csv.includes('SYNTHETISCHE-VERSION'));assert(!csv.includes('source_sha256'));assert.equal(csv.split('\r\n').length,6);
// i18n dictionary parity and timezone formatting checks
assert.deepEqual(Object.keys(api.TRANSLATIONS.de).sort(), Object.keys(api.TRANSLATIONS.en).sort());
assert.equal(api.detectLanguage('?lang=en','de'),'en');
assert.equal(api.detectLanguage('','en'),'en');
assert.equal(api.detectLanguage('',''),'de');
assert(api.formatDisplayTime('2026-12-03T12:00:00Z','de','utc').endsWith(' UTC'));
assert(api.formatDisplayTime('2026-12-03T12:00:00Z','en','utc').endsWith(' UTC'));
assert.notEqual(api.formatDisplayTime('2026-12-03T12:00:00Z','en','local'),'—');
console.log('Dashboard: zero values, unit/cycle separation, date filters, gaps, downsampling, CSV provenance, DE/EN i18n, and UTC/local time formatting verified with synthetic data.');
