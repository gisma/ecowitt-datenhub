// Reproduzierbar mit sql.js-httpvfs@0.8.12 und esbuild@0.25.0.
import {build} from 'esbuild';
import fs from 'node:fs';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
const require=createRequire(import.meta.url),target=new URL('../ecowitt_hub/dashboard/vendor/',import.meta.url);
fs.mkdirSync(target,{recursive:true});
await build({entryPoints:[new URL('./sqlite-browser-entry.js',import.meta.url).pathname],bundle:true,format:'esm',minify:true,outfile:new URL('sqlite-httpvfs.js',target).pathname,legalComments:'eof'});
const root=new URL('./',pathToFileURL(require.resolve('sql.js-httpvfs/package.json')));
for(const name of ['sqlite.worker.js','sql-wasm.wasm'])fs.copyFileSync(new URL('dist/'+name,root),new URL(name,target));
fs.copyFileSync(new URL('LICENSE',root),new URL('LICENSE-sql.js-httpvfs.txt',target));
fs.copyFileSync(require.resolve('comlink/LICENSE'),new URL('LICENSE-comlink.txt',target));
