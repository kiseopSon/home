const maxBytes = 15 * 1024 * 1024;
const maxPages = 30;
const maxScans = 3;
const root = '/resume-assets/';

function normalized(text) {
  return text.normalize('NFC').replace(/\r\n?/g,'\n').replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g,'').trim();
}

async function plainText(bytes) {
  if (bytes[0]===0xff&&bytes[1]===0xfe) return new TextDecoder('utf-16le').decode(bytes);
  if (bytes[0]===0xfe&&bytes[1]===0xff) return new TextDecoder('utf-16be').decode(bytes);
  try{return new TextDecoder('utf-8',{fatal:true}).decode(bytes);}
  catch{return new TextDecoder('euc-kr',{fatal:true}).decode(bytes);}
}

async function docx(bytes) {
  const {unzipSync}=await import(root+'fflate.mjs');
  const names=/^word\/(?:document|header\d+|footer\d+)\.xml$/;
  let budget=8000000;
  const entries=unzipSync(bytes,{filter:entry=>{
    if(!names.test(entry.name)||entry.originalSize>budget)return false;
    budget-=entry.originalSize;
    return true;
  }});
  if (!entries['word/document.xml']) throw Error('DOCX 본문을 읽지 못했습니다. 파일을 다시 저장해 주세요.');
  const word='http://schemas.openxmlformats.org/wordprocessingml/2006/main';
  const ordered=['word/document.xml',...Object.keys(entries).filter(x=>x!=='word/document.xml').sort()];
  return ordered.map(name=>{
    const xml=new DOMParser().parseFromString(new TextDecoder().decode(entries[name]),'application/xml');
    if (xml.querySelector('parsererror')) throw Error('DOCX 문서가 손상되었습니다.');
    return [...xml.getElementsByTagNameNS(word,'p')].map(p=>[...p.getElementsByTagNameNS(word,'t')].map(t=>t.textContent).join('')).join('\n');
  }).join('\n');
}

async function scanImage(canvas) {
  return canvas.toDataURL('image/jpeg',.79);
}

async function pdf(bytes,method,progress) {
  const lib=await import(root+'pdf.mjs');
  lib.GlobalWorkerOptions.workerSrc=root+'pdf.worker.mjs';
  const loading=lib.getDocument({data:bytes,cMapUrl:root+'cmaps/',cMapPacked:true,standardFontDataUrl:root+'standard_fonts/',wasmUrl:root+'wasm/',isEvalSupported:false,disableFontFace:false});
  try{
    const doc=await loading.promise;
    const pages=[], scans=[];
    let missing=0;
    for(let i=1;i<=Math.min(doc.numPages,maxPages);i++){
      const page=await doc.getPage(i);
      const text=(await page.getTextContent()).items.filter(x=>typeof x.str==='string').map(x=>x.str+(x.hasEOL?'\n':' ')).join('').trim();
      if (text) pages.push(text);
      else {
        const pos=pages.push(text)-1;
        missing++;
        if (scans.length<maxScans){
          const view=page.getViewport({scale:1});
          const viewport=page.getViewport({scale:Math.min(2.5,1900/Math.max(view.width,view.height))});
          const canvas=document.createElement('canvas');
          canvas.width=Math.ceil(viewport.width);canvas.height=Math.ceil(viewport.height);
          await page.render({canvas,viewport}).promise;
          scans.push({pos,image:await scanImage(canvas)});
          canvas.width=canvas.height=0;
        }
      }
      page.cleanup();
    }
    if(scans.length){
      const result=await recognizeImages(scans.map(x=>x.image),method,progress);
      for(let i=0;i<scans.length;i++) pages[scans[i].pos]=result.pages[i]||pages[scans[i].pos];
    }
    const warnings=[];
    if(doc.numPages>maxPages)warnings.push('PDF의 처음 '+maxPages+'쪽을 읽었습니다.');
    if(missing>scans.length)warnings.push('텍스트를 읽지 못한 스캔 페이지 '+(missing-scans.length)+'쪽이 있습니다.');
    return {text:pages.join('\n\n'),warnings};
  }catch(err){
    if(err.name==='PasswordException')throw Error('암호로 잠긴 PDF입니다. 암호를 해제한 사본을 올려 주세요.');
    throw err;
  }finally{await loading.destroy();}
}

async function runOcr(images){
  const response=await fetch('/api/work/resume/ocr',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({images})});
  const result=await response.json();
  if(!response.ok)throw Error(result.error||'이미지에서 텍스트를 추출하지 못했습니다.');
  return result;
}

async function recognizeImages(images,method,progress) {
  if(method==='openai'){
    progress('OpenAI에서 이미지 글자를 읽는 중입니다.');
    return runOcr(images);
  }
  progress('한글·영문 문자 인식 엔진을 준비하고 있습니다. 처음 실행은 시간이 걸릴 수 있습니다.');
  const asset=new URL(root+'ocr/',location.origin).href;
  const mirrors=['https://cdn.jsdelivr.net/npm/','https://unpkg.com/'];
  const language=async code=>{
    const path='@tesseract.js-data/'+code+'@1.0.0/4.0.0_best_int/'+code+'.traineddata.gz';
    for(const mirror of mirrors){
      try{
        const response=await fetch(mirror+path,{credentials:'omit',signal:AbortSignal.timeout(20000)});
        if(response.ok)return {code,data:new Uint8Array(await response.arrayBuffer())};
      }catch{/* Try the alternate public resource mirror. */}
    }
    throw Error('한글·영문 문자 인식 모델을 내려받지 못했습니다.');
  };
  let worker, timer, cancelled=false, fail;
  const failed=new Promise((_,reject)=>{fail=reject;});
  try{
    const task=(async()=>{
      const [{default:{createWorker}},...languages]=await Promise.all([import(asset+'engine.mjs'),language('kor'),language('eng')]);
      if(cancelled)return null;
      worker=await createWorker(languages,1,{
        workerPath:asset+'worker.mjs',workerBlobURL:false,
        corePath:mirrors[0]+'tesseract.js-core@6.0.0/tesseract-core-lstm.wasm.js',
        logger:msg=>{if(msg.status==='recognizing text')progress('이미지에서 글자를 추출하는 중입니다. '+Math.round(msg.progress*100)+'%');},
        errorHandler: fail,
      });
      if(cancelled){await worker.terminate();return null;}
      const pages=[];
      for(const image of images) pages.push((await worker.recognize(image)).data.text);
      return {pages};
    })();
    timer=setTimeout(()=>fail(Error('OCR timeout')),120000);
    return await Promise.race([task,failed]);
  }catch{
    throw Error('브라우저 문자 인식을 완료하지 못했습니다. 연결을 확인하고 다시 시도해 주세요.');
  }finally{
    cancelled=true;clearTimeout(timer);
    if(worker)await worker.terminate();
  }
}

async function imageForOcr(file) {
  let bitmap;
  if(typeof createImageBitmap==='function'){
    try{bitmap=await createImageBitmap(file);}catch{/* Some browsers decode via an image element. */}
  }
  if(!bitmap){
    const url=URL.createObjectURL(file);
    try{
      bitmap=await new Promise((resolve,reject)=>{
        const image=new Image();
        image.onload=()=>resolve(image);
        image.onerror=()=>reject(Error('이미지를 열 수 없습니다. 손상되지 않은 JPG, PNG 또는 WEBP 파일을 선택해 주세요.'));
        image.src=url;
      });
    }finally{URL.revokeObjectURL(url);}
  }
  try{
    const scale=Math.min(1,1900/Math.max(bitmap.width,bitmap.height));
    const canvas=document.createElement('canvas');
    canvas.width=Math.max(1,Math.round(bitmap.width*scale));
    canvas.height=Math.max(1,Math.round(bitmap.height*scale));
    const context=canvas.getContext('2d');
    context.fillStyle='#fff';context.fillRect(0,0,canvas.width,canvas.height);
    context.drawImage(bitmap,0,0,canvas.width,canvas.height);
    return await scanImage(canvas);
  }finally{bitmap.close?.();}
}

export async function extractResume(file,method='local',progress=()=>{}) {
  if(!file?.size)throw Error('이력서 파일을 선택해 주세요.');
  if(file.size>maxBytes)throw Error('이력서 파일은 15MB까지 올릴 수 있습니다.');
  const type=file.name.split('.').at(-1).toLowerCase();
  let result;
  if(['png','jpg','jpeg','webp'].includes(type)||/^image\/(jpeg|png|webp)$/i.test(file.type)){
    result={text:(await recognizeImages([await imageForOcr(file)],method,progress)).pages[0],warnings:[]};
  }else{
    const bytes=new Uint8Array(await file.arrayBuffer());
    if(type==='pdf')result=await pdf(bytes,method,progress);
    else if(type==='docx')result={text:await docx(bytes),warnings:[]};
    else if(['txt','md'].includes(type))result={text:await plainText(bytes),warnings:[]};
    else throw Error('PDF, DOCX, TXT, MD, PNG, JPG 또는 WEBP 파일을 선택하세요.');
  }
  result.text=normalized(result.text??'');
  if(!result.text)throw Error('읽을 수 있는 글자를 찾지 못했습니다. 더 선명한 이미지나 텍스트가 포함된 파일로 다시 시도해 주세요.');
  return result;
}

const resumeTech=['Java','Spring Boot','Spring','Python','FastAPI','JavaScript','TypeScript','React','Vue','Next.js','Node.js','Kotlin','Swift','Android','Flutter','PostgreSQL','MySQL','Oracle','Redis','Kafka','Airflow','Spark','Milvus','Docker','Kubernetes','AWS','GCP','Git','C++','C#','Golang','Elasticsearch','JPA','QueryDSL','Talend','OpenMetadata','MongoDB','Jenkins','Linux','Terraform','Django','Flask','GraphQL','gRPC','REST','HTML','CSS','Figma','TensorFlow','PyTorch'];
const escapePattern=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
export function draftResume(raw){
  const text=normalized(raw);
  const lines=text.split('\n').map(s=>s.trim()).filter(Boolean);
  const field=label=>lines.map(s=>s.match(new RegExp('^(?:'+label+')\\s*[:：]\\s*(.{1,200})$','i'))?.[1]).find(Boolean)??'';
  const name=field('이름|성명|name')||lines.slice(0,4).find(s=>/^[가-힣]{2,4}$/.test(s)&&!/^(이력서|자기소개|경력사항|지원자|개발자|포트폴리오)$/.test(s))||'';
  const summaryStart=lines.findIndex(s=>/^(소개|자기\s*소개|프로필|경력(?:\s*사항|\s*요약)?|프로젝트|업무\s*경험|experience|summary)\s*[:：]?(?:\s|$)/i.test(s));
  const summary=(summaryStart>=0?lines.slice(summaryStart):lines).join('\n');
  return {
    name,
    email:text.match(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/i)?.[0]??'',
    phone:text.match(/(?:\+82[\s.-]?(?:\(0\)\s*)?1[016789]|01[016789])[\s.-]?\d{3,4}[\s.-]?\d{4}(?!\d)/)?.[0]??'',
    role:field('희망\s*직군|희망\s*직무|지원\s*직무|지원\s*분야|target role')||text.match(/백[ -]?엔드|프론트[ -]?엔드|풀[ -]?스택|데이터\s*엔지니어|소프트웨어\s*엔지니어|백엔드\s*개발자|DevOps|Backend|Frontend/i)?.[0]||'',
    location:field('희망\s*지역|희망\s*근무지|preferred location'),
    skills:resumeTech.filter(s=>new RegExp('(?:^|[^a-z0-9_+#])'+escapePattern(s)+'(?=$|[^a-z0-9_+#])','i').test(text)).filter((s,_,list)=>s!=='Spring'||!list.includes('Spring Boot')).join(', '),
    summary,
  };
}
