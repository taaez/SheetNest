// SheetNest 웹 화면 v3 (제한 시간 안 순서 탐색). 계산은 worker.js(브라우저 안의 Python)가 하고, 이 파일은 화면만 맡는다.
// v2(실무용)는 면적이 큰 조각부터 한 번 배치했다. v3는 정한 시간 동안 배치 순서를 바꿔 가며 가장 짧은 배치를 찾는다.
// 배치 순서 3종(정렬 규칙, 국소 탐색, 유전 알고리즘) × 가능 위치 계산 3종(삼각법, NFP, 래스터) = 9개 조합(실험 4와 같은 코드).
import { cutSvg, download, dxf, fmt, partSvg, stripSvg } from "./export.js";

const $ = (id) => document.getElementById(id);
const el = {
  engine: $("engine"),
  instance: $("instance"),
  instanceNote: $("instance-note"),
  file: $("file"),
  uploadGo: $("upload-go"),
  optWidth: $("opt-width"),
  optRot: $("opt-rot"),
  optUnit: $("opt-unit"),
  summary: $("summary"),
  parts: $("parts"),
  realWidth: $("real-width"),
  realUnit: $("real-unit"),
  copies: $("copies"),
  copiesHint: $("copies-hint"),
  timeLimit: $("time-limit"),
  recommend: $("recommend"),
  runRec: $("run-rec"),
  stop: $("stop"),
  grid: $("grid"),
  pickRec: $("pick-rec"),
  pickAll: $("pick-all"),
  pickNote: $("pick-note"),
  run: $("run"),
  results: $("results"),
  verdict: $("verdict"),
  chart: $("chart"),
  chartLegend: $("chart-legend"),
  theadRow: $("thead-row"),
  tbody: document.querySelector("#table tbody"),
  strips: $("strips"),
  play: $("play"),
  step: $("step"),
  stepOut: $("step-out"),
};

const READY_TEXT = "";
const GROUP_LABELS = { "실험 인스턴스": "보고서 실험 도면", "기타 벤치마크": "그 밖의 공개 도면" };
const TO_CM = { mm: 0.1, cm: 1, m: 100, in: 2.54 };
const MAX_PIECES = 2000; // 세트 수를 늘릴 때의 조각 수 한도 (실험 5에서 1,584개까지 쟀다)
const UPLOAD_VALUE = "__upload__";

// 추천 규칙 (보고서 5.1.4절, 6.2.7절. web_v3/README.md 참고)
// 1) 조각이 PIECE_LIMIT개 이상이면 국소 탐색 + 래스터
// 2) 아니고 조각의 평균 꼭짓점이 VERTEX_LIMIT개 이상이면 유전 알고리즘 + 래스터
// 3) 그 밖에는 유전 알고리즘 + NFP
const PIECE_LIMIT = 300; // 실험 5: shirts 99개에서는 NFP 조합, 396개 이상에서는 래스터 조합이 가장 짧았다
const VERTEX_LIMIT = 10; // 실험 4: 평균 꼭짓점 9.1개 이하인 도면은 NFP 조합, 20개 이상(swim, gardeyn1)은 래스터 조합이 가장 짧았다
const REC_MANY = { order: "ls", placer: "raster", rule: "many" };
const REC_COMPLEX = { order: "ga", placer: "raster", rule: "complex" };
const REC_SIMPLE = { order: "ga", placer: "nfp", rule: "simple" };
// 안전망: 추천 조합이나 고른 조합이 첫 배치도 끝내지 못하는 경우(예: 오목한 조각이 많은 올린 도면의 NFP)에도
// 결과가 하나는 남도록, 정렬 규칙 + 래스터(배치 6번, 보통 몇 초 안에 끝남)를 함께 계산한다.
const SAFETY_KEY = "rules+raster";
const SEED = 0; // 국소 탐색과 유전 알고리즘의 난수 시드. 같은 도면, 같은 조합이면 같은 순서로 탐색한다

// 그래프 색: 가능 위치 계산마다 색, 배치 순서마다 선 모양
const PLACER_COLOR = { trig: "#c26a12", nfp: "#1d5c58", raster: "#4a63a8" };
const ORDER_DASH = { rules: "2 4", ls: "", ga: "8 4" };

const state = {
  phase: "init", // init, loading, idle, computing
  combos: { orders: [], placers: [] },
  instances: [],
  base: null, // 읽은 도면 그대로(1세트)
  copies: 1,
  inst: null, // 세트 수를 곱한 도면. 화면과 계산은 이것을 쓴다
  source: null,
  pendingSource: null,
  uploadSource: null,
  restoring: false,
  autoReal: false,
  picked: new Set(), // 비교하려고 고른 조합
  userPicked: false, // 사용자가 직접 골랐는지(아니면 추천에 맞춰 자동으로 고른다)
  selected: [], // 이번에 계산하는 조합
  results: {},
  progress: {}, // 조합 -> { points: [[초, 길이]], evals, t }
  running: new Set(),
  queue: [],
  runId: 0,
  runKind: "rec",
  rec: null,
  limitS: 60,
  limitText: "1분",
  instText: null,
  step: 0,
  timer: null,
  clock: null,
  t0: 0,
  drawPending: false,
};

const query = new URLSearchParams(location.search);
const keyOf = (order, placer) => `${order}+${placer}`;
const partsOf = (key) => {
  const [order, placer] = key.split("+");
  return { order, placer };
};
const orderLabel = (n) => (state.combos.orders.find((o) => o.name === n) || {}).label || n;
const placerLabel = (n) => (state.combos.placers.find((p) => p.name === n) || {}).label || n;
const labelOf = (key) => {
  const { order, placer } = partsOf(key);
  return `${orderLabel(order)} + ${placerLabel(placer)}`;
};
const allKeys = () => state.combos.orders.flatMap((o) => state.combos.placers.map((p) => keyOf(o.name, p.name)));

let worker = null;
startWorker();

function startWorker() {
  worker = new Worker("worker.js");
  worker.onmessage = onMessage;
  worker.onerror = (e) => onError({ during: "init", text: e.message || "계산을 시작하지 못했습니다" });
  worker.postMessage({ type: "init", pyodide: query.get("pyodide") || undefined });
}

function onMessage(ev) {
  const m = ev.data;
  if (m.type === "status") setEngine(m.text);
  else if (m.type === "ready") onReady(m);
  else if (m.type === "instance") onInstance(m.data, m.features);
  else if (m.type === "instanceJson") {
    if (m.purpose === "run") {
      state.instText = scaleText(m.text);
      const waiting = instTextWaiters;
      instTextWaiters = [];
      for (const f of waiting) f(state.instText);
    } else download(`${state.inst.summary.name}_instance.json`, m.text, "application/json");
  } else if (m.type === "error") onError(m);
}

// ---------------------------------------------------------------- 계산 작업자
// 화면 쪽 작업자(worker)는 도면 읽기만 맡고, 계산은 칸(slot)마다 띄운 작업자가 한다.
// 칸 수는 이 컴퓨터의 코어 수에 맞춰 최대 3개. 고른 조합이 더 많으면 앞의 조합이 끝나는 대로 이어서 계산한다.
// 동시에 너무 많이 돌리면 조합끼리 코어를 나눠 쓰느라 정한 시간 안에 배치하는 횟수가 줄어 비교가 불공평해진다.
const SLOTS = Math.max(1, Math.min(3, (navigator.hardwareConcurrency || 2) - 1));
const slots = [];
let instTextWaiters = [];

function getInstanceText() {
  if (state.instText) return Promise.resolve(state.instText);
  return new Promise((resolve) => {
    instTextWaiters.push(resolve);
    if (instTextWaiters.length === 1) worker.postMessage({ type: "instanceJson", purpose: "run" });
  });
}

function slotWorker(i) {
  if (slots[i]) return slots[i];
  const w = new Worker("worker.js");
  const s = { worker: w, on: {}, timer: null, key: null, text: null };
  s.ready = new Promise((resolve, reject) => {
    s.on.ready = resolve;
    s.on.fail = reject;
  });
  w.onmessage = (ev) => onSlotMessage(i, s, ev.data);
  w.onerror = (e) => onSlotMessage(i, s, { type: "error", during: "init", text: e.message || "계산을 시작하지 못했습니다" });
  w.postMessage({ type: "init", pyodide: query.get("pyodide") || undefined });
  slots[i] = s;
  return s;
}

function dropSlot(i) {
  const s = slots[i];
  if (!s) return;
  clearTimeout(s.timer);
  s.worker.terminate();
  slots[i] = null;
}

function onSlotMessage(i, s, m) {
  if (m.type === "ready") s.on.ready();
  else if (m.type === "loaded") s.on.loaded && s.on.loaded();
  else if (m.type === "running") {
    // 탐색은 Python 쪽에서 제한 시간을 지킨다. 조각 하나를 놓는 도중에는 멈출 수 없어서 조금 넘을 수 있는데,
    // 조각 하나가 아주 오래 걸리는 도면(예: gardeyn1의 NFP)은 여기서 넉넉히 기다린 뒤 작업자를 끝낸다.
    state.running.add(m.key);
    state.progress[m.key] = { points: [], evals: 0, t: 0, started: performance.now() };
    s.timer = setTimeout(() => onHardTimeout(i, m.key), (state.limitS * 1.2 + 15) * 1000);
    scheduleDraw();
  } else if (m.type === "progress") {
    const p = state.progress[m.key];
    if (!p) return;
    p.evals = m.evals;
    p.t = m.t;
    if (m.snap) p.snap = m.snap; // 그때까지의 최선 배치. 멈추거나 작업자를 끝내도 이것을 결과로 쓴다
    if (m.best !== null && (!p.points.length || m.best < p.points[p.points.length - 1][1])) p.points.push([m.t, m.best]);
    scheduleDraw();
  } else if (m.type === "result") {
    clearTimeout(s.timer);
    s.key = null;
    finishCombo(m.key, m.result);
    pump(i, state.runId);
  } else if (m.type === "error") {
    const text = friendly(m.text);
    if (m.during === "init") {
      dropSlot(i);
      s.on.fail(new Error(text));
    } else {
      clearTimeout(s.timer);
      const key = s.key;
      s.key = null;
      if (key) finishCombo(key, { key, status: "error", message: text });
      pump(i, state.runId);
    }
  }
}

// 끝나지 않은 조합의 결과: 받아 둔 최선 배치가 있으면 그것을, 없으면 status만 남긴다
function cutResult(key, why) {
  const snap = (state.progress[key] || {}).snap;
  return snap ? { ...snap, key, cut: why } : { key, status: why };
}

function onHardTimeout(i, key) {
  if (state.results[key] || state.phase !== "computing") return;
  dropSlot(i);
  finishCombo(key, cutResult(key, "timeout"));
  pump(i, state.runId);
}

// 칸 i에 다음 조합을 넣는다
async function pump(i, id) {
  if (id !== state.runId || state.phase !== "computing") return;
  const key = state.queue.shift();
  if (!key) return;
  const s = slotWorker(i);
  s.key = key;
  try {
    await s.ready;
  } catch (e) {
    if (id === state.runId) {
      finishCombo(key, { key, status: "error", message: `계산을 시작하지 못했습니다: ${e.message}` });
      pump(i, id);
    }
    return;
  }
  const text = await getInstanceText();
  if (id !== state.runId || state.phase !== "computing") return;
  if (s.text !== text) {
    await new Promise((resolve) => {
      s.on.loaded = resolve;
      s.worker.postMessage({ type: "loadJson", text });
    });
    s.text = text;
  }
  if (id !== state.runId || state.phase !== "computing") return;
  const { order, placer } = partsOf(key);
  s.worker.postMessage({ type: "search", key, method: order, placer, limit: state.limitS, seed: SEED });
}

function finishCombo(key, result) {
  state.results[key] = { key, ...result };
  state.running.delete(key);
  renderResults();
  if (state.phase === "computing" && state.selected.every((k) => state.results[k])) onDone();
}

function setEngine(text, cls = "") {
  el.engine.hidden = !text;
  el.engine.textContent = text;
  el.engine.className = `engine ${cls}`.trim();
}

function setUi() {
  const idle = state.phase === "idle";
  const computing = state.phase === "computing";
  const rec = state.inst && state.combos.orders.length ? recommend() : null;
  const clock = computing ? `계산 중 ${((performance.now() - state.t0) / 1000).toFixed(0)}초` : "";
  if (idle) {
    syncPicks(rec);
    renderRecommend(rec);
  }
  el.runRec.disabled = !idle || !rec;
  el.runRec.textContent = computing && state.runKind === "rec" ? clock : rec ? `추천 조합으로 계산 (${labelOf(rec.key)})` : "추천 조합으로 계산";
  el.run.disabled = !idle || !state.inst || !state.picked.size;
  el.run.textContent = computing && state.runKind === "all" ? clock : `고른 조합 계산해 비교 (${state.picked.size}개)`;
  el.pickNote.textContent = state.picked.size ? `약 ${waitText(state.picked.size)} 걸립니다.` : "";
  el.stop.hidden = !computing;
  el.instance.disabled = !idle;
  el.timeLimit.disabled = !idle;
  el.copies.disabled = !idle;
  el.uploadGo.disabled = !idle || !el.file.files.length;
  for (const c of el.grid.querySelectorAll("input")) c.disabled = !idle;
}

// 조합 n개를 칸 SLOTS개로 돌릴 때 걸리는 시간(처음 준비 시간은 뺀 어림)
function waitText(n) {
  const sec = Math.ceil(n / SLOTS) * Number(el.timeLimit.value);
  return sec < 60 ? `${sec}초` : `${Math.round(sec / 6) / 10}분`;
}

function startClock() {
  state.t0 = performance.now();
  state.clock = setInterval(setUi, 500);
}

function stopClock() {
  if (state.clock) clearInterval(state.clock);
  state.clock = null;
}

// ---------------------------------------------------------------- 준비
function onReady({ combos, instances }) {
  state.combos = combos;
  state.instances = instances;
  setEngine(READY_TEXT, "ready");
  const groups = new Map();
  for (const it of instances) {
    if (!groups.has(it.group)) groups.set(it.group, []);
    groups.get(it.group).push(it);
  }
  el.instance.innerHTML = "";
  for (const [group, items] of groups) {
    const og = document.createElement("optgroup");
    og.label = GROUP_LABELS[group] || group;
    for (const it of items) {
      const o = document.createElement("option");
      o.value = it.file;
      o.textContent = it.pieces ? `${it.name} (조각 ${it.pieces}개)` : it.name;
      og.appendChild(o);
    }
    el.instance.appendChild(og);
  }
  renderGrid();
  if (instances.length) loadBuiltin(instances[0].file);
}

// 3 × 3 조합 표. 줄은 배치 순서, 칸은 가능 위치 계산
function renderGrid() {
  const { orders, placers } = state.combos;
  let html = `<table class="grid"><thead><tr><th scope="col"><span class="sr">배치 순서</span></th>`;
  for (const p of placers) html += `<th scope="col" title="${p.desc}">${p.label}</th>`;
  html += `</tr></thead><tbody>`;
  for (const o of orders) {
    html += `<tr><th scope="row" title="${o.desc}">${o.label}</th>`;
    for (const p of placers) {
      const key = keyOf(o.name, p.name);
      html +=
        `<td><label class="cell" data-key="${key}"><input type="checkbox" value="${key}" aria-label="${o.label} + ${p.label}">` +
        `<span class="tag"></span></label></td>`;
    }
    html += `</tr>`;
  }
  html += `</tbody></table>`;
  html += `<details class="combo-help"><summary>조합 설명</summary><dl>`;
  for (const o of orders) html += `<div><dt>${o.label}</dt><dd>${o.desc}</dd></div>`;
  for (const p of placers) html += `<div><dt>${p.label}</dt><dd>${p.desc}</dd></div>`;
  html += `</dl></details>`;
  el.grid.innerHTML = html;
}

el.grid.addEventListener("change", (ev) => {
  const c = ev.target.closest("input[type=checkbox]");
  if (!c) return;
  if (c.checked) state.picked.add(c.value);
  else state.picked.delete(c.value);
  state.userPicked = true;
  setUi();
});
el.pickRec.addEventListener("click", () => {
  state.userPicked = false;
  setUi();
});
el.pickAll.addEventListener("click", () => {
  state.picked = new Set(allKeys());
  state.userPicked = true;
  setUi();
});

// 직접 고르지 않았으면 추천 조합만 고른 상태로 둔다. 표에 추천 표시
function syncPicks(rec) {
  if (!state.userPicked) state.picked = new Set(rec ? [rec.key] : []);
  for (const cell of el.grid.querySelectorAll("label.cell")) {
    const key = cell.dataset.key;
    cell.querySelector("input").checked = state.picked.has(key);
    const isRec = rec && rec.key === key;
    cell.classList.toggle("rec", !!isRec);
    cell.querySelector(".tag").textContent = isRec ? "추천" : "";
  }
}

function resetRun() {
  state.safety = null;
  state.results = {};
  state.progress = {};
  state.selected = [];
}

// ---------------------------------------------------------------- 도면 (v2와 같음)
// ---------------------------------------------------------------- 도면
function loadBuiltin(file) {
  const entry = state.instances.find((i) => i.file === file);
  const note = entry && entry.note ? entry.note.replace(/^\d+\.\s*/, "") : "";
  el.instanceNote.textContent = [note]
    .filter(Boolean)
    .map((t) => (/[.!?]$/.test(t) ? t : `${t}.`))
    .join(" ");
  state.pendingSource = { kind: "builtin", file };
  state.phase = "loading";
  setUi();
  worker.postMessage({ type: "loadBuiltin", file });
}

function postSource(src) {
  if (src.kind === "builtin") {
    worker.postMessage({ type: "loadBuiltin", file: src.file });
  } else {
    const buffer = src.buffer.slice(0);
    worker.postMessage({ type: "loadUpload", name: src.name, buffer, options: src.options }, [buffer]);
  }
}

function reloadSource() {
  if (state.source) postSource(state.source);
}

function loadUploaded(src) {
  el.instanceNote.textContent = `${src.name} 불러오는 중입니다.`;
  state.pendingSource = src;
  state.phase = "loading";
  setUi();
  postSource(src);
}

// 올린 파일을 도면 목록 맨 위에 보여 주고 고른 상태로 둔다
function markUpload(src) {
  let opt = document.getElementById("opt-upload");
  if (!opt) {
    const og = document.createElement("optgroup");
    og.label = "올린 도면";
    opt = document.createElement("option");
    opt.id = "opt-upload";
    opt.value = UPLOAD_VALUE;
    og.appendChild(opt);
    el.instance.prepend(og);
  }
  opt.textContent = `올린 파일: ${src.name}`;
  el.instance.value = UPLOAD_VALUE;
  state.uploadSource = src;
}

function showSourceInList() {
  const src = state.source;
  if (!src) return;
  el.instance.value = src.kind === "upload" ? UPLOAD_VALUE : src.file;
}

el.instance.addEventListener("change", () => {
  if (el.instance.value === UPLOAD_VALUE) {
    if (state.uploadSource) loadUploaded(state.uploadSource);
    return;
  }
  loadBuiltin(el.instance.value);
});
el.file.addEventListener("change", setUi);
el.uploadGo.addEventListener("click", async () => {
  const f = el.file.files[0];
  if (!f || state.phase !== "idle") return;
  const options = {
    width: el.optWidth.value ? Number(el.optWidth.value) : null,
    rotations: el.optRot.value.split(",").map(Number),
    unit: el.optUnit.value,
  };
  const buffer = await f.arrayBuffer();
  loadUploaded({ kind: "upload", name: f.name, buffer, options });
});

function onInstance(data, features) {
  data.features = features || null;
  state.base = data;
  state.copies = 1;
  el.copies.value = "1";
  el.copies.max = String(maxCopies());
  scaleInst();
  if (state.restoring) {
    // 멈춘 뒤 새 실행 환경에 같은 도면을 다시 넣은 경우: 끝난 결과는 그대로 둔다
    state.restoring = false;
    state.phase = "idle";
    setEngine("멈췄습니다. 끝난 방법의 결과는 그대로 두었으니 바로 다시 계산할 수 있습니다.", "ready");
    setUi();
    return;
  }
  state.source = state.pendingSource;
  if (state.source && state.source.kind === "upload") {
    markUpload(state.source);
    el.instanceNote.textContent = "직접 올린 도면입니다.";
  }
  resetRun();
  el.results.hidden = true;
  setEngine(READY_TEXT, "ready");
  const s = data.summary;
  renderInst();
  // 도면에 단위가 있으면(예: SVG mm) 실제 폭 칸을 도면 값으로 채운다. 사용자가 직접 적은 값은 건드리지 않는다.
  if (s.unit && TO_CM[s.unit]) {
    if (!el.realWidth.value || state.autoReal) {
      el.realWidth.value = String(Number(s.width.toPrecision(6)));
      el.realUnit.value = s.unit;
      state.autoReal = true;
    }
  } else if (state.autoReal) {
    el.realWidth.value = "";
    state.autoReal = false;
  }
  state.phase = "idle";
  setUi();
}

// ---------------------------------------------------------------- 세트 수
// 모든 조각의 수량에 세트 수를 곱한다. 실험 5에서 부품 수를 늘린 방식과 같다.
const maxCopies = () => Math.max(1, Math.floor(MAX_PIECES / state.base.summary.pieces));
const copyName = (name) => (state.copies > 1 ? `${name}_x${state.copies}` : name);

function scaleInst() {
  const n = state.copies;
  const s = state.base.summary;
  state.inst = {
    ...state.base,
    summary: { ...s, name: copyName(s.name), pieces: s.pieces * n, total_area: s.total_area * n, lower_bound: s.lower_bound * n },
    items: state.base.items.map((it) => ({ ...it, quantity: it.quantity * n })),
  };
  state.instText = null;
}

function scaleText(text) {
  if (state.copies === 1) return text;
  const d = JSON.parse(text);
  d.name = copyName(d.name);
  for (const it of d.items) it.quantity *= state.copies;
  return JSON.stringify(d);
}

el.copies.addEventListener("input", () => {
  if (state.phase !== "idle" || !state.base) return;
  const n = Math.min(maxCopies(), Math.max(1, Math.floor(Number(el.copies.value)) || 1));
  if (n === state.copies) return;
  stopPlay();
  state.copies = n;
  scaleInst();
  resetRun();
  el.results.hidden = true;
  renderInst();
  setUi();
});
// 범위를 벗어난 값은 칸을 벗어날 때 실제로 쓰는 값으로 고쳐 보여 준다
el.copies.addEventListener("change", () => {
  el.copies.value = String(state.copies);
});

function renderInst() {
  const s = state.inst.summary;
  const unit = s.unit ? ` ${s.unit}` : "";
  el.summary.hidden = false;
  el.summary.innerHTML =
    `<div><b>${s.types}종</b>조각 종류</div>` +
    `<div><b>${s.pieces}개</b>놓을 조각</div>` +
    `<div><b>${avgVertices().toFixed(1)}개</b>조각의 평균 꼭짓점</div>` +
    `<div><b>${fmt(s.width)}${unit}</b>원판 폭 (도면)</div>` +
    `<div><b>${fmt(s.lower_bound)}${unit}</b>이론상 최소 길이</div>`;
  el.parts.innerHTML = state.inst.items
    .map((it) => `<figure>${partSvg(it)}<figcaption>${it.quantity}개</figcaption></figure>`)
    .join("");
  const one = state.base.summary.pieces.toLocaleString("ko-KR");
  el.copiesHint.textContent =
    `한 세트는 조각 ${one}개입니다. 같은 제품을 여러 개 만들 때 늘리면 되고, 이 도면은 ${maxCopies()}세트까지 됩니다.`;
}

// 도면 1단위가 실제로 몇 cm인지. 실제 폭을 적지 않았으면 null.
function realScale() {
  const v = Number(el.realWidth.value);
  if (!state.inst || !(v > 0)) return null;
  return (v * TO_CM[el.realUnit.value]) / state.inst.summary.width;
}

function fmtCm(cm) {
  const a = Math.abs(cm);
  if (a >= 100) return `${(Math.round(cm) / 100).toFixed(2)} m`; // 202.5cm → 2.03m (반올림 오차 방지)
  if (a >= 1) return `${cm.toFixed(1)} cm`;
  return `${(cm * 10).toFixed(1)} mm`;
}

// 도면 단위 길이를 화면 글자로: 실제 폭을 적었으면 실제 길이, 아니면 도면 단위
function lenText(v) {
  const k = realScale();
  if (k) return fmtCm(v * k);
  const u = state.inst.summary.unit;
  return `${fmt(v, 5)}${u ? ` ${u}` : ""}`;
}

for (const input of [el.realWidth, el.realUnit]) {
  input.addEventListener("input", () => {
    state.autoReal = false;
    if (!el.results.hidden) renderResults();
  });
}

// ---------------------------------------------------------------- 계산 전 예상 시간과 추천
const builtinName = () => (state.instances.find((i) => i.file === (state.source || {}).file) || {}).name;

// 조각의 평균 꼭짓점 수. 조각 수(수량)로 가중한 평균이다(보고서 표 8과 같은 정의).
function avgVertices() {
  const items = (state.inst && state.inst.items) || [];
  const n = items.reduce((a, it) => a + it.quantity, 0);
  return n ? items.reduce((a, it) => a + it.quantity * it.polygon.length, 0) / n : 0;
}

function limitTextOf(sec) {
  return sec < 60 ? `${sec}초` : `${sec / 60}분`;
}

// 추천: 계산 전에 바로 알 수 있는 조각 수와 평균 꼭짓점 수로 정한다(제한 시간과 관계없다).
function recommend(limitS = Number(el.timeLimit.value)) {
  const pieces = state.inst.summary.pieces;
  const v = avgVertices();
  const pick = pieces >= PIECE_LIMIT ? REC_MANY : v >= VERTEX_LIMIT ? REC_COMPLEX : REC_SIMPLE;
  return { ...pick, key: keyOf(pick.order, pick.placer), pieces, vertices: v, limitS, limitText: limitTextOf(limitS) };
}

function renderRecommend(rec) {
  if (!rec) {
    el.recommend.hidden = true;
    return;
  }
  el.recommend.hidden = false;
  const v = rec.vertices.toFixed(1);
  let why = "";
  if (rec.rule === "many") {
    why =
      `조각이 ${rec.pieces.toLocaleString("ko-KR")}개로 ${PIECE_LIMIT}개 이상입니다. 조각이 많으면 NFP의 한 번 배치 시간이 가장 빨리 늘어 순서를 몇 번 바꿔 보지 못합니다. ` +
      `한 번 배치가 빠른 래스터로 순서를 조금씩 고치는 국소 탐색 + 래스터가 가장 짧았습니다.`;
  } else if (rec.rule === "complex") {
    why =
      `조각의 평균 꼭짓점이 ${v}개로 ${VERTEX_LIMIT}개 이상입니다. 꼭짓점이 많으면 NFP의 한 번 배치가 느려집니다. ` +
      `한 번 배치가 빠른 래스터로 순서를 많이 바꿔 보는 유전 알고리즘 + 래스터가 가장 짧았습니다.`;
  } else {
    why =
      `조각이 ${rec.pieces.toLocaleString("ko-KR")}개이고 평균 꼭짓점이 ${v}개로 모양이 단순합니다. ` +
      `NFP로도 순서를 충분히 바꿔 볼 수 있어, 위치가 정확한 NFP로 여러 순서를 섞어 가며 고치는 유전 알고리즘 + NFP가 5분 이상에서 평균적으로 가장 짧았습니다.`;
  }
  el.recommend.innerHTML =
    `<p class="r-head"><span>추천</span>${labelOf(rec.key)}</p>` +
    `<p>${why}</p>` +
    `<p class="r-src">추천 기준(조각 ${PIECE_LIMIT}개, 평균 꼭짓점 ${VERTEX_LIMIT}개)은 보고서의 실험 4(선정 도면 7개)와 실험 5(조각 수를 늘린 shirts)에서 정했습니다. ` +
    `조각 수 기준은 shirts 한 도면에서 정한 값이라 다른 도면에서는 달라질 수 있습니다.</p>`;
}

function josa(word, withFinal, withoutFinal) {
  const ch = String(word).trim().slice(-1);
  const code = ch.charCodeAt(0);
  if (code >= 0xac00 && code <= 0xd7a3) return (code - 0xac00) % 28 ? withFinal : withoutFinal;
  return /[a-zA-Z]/.test(ch) ? (/[lmnLMN]$/.test(ch) ? withFinal : withoutFinal) : withoutFinal;
}

el.timeLimit.addEventListener("change", setUi);

// ---------------------------------------------------------------- 실행
el.runRec.addEventListener("click", () => {
  const rec = recommend();
  startRun([rec.key], "rec");
});
el.run.addEventListener("click", () => startRun(allKeys().filter((k) => state.picked.has(k)), "all"));

function startRun(keys, kind) {
  if (!keys.length || !state.inst || state.phase !== "idle") return;
  stopPlay();
  const id = ++state.runId;
  state.runKind = kind;
  state.rec = recommend();
  state.limitS = Number(el.timeLimit.value);
  state.limitText = el.timeLimit.selectedOptions[0].textContent;
  resetRun();
  // 안전망을 맨 앞에 둔다(몇 초 안에 끝나므로 다른 조합의 계산 시간에는 거의 영향이 없다)
  state.safety = keys.includes(SAFETY_KEY) ? null : SAFETY_KEY;
  if (state.safety) keys = [SAFETY_KEY, ...keys];
  state.selected = keys;
  state.queue = [...keys];
  state.running = new Set();
  state.step = state.inst.summary.pieces;
  el.results.hidden = false;
  state.phase = "computing";
  startClock();
  setUi();
  renderResults();
  for (let i = 0; i < Math.min(SLOTS, keys.length); i++) pump(i, id);
}

el.stop.addEventListener("click", () => {
  if (state.phase !== "computing") return;
  // Python 계산은 중간에 끊을 수 없어서 계산 중인 작업자를 통째로 끝낸다(다음 계산 때 새로 띄운다)
  state.runId++;
  for (let i = 0; i < slots.length; i++) if (slots[i] && slots[i].key) dropSlot(i);
  for (const k of state.selected) if (!state.results[k]) state.results[k] = cutResult(k, "stopped");
  state.queue = [];
  onDone();
  setEngine("멈췄습니다. 끝난 조합은 그대로 두고, 계산 중이던 조합은 멈출 때까지 찾은 가장 짧은 배치를 남겼습니다. 바로 다시 계산할 수 있습니다.", "ready");
});

function onDone() {
  stopClock();
  state.running = new Set();
  state.phase = "idle";
  setUi();
  renderResults();
  el.results.scrollIntoView({ behavior: prefersReducedMotion() ? "auto" : "smooth", block: "start" });
}

const FRIENDLY_ERRORS = [
  [/^JSON 형식이 아닙니다\. 팀 공통 instance JSON이나 sparrow JSON 파일인지 확인하세요\.$/, "JSON 형식이 아닙니다. 팀 공통 instance JSON이나 sparrow JSON 파일을 올리면 됩니다."],
  [/^원판 폭을 알 수 없습니다\. 원판 폭 칸에 값을 적고 다시 불러오세요\.$/, "원판 폭을 찾지 못했습니다. 원판 폭 칸에 값을 적고 다시 불러오면 됩니다."],
  [/^지원하지 않는 파일 형식: (\S*) \(JSON, DXF, SVG, XML만 가능\)$/, "이 파일 형식($1)은 읽을 수 없습니다. JSON, DXF, SVG, XML 파일만 올릴 수 있습니다."],
  [/^형식 검사 실패: /, "도면 내용에 문제가 있습니다: "],
];

function friendly(text) {
  let t = String(text ?? "");
  for (const [re, to] of FRIENDLY_ERRORS) t = t.replace(re, to);
  return t;
}

function onError({ during, text: raw }) {
  const text = friendly(raw);
  if (during === "init") {
    stopClock();
    state.phase = "init";
    setEngine(`계산 준비를 하지 못했습니다. 인터넷 연결을 확인한 뒤 새로 고침하면 다시 준비합니다. (${text})`, "fail");
    setUi();
    return;
  }
  setEngine(`도면 읽기 중에 문제가 생겼습니다: ${text}`, "fail");
  if (state.inst) {
    el.instanceNote.textContent = `이 파일은 불러오지 못했습니다. 지금 도면(${state.inst.summary.name})은 그대로입니다.`;
    showSourceInList();
  }
  state.phase = state.inst ? "idle" : "init";
  setUi();
}

// ---------------------------------------------------------------- 결과 화면
const okResults = () => state.selected.map((k) => state.results[k]).filter((r) => r && r.status === "ok");
const byLength = (a, b) => a.length - b.length || state.selected.indexOf(a.key) - state.selected.indexOf(b.key);

// 진행 상황은 자주 오므로 화면은 한 프레임에 한 번만 다시 그린다
function scheduleDraw() {
  if (state.drawPending) return;
  state.drawPending = true;
  requestAnimationFrame(() => {
    state.drawPending = false;
    renderChart();
    renderTable();
    if (!okResults().length) renderVerdict();
  });
}

function renderResults() {
  if (!state.inst) return;
  renderVerdict();
  renderChart();
  renderTable();
  el.step.max = String(state.inst.summary.pieces);
  el.step.value = String(state.step);
  renderStrips();
}

// 지금까지 찾은 가장 짧은 길이 (끝났으면 결과, 계산 중이면 진행 상황)
function bestSoFar(key) {
  const r = state.results[key];
  if (r && r.status === "ok") return r.length;
  const p = state.progress[key];
  return p && p.points.length ? p.points[p.points.length - 1][1] : null;
}

function firstLength(key) {
  const r = state.results[key];
  if (r && r.baseline_length) return r.baseline_length;
  const p = state.progress[key];
  return p && p.points.length ? p.points[0][1] : null;
}

function renderVerdict() {
  const s = state.inst.summary;
  const oks = okResults();
  if (!oks.length) {
    const live = state.selected.map(bestSoFar).filter((v) => v !== null);
    el.verdict.innerHTML =
      state.phase === "computing"
        ? `<p class="v-wait">${state.limitText} 동안 순서를 바꿔 가며 계산하고 있습니다.${
            live.length ? ` 지금까지 가장 짧은 길이는 ${lenText(Math.min(...live))}입니다.` : ""
          } 시간이 다 되면 가장 짧은 배치를 여기에 보여 드리겠습니다.</p>`
        : `<p class="v-wait">${state.limitText} 안에 배치를 하나도 끝내지 못했습니다. 아래 표에서 이유를 확인할 수 있습니다. 시간을 늘리거나 래스터 조합을 고르면 됩니다.</p>`;
    return;
  }
  const valid = oks.filter((r) => r.valid);
  const pool = [...(valid.length ? valid : oks)].sort(byLength);
  const best = pool[0];
  const k = realScale();
  const unit = s.unit ? ` ${s.unit}` : "";
  const lenOf = (v) => (k ? fmtCm(v * k) : `${fmt(v, 6)}${unit}`);
  const many = pool.length > 1;
  const timed = state.selected.filter((key) => (state.results[key] || {}).status === "timeout");
  const win = !many && timed.length
    ? `<p class="v-win"><b>${labelOf(best.key)}</b>만 ${state.limitText} 안에 배치를 끝냈습니다</p>`
    : many
    ? `<p class="v-win"><b>${labelOf(best.key)}</b>${josa(placerLabel(partsOf(best.key).placer), "이", "가")} 가장 짧습니다</p>`
    : `<p class="v-win"><b>${labelOf(best.key)}</b> 결과입니다</p>`;
  const basis = k
    ? `실제 원판 폭 ${fmt(Number(el.realWidth.value), 6)} ${el.realUnit.value} 기준, 제한 시간 ${state.limitText}`
    : `원판 폭 ${fmt(s.width)}의 ${(best.length / s.width).toFixed(2)}배, 제한 시간 ${state.limitText}. 실제 원판 폭을 적으면 m 단위로 바꿔 드립니다.`;
  const lb = s.lower_bound;
  const minPct = Math.min(100, (lb / best.length) * 100);
  const tape =
    `<div class="tape" role="img" aria-label="이론상 최소 ${lenText(lb)}, 더 쓴 길이 ${lenText(best.length - lb)}">` +
    `<span class="min" style="width:${minPct}%"></span><span class="extra" style="width:${100 - minPct}%"></span></div>` +
    `<div class="tape-labels"><span>이론상 최소 ${lenText(lb)}</span><span>더 쓴 길이 ${lenText(best.length - lb)}</span></div>`;
  const gain = best.baseline_length ? 1 - best.length / best.baseline_length : null;
  const stats =
    `<dl class="v-stats">` +
    `<div><dt>버려지는 부분</dt><dd>${((1 - best.utilization) * 100).toFixed(1)}%</dd></div>` +
    `<div><dt>이론상 최소보다</dt><dd>+${(best.over_lower_bound * 100).toFixed(1)}%</dd></div>` +
    (gain !== null ? `<div><dt>순서를 바꿔 줄인 길이</dt><dd>${(gain * 100).toFixed(1)}%</dd></div>` : "") +
    `<div><dt>배치해 본 횟수</dt><dd>${best.evals.toLocaleString("ko-KR")}번</dd></div>` +
    `</dl>`;
  const gainText =
    gain !== null && best.baseline_length - best.length > 1e-9
      ? `<p class="v-note">면적이 큰 조각부터 한 번 놓았을 때(${lenOf(best.baseline_length)})보다 ${lenOf(best.baseline_length - best.length)} 짧아졌습니다.</p>`
      : `<p class="v-note">면적이 큰 조각부터 한 번 놓은 배치보다 짧은 순서는 찾지 못했습니다.</p>`;
  // 추천 조합과 비교
  let recText = "";
  const recKey = state.rec && state.rec.key;
  const recR = recKey && state.results[recKey];
  if (best.key === state.safety && !oks.some((r) => r.key !== state.safety)) {
    recText = `<p class="v-note">고른 조합이 ${state.limitText} 안에 배치를 하나도 끝내지 못해, 함께 계산한 ${labelOf(state.safety)}의 결과를 보여 드립니다.</p>`;
  }
  if (state.runKind === "all" && recKey && state.selected.includes(recKey) && many) {
    if (recR && recR.status === "ok" && recR.key !== best.key) {
      recText = `<p class="v-note">추천은 ${labelOf(recKey)}였지만, 이번에는 ${labelOf(best.key)}${josa(placerLabel(partsOf(best.key).placer), "이", "가")} ${(
        (recR.length / best.length - 1) *
        100
      ).toFixed(1)}% 더 짧았습니다.</p>`;
    } else if (recR && recR.key === best.key) {
      recText = `<p class="v-note">추천한 조합이 가장 짧았습니다.</p>`;
    }
  }
  const failed = oks.filter((r) => !r.valid);
  const check = failed.length
    ? `<p class="v-check bad">${failed.map((r) => labelOf(r.key)).join(", ")} 결과는 검사를 통과하지 못해 빼고 골랐습니다.</p>`
    : `<p class="v-check">조각이 겹치거나 원판 밖으로 나가지 않는지 검사를 통과했습니다.</p>`;
  el.verdict.innerHTML =
    `<div class="v-head"><p class="v-label">결론</p>${win}<p class="v-big">${lenOf(best.length)}</p><p class="v-basis">${basis}</p></div>` +
    `<div class="v-body">${tape}${stats}${gainText}${recText}${check}` +
    `<p class="v-tools"><button type="button" class="primary" data-act="svg" data-m="${best.key}">커터용 SVG 받기</button>` +
    `<button type="button" class="quiet" data-act="dxf" data-m="${best.key}">DXF</button>` +
    `<button type="button" class="quiet" data-act="json" data-m="${best.key}">결과 JSON</button></p></div>`;
}

// 경과 시간에 따른 가장 짧은 길이. 가로축은 0초부터 제한 시간까지, 세로축은 나온 길이의 범위
function renderChart() {
  const keys = state.selected;
  const series = keys.map((k) => {
    const r = state.results[k];
    const pts = r && r.trace ? r.trace.map(([t, L]) => [t, L]) : (state.progress[k] || { points: [] }).points;
    const end = r && r.status && (r.status !== "ok" || r.cut) ? (state.progress[k] || {}).t || 0 : r ? state.limitS : (state.progress[k] || {}).t || 0;
    return { key: k, pts, end };
  });
  const all = series.flatMap((s) => s.pts.map((p) => p[1]));
  if (!all.length) {
    el.chart.innerHTML = `<p class="chart-empty">${state.phase === "computing" ? "첫 배치를 계산하고 있습니다." : "그릴 결과가 없습니다."}</p>`;
    el.chartLegend.innerHTML = legendHtml(series);
    return;
  }
  const W = 760, H = 260, L = 64, R = 16, T = 12, B = 34;
  let lo = Math.min(...all), hi = Math.max(...all);
  if (hi - lo < 1e-9) {
    hi += Math.abs(hi) * 0.01 || 1;
    lo -= Math.abs(lo) * 0.01 || 1;
  }
  const pad = (hi - lo) * 0.08;
  lo -= pad;
  hi += pad;
  const x = (t) => L + (Math.min(t, state.limitS) / state.limitS) * (W - L - R);
  const y = (v) => T + ((hi - v) / (hi - lo)) * (H - T - B);
  let svg = `<svg viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg" font-size="12" font-family="inherit">`;
  // 축과 눈금
  for (let i = 0; i <= 4; i++) {
    const v = lo + ((hi - lo) * i) / 4;
    svg += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="#e3e9e7"/>`;
    const kk = realScale();
    svg += `<text x="${L - 6}" y="${y(v) + 4}" text-anchor="end" fill="#55676e">${kk ? fmtCm(v * kk) : fmt(v, 4)}</text>`;
  }
  for (let i = 0; i <= 4; i++) {
    const t = (state.limitS * i) / 4;
    svg += `<text x="${x(t)}" y="${H - 12}" text-anchor="middle" fill="#55676e">${t < 60 ? `${+t.toFixed(1)}초` : `${+(t / 60).toFixed(2)}분`}</text>`;
  }
  svg += `<line x1="${L}" x2="${L}" y1="${T}" y2="${H - B}" stroke="#9aa8a5"/><line x1="${L}" x2="${W - R}" y1="${H - B}" y2="${H - B}" stroke="#9aa8a5"/>`;
  for (const s of series) {
    if (!s.pts.length) continue;
    const { order, placer } = partsOf(s.key);
    let d = `M${x(s.pts[0][0])},${y(s.pts[0][1])}`;
    for (let i = 1; i < s.pts.length; i++) d += ` H${x(s.pts[i][0])} V${y(s.pts[i][1])}`;
    const endT = Math.max(s.end, s.pts[s.pts.length - 1][0]);
    d += ` H${x(endT)}`;
    svg +=
      `<path d="${d}" fill="none" stroke="${PLACER_COLOR[placer]}" stroke-width="2.2" stroke-dasharray="${ORDER_DASH[order]}"><title>${labelOf(s.key)}</title></path>` +
      `<circle cx="${x(s.pts[0][0])}" cy="${y(s.pts[0][1])}" r="3" fill="${PLACER_COLOR[placer]}"/>`;
  }
  svg += `</svg>`;
  el.chart.innerHTML = svg;
  el.chartLegend.innerHTML = legendHtml(series);
}

function legendHtml(series) {
  return series
    .map((s) => {
      const { order, placer } = partsOf(s.key);
      const v = bestSoFar(s.key);
      return (
        `<span class="lg"><svg width="30" height="10" aria-hidden="true"><line x1="1" x2="29" y1="5" y2="5" stroke="${PLACER_COLOR[placer]}" stroke-width="2.4" stroke-dasharray="${ORDER_DASH[order]}"/></svg>` +
        `${labelOf(s.key)}${v !== null ? ` <b>${lenText(v)}</b>` : ""}</span>`
      );
    })
    .join("");
}

function statusText(key) {
  const r = state.results[key];
  if (!r) return state.running.has(key) ? `계산 중 (${((state.progress[key] || {}).t || 0).toFixed(0)}초)` : state.phase === "computing" ? "차례를 기다리는 중" : "";
  if (r.status === "ok" && !r.valid) return `<span class="badge bad">검사 실패</span>`;
  if (r.status === "ok" && r.cut === "stopped") return "멈춤. 멈출 때까지 찾은 가장 짧은 배치입니다";
  if (r.status === "ok" && r.cut === "timeout")
    return "조각 하나를 놓는 데 너무 오래 걸려 계산을 끝냈습니다. 그때까지 찾은 가장 짧은 배치입니다";
  if (r.status === "ok") return key === state.safety ? "끝남 (결과가 없을 때를 대비해 함께 계산)" : "끝남";
  if (r.status === "timeout") return `<span class="badge bad">시간 초과</span> ${state.limitText} 안에 첫 배치도 끝나지 않았습니다`;
  if (r.status === "stopped") return "멈춤";
  return `<span class="badge bad">오류</span> ${escapeHtml(r.message)}`;
}

function renderTable() {
  const k = realScale();
  el.theadRow.innerHTML =
    `<th scope="col">조합</th><th scope="col">길이${k ? "" : ` (${state.inst.summary.unit || "도면 단위"})`}</th>` +
    `<th scope="col">사용률</th><th scope="col">처음 배치보다</th><th scope="col">배치해 본 횟수</th><th scope="col">상태</th>`;
  const order = [...state.selected].sort((a, b) => {
    const va = bestSoFar(a), vb = bestSoFar(b);
    if (va === null && vb === null) return 0;
    if (va === null) return 1;
    if (vb === null) return -1;
    return va - vb;
  });
  const done = okResults().filter((r) => r.valid).sort(byLength);
  const win = state.phase !== "computing" && done.length ? done[0].key : null;
  el.tbody.innerHTML = order
    .map((key) => {
      const r = state.results[key];
      const v = bestSoFar(key);
      const first = firstLength(key);
      const p = state.progress[key];
      const evals = r && r.status === "ok" ? r.evals : p ? p.evals : null;
      const util = r && r.status === "ok" ? `${(r.utilization * 100).toFixed(1)}%` : v ? `${((state.inst.summary.total_area / (state.inst.summary.width * v)) * 100).toFixed(1)}%` : "";
      const gain = v && first ? `${(((first - v) / first) * 100).toFixed(1)}% 짧음` : "";
      return (
        `<tr class="${key === win ? "win" : ""}"><th scope="row">${labelOf(key)}${key === win ? ' <span class="badge win">가장 짧음</span>' : ""}${
          state.rec && state.rec.key === key ? ' <span class="badge rec">추천</span>' : ""
        }</th>` +
        `<td>${v !== null ? (k ? fmtCm(v * k) : fmt(v, 6)) : ""}</td><td>${util}</td><td>${gain}</td>` +
        `<td>${evals !== null ? evals.toLocaleString("ko-KR") : ""}</td><td>${statusText(key)}</td></tr>`
      );
    })
    .join("");
}

function renderStrips() {
  const s = state.inst.summary;
  const oks = okResults().sort(byLength);
  const k = realScale();
  const scaleLength = Math.max(...oks.map((r) => r.length), s.lower_bound);
  el.stepOut.textContent = `${state.step} / ${s.pieces}개`;
  el.strips.innerHTML = "";
  const win = oks.filter((r) => r.valid)[0];
  const rest = state.selected.filter((key) => !oks.find((r) => r.key === key));
  for (const r of oks) {
    const card = document.createElement("article");
    const isWin = win && r.key === win.key;
    card.className = isWin ? "strip best" : "strip";
    card.innerHTML =
      `<header><h4>${labelOf(r.key)}${isWin ? ` <span class="badge win">가장 짧음</span>` : ""}</h4>` +
      `<span class="nums">길이 ${fmt(r.length, 6)}${k ? ` (${fmtCm(r.length * k)})` : ""}, 사용률 ${(r.utilization * 100).toFixed(1)}%, ${r.evals.toLocaleString("ko-KR")}번 배치</span>` +
      `<span class="tools">` +
      `<button type="button" class="quiet" data-act="svg" data-m="${r.key}">커터용 SVG</button>` +
      `<button type="button" class="quiet" data-act="dxf" data-m="${r.key}">DXF</button>` +
      `<button type="button" class="quiet" data-act="json" data-m="${r.key}">결과 JSON</button>` +
      `</span></header>` +
      `<div class="canvas">${stripSvg(r, s.width, { scaleLength, upto: state.step, lowerBound: s.lower_bound })}</div>`;
    el.strips.appendChild(card);
  }
  for (const key of rest) {
    const card = document.createElement("article");
    card.className = "strip";
    const r = state.results[key];
    const msg = !r
      ? state.running.has(key)
        ? "계산 중입니다. 시간이 다 되면 가장 짧은 배치를 그립니다."
        : state.phase === "computing"
          ? "차례를 기다리고 있습니다."
          : ""
      : r.status === "timeout"
        ? `시간 초과: ${state.limitText} 안에 첫 배치도 끝나지 않았습니다.`
        : r.status === "stopped"
          ? "멈춰서 결과가 없습니다."
          : escapeHtml(r.message || "");
    card.innerHTML = `<header><h4>${labelOf(key)}</h4></header><p class="msg">${msg}</p>`;
    el.strips.appendChild(card);
  }
}

function onDownload(ev) {
  const b = ev.target.closest("button[data-act]");
  if (!b) return;
  const r = state.results[b.dataset.m];
  const s = state.inst.summary;
  const k = realScale();
  const base = `${s.name}_${r.key.replace("+", "_")}_${state.limitS}s`;
  if (b.dataset.act === "svg") {
    if (k) download(`${base}_mm.svg`, cutSvg(r, s.width, "mm", k * 10), "image/svg+xml");
    else download(`${base}.svg`, cutSvg(r, s.width, s.unit), "image/svg+xml");
  } else if (b.dataset.act === "dxf") {
    if (k) download(`${base}_mm.dxf`, dxf(r, s.width, k * 10, "mm"), "application/dxf");
    else download(`${base}.dxf`, dxf(r, s.width), "application/dxf");
  } else {
    download(`${base}_solution.json`, JSON.stringify(r.solution, null, 1), "application/json");
  }
}
el.strips.addEventListener("click", onDownload);
el.verdict.addEventListener("click", onDownload);

// ---------------------------------------------------------------- 놓는 순서 재생
el.step.addEventListener("input", () => {
  stopPlay();
  state.step = Number(el.step.value);
  renderStrips();
});

el.play.addEventListener("click", () => {
  if (state.timer) return stopPlay();
  const n = state.inst.summary.pieces;
  if (prefersReducedMotion()) {
    state.step = n;
    el.step.value = String(n);
    return renderStrips();
  }
  state.step = 0;
  el.play.textContent = "멈춤";
  const interval = Math.max(40, Math.min(250, 8000 / n));
  state.timer = setInterval(() => {
    state.step += 1;
    el.step.value = String(state.step);
    renderStrips();
    if (state.step >= n) stopPlay();
  }, interval);
});

function stopPlay() {
  if (state.timer) clearInterval(state.timer);
  state.timer = null;
  el.play.textContent = "놓는 순서 재생";
}

function prefersReducedMotion() {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function escapeHtml(s) {
  return String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
}
