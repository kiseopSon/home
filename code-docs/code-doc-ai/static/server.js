let serverRevision = '';

function isServerProject() {
  return projectKey === 'server';
}

async function serverRequest(url, method = 'GET', data) {
  const response = await fetch(url, {
    method,
    cache: 'no-store',
    ...(data && {headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)}),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === 'string' ? body.detail : '서버 요청 실패 (' + response.status + ')');
  }
  return response.json();
}

async function loadServerProject() {
  if (busy || loading || pickerMode) return;
  loading = true;
  folderButtons();
  folderStatus('working', '서버 프로젝트 읽는 중…');
  try {
    const [listing, overview] = await Promise.all([
      serverRequest('/api/files'), serverRequest('/api/overview'),
    ]);
    projectName = listing.project;
    projectKey = 'server';
    serverRevision = overview.revision;
    sourceFiles = [];
    sample = listing.files.map(({path}) => [path, '서버 파일', '미분석', [], '', 0, false]);
    state = listing.files.map(({status, version}) => ({
      version, stale: status === 'stale' || status === 'error', history: [],
    }));
    rootDoc = overview.markdown;
    rootOriginal = overview.original;
    rootFile = overview.has_readme;
    rootStatus = overview.saved ? '서버에 저장된 프로젝트 README'
      : rootFile ? '기존 README 원문 · 수동 갱신 시 분석 섹션만 추가/교체' : '서버 프로젝트 · README 자동 생성 준비';
    selected = null;
    tab = 'README';
    buildTree();
    fold = new Set(allFolders.filter(path => path.includes('/')));
    $('search').value = '';
    const provider = listing.provider === 'demo' ? '정적 분석' : listing.provider;
    $('folderInfo').textContent = projectName + ' · 서버 · ' + provider + ' · ' + sample.length + '개 파일';
    log('[SYSTEM] 서버 프로젝트 로드: ' + projectName);
    renderTree();
    stats();
    render();

    if (!overview.saved && !overview.has_readme) await generateRoot(true);
    if (!rootStatus.startsWith('README 생성 실패')) {
      folderStatus('success', '완료 · ' + sample.length + '개 파일 / ' + allFolders.length + '개 폴더 / ' + listing.skipped + '개 제외', 100);
    } else {
      folderStatus('error', rootStatus);
    }
  } catch (error) {
    folderStatus('error', '서버 프로젝트 읽기 실패: ' + error.message);
    log('[ERROR] ' + error.message);
  } finally {
    loading = false;
    folderButtons();
    render();
  }
}

function formatServerHistory(history) {
  return history.map(entry => {
    const date = new Date(entry.time);
    return {...entry, time: Number.isNaN(date.getTime()) ? entry.time : date.toLocaleString('ko-KR')};
  });
}

async function readServerSource(i) {
  const entry = sample[i];
  if (entry.rawLoaded) return entry;
  if (entry.readPending) return entry.readPending;
  entry.readPending = (async () => {
    const file = await serverRequest('/api/file?path=' + encodeURIComponent(entry[0]));
    if (!isServerProject() || sample[i] !== entry) throw new Error('프로젝트가 변경되었습니다.');
    const symbols = file.symbols.map(symbol => [
      symbol.kind === 'class' ? 'class ' + symbol.name : symbol.signature,
      symbol.doc || '소스 ' + symbol.line + '행',
      symbol.kind === 'class' ? '해당 없음' : '시그니처 참고',
      symbol.signature.includes(' -> ') ? symbol.signature.split(' -> ').at(-1) : '미확인',
    ]);
    entry[1] = file.analysis_error || ('서버 파일 · 함수/클래스 ' + symbols.length + '개');
    entry[2] = file.imports.join(' | ') || '명시적 import 없음';
    entry[3] = symbols;
    entry[4] = file.source;
    entry.rawLoaded = true;
    entry.loaded = true;
    entry.analysisError = file.analysis_error;
    if (state[i].version <= (file.document?.version || 0)) state[i] = {
      version: file.document?.version || 0,
      stale: file.status === 'stale',
      history: formatServerHistory(file.history),
    };
    updateNode(i);
    stats();
    return entry;
  })();
  try {
    return await entry.readPending;
  } finally {
    delete entry.readPending;
  }
}

async function generateServerFile(i, force) {
  const entry = sample[i];
  const document = await serverRequest('/api/generate', 'POST', {path: entry[0], force});
  if (entry.rawLoaded) {
    // Generation reads the latest disk contents, so the next source view should do the same.
    entry.rawLoaded = false;
    entry.loaded = false;
  }
  state[i] = {version: document.version, stale: false, history: formatServerHistory(document.history)};
}
