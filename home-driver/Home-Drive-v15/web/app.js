const $ = id => document.getElementById(id);
const state = { folder: "", offset: 0, count: 0, controller: null, poll: null };
const search = $("search");
const actions = { "X-HomeDrive-Action": "1" };
const date = new Intl.DateTimeFormat("ko-KR", { dateStyle: "medium" });

function isMobileDevice(browser = navigator) {
  return browser.userAgentData?.mobile === true
    || /Android|iPhone|iPod|iPad|Windows Phone/i.test(browser.userAgent)
    || (/Macintosh/i.test(browser.userAgent) && browser.maxTouchPoints > 1);
}

const mobileDevice = isMobileDevice();

function node(tag, className, value) {
  const item = document.createElement(tag);
  if (className) item.className = className;
  if (value !== undefined) item.textContent = value;
  return item;
}

async function checkedResponse(url, options) {
  const response = await fetch(url, options);
  if (response.status === 403 && response.headers.get("Content-Type")?.includes("text/html")) {
    location.reload();
    throw new Error("접속 권한을 확인하세요.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.error || "작업을 완료하지 못했습니다.");
  }
  return response;
}

async function api(url, options) {
  return (await checkedResponse(url, options)).json();
}

function sizeLabel(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KB", "MB", "GB", "TB", "PB"];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(value >= 100 ? 0 : 1)} ${units[unit]}`;
}

function notice(message, error = false) {
  const element = $("notice");
  element.textContent = message;
  element.classList.toggle("error", error);
  element.hidden = !message;
}

function browse(folder) {
  search.value = "";
  state.folder = folder;
  location.hash = folder ? encodeURIComponent(folder) : "";
  render();
}

function updateBreadcrumbs(query) {
  const nav = $("breadcrumbs");
  nav.replaceChildren();
  const root = node("button", "", "모든 파일");
  root.onclick = () => browse("");
  nav.append(root);
  const parts = state.folder ? state.folder.split("/") : [];
  if (query) parts.splice(0, parts.length, "검색 결과");
  for (const [index, part] of parts.entries()) {
    nav.append(node("span", "", "/"));
    const last = index === parts.length - 1;
    const crumb = node(last ? "strong" : "button", "", part);
    if (last) crumb.setAttribute("aria-current", "page");
    else crumb.onclick = () => browse(parts.slice(0, index + 1).join("/"));
    nav.append(crumb);
  }
}

function itemParams(item, extra = {}) {
  const params = new URLSearchParams({ path: item.path, ...extra });
  if (item.pendingId) params.set("pending", item.pendingId);
  return params;
}

function bindDownload(link, item) {
  link.href = "/api/download?" + itemParams(item);
  link.setAttribute("aria-label", item.name + " 다운로드");
}

function trashRequest(route, payload) {
  return api(route, { method: "POST", headers: { ...actions, "Content-Type": "application/json" },
    body: JSON.stringify(payload) });
}

async function confirmDelete(item) {
  const dialog = $("delete-dialog");
  if (dialog.open) return;
  $("delete-title").textContent = item.folder ? "폴더를 삭제할까요?" : "파일을 삭제할까요?";
  $("delete-question").textContent = item.folder
    ? `${item.name} 폴더와 그 안의 모든 항목을 휴지통으로 이동합니다.` : item.name;
  const choice = new Promise(resolve => {
    dialog.returnValue = "cancel";
    dialog.addEventListener("close", () => resolve(dialog.returnValue), { once: true });
    dialog.showModal();
  });
  if (await choice !== "delete") return;
  try {
    await trashRequest("/api/trash", { path: item.path });
    if (viewer.open) {
      if (previewSelection.path !== item.path) renderPreview(previewSelection);
      else if (previewHistory.length) renderPreview(previewHistory.pop());
      else viewer.close();
    }
    notice("휴지통으로 이동했습니다.");
    if (state.folder === item.path || state.folder.startsWith(item.path + "/")) browse(item.parent);
    else render();
  } catch (error) {
    if ($("preview-dialog").open) showPreviewStatus(error.message);
    else notice(error.message, true);
  }
}

function deleteButton(item) {
  const button = node("button", "button secondary compact danger", "삭제");
  button.setAttribute("aria-label", item.name + " 삭제");
  button.onclick = () => confirmDelete(item);
  return button;
}

function trashStatus(message, error = false) {
  const status = $("trash-status");
  status.textContent = message;
  status.classList.toggle("error", error);
  status.hidden = !message;
}

async function renderTrash() {
  const list = $("trash-list");
  list.replaceChildren();
  trashStatus("불러오는 중…");
  try {
    const { items } = await api("/api/trash");
    trashStatus(items.length ? "" : "휴지통이 비어 있습니다.");
    for (const item of items) {
      const row = node("li");
      const details = node("div");
      details.append(node("strong", "", item.folder ? item.name + " (폴더)" : item.name), node("small", "muted", "/" + item.path),
        node("small", "muted", "영구 삭제 예정 " + date.format(new Date(item.expires * 1000))));
      const restore = node("button", "button secondary compact", "복원");
      restore.setAttribute("aria-label", item.name + " 복원");
      restore.onclick = async () => {
        restore.disabled = true;
        try {
          await trashRequest("/api/trash/restore", { id: item.id });
          render();
          await renderTrash();
        } catch (error) {
          restore.disabled = false;
          trashStatus(error.message, true);
        }
      };
      row.append(details, restore);
      list.append(row);
    }
  } catch (error) {
    trashStatus(error.message, true);
  }
}

$("open-trash").onclick = () => {
  $("trash-dialog").showModal();
  renderTrash();
};

function addRow(item, query) {
  const row = node("tr");
  const cell = node("td");
  const wrapper = node("button", "file-cell file-target");
  wrapper.type = "button";
  wrapper.setAttribute("aria-haspopup", "dialog");
  wrapper.onclick = () => openPreview(item);
  const icon = node("span", item.folder ? "file-icon folder" : "file-icon", item.folder ? "▰" : "▤");
  icon.setAttribute("aria-hidden", "true");
  const title = node("span", "file-title");
  if (item.pendingId) title.append(node("span", "pending-tag", "임시"));
  title.append(node("span", "name-text", item.name));
  if (query && item.parent) title.append(node("span", "file-path", item.parent));
  wrapper.append(icon, title);
  cell.append(wrapper);
  const controls = node("td", "file-actions");
  if (!item.folder) {
    const link = node("a", "button secondary compact", "다운로드");
    bindDownload(link, item);
    controls.append(link);
  }
  if (!item.pendingId) controls.append(deleteButton(item));
  row.append(cell, node("td", "size", item.folder ? "—" : sizeLabel(item.size)),
    node("td", "date", date.format(new Date(item.modified * 1000))), controls);
  row.setAttribute("role", "row");
  for (const cell of row.cells) cell.setAttribute("role", "cell");
  $("list").append(row);
}

async function render(append = false) {
  clearTimeout(state.poll);
  state.controller?.abort();
  const controller = new AbortController();
  state.controller = controller;
  const query = search.value.trim();
  updateBreadcrumbs(query);
  if (!append) {
    state.offset = 0;
    state.count = 0;
    $("list").replaceChildren();
    $("empty").hidden = true;
    $("count").textContent = "";
  }
  $("more").hidden = true;
  const params = new URLSearchParams({ parent: state.folder, q: query, offset: state.offset });
  try {
    const data = await api("/api/files?" + params, { signal: controller.signal });
    if (controller.signal.aborted) return;
    $("admin-link").hidden = mobileDevice || !data.adminAvailable;
    const pending = append ? [] : data.pendingItems || [];
    for (const item of [...pending, ...data.items]) addRow(item, query);
    state.count += data.items.length + pending.length;
    state.offset += data.items.length;
    $("count").textContent = `${state.count.toLocaleString("ko-KR")}개 표시`;
    $("empty").hidden = state.count !== 0;
    $("empty-title").textContent = data.scanning ? "파일을 불러오는 중" : query ? "검색 결과 없음" : "폴더가 비어 있어요";
    $("empty-text").textContent = data.scanning ? "검색 색인을 갱신하고 있습니다." : query ? "이름이나 경로의 다른 부분을 입력해 보세요." : "업로드를 누르거나 파일을 여기에 놓으세요.";
    $("index-status").textContent = data.scanError ? "색인을 갱신하지 못했습니다." : data.scanning ? "검색 색인 갱신 중" : "파일 이름과 경로 검색";
    $("more").hidden = !data.more;
    if (data.scanning) state.poll = setTimeout(render, 1300);
    else if (pending.length && !data.more) state.poll = setTimeout(render, 8000);
  } catch (error) {
    if (error.name === "AbortError") return;
    $("index-status").textContent = error.message;
    if (append) $("more").hidden = false;
  }
}

function uploadFile(file, folder, progress, status, extract) {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    const params = new URLSearchParams({ parent: folder, name: file.name });
    if (extract) params.set("mode", "extract");
    request.open("POST", "/api/upload?" + params);
    request.setRequestHeader("X-HomeDrive-Action", "1");
    request.setRequestHeader("Content-Type", "application/octet-stream");
    request.upload.onprogress = event => {
      if (event.lengthComputable) progress.value = event.total ? event.loaded / event.total : 0;
    };
    request.upload.onload = () => { status.textContent = "임시 저장 중…"; };
    request.onload = () => {
      if (request.status === 403 && request.getResponseHeader("Content-Type")?.includes("text/html")) location.reload();
      if (request.status === 201) return resolve();
      let message = "업로드를 완료하지 못했습니다.";
      try { message = JSON.parse(request.responseText).error || message; } catch {}
      reject(new Error(message));
    };
    request.onerror = () => reject(new Error("네트워크 연결이 끊겼습니다."));
    request.send(file);
  });
}

function chooseZipMode(filename, destination) {
  const dialog = $("zip-dialog");
  $("zip-question").textContent = `${filename}을(를) ${destination ? "/" + destination : "모든 파일"}에 어떻게 저장할까요?`;
  return new Promise(resolve => {
    dialog.returnValue = "cancel";
    dialog.addEventListener("close", () => resolve(dialog.returnValue), { once: true });
    dialog.showModal();
  });
}

let queue = Promise.resolve();
function queueFiles(files) {
  if (!files.length) return;
  const destination = state.folder;
  $("transfers").hidden = false;
  for (const file of files) {
    const row = node("li");
    const progress = node("progress");
    progress.max = 1;
    progress.value = 0;
    progress.setAttribute("aria-label", file.name + " 전송 진행률");
    const status = node("small", "", `대기 중 · ${destination || "모든 파일"}`);
    row.append(node("span", "", file.name), progress, status);
    $("jobs").prepend(row);
    queue = queue.then(async () => {
      try {
        const mode = /\.zip$/i.test(file.name) ? await chooseZipMode(file.name, destination) : "keep";
        if (mode === "cancel") {
          status.textContent = "취소됨";
          return;
        }
        const extract = mode === "extract";
        status.textContent = "전송 중";
        await uploadFile(file, destination, progress, status, extract);
        progress.value = 1;
        status.textContent = "임시 저장 완료 · 승인 대기";
        render();
      } catch (error) {
        status.textContent = error.message;
      }
    });
  }
}

function openHash() {
  let folder = "";
  try { folder = decodeURIComponent(location.hash.slice(1)); } catch {}
  if (folder !== state.folder) search.value = "";
  state.folder = folder;
  render();
}

let debounce;
let composingSearch = false;
function scheduleSearch() {
  clearTimeout(debounce);
  debounce = setTimeout(render, 150);
}
search.addEventListener("compositionstart", () => {
  composingSearch = true;
  clearTimeout(debounce);
});
search.addEventListener("compositionend", () => {
  composingSearch = false;
  scheduleSearch();
});
search.oninput = event => {
  if (!composingSearch && !event.isComposing) scheduleSearch();
};
document.addEventListener("keydown", event => {
  if (event.key === "/" && !event.ctrlKey && !event.metaKey && !event.altKey
      && !event.target.matches("input, textarea, [contenteditable]") && !document.querySelector("dialog[open]")) {
    event.preventDefault();
    search.focus();
  }
});
$("search-form").onsubmit = event => {
  event.preventDefault();
  if (composingSearch) return;
  clearTimeout(debounce);
  render();
};
$("root").onclick = () => browse("");
$("more").onclick = () => render(true);
$("upload").onchange = event => {
  queueFiles([...event.target.files]);
  event.target.value = "";
};
const drop = $("drop-area");
for (const eventName of ["dragover", "dragenter"]) {
  drop.addEventListener(eventName, event => {
    if (!event.dataTransfer.types.includes("Files")) return;
    event.preventDefault();
    drop.classList.add("dropping");
  });
}
drop.addEventListener("dragleave", event => {
  if (!drop.contains(event.relatedTarget)) drop.classList.remove("dropping");
});
window.addEventListener("dragover", event => {
  if (event.dataTransfer.types.includes("Files")) event.preventDefault();
});
window.addEventListener("drop", event => {
  if (!event.dataTransfer.types.includes("Files")) return;
  event.preventDefault();
  drop.classList.remove("dropping");
  if (drop.contains(event.target)) queueFiles([...event.dataTransfer.files]);
});

const dialog = $("folder-dialog");
$("new-folder").onclick = () => {
  $("folder-name").value = "";
  $("folder-error").textContent = "";
  dialog.showModal();
  $("folder-name").focus();
};
$("cancel-folder").onclick = () => dialog.close();
$("folder-form").onsubmit = async event => {
  event.preventDefault();
  const button = event.submitter;
  button.disabled = true;
  const name = $("folder-name").value.trim();
  try {
    await api("/api/folder?" + new URLSearchParams({ parent: state.folder }), {
      method: "POST", headers: { ...actions, "Content-Type": "application/json" }, body: JSON.stringify({ name })
    });
    dialog.close();
    notice(`${name} 폴더를 만들었습니다.`);
    render();
  } catch (error) {
    $("folder-error").textContent = error.message;
  } finally {
    button.disabled = false;
  }
};
const viewer = $("preview-dialog");
const previewContent = $("preview-content");
const previewStatus = $("preview-status");
const previewHistory = [];
let previewRequest;
let previewSelection;

function showPreviewStatus(message) {
  previewStatus.textContent = message;
  previewStatus.hidden = !message;
}

function openPreview(item, nested = false) {
  if (!nested) {
    previewHistory.length = 0;
    viewer.showModal();
  } else {
    previewHistory.push(previewSelection);
  }
  renderPreview(item);
}

async function renderPreview(item) {
  previewRequest?.abort();
  const controller = new AbortController();
  previewRequest = controller;
  previewSelection = item;
  $("preview-title").textContent = item.pendingId ? "임시 · " + item.name : item.name;
  $("preview-kind").textContent = item.folder ? "폴더 미리보기" : "파일 미리보기";
  $("preview-path").textContent = item.parent ? "/" + item.parent : "/";
  $("preview-back").hidden = previewHistory.length === 0;
  $("preview-browse").hidden = !item.folder;
  const download = $("preview-download");
  const params = itemParams(item);
  download.hidden = item.folder;
  if (!item.folder) bindDownload(download, item);
  const remove = $("preview-delete");
  remove.hidden = Boolean(item.pendingId);
  remove.onclick = () => confirmDelete(item);
  previewContent.replaceChildren();
  previewContent.scrollTop = 0;
  previewContent.setAttribute("aria-busy", "true");
  showPreviewStatus("불러오는 중…");
  try {
    if (item.folder) {
      const list = node("ul", "preview-list");
      previewContent.append(list);
      await previewFolder(item, list, controller, 0);
      return;
    }
    const data = await api("/api/preview?" + params, { signal: controller.signal });
    if (controller.signal.aborted) return;
    if (data.kind === "image") {
      await showImage(item, data, controller.signal);
    } else if (data.kind === "video") {
      await showVideo(item, data, controller.signal);
    } else if (data.kind === "pages") {
      await showDocumentPages(item, data.pages, controller);
    } else if (data.kind === "markdown") {
      const response = await checkedResponse("/api/preview/markdown?" + params, { signal: controller.signal });
      const document = await response.text();
      if (controller.signal.aborted) return;
      const frame = node("iframe", "pdf-frame");
      frame.title = item.name + " Markdown";
      frame.setAttribute("sandbox", "allow-same-origin");
      frame.srcdoc = document;
      previewContent.append(frame);
      showPreviewStatus("");
    } else {
      previewContent.append(node("pre", "readable-text", data.text || "표시할 텍스트가 없습니다."));
      showPreviewStatus(data.truncated ? "문서의 앞부분만 표시합니다." : data.document ? "문서의 텍스트를 표시합니다." : "");
    }
  } catch (error) {
    if (!controller.signal.aborted) showPreviewStatus(error.message);
  } finally {
    if (!controller.signal.aborted) previewContent.setAttribute("aria-busy", "false");
  }
}

async function showImage(item, data, signal) {
  $("preview-kind").textContent = "이미지 미리보기";
  const image = node("img", "preview-image");
  image.alt = item.name;
  image.decoding = "async";
  signal.addEventListener("abort", () => image.removeAttribute("src"), { once: true });
  image.src = data.source || "/api/preview/image?" + itemParams(item);
  try {
    await image.decode();
  } catch {
    if (!signal.aborted) throw new Error("이미지를 표시할 수 없습니다. 원본을 다운로드해 확인해 주세요.");
    return;
  }
  if (signal.aborted) return;
  const tools = node("div", "document-controls");
  const smaller = node("button", "button secondary compact", "축소");
  const larger = node("button", "button secondary compact", "확대");
  const fit = node("button", "button secondary compact", "화면 맞춤");
  const label = node("span", "muted", "100%");
  label.setAttribute("role", "status");
  tools.append(smaller, label, larger, fit);
  const surface = node("div", "image-surface");
  surface.append(image);
  previewContent.append(tools, surface);
  const fittedWidth = image.getBoundingClientRect().width;
  let percent = 100;
  function zoom(next) {
    percent = Math.max(25, Math.min(400, next));
    surface.classList.toggle("image-zoomed", percent !== 100);
    if (percent === 100) image.style.removeProperty("width");
    else image.style.width = `${fittedWidth * percent / 100}px`;
    label.textContent = `${percent}%`;
    smaller.disabled = percent === 25;
    larger.disabled = percent === 400;
  }
  smaller.onclick = () => zoom(percent - 25);
  larger.onclick = () => zoom(percent + 25);
  fit.onclick = () => zoom(100);
  showPreviewStatus("");
}

async function showVideo(item, initial, signal) {
  const params = itemParams(item);
  let data = initial;
  $("preview-kind").textContent = "동영상 미리보기";
  while (data.status === "preparing" && !signal.aborted) {
    showPreviewStatus("재생용 동영상을 준비 중입니다. 파일에 따라 몇 분 걸릴 수 있습니다.");
    await new Promise(resolve => setTimeout(resolve, 1200));
    if (signal.aborted) return;
    data = await api("/api/preview?" + params, { signal });
  }
  if (signal.aborted) return;
  const video = node("video", "preview-video");
  video.controls = true;
  video.playsInline = true;
  video.preload = "metadata";
  video.setAttribute("aria-label", item.name + " 재생");
  video.onerror = () => {
    if (!signal.aborted) showPreviewStatus("동영상을 재생하지 못했습니다. 다시 열거나 원본을 다운로드해 주세요.");
  };
  video.src = data.source || "/api/preview/video?" + params;
  signal.addEventListener("abort", () => {
    video.pause();
    video.removeAttribute("src");
    video.load();
  }, { once: true });
  const surface = node("div", "video-surface");
  surface.append(video);
  previewContent.append(surface);
  showPreviewStatus("");
}

async function showDocumentPages(item, total, controller) {
  const controls = node("div", "document-controls");
  const previous = node("button", "button secondary compact", "이전 페이지");
  const next = node("button", "button secondary compact", "다음 페이지");
  const jump = node("form", "page-jump");
  const input = node("input");
  input.type = "number";
  input.min = "1";
  input.max = String(total);
  input.required = true;
  input.setAttribute("aria-label", "페이지 번호");
  jump.append(input, node("span", "muted", `/ ${total}`));
  const zoom = node("button", "button secondary compact", "확대");
  const surface = node("div", "document-surface");
  const picture = node("img", "document-image");
  picture.hidden = true;
  controls.append(previous, jump, next, zoom);
  surface.append(picture);
  previewContent.append(controls, surface);
  let page = 1;
  let pageUrl;
  function release() {
    if (pageUrl) URL.revokeObjectURL(pageUrl);
    pageUrl = undefined;
  }
  controller.signal.addEventListener("abort", release, { once: true });
  async function load(target) {
    if (!Number.isInteger(target) || target < 1 || target > total) return;
    previous.disabled = next.disabled = input.disabled = true;
    showPreviewStatus("페이지를 불러오는 중…");
    try {
      const parameters = itemParams(item, { page: target });
      const response = await checkedResponse("/api/preview/page?" + parameters, { signal: controller.signal });
      const bytes = await response.blob();
      if (controller.signal.aborted) return;
      release();
      pageUrl = URL.createObjectURL(bytes);
      picture.src = pageUrl;
      picture.alt = `${item.name} · ${target}페이지`;
      picture.hidden = false;
      page = target;
      previewContent.scrollTop = 0;
      showPreviewStatus("");
    } catch (error) {
      if (!controller.signal.aborted) showPreviewStatus(error.message);
    } finally {
      if (!controller.signal.aborted) {
        input.disabled = false;
        input.value = page;
        previous.disabled = page === 1;
        next.disabled = page === total;
      }
    }
  }
  previous.onclick = () => load(page - 1);
  next.onclick = () => load(page + 1);
  jump.onsubmit = event => {
    event.preventDefault();
    load(input.valueAsNumber);
  };
  zoom.onclick = () => {
    zoom.textContent = surface.classList.toggle("zoomed") ? "화면 맞춤" : "확대";
  };
  await load(page);
}

async function previewFolder(item, list, controller, offset) {
  const params = new URLSearchParams({ parent: item.path, offset });
  const data = await api("/api/files?" + params, { signal: controller.signal });
  if (controller.signal.aborted) return;
  for (const entry of [...data.pendingItems || [], ...data.items]) {
    const row = node("li");
    const link = node("button", "preview-entry", entry.pendingId ? "임시 · " + entry.name : entry.name);
    link.setAttribute("aria-haspopup", "dialog");
    link.onclick = () => {
      openPreview(entry, true);
      $("preview-back").focus();
    };
    const operations = node("div", "preview-entry-actions");
    operations.append(node("span", "muted", entry.folder ? "폴더" : sizeLabel(entry.size)));
    if (!entry.pendingId) operations.append(deleteButton(entry));
    row.append(link, operations);
    list.append(row);
  }
  showPreviewStatus(list.childElementCount ? "" : data.scanning ? "검색 색인을 갱신하고 있습니다." : "빈 폴더입니다.");
  if (data.more) {
    const more = node("button", "button secondary compact preview-more", "더 보기");
    more.onclick = async () => {
      more.disabled = true;
      try {
        await previewFolder(item, list, controller, offset + data.items.length);
        more.remove();
      } catch (error) {
        if (!controller.signal.aborted) showPreviewStatus(error.message);
        more.disabled = false;
      }
    };
    previewContent.append(more);
  }
}

$("preview-close").onclick = () => viewer.close();
$("preview-back").onclick = () => {
  renderPreview(previewHistory.pop());
  if (!previewHistory.length) $("preview-close").focus();
};
$("preview-browse").onclick = () => {
  const folder = previewSelection.path;
  viewer.close();
  browse(folder);
};
viewer.addEventListener("close", () => {
  previewRequest?.abort();
  previewContent.replaceChildren();
});

window.addEventListener("hashchange", openHash);
openHash();
