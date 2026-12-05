const resumeSkills=Object.freeze({
  targeted:'공고의 핵심 업무와 요구 기술을 파악하고 원본에서 증명 가능한 관련 경험을 골라 앞에 둔다. 공고 키워드라도 경험 근거가 없으면 기술 목록에 추가하지 않는다.',
  impact:'원본의 업무를 문제, 수행한 행동, 확인된 결과 중심으로 정리한다. 결과 수치가 없으면 정성적으로만 기술하고 성과나 담당 범위를 부풀리지 않는다.',
  concise:'유사하거나 반복되는 설명을 합치고 한 항목에 한 가지 성과를 담는다. 회사명, 날짜, 연락처, 수치와 기술명은 원본 표기와 사실을 유지한다.',
});
const completionSchema={type:'object',additionalProperties:false,required:['draft','evidence','warnings'],properties:{
  draft:{type:'string'},
  evidence:{type:'array',items:{type:'object',additionalProperties:false,required:['claim','quote'],properties:{claim:{type:'string'},quote:{type:'string'}}}},
  warnings:{type:'array',items:{type:'string'}},
}};
async function resumeResponse(env,payload){
  const response=await fetch('https://api.openai.com/v1/responses',{
    method:'POST',redirect:'error',signal:AbortSignal.timeout(65000),
    headers:{Authorization:'Bearer '+env.OPENAI_API_KEY,'Content-Type':'application/json'},
    body:JSON.stringify({model:env.RESUME_MODEL||'gpt-4.1-mini',store:false,...payload}),
  });
  if(!response.ok)throw Error('AI 응답 오류');
  const data=await response.json();
  const text=(data.output??[]).flatMap(x=>x.content??[]).filter(x=>x.type==='output_text').map(x=>x.text).join('\n').trim();
  if(!text||data.status==='incomplete')throw Error('AI 응답이 완료되지 않았습니다.');
  return text;
}
const comparable=text=>text.normalize('NFC').replace(/\s+/g,' ').trim();
function validateResumeDraft(result,original){
  const draft=typed(result.draft).trim();
  if(!draft||draft.length>18000||!Array.isArray(result.evidence)||!result.evidence.length||!Array.isArray(result.warnings))throw Error('초안 검증 실패');
  const source=comparable(original), output=comparable(draft);
  const evidence=result.evidence.slice(0,20).map(item=>{
    const claim=typed(item?.claim).trim(),quote=typed(item?.quote).trim();
    return {claim,quote,verified:Boolean(claim&&quote&&source.includes(comparable(quote))&&output.includes(comparable(claim)))};
  });
  const warnings=result.warnings.slice(0,12).map(x=>limit(x,400)).filter(Boolean);
  if(evidence.some(x=>!x.verified))warnings.unshift('일부 AI 근거 문구를 원본 또는 초안과 대조하지 못했습니다. 해당 표현을 확인하세요.');
  return {draft,evidence,warnings};
}
