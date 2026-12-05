const now = () => new Date().toISOString();
const userAgent = 'DevHiringObservatory/1.0';
const rules = [
  ['백엔드', /백[ -]?엔드|back[ -]?end|서버\s*개발|스프링|\bspring\b|\bjava\b/i],
  ['프론트엔드', /프론트[ -]?엔드|front[ -]?end|퍼블리셔|\breact\b|\bvue\b|웹\s*개발/i],
  ['풀스택', /풀[ -]?스택|full[ -]?stack/i],
  ['모바일', /앱\s*개발|안드로이드|\bandroid\b|\bios\b|\bflutter\b/i],
  ['데이터·AI', /데이터\s*엔지니어|data engineer|머신러닝|machine learning|mlops|ai\s*(개발|엔지니어|engineer)|\bllm\b/i],
  ['인프라·DevOps', /devops|sre\b|플랫폼\s*엔지니어|클라우드\s*엔지니어|인프라\s*엔지니어/i],
  ['임베디드·게임', /임베디드|펌웨어|게임\s*(개발|프로그래머)|\bunity\b|\bunreal\b/i],
  ['기타 개발', /소프트웨어\s*(개발|엔지니어)|software engineer|프로그래머|개발자|정보보안\s*엔지니어|보안\s*개발|테스트\s*자동화/i],
];
function classify(title, metadata = '') {
  if (/부동산\s*개발|영업\s*개발|사업\s*개발|상품\s*개발|인재\s*개발|개발\s*영업/i.test(title)) return [];
  const concrete = rules.slice(0,-1).filter(([,pattern]) => pattern.test(title+' '+metadata)).map(([label]) => label);
  if (concrete.length) return concrete;
  return rules.at(-1)[1].test(title+' '+metadata) ? ['기타 개발'] : [];
}
const clean = (s, max=400) => String(s??'').replace(/<[^>]*>/g,' ').replace(/&(?:amp|lt|gt|quot|apos|#39|nbsp);/gi, m => ({amp:'&',lt:'<',gt:'>',quot:'"',apos:"'",'#39':"'",nbsp:' '})[m.slice(1,-1).toLowerCase()]).replace(/\s+/g,' ').trim().slice(0,max);
function stamp(value) {
  if (!value) return null;
  const s = String(value).trim();
  const d = /^\d{8}$/.test(s) ? new Date(s.slice(0,4)+'-'+s.slice(4,6)+'-'+s.slice(6)+'T00:00:00+09:00') : /^\d{10}$/.test(s) ? new Date(Number(s)*1000) : new Date(s);
  return Number.isFinite(+d) ? d.toISOString() : null;
}
async function upstream(url, headers={}) {
  const response = await fetch(url,{headers,redirect:'error',signal:AbortSignal.timeout(9000)});
  if (!response.ok) throw new Error('원천 응답 HTTP '+response.status);
  return response;
}
const sources = {
  saramin: {
    name:'사람인', host:'www.saramin.co.kr', path:'/zf_user/search/recruit?searchword=개발자',
    crawlKey:'SARAMIN_CRAWL_ENABLED', apiKey:'SARAMIN_API_KEY', link:/[?&]rec_idx=(\d+)/i,
    async api(key) {
      const query = new URLSearchParams({'access-key':key,keywords:'개발자,백엔드,프론트엔드,풀스택,DevOps,데이터 엔지니어,AI 엔지니어,소프트웨어 엔지니어,앱 개발,임베디드,펌웨어,프로그래머',count:'100',sort:'pd'});
      const data = await (await upstream('https://oapi.saramin.co.kr/job-search?'+query,{Accept:'application/json'})).json();
      if (!Array.isArray(data.jobs?.job) && Number(data.jobs?.total)!==0) throw new Error('사람인 응답 형식 확인 필요');
      return (data.jobs?.job??[]).map(j=>({id:j.id,title:j.position?.title,company:j.company?.detail?.name,url:j.url,published:j['posting-timestamp'],metadata:[j.position?.['job-code']?.name,j.keyword].filter(Boolean).join(' '),location:j.position?.location?.name,career:j.position?.['experience-level']?.name}));
    },
  },
  jobkorea: {
    name:'잡코리아', host:'www.jobkorea.co.kr', path:'/Search/?stext=개발자',
    crawlKey:'JOBKOREA_CRAWL_ENABLED', apiKey:'JOBKOREA_API_URL', link:/\/Recruit\/GI_Read\/(\d+)/i,
    async api(raw) {
      const url = new URL(raw);
      if (url.protocol!=='https:' || !/(^|\.)jobkorea\.co\.kr$/i.test(url.hostname)) throw new Error('잡코리아 API 주소 확인 필요');
      const res = await upstream(url,{Accept:'application/xml'});
      const bytes = await res.arrayBuffer();
      const prefix = new TextDecoder().decode(bytes.slice(0,300));
      const xml = new TextDecoder(/euc-kr|ks_c_5601/i.test(prefix+' '+res.headers.get('content-type'))?'euc-kr':'utf-8').decode(bytes);
      if (!/<DataList[>\s]/i.test(xml)) throw new Error('잡코리아 응답 형식 확인 필요');
      return [...xml.matchAll(/<Items>([\s\S]*?)<\/Items>/gi)].map(([,item])=>{
        const get = name => item.match(new RegExp('<'+name+'>([\\s\\S]*?)</'+name+'>','i'))?.[1]?.trim().replace(/^<!\[CDATA\[([\s\S]*)\]\]>$/,'$1');
        return {id:get('GI_No'),title:get('GI_Subject'),company:get('C_Name'),url:get('JK_URL'),published:get('GI_W_Date'),metadata:get('GI_Keyword'),location:get('AreaName')||get('Area_Name'),career:({'1':'신입','2':'경력','3':'신입·경력','4':'경력 무관'})[get('GI_Career')]};
      });
    },
  },
};
function mode(source, env) {
  return env[source.apiKey] ? 'api' : env[source.crawlKey]==='true' ? 'crawl' : null;
}
function robotsAllows(body, path) {
  const groups = [];
  let group;
  for (const raw of body.split(/\r?\n/)) {
    const line = raw.split('#',1)[0].trim();
    const at = line.indexOf(':');
    if (at<0) continue;
    const key = line.slice(0,at).toLowerCase(), value = line.slice(at+1).trim();
    if (key==='user-agent') {
      if (!group || group.rules.length) groups.push(group={agents:[],rules:[]});
      group.agents.push(value.toLowerCase());
    } else if ((key==='allow'||key==='disallow') && group && value) group.rules.push({allow:key==='allow',value});
  }
  const specific = groups.filter(g=>g.agents.includes('devhiringobservatory'));
  const candidates = (specific.length?specific:groups.filter(g=>g.agents.includes('*'))).flatMap(g=>g.rules);
  const best = candidates.filter(({value})=>{
    const parts = value.replace(/\$$/,'').split('*').map(p=>p.replace(/[.*+?^\x24{}()|[\]\\]/g,'\\$&'));
    return new RegExp('^'+parts.join('.*')+(value.endsWith('$')?'$':'')).test(path);
  }).sort((a,b)=>b.value.length-a.value.length || Number(b.allow)-Number(a.allow))[0];
  return best?.allow ?? true;
}
async function crawl(source) {
  const url = new URL(source.path,'https://'+source.host);
  const headers = {'User-Agent':userAgent};
  const robots = await (await upstream(new URL('/robots.txt',url),headers)).text();
  if (!robotsAllows(robots,url.pathname+url.search)) throw new Error('robots.txt에서 수집 경로 제한');
  const links = [];
  let current;
  const parser = new HTMLRewriter().on('a[href]',{
    element(el) {
      current = null;
      let target;
      try { target = new URL(el.getAttribute('href'),url); } catch { return; }
      const id = target.href.match(source.link)?.[1];
      if (!id || target.hostname!==source.host) return;
      const item = {id,url:target.href,title:el.getAttribute('title')??'',company:''};
      el.onEndTag(()=>{if (clean(item.title).length>3) links.push(item); current=null;});
      current = item;
    },
    text(chunk) { if(current) current.title += ' '+chunk.text; },
  });
  await parser.transform(await upstream(url,headers)).arrayBuffer();
  if (!links.length) throw new Error('공고 링크를 읽지 못했습니다');
  return links;
}
const bind = (db, sql, ...args) => db.prepare(sql).bind(...args);
const event = (db,id,stage,detail) => bind(db,'INSERT INTO events(run_id,time,stage,detail) VALUES(?,?,?,?)',id,now(),stage,detail).run();
function tidy(source, item) {
  const title = clean(item.title), id = String(item.id??'').trim().slice(0,128);
  let url;
  try { url = new URL(clean(item.url,2000)); } catch { return null; }
  if (!id || !title || !['https:','http:'].includes(url.protocol) || (url.hostname!==source.host && !url.hostname.endsWith('.'+source.host.replace(/^www\./,'')))) return null;
  url.protocol = 'https:';
  url.username = ''; url.password = '';
  if(source===sources.jobkorea) {
    for(const key of [...url.searchParams.keys()]) if(/^(api|token|key|access-key)$/i.test(key)) url.searchParams.delete(key);
  }
  return {id,title,company:clean(item.company),url:url.href,published:stamp(item.published),tags:classify(title,clean(item.metadata,800)),input:{metadata:clean(item.metadata,1000),location:clean(item.location),career:clean(item.career)}};
}
async function collect(key, source, env, started) {
  const db=env.DB, method=mode(source,env), id=crypto.randomUUID();
  if (!method) return {source:key,status:'unconfigured'};
  const lock = await bind(db,'INSERT INTO leases VALUES(?,?,?) ON CONFLICT(source) DO UPDATE SET token=excluded.token,expires=excluded.expires WHERE leases.expires < ?',key,id,new Date(Date.now()+180000).toISOString(),now()).run();
  if (!lock.meta.changes) return {source:key,status:'busy'};
  let fetched=0, added=0, status='done';
  try {
    await bind(db,"UPDATE runs SET status='error',finished=? WHERE source=? AND status='running'",now(),key).run();
    await bind(db,"INSERT INTO runs(id,source,mode,started,status) VALUES(?,?,?,?,'running')",id,key,method,started).run();
    await event(db,id,'요청',method==='api'?'공식 API 요청':'robots.txt 확인 및 목록 크롤링');
    const raw=method==='api' ? await source.api(env[source.apiKey]) : await crawl(source);
    fetched=raw.length;
    await bind(db,'UPDATE runs SET fetched=? WHERE id=?',fetched,id).run();
    await event(db,id,'분류',fetched+'건을 개발직군 키워드와 비교합니다.');
    const unique = new Map();
    for(const item of raw) {
      const job=tidy(source,item);
      if(job?.tags.length && !unique.has(job.id)) unique.set(job.id,job);
    }
    await event(db,id,'저장',unique.size+'건 대상. 기존 공고의 최초 기록을 유지합니다.');
    const jobs=[...unique.values()];
    for(let offset=0;offset<jobs.length;offset+=12) {
      const chunk=jobs.slice(offset,offset+12);
      const statements=chunk.map(j=>bind(db,'INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(source,external_id) DO NOTHING',key,j.id,j.title,j.company,j.url,j.published,started,id));
      for(const j of chunk) {
        statements.push(bind(db,'INSERT INTO posting_inputs SELECT ?,?,? WHERE EXISTS(SELECT 1 FROM jobs WHERE source=? AND external_id=? AND first_run_id=?)',key,j.id,JSON.stringify(j.input),key,j.id,id));
        statements.push(bind(db,'DELETE FROM job_tags WHERE source=? AND external_id=? AND EXISTS(SELECT 1 FROM jobs WHERE source=? AND external_id=? AND first_run_id=?)',key,j.id,key,j.id,id));
        for(const t of j.tags) statements.push(bind(db,'INSERT INTO job_tags SELECT ?,?,? WHERE EXISTS(SELECT 1 FROM jobs WHERE source=? AND external_id=? AND first_run_id=?)',key,j.id,t,key,j.id,id));
      }
      const results=await db.batch(statements);
      added+=results.slice(0,chunk.length).reduce((total,row)=>total+row.meta.changes,0);
      await bind(db,'UPDATE runs SET added=? WHERE id=?',added,id).run();
    }
    await event(db,id,'완료','원천 '+fetched+'건 · 최초 저장 '+added+'건');
  } catch(error) {
    status='error';
    const message = String(error.message??'');
    const known = /^(?:원천 응답 HTTP \d{3}|robots\.txt에서 수집 경로 제한|공고 링크를 읽지 못했습니다|(?:사람인|잡코리아) (?:응답 형식|API 주소) 확인 필요)$/;
    await event(db,id,'오류',known.test(message)?message:'원천 연결 또는 저장을 완료하지 못했습니다.');
  } finally {
    await db.batch([
      bind(db,'UPDATE runs SET finished=?,status=?,fetched=?,added=? WHERE id=?',now(),status,fetched,added,id),
      bind(db,'DELETE FROM leases WHERE source=? AND token=?',key,id),
    ]);
  }
  return {source:key,status,fetched,added};
}
const json = (value,status=200)=>Response.json(value,{status,headers:{'Cache-Control':'private, no-store'}});
const options = env=>Object.entries(sources).map(([id,s])=>({id,name:s.name,mode:mode(s,env)}));
const ip = req => req.headers.get('CF-Connecting-IP')?.trim() || '';
const normalIp=value=>{try{return new URL('http://'+(value.includes(':')?'['+value+']':value)).hostname.replace(/^\[|\]$/g,'');}catch{return '';}};
const approved = async (req,env) => {
  const current=normalIp(ip(req));
  return Boolean(current&&((env.APPROVED_IPS??'').split(',').map(x=>normalIp(x.trim())).includes(current)||await one(env.DB,'SELECT 1 FROM approved_ips WHERE ip=?',current)));
};
async function snapshot(db, source, days) {
  const later = new Date(Date.now()+32400000).toISOString().slice(0,10);
  const from = new Date(Date.parse(later+'T00:00:00+09:00')-(days-1)*86400000).toISOString();
  const base = "j.first_seen>=? AND ((?='all' AND j.source NOT LIKE 'demo_%') OR (?='demo' AND j.source LIKE 'demo_%') OR j.source=?)";
  const queries = [
    bind(db,'SELECT id,source,mode,started,finished,status,fetched,added FROM runs ORDER BY started DESC LIMIT 18'),
    bind(db,'SELECT source,max(finished) AS last FROM runs WHERE status=\'done\' GROUP BY source'),
    bind(db,'SELECT j.source,count(*) AS n FROM jobs j WHERE '+base+' GROUP BY j.source',from,source,source,source),
    bind(db,'SELECT date(j.first_seen,\'+9 hours\') AS day,count(*) AS n FROM jobs j WHERE '+base+' GROUP BY day ORDER BY day',from,source,source,source),
    bind(db,'SELECT t.tag,count(*) AS n FROM jobs j JOIN job_tags t USING(source,external_id) WHERE '+base+' GROUP BY t.tag ORDER BY n DESC,t.tag',from,source,source,source),
    bind(db,'SELECT j.source,j.external_id,j.title,j.company,j.url,j.published,j.first_seen, (SELECT group_concat(t.tag,\' / \') FROM job_tags t WHERE t.source=j.source AND t.external_id=j.external_id) AS tags, a.result AS analysis FROM jobs j LEFT JOIN posting_analysis a USING(source,external_id) WHERE '+base+' ORDER BY first_seen DESC,j.source,j.external_id LIMIT 100',from,source,source,source),
  ];
  const [runs,last,totals,trend,tags,jobs]=(await db.batch(queries)).map(x=>x.results);
  const demand=await all(db,"SELECT t.tag,SUM(CASE WHEN j.first_seen>=? THEN 1 ELSE 0 END) AS recent,SUM(CASE WHEN j.first_seen<? THEN 1 ELSE 0 END) AS prior FROM jobs j JOIN job_tags t USING(source,external_id) WHERE j.first_seen>=? AND ((?='all' AND j.source NOT LIKE 'demo_%') OR (?='demo' AND j.source LIKE 'demo_%') OR j.source=?) GROUP BY t.tag ORDER BY recent DESC,t.tag",new Date(Date.parse(later+'T00:00:00+09:00')-6*86400000).toISOString(),new Date(Date.parse(later+'T00:00:00+09:00')-6*86400000).toISOString(),new Date(Date.parse(later+'T00:00:00+09:00')-13*86400000).toISOString(),source,source,source);
  return {runs,last,totals,trend,tags,jobs,demand,from,later,days,time:now()};
}
const configured=env=>Object.entries(sources).filter(([,source])=>mode(source,env));
const runCollection=(env,selected,started=now())=>Promise.all(selected.map(([key,source])=>collect(key,source,env,started)));
async function mcp(req,env) {
  const body=await req.json().catch(()=>null);
  const id=body?.id??null;
  const result=value=>json({jsonrpc:'2.0',id,result:value});
  const error=(code,message)=>json({jsonrpc:'2.0',id,error:{code,message}});
  if (!body || body.jsonrpc!=='2.0' || typeof body.method!=='string') return error(-32600,'Invalid Request');
  if (body.method.startsWith('notifications/')) return new Response(null,{status:202});
  if (body.method==='server/discover') return result({supportedVersions:['2026-07-28'],capabilities:{tools:{}}});
  if (body.method==='initialize') return result({protocolVersion:'2025-03-26',capabilities:{tools:{}},serverInfo:{name:'dev-hiring-observatory',version:'1.0.0'}});
  if (body.method==='ping') return result({});
  if (body.method==='tools/list') return result({tools:[{name:'collect_jobs',description:'연결된 원천을 수집하고 미가공 최초 기록을 분석합니다. 연결이 없으면 가공 대기열만 정리합니다.',inputSchema:{type:'object',properties:{},additionalProperties:false}}]});
  if (body.method!=='tools/call' || body.params?.name!=='collect_jobs') return error(-32601,'Method not found');
  if (!req.headers.get('oai-authenticated-user-id')) return error(-32001,'인증이 필요합니다.');
  const selected=configured(env);
  const reply=(text,isError=false)=>result({isError,content:[{type:'text',text}]});
  const runs=await runCollection(env,selected);
  const processing=await processPending(env);
  const details=await runNextDetail(env);
  return reply(JSON.stringify({runs,processing,details}),runs.some(run=>run.status==='error'));
}
export default {
  async fetch(req,env,ctx) {
    const url=new URL(req.url), method=req.method;
    if (method==='GET' && url.pathname.startsWith('/resume-assets/')) {
      const key=url.pathname.slice('/resume-assets/'.length);
      if(!Object.hasOwn(resumeAssets,key))return new Response(null,{status:404});
      const asset=resumeAssets[key];
      const content=asset.base64?Uint8Array.from(atob(asset.base64),character=>character.charCodeAt(0)):asset.body;
      return new Response(content,{headers:{'Content-Type':asset.type,'Cache-Control':'private, no-cache','X-Content-Type-Options':'nosniff'}});
    }
    const work=await workbench(req,env,ctx,url);
    if(work)return work;
    if (method==='POST' && url.pathname==='/mcp') return mcp(req,env);
    if (method==='GET' && ['/', '/stats','/processing','/settings','/targets','/career','/applications'].includes(url.pathname)) return new Response(dashboard,{headers:{'Content-Type':'text/html;charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}});
    if (method==='GET' && url.pathname==='/api/snapshot') {
      const source=url.searchParams.get('source')??'all', days=Number(url.searchParams.get('days')??'7');
      if (!(source==='all'||source==='demo'||(Object.hasOwn(sources,source)||Object.hasOwn(demoSources,source)))||![7,14,30].includes(days)) return json({error:'조회 범위가 올바르지 않습니다.'},400);
      return json({...await snapshot(env.DB,source,days),sources:options(env),processing:await one(env.DB,'SELECT * FROM processing_cycles ORDER BY started DESC LIMIT 1')});
    }
    if (method==='GET' && url.pathname==='/api/processing') {
      if (!await approved(req,env)) return json({error:'승인된 IP에서만 볼 수 있습니다.',ip:ip(req)||null},403);
      const data=await env.DB.prepare('SELECT e.id,e.time,e.stage,e.detail,r.source FROM events e JOIN runs r ON r.id=e.run_id ORDER BY e.id DESC LIMIT 80').all();
      return json({events:data.results.map(e=>({...e,name:sourceName(e.source)}))});
    }
    if (method==='POST' && url.pathname==='/api/collect') {
      const sameOrigin = req.headers.get('Origin')===url.origin && Boolean(req.headers.get('oai-authenticated-user-id'));
      const internal = env.COLLECT_TOKEN && req.headers.get('Authorization')==='Bearer '+env.COLLECT_TOKEN;
      if (!sameOrigin&&!internal) return json({error:'수집 실행 권한이 필요합니다.'},403);
      const selected=configured(env);
      if (!selected.length) return json({error:'연결된 수집 원천이 없습니다.'},409);
      const started=now();
      const operation=runCollection(env,selected,started);
      if (internal) return json({results:await operation});
      ctx.waitUntil(operation);
      return json({started},202);
    }
    return json({error:'페이지를 찾을 수 없습니다.'},404);
  },
};
