const $ = id => document.getElementById(id);
const date = new Intl.DateTimeFormat("ko-KR", { dateStyle: "medium", timeStyle: "short" });

function notice(message, error = false) {
  $("notice").textContent = message;
  $("notice").classList.toggle("error", error);
  $("notice").hidden = !message;
}

async function api(path, data) {
  const init = data === undefined ? {} : {
    method: "POST", headers: { "X-HomeDrive-Action": "1", "Content-Type": "application/json" },
    body: JSON.stringify(data)
  };
  const response = await fetch("/admin/api/" + path, init);
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || "작업을 완료하지 못했습니다.");
  return body;
}

function renderAddress(item) {
  const row = document.createElement("tr");
  for (const [value, className] of [[item.ip, ""], [item.label || "—", ""], [date.format(new Date(item.added_at)), "date"]]) {
    const cell = document.createElement("td");
    cell.textContent = value;
    cell.className = className;
    row.append(cell);
  }
  const actions = document.createElement("td");
  const revoke = document.createElement("button");
  revoke.className = "button secondary compact danger";
  revoke.textContent = "승인 해제";
  revoke.setAttribute("aria-label", item.ip + " 승인 해제");
  revoke.onclick = async () => {
    revoke.disabled = true;
    try {
      await api("revoke", { ip: item.ip });
      notice(item.ip + "의 접근을 해제했습니다.");
      await refresh();
    } catch (error) {
      notice(error.message, true);
      revoke.disabled = false;
    }
  };
  actions.append(revoke);
  row.append(actions);
  return row;
}

let timer;
let refreshSequence = 0;
async function refresh() {
  clearTimeout(timer);
  const invocation = ++refreshSequence;
  try {
    const data = await api("access");
    if (invocation !== refreshSequence) return;
    $("back-to-drive").href = location.protocol === "https:" ? "/" : "https://" + data.domain + "/";
    $("domain").textContent = `${data.domain} · 파일당 ${data.uploadGiB} GiB`;
    $("addresses").replaceChildren(...data.addresses.map(renderAddress));
    $("count").textContent = `${data.addresses.length}개`;
    $("empty").hidden = data.addresses.length > 0;
    $("refresh").disabled = data.scanning;
    $("index-status").textContent = data.scanning ? "검색 색인 갱신 중"
      : data.scanError ? "색인을 갱신하지 못했습니다."
      : data.indexedAt ? "마지막 갱신 · " + date.format(new Date(data.indexedAt)) : "첫 갱신 대기 중";
    timer = setTimeout(refresh, data.scanning ? 1000 : 5000);
  } catch (error) {
    if (invocation !== refreshSequence) return;
    notice(error.message, true);
    timer = setTimeout(refresh, 5000);
  }
}

$("approve").onsubmit = async event => {
  event.preventDefault();
  const button = event.submitter;
  button.disabled = true;
  try {
    const { ip } = await api("approve", { ip: $("ip").value.trim(), label: $("label").value.trim() });
    event.target.reset();
    notice(ip + "의 접근을 승인했습니다.");
    await refresh();
  } catch (error) {
    notice(error.message, true);
  } finally {
    button.disabled = false;
  }
};

$("refresh").onclick = async () => {
  $("refresh").disabled = true;
  try {
    await api("reindex", {});
    notice("검색 색인 갱신을 요청했습니다.");
    await refresh();
  } catch (error) {
    notice(error.message, true);
    $("refresh").disabled = false;
  }
};
refresh();


async function refreshUploads() {
  const empty = $("pending-empty");
  try {
    const { items } = await api("uploads");
    empty.textContent = items.length ? "" : "승인 대기 중인 파일이 없습니다.";
    $("pending-uploads").replaceChildren(...items.map(uploadRow));
  } catch (error) {
    empty.textContent = error.message;
  }
}

function uploadRow(item) {
  const row = document.createElement("li");
  const label = document.createElement("div");
  const title = document.createElement("strong");
  title.textContent = item.path;
  const time = document.createElement("small");
  time.className = "muted";
  time.textContent = date.format(new Date(item.modified * 1000)) + (item.mode === "extract" ? " · ZIP 압축 해제" : "");
  label.append(title, time);
  const actions = document.createElement("div");
  actions.className = "actions";
  const file = document.createElement("a");
  file.className = "button secondary compact";
  file.href = "/admin/api/uploads/file?" + new URLSearchParams({ id: item.pendingId });
  file.textContent = "원본 확인";
  const approve = document.createElement("button");
  approve.className = "button primary compact";
  approve.textContent = "정식 등록";
  approve.setAttribute("aria-label", item.name + " 정식 등록");
  approve.onclick = async () => {
    approve.disabled = true;
    try {
      await api("uploads/approve", { id: item.pendingId });
      notice(item.name + " 정식 등록 완료");
      await refreshUploads();
    } catch (error) {
      notice(error.message, true);
      approve.disabled = false;
    }
  };
  actions.append(file, approve);
  row.append(label, actions);
  return row;
}
$("reload-uploads").onclick = refreshUploads;
refreshUploads();
