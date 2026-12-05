const path=location.pathname, node=id=>document.getElementById(id);
const config={
  '/':['수집 현황','원천 연결과 수집 진행 상태, 최초 기록 공고를 확인합니다.'],
  '/stats':['개발직군 통계','최근 7일 수요, 개발직군 분포, 응답이 기록된 직군을 비교합니다.'],
  '/processing':['데이터 가공','승인된 IP에서 수집·분류·저장 로그와 가공 상태를 확인합니다.'],
  '/targets':['별도 추출함','수집된 공고의 상세 페이지를 필요할 때 크롤링하고 분석합니다.'],
  '/career':['공고별 이력서 작성','이력서를 업로드하고 지원할 회사를 선택한 뒤 AI와 초안을 다듬습니다.'],
  '/applications':['지원 접수함','접수 시각과 열람·무시·거절 상태의 변경 기록을 확인합니다.'],
  '/settings':['원천 연결 · IP 승인','사람인·잡코리아 연결 상태와 가공 로그 허용 IP를 관리합니다.'],
};
const names={saramin:'사람인',jobkorea:'잡코리아',demo_saramin:'사람인 데모',demo_jobkorea:'잡코리아 데모'};
const statuses={unread:'기업 미열람',read:'기업 열람 확인',ignored:'열람 후 무응답',rejected:'거절',accepted:'응답',submitted:'접수',running:'진행 중',done:'완료',error:'오류'};
const methods={api:'공식 API',crawl:'웹 크롤링',demo:'데모'};
const e=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
const stamp=new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',dateStyle:'short',timeStyle:'medium'});
const time=s=>s?stamp.format(new Date(s)):'—';
const num=n=>Number(n??0).toLocaleString('ko-KR');
const badge=(s,t='')=>'<span class="badge '+t+'">'+e(s)+'</span>';
const empty=s=>'<div class="empty">'+e(s)+'</div>';
const tags=values=>values?.length?values.map(x=>badge(x)).join(''):'—';
const fallback=s=>s?e(s):'—';
const parse=s=>{try{return JSON.parse(s??'{}');}catch{return {};}};
const kstDate=s=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Seoul'}).format(new Date(s));
const sourceName=k=>names[k]??k;
const link=(s,label='원문 열기')=>{try{const x=new URL(s);if(['http:','https:'].includes(x.protocol))return '<a class="btnlink" href="'+e(x.href)+'" target="_blank" rel="noopener noreferrer">'+e(label)+'</a>';}catch{}return '—';};
const section=(h,v)=>'<section class="section"><h2>'+e(h)+'</h2>'+v+'</section>';
const table=(heads,rows,message,style='compact')=>'<div class="table-wrap"><table class="'+style+'"><thead><tr>'+heads.map(h=>'<th scope="col">'+e(h)+'</th>').join('')+'</tr></thead><tbody>'+(rows.length?rows.map(r=>'<tr>'+r.map(c=>'<td>'+c+'</td>').join('')+'</tr>').join(''):'<tr><td class="empty" colspan="'+heads.length+'">'+e(message)+'</td></tr>')+'</tbody></table></div>';
const metric=(h,v,sub='')=>'<article class="card metric"><span class="muted">'+e(h)+'</span><strong>'+e(v)+'</strong><small>'+e(sub)+'</small></article>';
const notice=msg=>node('notice').textContent=msg;
const skillsText=s=>s.toLowerCase().split(/[,/;\n]+/).map(x=>x.trim()).filter(Boolean);
let importModule;
let filters={mode:sessionStorage.getItem('data-mode')??'all',days:'7'}, prior='', busy=false, pending=false;
const modeIsDemo=()=>filters.mode==='demo';
const statusTone={read:'green',ignored:'amber',accepted:'green',rejected:'red',running:'green',done:'green',error:'red'};
const rstatus=s=>badge(statuses[s]??s,statusTone[s]??'');
const endpoint=(mode=filters.mode)=>'/api/snapshot?'+new URLSearchParams({source:mode,days:filters.days});
const req=(route,method='GET',data)=>fetch(route,{method,...(data===undefined?{}:{headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})});
async function api(route,method='GET',data){const r=await req(route,method,data),v=await r.json();if(!r.ok)throw Error(v.error??'요청에 실패했습니다.');return v;}
function filterUI(){
  if(!['/','/stats','/career','/applications','/targets'].includes(path))return;
  node('filters').innerHTML='<div class="row"><label>데이터 <select id="mode"><option value="all">실데이터</option><option value="demo">데모 데이터</option></select></label>'+(['/applications','/targets'].includes(path)?'':'<label>기간 <select id="days"><option value="7">최근 7일</option><option value="14">최근 14일</option><option value="30">최근 30일</option></select></label>')+'</div><span class="legend">한국 시간 (KST)</span>';
  node('mode').value=filters.mode;
  if(node('days'))node('days').value=filters.days;
}
[node('title').textContent,node('subtitle').textContent]=config[path]??config['/'];
document.querySelector('nav a[href="'+path+'"]')?.setAttribute('aria-current','page');
filterUI();
if(path==='/')node('actions').innerHTML='<button id="real" data-do="real">실수집 시작</button><button class="primary" data-do="demo">데모 수집 실행</button>';
if(path==='/processing')node('actions').innerHTML='<a class="btnlink" href="/settings#ips">IP 승인 관리</a>';
function analysis(result){
  return '<div class="row">'+tags(result.roles)+' '+badge(result.extraction??'가공 대기','amber')+'</div><p><strong>주요 내용</strong></p>'+(result.points?.length?'<ul>'+result.points.map(x=>'<li>'+e(x)+'</li>').join('')+'</ul>':'<p class="muted">원천 데이터에 본문이 없습니다.</p>')+
    '<p><strong>필요 기술</strong> '+tags(result.skills)+'</p><p><strong>회사 위치</strong> '+fallback(result.location)+' · <strong>경력</strong> '+fallback(result.career)+'</p><p><strong>필요 자격증</strong> '+fallback(result.certificates)+'</p><p><strong>우대사항</strong> '+fallback(result.preferred)+'</p>';
}
function openDetails(){return new Set([...document.querySelectorAll('details[open][data-key]')].map(x=>x.dataset.key));}
function renderMain(data){
  const {runs,sources,totals,jobs,last,processing}=data, selectedRuns=runs.filter(x=>(x.mode==='demo')===modeIsDemo());
  const active=selectedRuns.filter(x=>x.status==='running'), latest=selectedRuns[0], n=totals.reduce((a,b)=>a+b.n,0);
  const stage=active.length?(active.some(x=>x.fetched>0)?2:1):(latest?.status==='done'?4:0), opened=openDetails();
  const realButton=node('real');realButton.disabled=pending||!sources.some(x=>x.mode)||runs.some(x=>x.mode!=='demo'&&x.status==='running');
  node('signal').classList.toggle('active',!!active.length);
  node('signal').innerHTML='<i class="dot"></i>'+ (active.length?'수집 진행 중':'운영 대시보드');
  const sourceRows=sources.map(s=>{
    const x=runs.find(r=>r.source===s.id), successful=last.find(v=>v.source===s.id);
    return [e(s.name),badge(methods[s.mode]??'미연결',s.mode?'green':'amber'),x?rstatus(x.status):badge('대기'),time(successful?.last),num(x?.fetched)+'건',num(x?.added)+'건','<a href="/settings">연결 설정</a>'];
  });
  const jobsRows=jobs.map(j=>{
    const a=parse(j.analysis), key=j.source+'|'+j.external_id;
    return ['<div class="title-cell"><strong>'+e(j.title)+'</strong><br><small>'+e(j.company||'회사 미제공')+'</small><details data-key="'+e(key)+'" '+(opened.has(key)?'open':'')+'><summary>주요 내용과 우대사항</summary>'+analysis(a)+'</details></div>',e(sourceName(j.source)),tags(a.roles??j.tags?.split(' / ')),fallback(a.location),a.career?badge(a.career):'—',tags(a.skills),fallback(a.certificates),time(j.first_seen),link(j.url,modeIsDemo()?'원천 홈':'원문')];
  });
  node('content').innerHTML=(modeIsDemo()?'<div class="notice">샘플 공고와 데모 접수를 표시합니다.</div>':'')+
    '<div class="grid">'+metric('최초 저장 공고',num(n)+'건',filters.days+'일 기준')+metric('실수집 원천',sources.filter(s=>s.mode).length+' / '+sources.length,'사람인 · 잡코리아')+metric('진행 중 실행',active.length+'건',modeIsDemo()?'데모':'실데이터')+metric('최근 가공 완료',processing?.finished?time(processing.finished):'대기',processing?.finished?num(processing.count)+'건 가공':'1시간 주기')+'</div>'+
    section('수집 파이프라인','<div class="card"><div class="row"><strong>'+(active.length?'수집 중':latest?'최근 실행':'실행 대기')+'</strong><span class="ticker">'+(latest?time(latest.started):'')+'</span></div><div class="steps">'+['원천 요청','키워드 분류','최초 기록 저장','통계 집계'].map((s,i)=>'<div class="step '+(stage>i?'on':'')+'">'+e(s)+'</div>').join('')+'</div><small>수집 이력을 2초 간격으로 갱신합니다.</small></div>')+
    section('원천별 연결 상태',table(['원천','연결 방식','최근 상태','마지막 성공','응답','최초 저장','관리'],sourceRows,'등록된 원천 없음'))+
    section('최근 수집 실행',table(['시작 (KST)','원천','방식','상태','응답','최초 저장','종료'],selectedRuns.map(r=>[time(r.started),e(sourceName(r.source)),e(methods[r.mode]??r.mode),rstatus(r.status),num(r.fetched)+'건',num(r.added)+'건',time(r.finished)]),'수집 실행 기록이 없습니다.'))+
    section('최초 수집 공고',table(['공고·회사','원천','직군','회사 위치','경력','필요 기술','자격증','최초 수집','참조 링크'],jobsRows,modeIsDemo()?'데모 수집 실행을 눌러 샘플 공고를 저장하세요.':'원천을 연결하면 실제 공고가 표시됩니다.','wide'));
}
function dailyChart(d){
  const byDay=new Map(d.trend.map(x=>[x.day,Number(x.n)])), latest=Date.parse(d.later+'T00:00:00Z');
  const days=Array.from({length:d.days},(_,i)=>new Date(latest-(d.days-1-i)*86400000).toISOString().slice(0,10));
  const top=Math.max(4,Math.ceil(Math.max(0,...byDay.values())/4)*4);
  const columns=days.map(day=>{
    const value=byDay.get(day)??0, label=day.slice(5).replace('-','/');
    return '<div class="day-column"><div class="day-bar" title="'+e(day+' · '+num(value)+'건')+'"><i style="--bar-height:'+(100*value/top)+'%"></i>'+(value?'<b style="--bar-height:'+(100*value/top)+'%">'+num(value)+'</b>':'')+'</div><span>'+e(label)+'</span></div>';
  }).join('');
  return '<div class="card"><div class="chart-scroll"><div class="daily-chart" style="--columns:'+days.length+'"><div class="ticks">'+[4,3,2,1,0].map(i=>'<span>'+num(top*i/4)+'</span>').join('')+'</div><div class="day-columns">'+columns+'</div></div></div><p class="legend">건수 · 한국 시간 기준 최초 수집일</p></div>';
}
function comparisonChart(rows,series,emptyMessage){
  if(!rows.length)return '<div class="card">'+empty(emptyMessage)+'</div>';
  const top=Math.max(1,...rows.flatMap(row=>series.map(x=>Number(row[x.key])||0)));
  return '<div class="card"><div class="chart-legend">'+series.map(x=>'<span><i class="'+x.color+'"></i>'+e(x.label)+'</span>').join('')+'</div>'+
    rows.map(row=>'<div class="chart-row"><strong>'+e(row.label)+'</strong><div class="chart-series">'+series.map(x=>{
      const value=Number(row[x.key])||0;
      return '<div class="chart-band" title="'+e(x.label+' '+num(value)+'건')+'"><div class="chart-track"><i class="'+x.color+'" style="width:'+100*value/top+'%"></i></div><span>'+num(value)+'건</span></div>';
    }).join('')+'</div></div>').join('')+'</div>';
}
function renderStats(d, applications){
  const app=applications.items.filter(a=>(a.mode==='demo')===modeIsDemo());
  const responseIds=new Set(applications.history.filter(h=>['accepted','rejected'].includes(h.status)).map(h=>h.application_id));
  const responded=new Map();
  for(const a of app)if(responseIds.has(a.id)||['accepted','rejected'].includes(a.status))responded.set(a.role,(responded.get(a.role)??0)+1);
  const responses=[...responded.entries()].sort((a,b)=>b[1]-a[1]).map(([label,count])=>({label,count}));
  const demand=d.demand.map(x=>({...x,label:x.tag}));
  const total=d.totals.reduce((s,x)=>s+x.n,0);
  const chartData=content=>'<div class="chart-data">'+content+'</div>';
  node('content').innerHTML='<div class="grid">'+metric('최초 수집 공고',num(total)+'건',d.days+'일 집계')+metric('개발직군',num(d.tags.length)+'개','복수 직군 집계')+metric('응답이 온 직군',num(responded.size)+'개','응답·거절 이력')+metric('가장 많이 수집된 직군',d.demand[0]?.tag??'—','최근 7일')+'</div>'+
    (!total?'<p class="notice">선택한 기간의 수집 기록이 없습니다. 데모 그래프는 수집 현황에서 데모를 실행한 뒤 볼 수 있습니다.</p>':'')+
    section('일별 최초 수집',dailyChart(d)+chartData(table(['일자 (KST)','최초 공고'],Array.from({length:d.days},(_,i)=>new Date(Date.parse(d.later+'T00:00:00Z')-(d.days-1-i)*86400000).toISOString().slice(0,10)).map(day=>[e(day),num(d.trend.find(x=>x.day===day)?.n)+'건']),'집계할 공고가 없습니다.')))+
    '<div class="split">'+section('최근 7일 개발직군 수요',comparisonChart(demand,[{key:'recent',label:'최근 7일',color:'recent'},{key:'prior',label:'직전 7일',color:'prior'}],'집계할 공고가 없습니다.')+chartData(table(['직군','최근 7일','직전 7일','증감'],demand.map(x=>[e(x.tag),num(x.recent)+'건',num(x.prior)+'건',(x.recent-x.prior>0?'+':'')+num(x.recent-x.prior)+'건']),'집계할 공고가 없습니다.')))+
    section('반응이 온 직군',comparisonChart(responses,[{key:'count',label:'응답·거절 접수',color:'recent'}],'응답 또는 거절로 기록한 접수가 없습니다.')+chartData(table(['직군','응답 건수'],responses.map(x=>[e(x.label),num(x.count)+'건']),'응답 또는 거절로 기록한 접수가 없습니다.')))+'</div>';
}
function renderSettings(data,ips){
  const settings={saramin:['SARAMIN_API_KEY','https://oapi.saramin.co.kr/guide/info','승인 후 발급된 access-key'],jobkorea:['JOBKOREA_API_URL','https://www.jobkorea.co.kr/service/api','승인 후 발급된 HTTPS XML URL · 공급사 등록 송신 IP 필요']};
  node('content').innerHTML=section('원천 연결',table(['원천','상태','Sites 환경 변수','승인 신청'],data.sources.map(s=>[e(s.name),badge(methods[s.mode]??'연결 대기',s.mode?'green':'amber'),'<code>'+settings[s.id][0]+'</code><br><small>'+e(settings[s.id][2])+'</small>',link(settings[s.id][1],'공식 안내')]),'등록된 원천 없음'))+
    '<p class="legend">API가 우선입니다. 크롤링 사용이 허용된 경우 SARAMIN_CRAWL_ENABLED 또는 JOBKOREA_CRAWL_ENABLED를 true로 설정합니다. 이미지 전사는 OPENAI_API_KEY 연결 후 활성화됩니다.</p>'+
    '<section class="section" id="ips"><h2>가공 로그 IP 승인</h2><div class="card"><div class="row"><span>현재 접속 IP <strong>'+fallback(data.ip)+'</strong></span>'+badge(data.approved?'승인됨':'미승인',data.approved?'green':'amber')+(data.manage&&data.ip&&!data.approved?'<button class="primary" data-do="approve" data-ip="'+e(data.ip)+'">현재 IP 승인</button>':'')+'</div>'+
    (data.manage?'<form class="row section" id="ip-form"><label>허용할 IP <input name="ip" placeholder="IPv4 또는 IPv6" required></label><button>IP 추가</button></form>':'')+'</div>'+
    table(['승인 IP','승인 시각','관리'],ips.map(x=>[e(x.ip),time(x.approved_at),'<button data-do="remove-ip" data-ip="'+e(x.ip)+'">해제</button>']),'화면에서 승인한 IP가 없습니다.')+'</section>';
}
function renderProcessing(log,config){
  const p=config.processing;
  node('content').innerHTML='<div class="split">'+metric('마지막 가공',p?.finished?time(p.finished):p?.started?'진행 중':'기록 없음',p?.finished?num(p.count)+'건 가공':'')+metric('가공 주기','1시간',config.approved?'승인 IP로 접속 중':'IP 승인 필요')+'</div>'+
  (log.events?section('가공 로그',table(['시각 (KST)','원천','단계','내용'],log.events.map(x=>[time(x.time),e(x.name),badge(x.stage,x.stage==='오류'?'red':'green'),e(x.detail)]),'수집 또는 가공을 실행하면 기록이 표시됩니다.')):'<div class="card section"><h2>현재 접속 IP '+fallback(config.ip)+'</h2><p>'+e(log.error)+'</p><a class="btnlink" href="/settings#ips">승인 화면 열기</a></div>');
  if(config.approved&&config.manage)node('actions').innerHTML='<button data-do="process">가공 대기열 정리</button><a class="btnlink" href="/settings#ips">IP 승인 관리</a>';
}
let targetPage=0, draining=false;
function drainTargets(demo){
  if(draining)return;
  draining=true;
  void (async()=>{
    try{
      while(modeIsDemo()===demo){
        const result=await api('/api/work/targets','POST',{action:'next',demo});
        if(!result.processed)break;
        await refresh(true);
      }
    }catch(error){notice(error.message);}
    finally{draining=false;}
  })();
}
function renderTargets(data){
  const {rows,counts,legacy}=data, opened=openDetails();
  const total=Object.values(counts).reduce((sum,n)=>sum+n,0);
  node('actions').innerHTML='<button class="primary" data-do="target-all" '+(!counts.waiting?'disabled':'')+'>전체 분석 시작'+(counts.waiting?' ('+num(counts.waiting)+'건)':'')+'</button>';
  const detail=(a,id)=>'<details data-key="'+e(id)+'" '+(opened.has(id)?'open':'')+'><summary>분석 결과 보기</summary>'+analysis(a)+'</details>';
  const labels={waiting:'분석 전',queued:'대기 중',running:'크롤링 중',done:'분석 완료',error:'실패'};
  const options=rows.map(r=>{
    const key=r.source+'|'+r.external_id, a=parse(r.result);
    const button=['waiting','error'].includes(r.state)?'<button data-do="target-one" data-source="'+e(r.source)+'" data-id="'+e(r.external_id)+'">'+(r.state==='error'?'다시 분석':'개별 분석')+'</button>':'';
    return ['<strong>'+e(r.title)+'</strong><br><small>'+e(r.company)+'</small>',e(sourceName(r.source)),time(r.first_seen),badge(labels[r.state],r.state==='error'?'red':['done','running'].includes(r.state)?'green':''),link(r.url,'원문 URL'),' <div class="row">'+button+'</div>'+(r.state==='done'?detail(a,key):a.error?'<small>'+e(a.error)+'</small>':'')];
  });
  node('content').innerHTML='<div class="grid">'+metric('분석 전',num(counts.waiting)+'건')+metric('대기 중',num(counts.queued)+'건')+metric('크롤링 중',num(counts.running)+'건')+metric('분석 완료',num(counts.done)+'건',num(counts.error)+'건 실패')+'</div>'+
    section('수집된 공고 URL',table(['공고','원천','최초 수집','상태','참조 링크','분석'],options,'수집 기록이 없습니다. 수집 현황에서 원천을 연결하거나 데모 수집을 실행하세요.','wide'))+
    (total>50?'<div class="row section"><button data-do="target-prev" '+(!targetPage?'disabled':'')+'>이전</button><span>'+num(targetPage+1)+' / '+num(Math.ceil(total/50))+' 페이지</span><button data-do="target-next" '+((targetPage+1)*50>=total?'disabled':'')+'>다음</button></div>':'')+
    (legacy.length?section('이전에 직접 등록한 추출 기록',table(['등록 (KST)','상태','분석 결과','원문'],legacy.map(r=>{const a=parse(r.result);return [time(r.created),rstatus(r.state),r.state==='done'?detail(a,r.id):e(a.error??''),link(r.url)];}),'기록 없음')):'');
}
const career={jobs:[],selected:null,approved:'',writing:false,importing:false,turn:0};
function careerJobs(){
  const profile=career.approved&&importModule?importModule.draftResume(career.approved):{};
  const skills=new Set(skillsText(profile.skills??''));
  const ranked=career.jobs.map((j,index)=>{
    const a=parse(j.analysis);
    const matched=(a.skills??[]).filter(skill=>skills.has(skill.toLowerCase()));
    return {j,index,matched};
  }).sort((a,b)=>b.matched.length-a.matched.length);
  const select=node('career-job'), previous=career.selected;
  select.innerHTML='<option value="">지원할 공고 선택</option>'+ranked.map(({j,index,matched})=>'<option value="'+index+'" '+(previous?.source===j.source&&previous?.external_id===j.external_id?'selected':'')+'>'+e((j.company?j.company+' · ':'')+j.title+(matched.length?' · '+matched.join(', '):'')+(j.source.startsWith('demo_')?' · 데모':''))+'</option>').join('');
  if(previous&&!career.jobs.some(j=>j.source===previous.source&&j.external_id===previous.external_id)){
    select.insertAdjacentHTML('beforeend','<option value="current" selected>'+e(previous.title)+'</option>');
  }
  node('career-empty').textContent=ranked.length?'':'선택한 모드에 수집 공고가 없습니다.';
}
function renderCareer(data,enabled){
  career.jobs=data.jobs;
  if(!node('career-job')){
    career.aiEnabled=Boolean(enabled);
    node('content').innerHTML='<form id="resume-import" class="card form"><div><h2>원본 이력서 업로드</h2><p class="muted">PDF, DOCX, TXT, MD 및 사진 · 최대 15MB</p></div><label>이력서 파일<input name="file" type="file" accept=".pdf,.docx,.txt,.md,.png,.jpg,.jpeg,.webp" required></label><label>텍스트 추출 방식<select name="ocr"><option value="local">일반 추출 · 문서 읽기 / 브라우저 OCR</option><option value="openai" '+(!enabled?'disabled':'')+'>AI 보조 추출'+(!enabled?' · OpenAI 키 필요':'')+'</option></select></label><p class="legend">일반 추출은 브라우저에서 처리합니다. AI 보조 추출은 추출한 글자와 필요한 스캔 이미지를 OpenAI로 보내 전사 오류와 줄바꿈을 정리합니다. 두 방식 모두 검수 후 다음 단계로 넘어갑니다.</p><div><button>텍스트 추출</button></div><p id="import-progress" class="legend" role="status"></p><div id="import-result" aria-live="polite"></div></form>'+
    '<section class="section card form"><h2>지원할 공고</h2><label>회사 · 직무<select id="career-job"></select></label><p id="career-empty" class="legend"></p><div id="career-reference"></div><p class="legend">작성 시 업로드한 이력서 텍스트와 공고 정보를 OpenAI로 보냅니다. 편집 중인 내용은 이 페이지에 유지됩니다.</p>'+(!enabled?'<p class="notice">AI 이력서 작성을 사용하려면 OPENAI_API_KEY를 연결하세요.</p>':'')+'<div><button class="primary" type="button" id="career-generate" data-do="career-generate" disabled>AI 초안 작성</button></div></section>'+
    '<section id="career-editor" class="section card form"><div class="career-workspace"><div class="form"><h2>AI 대화</h2><label>편집 스킬<select id="career-preset"><option value="targeted">공고 맞춤</option><option value="impact">성과 중심</option><option value="concise">간결하게 정리</option></select></label><details><summary>내 편집 스킬 적용</summary><div class="form"><label>스킬 파일 (.md 또는 .txt)<input id="career-skill-file" type="file" accept=".md,.txt,text/plain,text/markdown"></label><label>스킬 규칙<textarea id="career-skill" rows="5" maxlength="10000" placeholder="예: 프로젝트마다 역할, 기술, 성과 순으로 정리한다."></textarea></label><p class="legend">다음 AI 요청부터 사용합니다. 첨부 파일의 텍스트를 편집 규칙으로 읽습니다.</p></div></details><ol id="career-chat" class="alert-list" aria-live="polite"></ol><p id="career-chat-hint" class="legend">추출 텍스트를 검수 통과시키고 공고를 선택하면 초안을 작성할 수 있습니다.</p><form id="career-feedback" class="form"><label>AI에게 요청<textarea name="feedback" maxlength="2000" placeholder="예: 이 회사에 맞춰 배치 모니터링 경험을 강조해줘." required></textarea></label><div><button id="career-send" disabled>메시지 보내기</button></div></form></div><div class="form"><h2>이력서 초안</h2><label>최종 이력서<textarea id="career-draft" rows="16" maxlength="18000" placeholder="AI 응답이 오면 이곳에서 초안을 보고 편집할 수 있습니다."></textarea></label><div id="career-evidence"></div><div class="row" id="career-final"></div></div></div></section>';
  }
  careerJobs();
}
function syncCareerReview(){
  const ready=Boolean(career.aiEnabled&&career.approved&&career.selected&&!career.writing&&!career.importing);
  node('career-generate').disabled=!ready;
  node('career-send').disabled=!ready;
}
function clearCareerDraft(){
  career.turn=0;
  for(const id of ['career-chat','career-final','career-evidence'])node(id).replaceChildren();
  node('career-draft').value='';
  node('career-feedback').reset();
}
function reviewCareer(accept){
  if(career.importing||career.writing)return;
  const preview=node('import-preview');
  if(!preview)return;
  if(accept){
    const text=preview.value.trim();
    if(!text||text.length>35000)throw Error('검수할 텍스트를 1~35,000자로 입력하세요.');
    career.approved=text;
    preview.readOnly=true;
    node('review-actions').innerHTML=badge('검수 통과','green');
    node('career-chat-hint').textContent='공고와 편집 스킬을 선택한 뒤 요청을 보내세요.';
    notice('검수 통과한 텍스트를 다음 단계에 사용할 수 있습니다.');
  }else{
    career.approved='';
    node('resume-import').reset();
    node('import-result').replaceChildren();
    node('import-progress').textContent='';
    clearCareerDraft();
    node('career-chat-hint').textContent='새 이력서를 업로드하고 추출 결과를 검수하세요.';
    notice('검수 결과를 폐기하고 이번 가져오기를 취소했습니다.');
  }
  careerJobs();
  syncCareerReview();
}
function showCareerEvidence(result){
  const rows=result.evidence.map(item=>'<li><p>'+badge(item.verified?'인용 대조 완료':'확인 필요',item.verified?'green':'amber')+' '+e(item.claim)+'</p><p class="legend">원본 근거 · '+e(item.quote)+'</p></li>').join('');
  node('career-evidence').innerHTML='<details open><summary>AI 작성 근거 · 검수 메모</summary>'+result.warnings.map(w=>'<p class="notice">'+e(w)+'</p>').join('')+'<ul>'+rows+'</ul><small>표시된 인용을 대조했습니다. 제출할 전체 내용은 직접 검토하세요.</small></details>';
}
function careerChoose(select){
  const previous=career.selected;
  const job=select.value==='current'?previous:select.value===''?null:career.jobs[Number(select.value)];
  if((job?.source===previous?.source&&job?.external_id===previous?.external_id)||career.writing){careerJobs();return;}
  if(node('career-draft').value&&!window.confirm('공고를 바꾸면 현재 초안과 채팅이 초기화됩니다. 바꿀까요?')){careerJobs();return;}
  career.selected=job;
  clearCareerDraft();
  syncCareerReview();
  node('career-reference').innerHTML=job?link(job.url,job.source.startsWith('demo_')?'데모 원천 홈':'공고 원문'):'';
}
async function tailorCareer(feedback=''){
  if(career.writing)return;
  if(career.importing)throw Error('텍스트 추출이 끝난 뒤 다시 시도하세요.');
  const job=career.selected, original=career.approved;
  const current=feedback?node('career-draft').value.trim():'';
  if(!job||!original)throw Error('이력서 미리보기에서 검수 통과를 누르고 지원할 공고를 선택하세요.');
  if(original.length>35000)throw Error('추출 미리보기에서 원본을 35,000자 이내로 줄여 주세요.');
  if(!feedback&&node('career-draft').value&&!window.confirm('새 초안으로 현재 작업을 바꿀까요?'))return;
  career.writing=true;
  const draft=node('career-draft');
  draft.readOnly=true;node('career-job').disabled=true;syncCareerReview();
  try{
    notice(feedback?'AI가 수정 요청을 반영하는 중입니다.':'AI가 선택한 공고에 맞춰 초안을 작성하는 중입니다.');
    const result=await api('/api/work/resume/tailor','POST',{source:job.source,id:job.external_id,original,current,feedback,preset:node('career-preset').value,skill:node('career-skill').value});
    if(!current){career.turn=0;node('career-chat').replaceChildren();}
    if(feedback){
      const turn=document.createElement('li');turn.className='alert-item';
      turn.textContent='나 · '+feedback;
      node('career-chat').append(turn);
    }
    career.turn++;
    const turn=document.createElement('li');turn.className='alert-item';
    turn.textContent='AI · '+(current?'수정 요청을 반영한 버전 '+career.turn+'을 편집기에 넣었습니다.':'첫 초안을 편집기에 넣었습니다.');
    node('career-chat').append(turn);
    draft.value=result.draft;
    showCareerEvidence(result);
    node('career-chat-hint').textContent='추가 요청을 보내거나 오른쪽 편집기에서 직접 수정할 수 있습니다.';
    const demo=job.source.startsWith('demo_');
    node('career-final').innerHTML='<button type="button" data-do="career-download">이력서 다운로드 (.md)</button>'+(demo?'<button type="button" class="primary" data-do="career-submit">데모 지원</button>':link(job.url,'공식 지원 페이지 열기')+'<button type="button" data-do="career-submit">지원 완료 기록</button>');
    notice(result.hasDetails?'공고 상세 분석을 포함해 작성했습니다.':'수집된 공고 기본·가공 정보를 바탕으로 작성했습니다.');
    if(!current)node('career-editor').scrollIntoView({block:'start'});
  }finally{career.writing=false;draft.readOnly=false;node('career-job').disabled=false;syncCareerReview();}
}
function downloadCareer(){
  const text=node('career-draft').value.trim();
  if(!text)throw Error('다운로드할 이력서가 없습니다.');
  const label=(career.selected?.company||'지원').replace(/[\\/:*?"<>|]/g,'_').slice(0,50);
  const href=URL.createObjectURL(new Blob([text],{type:'text/markdown;charset=utf-8'}));
  const a=document.createElement('a');a.href=href;a.download=label+'-이력서.md';a.click();
  setTimeout(()=>URL.revokeObjectURL(href),1000);
}
function alertEndpoint(summary=false){
  return '/api/work/application-alerts?'+new URLSearchParams({mode:filters.mode,...(summary?{summary:'1'}:{})});
}
const alertTitle={unread:'기업 미열람으로 변경',read:'기업 열람 확인',ignored:'열람 후 무응답',rejected:'거절 기록',accepted:'기업 응답 기록',submitted:'접수 상태 변경'};
function renderAlerts(data){
  const nav=document.querySelector('nav a[href="/applications"]');
  if(nav)nav.innerHTML='지원 접수함'+(data.unread?' '+badge(num(data.unread),'green'):'');
  const panel=node('application-alerts');
  if(!panel)return;
  const list=data.alerts.map(a=>{
    const first=a.status==='unread'&&a.time===a.submitted;
    const label=first?'접수 기록 등록':alertTitle[a.status]??a.status;
    return '<li class="alert-item '+(a.read_at?'':'new-alert')+'"><div><div class="row">'+(a.status==='read'||a.status==='ignored'?rstatus(a.status):'<strong>'+e(label)+'</strong>')+(!a.read_at?badge('미확인','green'):'')+'</div><a href="#application-'+e(a.application_id)+'">'+e(a.title)+'</a><p class="legend">'+e(sourceName(a.source))+' · '+time(a.time)+'</p>'+(a.reason?'<p>'+e(a.reason)+'</p>':'')+'</div>'+(!a.read_at?'<button data-do="alert-read" data-event="'+a.id+'">확인</button>':'')+'</li>';
  }).join('');
  panel.innerHTML='<div class="alert-heading"><div><h2>지원 알림 '+badge('미확인 '+num(data.unread)+'건',data.unread?'green':'')+'</h2><p class="legend">'+(modeIsDemo()?'데모 접수와 상태 변경을 표시합니다.':'접수함에 기록된 상태 변경을 표시합니다. 외부 채용 사이트 알림 연동은 연결되어 있지 않습니다.')+'</p></div>'+(data.unread?'<button data-do="alert-all" data-event="'+data.last+'">모두 확인</button>':'')+'</div>'+(list?'<ul class="alert-list">'+list+'</ul>':empty('아직 지원 알림이 없습니다.'));
}
async function refreshAlerts(){
  const mode=filters.mode;
  const data=await api(alertEndpoint(path!=='/applications'));
  if(mode===filters.mode)renderAlerts(data);
}
function renderApplications(data){
  const items=data.items.filter(a=>(a.mode==='demo')===modeIsDemo());
  const day=kstDate(new Date()), month=day.slice(0,7), allStatuses=Object.keys(statuses).slice(0,6), opened=openDetails();
  const rows=items.map(a=>{
    const history=data.history.filter(h=>h.application_id===a.id);
    const options=allStatuses.map(s=>'<option value="'+s+'" '+(a.status===s?'selected':'')+'>'+statuses[s]+'</option>').join('');
    return ['<strong id="application-'+e(a.id)+'">'+e(a.title)+'</strong><br><small>'+e(a.role)+' · '+e(a.mode==='demo'?'데모':'직접 제출 기록')+'</small>',time(a.submitted),rstatus(a.status),time(a.first_read),fallback(a.reason),'<form class="row" data-application="'+e(a.id)+'"><select aria-label="변경할 접수 상태" name="status">'+options+'</select><input aria-label="거절 사유" placeholder="거절 사유" name="reason" value="'+e(a.reason)+'"><button>상태 저장</button></form><details class="timeline" data-key="'+e(a.id)+'" '+(opened.has(a.id)?'open':'')+'><summary>변경 기록</summary>'+history.map(h=>'<p>'+time(h.time)+' · '+e(statuses[h.status]??h.status)+(h.reason?' · '+e(h.reason):'')+'</p>').join('')+'</details>'];
  });
  const count=state=>num(items.filter(a=>a.status===state).length)+'건';
  node('content').innerHTML='<div class="grid">'+metric('오늘 접수',items.filter(a=>kstDate(a.submitted)===day).length+'건','KST')+metric('이번 달 접수',items.filter(a=>kstDate(a.submitted).startsWith(month)).length+'건','KST')+
    metric('기업 미열람',count('unread'))+metric('기업 열람 확인',count('read'),'기업이 열어본 사실을 기록')+
    metric('열람 후 무응답',count('ignored'),'열람 후 답변을 받지 못한 상태로 기록')+metric('기업 응답',count('accepted'))+metric('거절',count('rejected'))+'</div>'+
    '<section id="application-alerts" class="card section" aria-label="지원 알림"></section>'+section('접수 목록',table(['공고','접수 (KST)','상태','기업 최초 열람 (KST)','거절 사유','업데이트 · 이력'],rows,'선택한 모드에 접수 기록이 없습니다.','wide'))+
    '<p class="legend">기업이 열어본 사실을 확인하면 ‘기업 열람 확인’을 선택하세요. 이후 답변을 받지 못한 상태를 따로 남기려면 ‘열람 후 무응답’을 선택하세요. 실제 지원 상태는 직접 저장합니다.</p>';
}
async function refresh(force=false){
  if(busy||(!force&&document.hidden))return;
  busy=true;
  try{
    const before=filters.mode+'|'+filters.days;
    node('clock').textContent='조회 기준 '+time(new Date())+' KST';
    if(path==='/settings'){
      const c=await api('/api/work/config'), ips=c.manage?(await api('/api/work/ips')).items:[];
      renderSettings(c,ips);
    }else if(path==='/processing'){
      const [log,c]=await Promise.all([req('/api/processing').then(x=>x.json()),api('/api/work/config')]);
      const key=JSON.stringify([log,c]);
      if(key!==prior||force){renderProcessing(log,c);prior=key;}
    }else if(path==='/targets'){
      const data=await api('/api/work/targets?'+new URLSearchParams({mode:filters.mode,page:String(targetPage)}));
      if(before!==filters.mode+'|'+filters.days)return;
      const key=JSON.stringify([filters.mode,targetPage,data]);
      if(key!==prior||force){renderTargets(data);prior=key;}
      if(data.counts.queued&&!draining)drainTargets(modeIsDemo());
    }else if(path==='/applications'){
      const [a,alerts]=await Promise.all([api('/api/work/applications'),api(alertEndpoint())]);
      if(before!==filters.mode+'|'+filters.days)return;
      renderApplications(a);renderAlerts(alerts);
    }else{
      const d=await api(endpoint());
      if(before!==filters.mode+'|'+filters.days)return;
      const {time:_,...records}=d, key=before+JSON.stringify(records);
      if(path==='/') {if(key!==prior||force){renderMain(d);prior=key;}}
      if(path==='/stats')renderStats(d,await api('/api/work/applications'));
      if(path==='/career'){const c=node('career-job')?null:await api('/api/work/config');renderCareer(d,c?.ocr);}
    }
  }catch(err){notice(err.message||'정보를 불러오지 못했습니다.');}
  finally{busy=false;}
}
document.addEventListener('change',event=>{
  if(event.target.id==='career-skill-file'){
    const file=event.target.files[0];
    if(!file)return;
    if(!/\.(md|txt)$/i.test(file.name)||file.size>40000){notice('10,000자 이내의 Markdown 또는 TXT 스킬을 선택하세요.');return;}
    void file.text().then(text=>{
      if(!text.trim()||text.length>10000)throw Error('스킬 내용은 1~10,000자로 작성하세요.');
      node('career-skill').value=text;
      notice('내 편집 스킬을 불러왔습니다. 다음 AI 요청부터 적용됩니다.');
    }).catch(error=>notice(error.message));
    return;
  }
  if(event.target.id==='career-job'){careerChoose(event.target);return;}
  if(!['mode','days'].includes(event.target.id))return;
  filters[event.target.id]=event.target.value;
  if(path==='/targets')targetPage=0;
  sessionStorage.setItem('data-mode',filters.mode);
  void refresh(true);
  if(path!=='/applications')void refreshAlerts().catch(()=>{});
});
document.addEventListener('click',async event=>{
  const btn=event.target.closest('button[data-do]');if(!btn)return;
  const what=btn.dataset.do;
  btn.disabled=true;pending=true;
  try{
    if(what==='alert-read'||what==='alert-all'){
      await api(alertEndpoint(),'POST',what==='alert-all'?{through:Number(btn.dataset.event)}:{id:Number(btn.dataset.event)});
      await refreshAlerts();
      return;
    }
    if(what==='target-prev'||what==='target-next')targetPage+=what==='target-next'?1:-1;
    if(what==='target-all'||what==='target-one'){
      const demo=modeIsDemo(), all=what==='target-all';
      if(!all)notice('선택한 공고의 상세 페이지를 분석 중입니다.');
      const result=await api('/api/work/targets','POST',all?{action:'all',demo}:{action:'one',demo,source:btn.dataset.source,id:btn.dataset.id});
      notice(all?num(result.queued)+'건을 분석 대기열에 추가했습니다.':result.state==='error'?'상세 분석에 실패했습니다. 목록에서 원인을 확인할 수 있습니다.':result.processed?'상세 분석을 완료했습니다.':'이미 분석을 요청한 공고입니다.');
      if(all&&result.queued)drainTargets(demo);
    }
    if(what==='demo'){
      await api('/api/work/demo','POST',{});filters.mode='demo';sessionStorage.setItem('data-mode','demo');filterUI();notice('데모 수집을 시작했습니다. 수집 이력과 최초 공고 표가 업데이트됩니다.');
    }
    if(what==='real'){await api('/api/collect','POST',{});filters.mode='all';sessionStorage.setItem('data-mode','all');filterUI();notice('실수집 요청을 접수했습니다.');}
    if(what==='process'){const r=await api('/api/work/process','POST',{});notice(r.busy?'가공이 진행 중입니다.':num(r.count)+'건 가공했습니다.');}
    if(what==='approve'||what==='remove-ip'){await api('/api/work/ips','POST',{ip:btn.dataset.ip,remove:what==='remove-ip'});notice(what==='approve'?'IP를 승인했습니다. 데이터 가공 화면에서 로그를 볼 수 있습니다.':'IP 승인을 해제했습니다.');}
    if(what==='review-pass'||what==='review-reject'){reviewCareer(what==='review-pass');return;}
    if(what==='career-generate')await tailorCareer();
    if(what==='career-download')downloadCareer();
    if(what==='career-submit'){
      if(career.writing)return;
      const job=career.selected, tailored=node('career-draft').value.trim();
      if(!job||!tailored)throw Error('지원할 공고와 최종 이력서를 확인하세요.');
      const demo=job.source.startsWith('demo_');
      if(!window.confirm(demo?'현재 이력서로 데모 지원을 접수할까요?':'공식 지원 페이지에서 이 이력서로 제출을 완료했습니까?'))return;
      const result=await api('/api/work/applications','POST',{source:job.source,external_id:job.external_id,action:demo?'apply':'record',tailored});
      notice(result.existing?'이미 지원 접수함에 기록된 공고입니다.':demo?'최종 이력서로 데모 지원을 기록했습니다.':'최종 이력서와 함께 실제 지원 완료를 기록했습니다.');
    }
  }catch(err){notice(err.message);}
  finally{btn.disabled=false;pending=false;if(path==='/career')syncCareerReview();if(!what.startsWith('alert-')&&!what.startsWith('review-'))void refresh(true);}
});
document.addEventListener('submit',async event=>{
  const form=event.target;
  if(!form.matches('#ip-form,#resume-import,#career-feedback,[data-application]'))return;
  event.preventDefault();
  const button=form.querySelector('button');button.disabled=true;
  const data=new FormData(form);
  try{
    if(form.id==='ip-form'){await api('/api/work/ips','POST',{ip:data.get('ip')});form.reset();notice('IP를 승인했습니다.');}
    if(form.id==='resume-import'){
      if(career.writing)throw Error('AI 작성이 끝난 뒤 다른 파일을 가져올 수 있습니다.');
      if(node('career-draft').value&&!window.confirm('새 파일을 가져오면 현재 초안과 채팅이 초기화됩니다. 계속할까요?'))return;
      const out=node('import-result');
      const progress=message=>node('import-progress').textContent=message;
      progress('파일을 읽는 중입니다.');
      career.importing=true;syncCareerReview();
      try{
        importModule??=await import('/resume-assets/import.mjs');
        const mode=form.elements.ocr.value;
        const extracted=await importModule.extractResume(form.elements.file.files[0],mode,progress);
        if(mode==='openai'){
          progress('AI가 추출 텍스트의 줄바꿈과 명백한 오타를 정리하고 있습니다.');
          const assisted=await api('/api/work/resume/extract-assist','POST',{text:extracted.text});
          extracted.text=assisted.text;
        }
        career.approved='';
        out.innerHTML='<div class="form"><div>'+badge(mode==='openai'?'AI 보조 추출':'일반 추출')+'</div><label>추출 미리보기<textarea id="import-preview" rows="9" maxlength="35000"></textarea></label>'+extracted.warnings.map(w=>'<p class="notice">'+e(w)+'</p>').join('')+'<div class="row" id="review-actions"><button class="primary" type="button" data-do="review-pass">검수 통과</button><button type="button" data-do="review-reject">검수 거절</button></div></div>';
        node('import-preview').value=extracted.text;
        clearCareerDraft();
        node('career-chat-hint').textContent='미리보기에서 텍스트를 확인하고 검수 통과를 눌러 주세요.';
        careerJobs();
        progress('텍스트를 추출했습니다. 미리보기에서 내용을 직접 확인하세요.');
      }catch(error){progress('텍스트를 추출하지 못했습니다.');throw error;}
      finally{career.importing=false;syncCareerReview();}
    }
    if(form.id==='career-feedback'){const feedback=String(data.get('feedback')??'').trim();if(!feedback)throw Error('수정 요청을 입력하세요.');await tailorCareer(feedback);form.reset();}
    if(form.dataset.application){await api('/api/work/applications','PUT',{id:form.dataset.application,status:data.get('status'),reason:data.get('reason')});notice('접수 상태와 변경 시각을 저장했습니다.');}
    await refresh(true);
  }catch(err){notice(err.message);}
  finally{button.disabled=false;if(path==='/career')syncCareerReview();}
});
void refresh(true);
if(['/','/processing','/targets'].includes(path))setInterval(refresh,2000);

if(path!=='/applications')void refreshAlerts().catch(()=>{});
setInterval(()=>{if(!document.hidden&&!pending)void refreshAlerts().catch(()=>{});},20000);
