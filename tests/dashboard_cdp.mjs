import {createRequire} from 'node:module';
const WebSocketClient=globalThis.WebSocket||createRequire(import.meta.url)('undici').WebSocket;
// Lokale Chrome-Prüfung mit echter Wartezeit für Worker/WASM; nur synthetische Daten.
const [port,url]=process.argv.slice(2);
const targets=await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
const target=targets.find(t=>t.type==='page'&&t.url===url);
if(!target)throw Error('Prüfseite nicht gefunden.');
const ws=new WebSocketClient(target.webSocketDebuggerUrl),pending=new Map();let sequence=0;
await new Promise((ok,no)=>{ws.addEventListener('open',ok,{once:true});ws.addEventListener('error',no,{once:true});});
ws.addEventListener('message',e=>{const message=JSON.parse(e.data);if(message.id){const p=pending.get(message.id);if(p){pending.delete(message.id);message.error?p.reject(Error(JSON.stringify(message.error))):p.resolve(message.result);}}else if(message.method==='Runtime.exceptionThrown'){process.stderr.write(JSON.stringify(message.params.exceptionDetails)+'\n');}});
const call=(method,params={})=>new Promise((resolve,reject)=>{const id=++sequence;pending.set(id,{resolve,reject});ws.send(JSON.stringify({id,method,params}));});
await call('Runtime.enable');
for(let i=0;i<350;i++){
 const result=await call('Runtime.evaluate',{expression:"document.getElementById('browser-test-result')?.textContent",returnByValue:true});
 const value=result.result?.value;
 if(value){const dom=await call('Runtime.evaluate',{expression:'document.documentElement.outerHTML',returnByValue:true});process.stdout.write(dom.result.value);ws.close();process.exit(value.startsWith('OK:')?0:1);}
 await new Promise(r=>setTimeout(r,100));
}
const state=await call('Runtime.evaluate',{expression:"document.getElementById('message')?.textContent",returnByValue:true});
process.stderr.write('Zeitüberschreitung: '+state.result.value+'\n');ws.close();process.exit(1);
