import { mkdir, readFile, readdir, writeFile, copyFile } from 'node:fs/promises';
await mkdir('dist/server', {recursive:true});
await mkdir('dist/.openai', {recursive:true});
const [html,app,ui,source,resumeSkills]=await Promise.all([
  readFile('worker/dashboard.html','utf8'),readFile('worker/workbench.js','utf8'),
  readFile('worker/ui.js','utf8'),readFile('worker/index.js','utf8'),readFile('worker/resume-skills.js','utf8'),
]);
const modules={
  'import.mjs':'worker/resume-import.js',
  'ocr/engine.mjs':'node_modules/tesseract.js/dist/tesseract.esm.min.js',
  'ocr/worker.mjs':'node_modules/tesseract.js/dist/worker.min.js',
  'ocr/LICENSE.txt':'node_modules/tesseract.js/LICENSE.md',
  'pdf.mjs':'node_modules/pdfjs-dist/legacy/build/pdf.min.mjs',
  'pdf.worker.mjs':'node_modules/pdfjs-dist/legacy/build/pdf.worker.min.mjs',
  'fflate.mjs':'node_modules/fflate/esm/browser.js',
  'pdf-LICENSE.txt':'node_modules/pdfjs-dist/LICENSE',
  'fflate-LICENSE.txt':'node_modules/fflate/LICENSE',
};
const maps='node_modules/pdfjs-dist/cmaps';
const selected=(await readdir(maps)).filter(name=>/^(?:Adobe-Korea1|KSC|UniKS|Adobe-GB1|GB|UniGB|Adobe-Japan1|UniJIS|Adobe-CNS1|UniCNS|B5|ETen|HK)/.test(name));
const pdfResources=await Promise.all(['standard_fonts','wasm'].map(async dir=>{
  const directory='node_modules/pdfjs-dist/'+dir;
  return Promise.all((await readdir(directory)).map(async name=>[dir+'/'+name,{type:name.endsWith('.wasm')?'application/wasm':name.endsWith('.js')?'text/javascript; charset=utf-8':'application/octet-stream',base64:(await readFile(directory+'/'+name)).toString('base64')}]));
}));
const assets=Object.fromEntries(await Promise.all([
  ...pdfResources.flat().map(entry=>Promise.resolve(entry)),
  ...Object.entries(modules).map(async ([name,path])=>[name,{type:name.endsWith('.mjs')?'text/javascript; charset=utf-8':'text/plain; charset=utf-8',body:await readFile(path,'utf8')}]),
  ...selected.map(async name=>['cmaps/'+name,{type:'application/octet-stream',base64:(await readFile(maps+'/'+name)).toString('base64')}]),
]));
const declarations='const dashboard = '+JSON.stringify(html.replace('<!--UI_SCRIPT-->',()=>ui))+';\nconst resumeAssets = '+JSON.stringify(assets)+';\n';
await writeFile('dist/server/index.js',declarations+source+'\n'+app+'\n'+resumeSkills);
await copyFile('.openai/hosting.json','dist/.openai/hosting.json');
